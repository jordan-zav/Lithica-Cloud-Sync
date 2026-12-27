# Copyright (c) 2026 Jordan Zavaleta
# This file is part of lithica-cloud-sync.
# lithica-cloud-sync is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from pathlib import Path
import base64
import json
import sqlite3
from contextlib import closing

from .models import LayerError


def project_crs(extracted):
    """Read the project's display CRS separately from each layer's storage CRS."""
    from qgis.core import QgsCoordinateReferenceSystem

    root = Path(getattr(extracted, "root", Path(extracted.geopackage).parent))
    try:
        path = root / "manifest.json"
        if path.stat().st_size > 1024 * 1024:
            return QgsCoordinateReferenceSystem()
        manifest = json.loads(path.read_text(encoding="utf-8-sig"))
        code = manifest.get("crsCode")
        if not isinstance(code, str):
            return QgsCoordinateReferenceSystem()
        crs = QgsCoordinateReferenceSystem(code)
        if crs.isValid():
            return crs

        def from_definition(value):
            result = QgsCoordinateReferenceSystem()
            if isinstance(value, str) and len(value) <= 1024 * 1024:
                value = value.strip()
                if value.startswith("+proj="):
                    result.createFromProj(value)
                elif value.startswith(("PROJCS[", "GEOGCS[", "PROJCRS[", "GEODCRS[", "BOUNDCRS[", "COMPOUNDCRS[")):
                    result.createFromWkt(value)
            return result

        definition = manifest.get("crsDefinition")
        if not definition and manifest.get("coordinateMode", manifest.get("coordinateDisplayMode")) == "projected":
            definition = manifest.get("projectedDefinition")
        crs = from_definition(definition)
        if crs.isValid():
            return crs
        # A private authority code can be registered locally in the GeoPackage
        # even though the desktop EPSG database does not know it.
        authority, separator, number = code.partition(":")
        if separator and number.isdigit():
            with closing(sqlite3.connect(Path(extracted.geopackage).resolve().as_uri() + "?mode=ro", uri=True)) as db:
                row = db.execute(
                    "SELECT definition FROM gpkg_spatial_ref_sys WHERE "
                    "(organization=? AND organization_coordsys_id=?) OR srs_id=? "
                    "ORDER BY CASE WHEN organization=? THEN 0 ELSE 1 END LIMIT 1",
                    (authority, int(number), int(number), authority),
                ).fetchone()
                if row:
                    return from_definition(row[0])
        return crs
    except (OSError, ValueError, AttributeError, sqlite3.Error):
        return QgsCoordinateReferenceSystem()


def pending_raster_count(extracted):
    """Return the unresolved registrations from the current import, if loaded."""
    from qgis.core import QgsProject, QgsLayerTreeGroup

    parent = QgsProject.instance().layerTreeRoot().findGroup("Lithica Mapper" if extracted.product == "mapper" else "Lithica Explorer")
    if parent is not None:
        counts = [child.customProperty("lithica/pendingRasterCount", -1) for child in parent.children()
                  if isinstance(child, QgsLayerTreeGroup) and child.customProperty("lithica/projectId", "") == extracted.project_id]
        if counts and all(count >= 0 for count in counts):
            return sum(counts)
    try:
        with closing(sqlite3.connect(Path(extracted.geopackage).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lithica_raster_layers'").fetchone()
            return db.execute("SELECT count(*) FROM lithica_raster_layers").fetchone()[0] if exists else 0
    except (OSError, sqlite3.Error):
        return 0


def undefined_native_crs(extracted):
    """OGR may supply a guessed geographic CRS for GeoPackage SRS 0/-1."""
    try:
        with closing(sqlite3.connect(Path(extracted.geopackage).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute(
                "SELECT g.table_name,g.srs_id,s.definition FROM gpkg_geometry_columns g "
                "LEFT JOIN gpkg_spatial_ref_sys s ON s.srs_id=g.srs_id"
            )
            return {name for name, identity, definition in rows
                    if identity in (None, -1, 0) or not definition or definition.strip().lower() == "undefined"}
    except sqlite3.Error as error:
        raise LayerError("Cannot validate the stored GeoPackage layer CRS") from error


def restore_embedded_svg_fills(layer):
    """Give QGIS' SVG cache an inline source when a QML fill stores hex data.

    SVGFill's render path uses svgFilePath even for its QByteArray constructor
    in QGIS 3.44. Converting the same bytes to an inline URI preserves the
    embedded texture without modifying the source GeoPackage or writing files.
    """
    from qgis.core import QgsRenderContext, QgsVectorLayer

    if not isinstance(layer, QgsVectorLayer):
        return 0
    renderer = layer.renderer()
    if renderer is None:
        return 0
    repaired = 0

    def visit(symbol):
        nonlocal repaired
        for symbol_layer in symbol.symbolLayers():
            if symbol_layer.layerType() == "SVGFill" and not symbol_layer.svgFilePath():
                data = symbol_layer.properties().get("data", "")
                if data:
                    try:
                        svg = bytes.fromhex(data)
                    except ValueError:
                        continue
                    if svg:
                        symbol_layer.setSvgFilePath("base64:" + base64.b64encode(svg).decode("ascii"))
                        repaired += 1
            child = symbol_layer.subSymbol()
            if child is not None:
                visit(child)

    for symbol in renderer.symbols(QgsRenderContext()):
        visit(symbol)
    if repaired:
        layer.triggerRepaint()
    return repaired


def style_observation_points(layer):
    """Show observation points as markers instead of the faint export default.

    Explorer draws observations with its own map marker and writes only the
    default translucent layer symbol. Symbols the user customised are kept.
    """
    from qgis.core import QgsRenderContext, QgsVectorLayer
    from qgis.PyQt.QtGui import QColor

    if not isinstance(layer, QgsVectorLayer) or layer.fields().indexOf("observation_id") < 0:
        return 0
    renderer = layer.renderer()
    if renderer is None:
        return 0
    changed = 0
    for symbol in renderer.symbols(QgsRenderContext()):
        if symbol.symbolLayerCount() != 1 or symbol.symbolLayer(0).layerType() != "SimpleMarker":
            continue
        marker = symbol.symbolLayer(0)
        if marker.fillColor().getRgb() != (124, 77, 50, 102):
            continue
        marker.setColor(QColor("#c8662f"))
        marker.setStrokeColor(QColor("#ffffff"))
        marker.setStrokeWidth(0.8)
        marker.setSize(5.0)
        changed += 1
    return changed


def open_project_layers(iface, extracted, raster_cache=None):
    from qgis.core import QgsLayerTreeGroup, QgsProject, QgsProviderRegistry, QgsVectorLayer

    project = QgsProject.instance()
    was_empty = not project.mapLayers()
    declared_crs = project_crs(extracted)
    root = project.layerTreeRoot()
    product_name = "Lithica Mapper" if extracted.product == "mapper" else "Lithica Explorer"
    parent = root.findGroup(product_name)
    old_groups = []
    if parent is not None:
        for child in parent.children():
            if not isinstance(child, QgsLayerTreeGroup):
                continue
            identity = child.customProperty("lithica/projectId", "")
            legacy_match = not identity and any(
                node.layer() is not None and node.layer().customProperty("lithica/projectId", "") == extracted.project_id
                for node in child.findLayers()
            )
            if identity == extracted.project_id or legacy_match:
                old_groups.append(child)
    visible = old_groups[0].itemVisibilityChecked() if old_groups else True

    path_str = str(Path(extracted.geopackage))
    ogr = QgsProviderRegistry.instance().providerMetadata("ogr")
    if ogr is None:
        raise LayerError("QGIS OGR provider is unavailable")
    undefined_crs = undefined_native_crs(extracted)

    sub_layers = ogr.querySublayers(path_str)
    layers_to_add = []

    if sub_layers:
        for sub in sub_layers:
            vlayer = QgsVectorLayer(sub.uri(), sub.name(), "ogr")
            if not vlayer.isValid():
                raise LayerError(f"Cannot open GeoPackage layer: {sub.name()}")
            layers_to_add.append(vlayer)
    else:
        # Fallback if no sublayers are returned
        layer = QgsVectorLayer(path_str, extracted.project_name, "ogr")
        if not layer.isValid():
            raise LayerError(f"No valid layers found in {extracted.geopackage.name}")
        layers_to_add.append(layer)

    for layer in layers_to_add:
        if layer.isSpatial() and (not layer.crs().isValid() or layer.name() in undefined_crs):
            raise LayerError(f"{layer.name()}: invalid or missing layer CRS in GeoPackage")

    from .rasters import load_mapper_rasters
    raster_layers, raster_issues = load_mapper_rasters(extracted, raster_cache)
    layers_to_add.extend(raster_layers)

    if parent is None:
        parent = root.addGroup(product_name)
    group = parent.addGroup(extracted.project_name)
    group.setCustomProperty("lithica/projectId", extracted.project_id)
    group.setCustomProperty("lithica/product", extracted.product)
    group.setCustomProperty("lithica/pendingRasterCount", len(raster_issues))
    group.setCustomProperty("lithica/rasterImportIssues", json.dumps(raster_issues))

    def inside_old_groups(node):
        ancestor = node.parent()
        while ancestor is not None:
            if ancestor in old_groups:
                return True
            ancestor = ancestor.parent()
        return False

    external_references = {node.layerId() for node in root.findLayers() if not inside_old_groups(node)}
    for old in old_groups:
        owned = [node.layerId() for node in old.findLayers()
                 if node.layer() is not None and node.layer().customProperty("lithica/projectId", "") == extracted.project_id]
        for node in list(old.findLayers()):
            if node.layerId() in owned and node.layerId() in external_references:
                node.parent().removeChildNode(node)
        project.removeMapLayers([identity for identity in owned if identity not in external_references])
        # Preserve unrelated layers that the user may have placed in the group.
        for child in old.children():
            group.addChildNode(child.clone())
        parent.removeChildNode(old)

    for layer in layers_to_add:
        if isinstance(layer, QgsVectorLayer):
            restore_embedded_svg_fills(layer)
            style_observation_points(layer)
        layer.setCustomProperty("lithica/projectId", extracted.project_id)
        layer.setCustomProperty("lithica/product", extracted.product)
        project.addMapLayer(layer, False)
        node = group.addLayer(layer)
        if layer.customProperty("lithica/rasterId", ""):
            node.setItemVisibilityChecked(layer.customProperty("lithica/initialVisibility", True))

    group.setItemVisibilityChecked(visible)
    if was_empty and declared_crs.isValid():
        # QGIS reprojects for display. Never relabel the stored coordinates or
        # change the CRS of a map that already contains the user's layers.
        project.setCrs(declared_crs)
    if iface and layers_to_add:
        iface.setActiveLayer(layers_to_add[0])
        if group.customProperty("lithica/pendingRasterCount", 0) and hasattr(iface, "messageBar"):
            from .i18n import current_translator
            tr = current_translator()
            iface.messageBar().pushWarning("Lithica Cloud Sync", tr.text("pending_rasters").format(
                count=group.customProperty("lithica/pendingRasterCount", 0)))
    return layers_to_add


def active_project_ids(cache):
    """Protect plugin groups and manually loaded files under the cache root."""
    from qgis.core import QgsProject

    active = set()
    for layer in QgsProject.instance().mapLayers().values():
        identity = layer.customProperty("lithica/projectId", "")
        if identity:
            active.add(identity)
        source = layer.source().split("|", 1)[0]
        if source and Path(source).is_absolute():
            try:
                relative = Path(source).resolve().relative_to(cache.root)
            except (OSError, ValueError):
                continue
            if relative.parts:
                active.add(relative.parts[0])
    return active


def remove_project_layers(cache, project_ids):
    """Take the layers of these cached copies out of the QGIS project."""
    from qgis.core import QgsProject

    folders = [cache.project_root(identity) for identity in project_ids]
    doomed = []
    for layer in QgsProject.instance().mapLayers().values():
        source = layer.source().split("|", 1)[0]
        path = Path(source).resolve() if source and Path(source).is_absolute() else None
        if (layer.customProperty("lithica/projectId", "") in project_ids
                or (path and any(folder in path.parents for folder in folders))):
            doomed.append(layer.id())
    QgsProject.instance().removeMapLayers(doomed)
    return len(doomed)


def zoom_to_layers(canvas, layers):
    from qgis.core import QgsCoordinateTransform, QgsProject, QgsRectangle

    destination = canvas.mapSettings().destinationCrs()
    extent = QgsRectangle()
    for layer in layers:
        if not layer.isSpatial() or (hasattr(layer, "featureCount") and layer.featureCount() == 0):
            continue
        transform = QgsCoordinateTransform(layer.crs(), destination, QgsProject.instance())
        bounds = layer.extent()
        if bounds.isNull():
            continue
        if bounds.isEmpty():
            bounds.grow(0.00001 if layer.crs().isGeographic() else 1.0)
        extent.combineExtentWith(transform.transformBoundingBox(bounds))
    if not extent.isEmpty():
        extent.scale(1.12)
        canvas.setExtent(extent)
        canvas.refresh()

"""Broader import audit: identity, custom CRS, geometry and cached projects."""

import hashlib
import json
import math
import os
import sqlite3
import shutil
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from qgis.core import (
        QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature,
        QgsGeometry, QgsPointXY, QgsProject, QgsVectorFileWriter, QgsVectorLayer,
    )
    from lithica_drive_sync.layers import open_project_layers, project_crs, pending_raster_count
    from lithica_drive_sync.models import ExtractedProject
    from lithica_drive_sync.materials import project_files

    class Iface:
        def __init__(self):
            self.warnings = []

        def setActiveLayer(self, layer):
            pass

        def messageBar(self):
            return self

        def pushWarning(self, title, text):
            self.warnings.append((title, text))

    app = QgsApplication([], False)
    app.initQgis()
    project = QgsProject.instance()
    results = []

    def check(name, operation):
        try:
            detail = operation()
            results.append({"case": name, "passed": True, "detail": detail})
        except Exception as error:
            results.append({"case": name, "passed": False, "error": str(error) or type(error).__name__})
        finally:
            project.clear()

    def geometry_vertices(geometry):
        return [(point.x(), point.y(), point.z() if point.is3D() else None,
                 point.m() if point.isMeasure() else None) for point in geometry.vertices()]

    def inspect_geometry(gpkg, imported):
        verified = 0
        with sqlite3.connect(gpkg.as_uri() + "?mode=ro", uri=True) as db:
            registrations = dict(db.execute("SELECT table_name,column_name FROM gpkg_geometry_columns"))
            for layer in imported:
                if layer.name() not in registrations:
                    continue
                table = layer.name().replace('"', '""')
                column = registrations[layer.name()].replace('"', '""')
                primary = next(row[1] for row in db.execute(f'PRAGMA table_info("{table}")') if row[5])
                original = {}
                for fid, blob in db.execute(f'SELECT "{primary}","{column}" FROM "{table}"'):
                    if blob is None:
                        original[fid] = []
                        continue
                    envelope = (blob[3] >> 1) & 7
                    offset = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[envelope]
                    geometry = QgsGeometry()
                    geometry.fromWkb(blob[offset:])
                    assert not geometry.isNull(), (layer.name(), "invalid source geometry")
                    original[fid] = geometry_vertices(geometry)
                observed = {feature.id(): geometry_vertices(feature.geometry()) for feature in layer.getFeatures()}
                assert observed.keys() == original.keys(), (layer.name(), "feature IDs/count changed")
                for fid, vertices in original.items():
                    assert observed[fid] == vertices, (layer.name(), fid, "stored coordinates changed")
                    verified += 1
        return verified

    try:
        # Keep these fixtures as audit evidence. OGR may retain pooled handles
        # until QGIS exits; do not force-delete files while providers own them.
        with nullcontext(tempfile.mkdtemp(prefix="matrix-")) as directory:
            root = Path(directory)
            gpkg = root / "map.gpkg"
            location = QgsPointXY(-77, -12)
            for index, epsg in enumerate((4326, 32718)):
                geometry_type = "PointZM" if epsg == 4326 else "Point"
                source = QgsVectorLayer(f"{geometry_type}?crs=EPSG:{epsg}", f"points_{epsg}", "memory")
                point = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), source.crs(), project).transform(location)
                feature = QgsFeature()
                feature.setGeometry(QgsGeometry.fromWkt("POINT ZM(-77 -12 123 7)") if epsg == 4326
                                    else QgsGeometry.fromPointXY(point))
                assert source.dataProvider().addFeature(feature)
                options = QgsVectorFileWriter.SaveVectorOptions()
                options.driverName = "GPKG"
                options.layerName = source.name()
                if index:
                    options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
                outcome = QgsVectorFileWriter.writeAsVectorFormatV3(source, str(gpkg), project.transformContext(), options)
                assert outcome[0] == QgsVectorFileWriter.NoError, outcome

            def fixture(kind="explorer", code="EPSG:32718", identity="fixture", name="Project", extra=None):
                metadata = {"crsCode": code, "projectId": identity, "projectName": name, "product": kind}
                metadata.update(extra or {})
                (root / "manifest.json").write_text(json.dumps(metadata), encoding="utf-8")
                return ExtractedProject(identity, name, root, gpkg, kind)

            def import_case(kind, code, existing=None):
                if existing:
                    background = QgsVectorLayer(f"Point?crs={existing}", "user map", "memory")
                    project.addMapLayer(background)
                    project.setCrs(QgsCoordinateReferenceSystem(existing))
                extracted = fixture(kind, code)
                digest = hashlib.sha256(gpkg.read_bytes()).hexdigest()
                imported = open_project_layers(Iface(), extracted)
                expected = QgsCoordinateReferenceSystem(existing or code)
                assert project.crs() == expected, project.crs().authid()
                assert {layer.crs().authid() for layer in imported} == {"EPSG:4326", "EPSG:32718"}
                for layer in imported:
                    for feature in layer.getFeatures():
                        point = QgsCoordinateTransform(layer.crs(), project.crs(), project).transform(feature.geometry().asPoint())
                        assert math.isfinite(point.x()) and math.isfinite(point.y())
                count = inspect_geometry(gpkg, imported)
                assert hashlib.sha256(gpkg.read_bytes()).hexdigest() == digest
                return {"project_crs": project.crs().authid(), "features_unchanged": count}

            for kind in ("explorer", "mapper"):
                for epsg in (4326, 3857, 32718, 32618, 32644, 24878, 29188):
                    for existing in (None, "EPSG:3857", "EPSG:32718"):
                        check(f"{kind}/{epsg}/existing={existing}",
                              lambda k=kind, code=f"EPSG:{epsg}", e=existing: import_case(k, code, e))

            def duplicate_names():
                first = open_project_layers(Iface(), fixture(identity="first", name="Same name"))
                first_ids = {layer.id() for layer in first}
                second = open_project_layers(Iface(), fixture(identity="second", name="Same name"))
                assert first_ids.issubset(project.mapLayers()), "first project removed by a name collision"
                assert all(project.layerTreeRoot().findLayer(identity) is not None for identity in first_ids), "first project's layer-tree nodes removed by a name collision"
                assert len(project.mapLayers()) == 4, "projects with equal names were combined"
                assert len({layer.customProperty("lithica/projectId") for layer in project.mapLayers().values()}) == 2
                return {"independent_projects": 2, "layers": len(project.mapLayers())}

            check("distinct projects with identical names", duplicate_names)

            def repeat_and_rename():
                open_project_layers(Iface(), fixture(identity="stable", name="Old name"))
                open_project_layers(Iface(), fixture(identity="stable", name="New name"))
                assert len(project.mapLayers()) == 2, "renaming a project left duplicate layers"
                open_project_layers(Iface(), fixture(identity="stable", name="New name"))
                assert len(project.mapLayers()) == 2, "repeated imports left duplicate layers"
                return {"layers_after_three_imports": len(project.mapLayers())}

            check("same project reimported and renamed", repeat_and_rename)

            def cross_product_identity():
                first = open_project_layers(Iface(), fixture("explorer", identity="shared-id", name="Shared name"))
                first_ids = {layer.id() for layer in first}
                open_project_layers(Iface(), fixture("mapper", identity="shared-id", name="Shared name"))
                assert first_ids.issubset(project.mapLayers())
                assert len(project.mapLayers()) == 4
                assert all(project.layerTreeRoot().findLayer(identity) is not None for identity in first_ids)
                return {"products_independent": True}

            check("Explorer and Mapper can share a name and ID", cross_product_identity)

            def visibility_and_foreign_layer():
                imported = open_project_layers(Iface(), fixture(identity="stable", name="Project"))
                group = project.layerTreeRoot().findGroup("Lithica Explorer").findGroup("Project")
                group.setItemVisibilityChecked(False)
                foreign = QgsVectorLayer("Point?crs=EPSG:3857", "user layer", "memory")
                project.addMapLayer(foreign, False)
                group.addLayer(foreign)
                foreign_id = foreign.id()
                open_project_layers(Iface(), fixture(identity="stable", name="Renamed"))
                new_group = project.layerTreeRoot().findGroup("Lithica Explorer").findGroup("Renamed")
                assert not new_group.itemVisibilityChecked(), "visibility changed"
                assert foreign_id in project.mapLayers(), "unrelated user layer removed"
                assert new_group.findLayer(foreign_id) is not None, "user layer missing from the tree"
                assert len(project.mapLayers()) == 3
                return {"hidden_group_preserved": True, "foreign_layer_preserved": True}

            check("reimport keeps visibility and unrelated user layers", visibility_and_foreign_layer)

            def outside_reference():
                imported = open_project_layers(Iface(), fixture(identity="stable", name="Project"))
                identity = imported[0].id()
                original = project.layerTreeRoot().findLayer(identity)
                project.layerTreeRoot().addChildNode(original.clone())
                open_project_layers(Iface(), fixture(identity="stable", name="Renamed"))
                assert identity in project.mapLayers(), "a user reference outside the imported group was removed"
                assert project.layerTreeRoot().findLayer(identity) is not None
                return {"external_layer_reference_preserved": True}

            check("reimport preserves user references outside the project group", outside_reference)

            def custom_crs():
                custom = QgsCoordinateReferenceSystem.fromProj("+proj=laea +lat_0=-12.123 +lon_0=-75.987 +datum=WGS84 +units=m +no_defs")
                assert custom.isValid()
                extracted = fixture("mapper", "EPSG:990001", extra={"coordinateMode": "projected", "projectedDefinition": custom.toWkt()})
                assert project_crs(extracted).isValid(), "custom definition ignored"
                imported = open_project_layers(Iface(), extracted)
                for location in (QgsPointXY(-77, -12), QgsPointXY(-70, 5), QgsPointXY(-65, -20)):
                    actual = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), project.crs(), project).transform(location)
                    expected = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), custom, project).transform(location)
                    assert math.hypot(actual.x() - expected.x(), actual.y() - expected.y()) < 1e-6, (project.crs().toProj(), custom.toProj())
                assert inspect_geometry(gpkg, imported) == 2
                return {"custom_crs_preserved": True}

            check("custom projected CRS definition", custom_crs)

            def custom_registered_in_geopackage():
                custom = QgsCoordinateReferenceSystem.fromProj("+proj=laea +lat_0=-12.123 +lon_0=-75.987 +datum=WGS84 +units=m +no_defs")
                with sqlite3.connect(gpkg) as db:
                    db.execute("INSERT OR REPLACE INTO gpkg_spatial_ref_sys VALUES(?,?,?,?,?,?)",
                               ("Private projection", 990002, "EPSG", 990002, custom.toWkt(), "audit fixture"))
                extracted = fixture("explorer", "EPSG:990002")
                assert project_crs(extracted).isValid(), "local CRS definition was ignored"
                open_project_layers(Iface(), extracted)
                assert project.crs().isValid()
                return {"geopackage_custom_definition_recovered": True}

            check("custom CRS definition registered in GeoPackage", custom_registered_in_geopackage)

            def unknown_metadata(missing=False):
                extracted = fixture(code="INVALID:UNKNOWN")
                if missing:
                    (root / "manifest.json").write_text('{}', encoding="utf-8")
                background = QgsVectorLayer("Point?crs=EPSG:3857", "user map", "memory")
                project.addMapLayer(background)
                project.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
                imported = open_project_layers(Iface(), extracted)
                assert not project_crs(extracted).isValid()
                assert project.crs().authid() == "EPSG:3857"
                assert {layer.crs().authid() for layer in imported} == {"EPSG:4326", "EPSG:32718"}
                return {"existing_map_and_native_crs_preserved": True}

            check("unrecognized project CRS cannot relabel valid geometry", unknown_metadata)
            check("legacy missing project CRS preserves the existing map", lambda: unknown_metadata(True))

            def invalid_layer():
                invalid = root / "invalid.gpkg"
                shutil.copy2(gpkg, invalid)
                with sqlite3.connect(invalid) as db:
                    db.execute("UPDATE gpkg_geometry_columns SET srs_id=0 WHERE table_name='points_4326'")
                    db.execute("UPDATE gpkg_contents SET srs_id=0 WHERE table_name='points_4326'")
                background = QgsVectorLayer("Point?crs=EPSG:3857", "user map", "memory")
                project.addMapLayer(background)
                project.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
                extracted = ExtractedProject("broken", "Invalid layer", root, invalid)
                try:
                    open_project_layers(Iface(), extracted)
                except RuntimeError as error:
                    assert "CRS" in str(error)
                else:
                    raise AssertionError("undefined layer CRS was silently accepted")
                assert len(project.mapLayers()) == 1
                assert project.crs().authid() == "EPSG:3857"
                assert project.layerTreeRoot().findGroup("Lithica Explorer") is None
                return {"invalid_source_rejected_before_changing_user_map": True}

            check("invalid native CRS is rejected without partial changes", invalid_layer)

        if os.environ.get("LITHICA_INSPECT_CACHED_TEXTURES") == "1":
            cache = Path(os.environ["APPDATA"]) / "QGIS/QGIS3/profiles/default/python/plugins/lithica_drive_sync/cache"
            for manifest_file in cache.glob("*/current/manifest.json"):
                def inspect_cached(path=manifest_file):
                    manifest = json.loads(path.read_text(encoding="utf-8"))
                    kind = manifest.get("product", "explorer")
                    gpkg = path.parent / ("map.gpkg" if kind == "mapper" else "observations.gpkg")
                    digest = hashlib.sha256(gpkg.read_bytes()).hexdigest()
                    originals = {}
                    for relative, file_path in project_files(path.parent):
                        checksum = hashlib.sha256()
                        with file_path.open("rb") as stream:
                            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                                checksum.update(chunk)
                        originals[relative] = checksum.hexdigest()
                    extracted = ExtractedProject(manifest["projectId"], manifest["projectName"], path.parent, gpkg, kind)
                    iface = Iface()
                    imported = open_project_layers(iface, extracted)
                    count = inspect_geometry(gpkg, imported)
                    with sqlite3.connect(gpkg.as_uri() + "?mode=ro", uri=True) as db:
                        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                        rasters = db.execute("SELECT count(*) FROM lithica_raster_layers").fetchone()[0] if "lithica_raster_layers" in tables else 0
                    unresolved = pending_raster_count(extracted)
                    assert bool(iface.warnings) == bool(unresolved), "pending raster import was not disclosed"
                    if rasters:
                        parent = project.layerTreeRoot().findGroup("Lithica Mapper" if kind == "mapper" else "Lithica Explorer")
                        group = next(child for child in parent.children() if child.customProperty("lithica/projectId", "") == extracted.project_id)
                        assert unresolved == 0, group.customProperty("lithica/rasterImportIssues", "")
                    assert hashlib.sha256(gpkg.read_bytes()).hexdigest() == digest
                    verified = 0
                    for relative, file_path in project_files(path.parent):
                        if relative not in originals:
                            continue
                        checksum = hashlib.sha256()
                        with file_path.open("rb") as stream:
                            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                                checksum.update(chunk)
                        assert checksum.hexdigest() == originals[relative], f"Original file changed: {relative}"
                        verified += 1
                    assert verified == len(originals), "Original files disappeared"
                    return {"name": manifest["projectName"], "product": kind,
                            "project_crs": project.crs().authid(), "features_unchanged": count,
                            "spatial_layers": sum(isinstance(layer, QgsVectorLayer) and layer.isSpatial() for layer in imported),
                            "raster_records": rasters, "rasters_loaded": len([layer for layer in imported if layer.customProperty("lithica/rasterId", "")]),
                            "rasters_pending": unresolved, "original_files_verified": verified, "sha256": digest}
                check(f"cached/{manifest_file.parent.parent.name}", inspect_cached)
        report = {"cases": results, "passed": sum(row["passed"] for row in results), "failed": sum(not row["passed"] for row in results)}
        target = Path(os.environ["DEVRESOURCES_SESSION"]) / "project_import_audit.json"
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        for row in results:
            if not row["passed"]:
                print("FAIL", row["case"], row["error"])
        print(f"Project import audit: {report['passed']} passed, {report['failed']} failed; report={target}")
        assert report["failed"] == 0
    finally:
        project.clear()
        app.exitQgis()


if __name__ == "__main__":
    main()

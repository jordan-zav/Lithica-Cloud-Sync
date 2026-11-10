"""Check project/layer CRS separation and audit downloaded project metadata."""

import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from qgis.core import (
        QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
        QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorFileWriter, QgsVectorLayer,
    )
    from lithica_drive_sync.layers import open_project_layers, project_crs
    from lithica_drive_sync.models import ExtractedProject

    class Iface:
        def setActiveLayer(self, layer):
            pass

    app = QgsApplication([], False)
    app.initQgis()
    project = QgsProject.instance()
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "observations.gpkg"
            projected = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"),
                                               QgsCoordinateReferenceSystem("EPSG:32718"), project).transform(QgsPointXY(-77, -12))
            for index, (code, point) in enumerate(((4326, QgsPointXY(-77, -12)), (32718, projected))):
                layer = QgsVectorLayer(f"Point?crs=EPSG:{code}", f"points_{code}", "memory")
                feature = QgsFeature()
                feature.setGeometry(QgsGeometry.fromPointXY(point))
                assert layer.dataProvider().addFeature(feature)
                options = QgsVectorFileWriter.SaveVectorOptions()
                options.driverName = "GPKG"
                options.layerName = layer.name()
                if index:
                    options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
                result = QgsVectorFileWriter.writeAsVectorFormatV3(layer, str(path), project.transformContext(), options)
                assert result[0] == QgsVectorFileWriter.NoError, result
            (root / "manifest.json").write_text('{"crsCode":"EPSG:32718"}', encoding="utf-8")
            extracted = ExtractedProject("crs-test", "CRS test", root, path)
            digest = hashlib.sha256(path.read_bytes()).digest()
            project.clear()
            imported = open_project_layers(Iface(), extracted)
            assert project.crs().authid() == "EPSG:32718"
            assert {layer.crs().authid() for layer in imported} == {"EPSG:4326", "EPSG:32718"}
            geographic = next(layer for layer in imported if layer.crs().authid() == "EPSG:4326")
            stored = next(geographic.getFeatures()).geometry().asPoint()
            assert abs(stored.x() + 77) < 1e-10 and abs(stored.y() + 12) < 1e-10
            project.clear()
            del imported, geographic
            background = QgsVectorLayer("Point?crs=EPSG:3857", "existing map", "memory")
            project.addMapLayer(background)
            project.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
            imported = open_project_layers(Iface(), extracted)
            assert project.crs().authid() == "EPSG:3857"
            assert hashlib.sha256(path.read_bytes()).digest() == digest
            (root / "manifest.json").write_text('{"crsCode":"INVALID:SRC"}', encoding="utf-8")
            assert not project_crs(extracted).isValid()
            project.clear()
            del imported
            print("CRS regression: PASS (manifest 32718, mixed layer CRS preserved, existing map 3857 unchanged)")

        if os.environ.get("LITHICA_INSPECT_CACHED_TEXTURES") == "1":
            cache = Path(os.environ["APPDATA"]) / "QGIS/QGIS3/profiles/default/python/plugins/lithica_drive_sync/cache"
            for manifest_file in cache.glob("*/current/manifest.json"):
                manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
                kind = manifest.get("product", "explorer")
                gpkg = manifest_file.parent / ("map.gpkg" if kind == "mapper" else "observations.gpkg")
                if not gpkg.exists():
                    continue
                extracted = ExtractedProject(manifest["projectId"], manifest["projectName"], manifest_file.parent, gpkg, kind)
                digest = hashlib.sha256(gpkg.read_bytes()).digest()
                project.clear()
                imported = open_project_layers(Iface(), extracted)
                declared = project_crs(extracted)
                if declared.isValid():
                    assert project.crs() == declared
                with sqlite3.connect(gpkg.as_uri() + "?mode=ro", uri=True) as db:
                    expected = dict(db.execute("SELECT table_name,srs_id FROM gpkg_geometry_columns"))
                for layer in imported:
                    if layer.name() in expected:
                        assert layer.crs().isValid(), layer.name()
                        assert layer.crs().authid() == f"EPSG:{expected[layer.name()]}", (layer.name(), layer.crs().authid())
                assert digest == hashlib.sha256(gpkg.read_bytes()).digest()
                print(f"Cached {kind}: project={declared.authid()}, layers={sorted({layer.crs().authid() for layer in imported if layer.isSpatial()})}, original unchanged")
                project.clear()
                del imported
    finally:
        project.clear()
        app.exitQgis()


if __name__ == "__main__":
    main()

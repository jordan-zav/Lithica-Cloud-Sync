"""Independent analytical checks of Mapper homographies and raster placement."""

import copy
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import subprocess
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    import numpy as np
    from osgeo import gdal
    from qgis.core import (QgsApplication, QgsRasterLayer, QgsVectorLayer, QgsProject,
                           QgsFeature, QgsGeometry, QgsPointXY, QgsVectorFileWriter,
                           QgsMapSettings, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                           QgsMapRendererSequentialJob)
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor, QImage
    from lithica_drive_sync import rasters
    from lithica_drive_sync.materials import local_asset
    from lithica_drive_sync.models import ExtractedProject

    app = QgsApplication([], False)
    app.initQgis()
    report = []
    root = Path(tempfile.mkdtemp(prefix="raster-audit-"))

    def check(name, operation):
        detail = operation()
        report.append({"case": name, "passed": True, "detail": detail})
        print("PASS", name)

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def transform(matrix, points):
        # Test oracle: analytic input matrix, independent of fitted coefficients.
        values = np.array([[p[0], p[1], 1] for p in points]) @ matrix.T
        return values[:, :2] / values[:, 2:3]

    try:
        width, height = 32, 24
        x, y = np.meshgrid(np.arange(width), np.arange(height))
        rgba = np.stack((x * 7, y * 9, np.full_like(x, 42), np.where((x < 5) & (y < 4), 0, 255))).astype(np.uint8)
        memory = gdal.GetDriverByName("MEM").Create("", width, height, 4, gdal.GDT_Byte)
        for index, interpretation in enumerate((gdal.GCI_RedBand, gdal.GCI_GreenBand, gdal.GCI_BlueBand, gdal.GCI_AlphaBand)):
            memory.GetRasterBand(index + 1).WriteArray(rgba[index])
            memory.GetRasterBand(index + 1).SetColorInterpretation(interpretation)
        source_path = root / "image.png"
        output = gdal.GetDriverByName("PNG").CreateCopy(str(source_path), memory)
        output = memory = None
        source_hash = digest(source_path)
        gpkg = root / "map.gpkg"
        with sqlite3.connect(gpkg) as db:
            db.execute("CREATE TABLE lithica_raster_layers(layer_id TEXT PRIMARY KEY,metadata_json TEXT,draw_order INTEGER)")
        extracted = ExtractedProject("raster-project", "Raster project", root, gpkg, "mapper")

        def metadata(matrix, mode="legacyProjective"):
            pixels = [(0, 0), (width, 0), (width, height), (0, height)]
            coordinates = transform(matrix, pixels)
            return {"id": "raster-1", "name": "Map image", "renderedFile": "image.png",
                    "width": width, "height": height, "visible": False, "opacity": 0.5,
                    "georeferenceMode": mode, "crs": {"authority": "EPSG", "code": 32718},
                    "controlPoints": [{"pixelX": p[0], "pixelY": p[1], "x": g[0], "y": g[1]}
                                      for p, g in zip(pixels, coordinates)]}

        affine = np.array([[2., 0, 500000], [0, -2., 8700000], [0, 0, 1.]])
        local_projective = np.array([[2., 0.4, 0], [-0.1, -1.8, 0], [0.002, 0.001, 1.]])
        projective = np.array([[1., 0, 500000], [0, 1., 8700000], [0, 0, 1.]]) @ local_projective

        def affine_pixels():
            data = metadata(affine, "rectangle")
            target = rasters.derive_raster(extracted, data, root / "derived")
            ds = gdal.Open(str(target))
            assert (ds.RasterXSize, ds.RasterYSize) == (width, height)
            assert np.allclose(ds.GetGeoTransform(), (500000, 2, 0, 8700000, 0, -2), rtol=0, atol=1e-7)
            actual = ds.ReadAsArray()
            assert np.array_equal(actual[3], rgba[3])
            assert np.max(abs(actual[:3, rgba[3] > 0].astype(int) - rgba[:3, rgba[3] > 0].astype(int))) <= 1
            assert ds.GetMetadataItem("LITHICA_SOURCE_SHA256") == source_hash
            layer = QgsRasterLayer(str(target), "Analytic rectangle", "gdal")
            assert layer.isValid() and layer.crs().authid() == "EPSG:32718"
            assert layer.extent().contains(500001, 8699999)
            ds = None
            assert digest(source_path) == source_hash
            return {"dimensions": [width, height], "pixels_match": True, "source_unchanged": True}

        check("affine rectangle: orientation, pixel centers, alpha and SRC", affine_pixels)

        def projective_pixels():
            data = metadata(projective)
            fitted = rasters.homography(data["controlPoints"])
            probes = [(a, b) for a in np.linspace(0, width, 11) for b in np.linspace(0, height, 9)]
            error = np.max(np.linalg.norm(rasters.map_pixels(fitted, probes) - transform(projective, probes), axis=1))
            assert error < 1e-6, error
            target = rasters.derive_raster(extracted, data, root / "derived")
            stamp = target.stat().st_mtime_ns
            assert rasters.derive_raster(extracted, data, root / "derived") == target
            assert target.stat().st_mtime_ns == stamp, "cache reused by rewriting the file"
            ds = gdal.Open(str(target))
            values = ds.ReadAsArray()
            gt = ds.GetGeoTransform()
            points = [(gt[0] + (i + 0.5) * gt[1], gt[3] + (j + 0.5) * gt[5])
                      for j in range(ds.RasterYSize) for i in range(ds.RasterXSize)]
            pixels = transform(np.linalg.inv(projective), points)
            checked = 0
            for index, (px, py) in enumerate(pixels):
                row, col = divmod(index, ds.RasterXSize)
                if 7 < px < width - 2 and 6 < py < height - 2:
                    assert abs(int(values[0, row, col]) - (px - 0.5) * 7) <= 1.01
                    assert abs(int(values[1, row, col]) - (py - 0.5) * 9) <= 1.01
                    assert values[2, row, col] == 42 and values[3, row, col] == 255
                    checked += 1
                elif px < -1e-6 or py < -1e-6 or px > width + 1e-6 or py > height + 1e-6:
                    assert values[3, row, col] == 0
            assert checked > 50
            ds = None
            return {"analytical_probes": len(probes), "max_error_map_units": float(error), "pixels_checked": checked}

        check("projective mapping: independent inverse sampling and cache reuse", projective_pixels)

        def mapper_rectangle_contract():
            # Exact convex pixel fixture from Mapper cfe383c's session test,
            # scaled to our image. Ground controls describe a rectangle.
            original_pixels = np.array([(120., 70.), (920., 140.), (780., 740.), (180., 660.)])
            pixels = original_pixels * np.array([width / 1000, height / 800])
            ground = np.array([(500000., 8660100.), (500200., 8660100.),
                               (500200., 8660000.), (500000., 8660000.)])
            data = metadata(affine, "rectangle")
            data["controlPoints"] = [dict(pixelX=p[0], pixelY=p[1], x=g[0], y=g[1])
                                     for p, g in zip(pixels, ground)]
            fitted = rasters.homography(data["controlPoints"])
            assert np.max(np.linalg.norm(rasters.map_pixels(fitted, pixels) - ground, axis=1)) < 1e-6
            # An independent 8-equation solve checks points between controls.
            rows, rhs = [], []
            for (px, py), (gx, gy) in zip(pixels, ground - ground[0]):
                rows.extend(([px, py, 1, 0, 0, 0, -gx*px, -gx*py],
                             [0, 0, 0, px, py, 1, -gy*px, -gy*py]))
                rhs.extend((gx, gy))
            oracle = np.r_[np.linalg.solve(rows, rhs), 1].reshape(3, 3)
            probes = [(a, b) for a in np.linspace(0, width, 11) for b in np.linspace(0, height, 9)]
            error = np.max(np.linalg.norm(rasters.map_pixels(fitted, probes) -
                                          (transform(oracle, probes) + ground[0]), axis=1))
            assert error < 1e-6, error
            target = rasters.derive_raster(extracted, data, root / "derived")
            layer = QgsRasterLayer(str(target), "Mapper perspective rectangle", "gdal")
            assert layer.isValid() and layer.crs().authid() == "EPSG:32718"
            assert all(layer.extent().contains(float(g[0]), float(g[1])) for g in ground)
            ds = gdal.Open(str(target))
            assert np.count_nonzero(ds.ReadAsArray()[3]) > 100
            ds = None
            assert digest(source_path) == source_hash

            # Reproduce Mapper's current two-triangle display geometry at its
            # four controls, including the UTM -> Web Mercator camera mapping.
            crs = QgsCoordinateReferenceSystem("EPSG:32718")
            screen = QgsCoordinateReferenceSystem("EPSG:3857")
            forward = QgsCoordinateTransform(crs, screen, QgsProject.instance())
            inverse = QgsCoordinateTransform(screen, crs, QgsProject.instance())
            corners = rasters.map_pixels(fitted, [(0, 0), (width, 0), (width, height), (0, height)])
            screen_corners = np.array([(p.x(), p.y()) for p in
                                      (forward.transform(QgsPointXY(*g)) for g in corners)])
            display_errors = []
            for (px, py), expected in zip(pixels, ground):
                u, v = px / width, py / height
                if v <= u:
                    weights = np.array([1-u, u-v, v, 0])
                else:
                    weights = np.array([1-v, 0, u, v-u])
                point = inverse.transform(QgsPointXY(*(weights @ screen_corners)))
                display_errors.append(float(np.linalg.norm(np.array([point.x(), point.y()]) - expected)))
            return {"upstream_commit": "cfe383c", "analytical_probes": len(probes),
                    "maximum_homography_error_m": float(error), "qgis_import": True,
                    "simulated_mapper_two_triangle_errors_m": display_errors,
                    "simulation_only_no_flutter_execution": True}

        check("Mapper perspective rectangle contract and display mesh review", mapper_rectangle_contract)

        def geographic_raster():
            transform_matrix = np.array([[0.0002, 0, -77], [0, -0.0002, -12], [0, 0, 1.]])
            data = metadata(transform_matrix, "rectangle")
            data["crs"]["code"] = 4326
            target = rasters.derive_raster(extracted, data, root / "derived")
            layer = QgsRasterLayer(str(target), "Geographic raster", "gdal")
            assert layer.isValid() and layer.crs().authid() == "EPSG:4326"
            assert abs(layer.extent().xMinimum() + 77) < 1e-10
            return {"geographic_crs_preserved": True}

        check("geographic raster retains degrees and its own SRC", geographic_raster)

        def invalid_controls():
            variants = []
            base = metadata(affine)
            for change in ("duplicate", "collinear", "nan", "missing-image", "wrong-size", "unknown-crs", "polygon", "horizon"):
                data = copy.deepcopy(base)
                if change == "duplicate": data["controlPoints"][1] = data["controlPoints"][0]
                elif change == "collinear":
                    for index, point in enumerate(data["controlPoints"]): point.update(x=index, y=index)
                elif change == "nan": data["controlPoints"][0]["x"] = float("nan")
                elif change == "missing-image": data["renderedFile"] = "../image.png"
                elif change == "wrong-size": data["width"] = 99
                elif change == "unknown-crs": data["crs"] = {"authority": "INVALID", "code": 999}
                elif change == "polygon": data["georeferenceMode"] = "polygon"
                elif change == "horizon": data = metadata(np.array([[1., 0, 0], [0, 1., 0], [2 / width, 0, -1.]]))
                try:
                    rasters.derive_raster(extracted, data, root / "rejected")
                except rasters.RasterImportError:
                    variants.append(change)
                else:
                    raise AssertionError(f"Invalid raster accepted: {change}")
            with patch.object(rasters, "MAX_PIXELS", 10):
                try: rasters.derive_raster(extracted, base, root / "rejected")
                except rasters.RasterImportError: variants.append("pixel-limit")
                else: raise AssertionError("pixel limit ignored")
            assert digest(source_path) == source_hash
            return {"rejected": variants}

        check("unsafe or unsupported rasters remain pending without changing sources", invalid_controls)

        def layer_metadata():
            data = metadata(affine, "rectangle")
            with sqlite3.connect(gpkg) as db:
                db.execute("INSERT INTO lithica_raster_layers VALUES(?,?,0)", (data["id"], json.dumps(data)))
            original = digest(gpkg)
            layers, issues = rasters.load_mapper_rasters(extracted, root / "derived")
            assert len(layers) == 1 and not issues
            assert layers[0].customProperty("lithica/initialVisibility") is False
            assert abs(layers[0].renderer().opacity() - 0.5) < 1e-9
            assert digest(gpkg) == original
            return {"visible_false_preserved": True, "opacity_preserved": True}

        check("raster layer preserves visibility, opacity and original GeoPackage", layer_metadata)

        def worker_preparation():
            for run in range(5):
                with ThreadPoolExecutor(max_workers=2) as executor:
                    jobs = [executor.submit(rasters.prepare_mapper_rasters, extracted, root / f"worker-cache-{run}") for _ in range(2)]
                    for job in jobs:
                        issues = job.result(timeout=30)
                        assert issues == [], issues
            processes = [subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--worker", str(root), str(root / "process-cache")],
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                         for _ in range(2)]
            for process in processes:
                stdout, stderr = process.communicate(timeout=45)
                assert process.returncode == 0, stderr[-2000:]
                assert json.loads(stdout.strip().splitlines()[-1])["issues"] == [], stdout
            layers, issues = rasters.load_mapper_rasters(extracted, root / "process-cache")
            assert len(layers) == 1 and not issues
            return {"thread_races_checked": 5, "concurrent_processes": 2, "main_thread_layer_creation": "passed"}

        check("worker preparation and concurrent reuse of the same derived raster", worker_preparation)

        def project_roundtrip():
            from lithica_drive_sync.layers import open_project_layers, pending_raster_count, restore_embedded_svg_fills
            project = QgsProject.instance()
            project.clear()
            native = QgsVectorLayer("Point?crs=EPSG:4326", "observations", "memory")
            feature = QgsFeature()
            feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(-77, -12)))
            assert native.dataProvider().addFeature(feature)
            pipeline_gpkg = root / "pipeline.gpkg"
            options = QgsVectorFileWriter.SaveVectorOptions()
            options.driverName = "GPKG"
            options.layerName = "observations"
            result = QgsVectorFileWriter.writeAsVectorFormatV3(native, str(pipeline_gpkg), project.transformContext(), options)
            assert result[0] == QgsVectorFileWriter.NoError, result
            data = metadata(affine, "rectangle")
            with sqlite3.connect(pipeline_gpkg) as db:
                db.execute("CREATE TABLE lithica_raster_layers(layer_id TEXT PRIMARY KEY,metadata_json TEXT,draw_order INTEGER)")
                db.execute("INSERT INTO lithica_raster_layers VALUES(?,?,0)", (data["id"], json.dumps(data)))
            (root / "manifest.json").write_text('{"crsCode":"EPSG:32718"}', encoding="utf-8")
            item = ExtractedProject("pipeline", "With raster", root, pipeline_gpkg, "mapper")
            original = digest(pipeline_gpkg)

            class Iface:
                def __init__(self): self.warnings = []
                def setActiveLayer(self, layer): pass
                def messageBar(self): return self
                def pushWarning(self, title, text): self.warnings.append(text)

            iface = Iface()
            imported = open_project_layers(iface, item, root / "derived")
            loaded = [layer for layer in imported if isinstance(layer, QgsRasterLayer)]
            assert len(loaded) == 1 and not iface.warnings
            assert pending_raster_count(item) == 0
            assert project.crs().authid() == "EPSG:32718"
            assert not project.layerTreeRoot().findLayer(loaded[0].id()).itemVisibilityChecked()
            assert restore_embedded_svg_fills(loaded[0]) == 0
            count = len(project.mapLayers())
            open_project_layers(iface, item, root / "derived")
            assert len(project.mapLayers()) == count
            saved = root / "roundtrip.qgz"
            assert project.write(str(saved))
            project.clear()
            assert project.read(str(saved))
            loaded = [layer for layer in project.mapLayers().values() if isinstance(layer, QgsRasterLayer)]
            assert len(loaded) == 1 and loaded[0].isValid()
            assert loaded[0].crs().authid() == "EPSG:32718"
            assert not project.layerTreeRoot().findLayer(loaded[0].id()).itemVisibilityChecked()
            assert abs(loaded[0].renderer().opacity() - 0.5) < 1e-9
            assert digest(pipeline_gpkg) == original and digest(source_path) == source_hash
            project.clear()
            return {"mixed_import": "passed", "reimport": "passed", "qgz_roundtrip": "passed"}

        check("complete vector/raster import, reimport and saved QGIS project", project_roundtrip)

        if os.environ.get("LITHICA_INSPECT_CACHED_TEXTURES") == "1":
            def actual_mapper():
                cache = Path(os.environ["APPDATA"]) / "QGIS/QGIS3/profiles/default/python/plugins/lithica_drive_sync/cache"
                checked = []
                for manifest_path in cache.glob("*/current/manifest.json"):
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    if manifest.get("product") != "mapper": continue
                    item = ExtractedProject(manifest["projectId"], manifest["projectName"], manifest_path.parent,
                                            manifest_path.parent / "map.gpkg", "mapper")
                    records = rasters.raster_records(item)
                    for identity, data, error in records:
                        assert error is None
                        image_path = local_asset(item.root, data["renderedFile"])
                        before = {str(path): digest(path) for path in (item.geopackage, image_path)}
                        target = rasters.derive_raster(item, data, root / "actual-derived")
                        fitted = rasters.homography(data["controlPoints"])
                        coordinates = rasters.map_pixels(fitted, [[p["pixelX"], p["pixelY"]] for p in data["controlPoints"]])
                        residual = np.linalg.norm(coordinates - np.array([[p["x"], p["y"]] for p in data["controlPoints"]]), axis=1)
                        assert residual.max() < 1e-5, residual
                        # Compare the stored homography with Mapper's 16-cell
                        # triangular display mesh at each triangle centroid.
                        mesh_error = 0.
                        for row in range(16):
                            for column in range(16):
                                x0, x1 = data["width"] * column / 16, data["width"] * (column + 1) / 16
                                y0, y1 = data["height"] * row / 16, data["height"] * (row + 1) / 16
                                for triangle in (((x0, y0), (x1, y0), (x1, y1)), ((x0, y0), (x1, y1), (x0, y1))):
                                    centroid = np.mean(triangle, axis=0)
                                    exact = rasters.map_pixels(fitted, [centroid])[0]
                                    displayed = rasters.map_pixels(fitted, triangle).mean(axis=0)
                                    mesh_error = max(mesh_error, np.linalg.norm(exact - displayed))
                        layer = QgsRasterLayer(str(target), data["name"], "gdal")
                        assert layer.isValid() and layer.crs().authid() == f"{data['crs']['authority']}:{data['crs']['code']}"
                        rendering = []
                        for epsg in (4326, 3857):
                            destination = QgsCoordinateReferenceSystem(f"EPSG:{epsg}")
                            settings = QgsMapSettings()
                            settings.setLayers([layer])
                            settings.setDestinationCrs(destination)
                            settings.setExtent(QgsCoordinateTransform(layer.crs(), destination, QgsProject.instance()).transformBoundingBox(layer.extent()))
                            settings.setOutputSize(QSize(512, 512))
                            settings.setBackgroundColor(QColor(0, 0, 0, 0))
                            job = QgsMapRendererSequentialJob(settings)
                            job.start()
                            job.waitForFinished()
                            assert not job.errors(), [error.message for error in job.errors()]
                            image = job.renderedImage().convertToFormat(QImage.Format.Format_RGBA8888)
                            pixels = np.frombuffer(image.constBits().asstring(image.sizeInBytes()), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
                            count = int(np.count_nonzero(pixels[:, 3::4]))
                            assert count > 1000, "QGIS rendered a blank raster"
                            preview = Path(os.environ["DEVRESOURCES_SESSION"]) / f"raster_qgis_{epsg}.png"
                            assert image.save(str(preview))
                            rendering.append({"destination_crs": f"EPSG:{epsg}", "nontransparent_pixels": count, "preview": str(preview)})
                        for path in (item.geopackage, image_path): assert digest(path) == before[str(path)]
                        checked.append({"project": item.project_name, "crs": layer.crs().authid(),
                                        "maximum_control_residual": float(residual.max()),
                                        "maximum_difference_from_app_display_mesh": float(mesh_error),
                                        "qgis_rendering": rendering, "derived": str(target)})
                assert checked, "no real raster fixtures found"
                return checked

            check("real Mapper raster: control residual, QGIS readability and unchanged originals", actual_mapper)
        target = Path(os.environ["DEVRESOURCES_SESSION"]) / "raster_import_audit.json"
        target.write_text(json.dumps({"checks": report}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Raster import audit: {len(report)} groups PASS; report={target}")
    finally:
        app.exitQgis()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        from qgis.core import QgsApplication
        from lithica_drive_sync.models import ExtractedProject
        from lithica_drive_sync.rasters import prepare_mapper_rasters
        app = QgsApplication([], False)
        app.initQgis()
        try:
            root = Path(sys.argv[2])
            item = ExtractedProject("worker", "Worker", root, root / "map.gpkg", "mapper")
            print(json.dumps({"issues": prepare_mapper_rasters(item, Path(sys.argv[3]))}))
        finally:
            app.exitQgis()
    else:
        main()

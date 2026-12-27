"""Exercise the panel with a temporary cache and a synthetic, offline Drive."""

import hashlib
import json
import os
import sys
import tempfile
import time
import zipfile
from concurrent.futures import CancelledError
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from qgis.core import (
        QgsApplication, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry,
        QgsVectorFileWriter, QgsPointXY, Qgis,
    )
    from qgis.gui import QgsMapCanvas
    from qgis.PyQt.QtWidgets import QMainWindow, QMessageBox, QWidget
    from qgis.PyQt.QtTest import QTest
    from qgis.PyQt.QtGui import QColor, QFont, QPalette
    from lithica_drive_sync import dock
    from lithica_drive_sync.models import ProjectFile
    from lithica_drive_sync.oauth import TokenSet
    from lithica_drive_sync.credential_store import MemoryCredentialStore
    from lithica_drive_sync.cache import ProjectCache

    root = Path(tempfile.mkdtemp(prefix="cloud-panel-"))
    app = QgsApplication([], True, str(root))
    app.initQgis()
    window = QMainWindow()
    canvas = QgsMapCanvas(window)
    project = QgsProject.instance()
    iface = SimpleNamespace(mainWindow=lambda: window, setActiveLayer=lambda layer: None,
                            mapCanvas=lambda: canvas)
    cache = ProjectCache(root / "copies")
    store = MemoryCredentialStore()
    store.save(TokenSet("synthetic", datetime.now(timezone.utc) + timedelta(hours=1)))
    files = []
    calls = []
    payloads = {}

    def download(token, file, path, progress):
        calls.append(file.id)
        data = payloads[file.id]
        with path.open("wb") as stream:
            stream.write(data[:512])
            progress(512, len(data))
            time.sleep(.3)
            stream.write(data[512:])
            progress(len(data), len(data))

    def wait():
        deadline = time.monotonic() + 15
        while panel._future is not None:
            assert time.monotonic() < deadline, panel.status.text()
            QTest.qWait(25)
        assert panel.picker.isEnabled()

    try:
        for product, filename, schema in (("mapper", "map.gpkg", "v2"),
                                          ("explorer", "observations.gpkg", "v1")):
            source = QgsVectorLayer("Point?crs=EPSG:4326", "stations", "memory")
            for x in (-77.0, -76.9):
                feature = QgsFeature()
                feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, -12.0)))
                assert source.dataProvider().addFeature(feature)
            options = QgsVectorFileWriter.SaveVectorOptions()
            options.driverName = "GPKG"
            result = QgsVectorFileWriter.writeAsVectorFormatV3(
                source, str(root / filename), project.transformContext(), options)
            assert result[0] == QgsVectorFileWriter.NoError
            with zipfile.ZipFile(root / "copy.zip", "w") as archive:
                archive.write(root / filename, filename)
                archive.writestr("manifest.json", json.dumps({
                    "projectId": product, "product": product, "syncSchema": "lithica.drive.sync." + schema,
                    "projectName": "Trabajo " + product, "crsCode": "EPSG:4326",
                }))
                archive.writestr("assets/photo.jpg", b"placeholder")
                archive.writestr("observations.json", json.dumps([
                    {"photos": [{"archiveAssetPath": "assets/photo.jpg"}]}]))
            data = (root / "copy.zip").read_bytes()
            payloads[product] = data
            files.append(ProjectFile(product, "lithica-project-" + product + ".zip",
                                     datetime.now(timezone.utc), len(data),
                                     hashlib.md5(data, usedforsecurity=False).hexdigest(), product))
        fake = SimpleNamespace(download=download, list_projects=lambda token: files,
                               account_email=lambda token: "test@example.invalid")
        with patch.object(dock, "QgisCredentialStore", return_value=store), \
                patch.object(dock, "ProjectCache", return_value=cache), \
                patch.object(dock, "DriveClient", return_value=fake):
            panel = dock.LithicaDriveDock(iface, Path(dock.__file__).parent)
        panel.show()
        panel.resize(360, 720)
        panel.language.setCurrentIndex(1)
        assert panel.connect_button.text() == "Conectar"
        panel.refresh_button.click()
        wait()
        assert panel.picker.items.count() == 2, panel.status.text()
        assert panel.account_label.text() == "test@example.invalid"
        panel.picker.product.setCurrentIndex(2)
        assert panel.picker.items.count() == 1
        panel.download_button.click()
        deadline = time.monotonic() + 10
        while panel.progress.maximum() != 100:
            assert panel._future is not None and time.monotonic() < deadline, panel.status.text()
            QTest.qWait(10)
        panel.cancel_download.click()
        wait()
        assert not cache.inventory(), panel.status.text()
        panel.download_button.click()
        wait()
        assert len(project.mapLayers()) == 1, panel.status.text()
        assert panel._summary["photos"] == 1 and panel._summary["files"] == 0

        # A newer file in Drive is offered as an update, but not while its layers are open.
        current = panel.projects
        newer = [replace(file, md5_checksum="0" * 32) if file.id == "mapper" else file
                 for file in current]
        panel._projects_loaded(newer)
        assert panel.download_button.text() == "Actualizar y abrir"
        panel.download_button.click()
        assert panel._future is None and "Retira del mapa" in panel.status.text()
        panel._projects_loaded(current)
        assert panel.download_button.text() == "Abrir copia local"
        panel.download_button.click()
        wait()
        assert calls == ["mapper", "mapper"]
        # Declining keeps the copy and its layers.
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            panel.clear_cache()
        assert len(cache.inventory()) == 1 and project.mapLayers()
        panel.picker.product.setCurrentIndex(1)
        panel.download_button.click()
        wait()
        assert len(cache.inventory()) == 2, panel.status.text()
        panel.disconnect_button.click()
        panel.language.setCurrentIndex(2)
        panel.picker.product.setCurrentIndex(0)
        panel.picker.source.setCurrentIndex(2)
        assert panel.picker.items.count() == 2
        assert panel.download_button.text() == "Open local copy"
        project.clear()
        panel.download_button.click()
        wait()
        assert len(project.mapLayers()) == 1, panel.status.text()
        assert calls == ["mapper", "mapper", "explorer"]
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            panel.clear_cache()
        # Everything downloaded goes, including the open copy and its layers.
        assert not cache.inventory(), panel.status.text()
        assert not project.mapLayers() and panel._downloaded_project is None
        assert not list(cache.root.rglob("*.gpkg"))
        panel._is_connected = True
        panel._projects_loaded(files)

        shots = os.environ.get("LITHICA_PANEL_SHOTS")
        if shots:
            panel.settings.setValue("LithicaDriveSync/languageMode", "es")
            panel.language.setCurrentIndex(0)
            panel.language.setCurrentIndex(1)
            panel.picker.source.setCurrentIndex(1)
            project.clear()
            panel.download_button.click()
            wait()
            light = app.palette()
            dark = QPalette(QColor("#3a3a3a"), QColor("#2b2b2b"))
            for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text,
                         QPalette.ColorRole.ButtonText):
                dark.setColor(role, QColor("#eeeeee"))
            dark.setColor(QPalette.ColorRole.Base, QColor("#2f2f2f"))
            for name, palette in (("light", light), ("dark", dark)):
                app.setStyle("Fusion")
                app.setFont(QFont("Segoe UI", 9))
                app.setPalette(palette)
                # QGIS applies its theme before plugins build their widgets.
                panel.language.setCurrentIndex(0)
                panel.language.setCurrentIndex(1)
                panel.picker.source.setCurrentIndex(1)
                panel.resize(380, 1040)
                QTest.qWait(200)
                assert panel.grab().save(str(Path(shots) / f"panel-{name}.png"))
                overflow = panel.widget().horizontalScrollBar().maximum()
                assert overflow == 0, f"panel needs horizontal scrolling: {overflow}px"
                panel.resize(290, 1040)
                QTest.qWait(150)
                assert not panel.clear_button.isHidden()
                overflow = panel.widget().horizontalScrollBar().maximum()
                wide = sorted(((w.minimumSizeHint().width(), type(w).__name__) for w in
                               panel.widget().widget().findChildren(QWidget)), reverse=True)[:6]
                assert overflow == 0, f"narrow panel overflows {overflow}px: {wide}"
    
        # Unloading during a download cancels it and frees the cache.
        panel._projects_loaded(files)
        panel._is_connected = True
        store.save(TokenSet("synthetic", datetime.now(timezone.utc) + timedelta(hours=1)))
        project.clear()
        cache_before = set(cache.inventory())
        panel.picker.source.setCurrentIndex(0)
        panel.picker.product.setCurrentIndex(0)
        panel.picker.items.setCurrentRow(0)
        panel._update_buttons()
        assert panel.picker.selected() is not None
        if panel.picker.local_copy(panel.picker.selected()) is None:
            panel.download_button.click()
            pending = panel._future
            QTest.qWait(100)
            panel.shutdown()
            assert panel._future is None and not panel._lock.isLocked()
            try:
                pending.result(timeout=10)
            except CancelledError:
                pass
            assert set(cache.inventory()) == cache_before
        panel.close()
        print(Qgis.QGIS_VERSION, "Cloud Sync panel PASS")
    finally:
        project.clear()
        window.close()
        app.exitQgis()


if __name__ == "__main__":
    main()

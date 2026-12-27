"""Run on the development PC using the QGIS Python environment."""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from qgis.core import QgsApplication
    from qgis.PyQt.QtWidgets import QLabel, QPushButton
    from qgis.PyQt.QtGui import QImage
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtTest import QTest
    from lithica_drive_sync.i18n import Translator
    from lithica_drive_sync.materials_dialog import ProjectMaterialsDialog, PhotoDialog
    from lithica_drive_sync.models import ExtractedProject

    app = QgsApplication([], True)
    app.initQgis()
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = QImage(800, 600, QImage.Format.Format_RGB32)
            image.fill(0xFF00AA00)
            assert image.save(str(root / "photo.png"))
            (root / "voice.m4a").write_bytes(b"dispatch fixture")
            (root / "video.mp4").write_bytes(b"dispatch fixture")
            (root / "notes.txt").write_text("field notes", encoding="utf-8")
            (root / "stamped.png").write_bytes((root / "photo.png").read_bytes())
            (root / "observations.json").write_text(json.dumps([{
                "sampleId": "EST-12", "title": "Talud", "geometryType": "dataPoint", "notes": "Fractura",
                "recordedAt": "2026-06-25T15:47:57", "location": {"latitude": -12.0, "longitude": -77.0},
                "templateFields": {"rqd_percent": "75"}, "rmrRating": {"total": 57},
                "photos": [{"archiveAssetPath": "photo.png", "archiveOriginalAssetPath": "photo.png",
                            "archiveStampedAssetPath": "stamped.png"},
                           {"archiveAssetPath": "voice.m4a", "mediaType": "voice"},
                           {"archiveAssetPath": "video.mp4", "mediaType": "video"}],
            }, {"id": "obs-123456", "geometryType": "line", "photos": []}]), encoding="utf-8")
            project = ExtractedProject("test", "Campo", root, root / "observations.gpkg")
            for language in ("es", "en"):
                dialog = ProjectMaterialsDialog(project, Translator(language))
                assert dialog.font().pointSizeF() >= 11
                dialog.show()
                app.processEvents()
                texts = [dialog.stations.item(i).text() for i in range(dialog.stations.count())]
                assert not any("obs-123456" in text for text in texts), texts
                station = dialog.stations.currentItem()
                assert station.text().startswith("Talud")
                assert [tile.property("kind") for tile in dialog.tiles] == ["photo", "audio", "video"]
                page = " ".join(label.text() for label in dialog.page.findChildren(QLabel))
                assert "75" in page and "57" in page and "Fractura" in page and "-77" in page
                opened = []

                def inspect_popup(popup):
                    popup.show()
                    app.processEvents()
                    initial = popup.view.transform().m11()
                    popup.zoom_in.click()
                    assert popup.view.transform().m11() > initial
                    popup.zoom_out.click()
                    assert abs(popup.view.transform().m11() - initial) < 0.001
                    popup.fit_button.click()
                    assert popup.view._fit
                    assert popup.view.scene().items()[0].pixmap().size() == image.size()
                    opened.append(popup.windowTitle())
                    popup.close()
                    return 0

                with patch.object(PhotoDialog, "exec", inspect_popup):
                    QTest.mouseClick(dialog.tiles[0], Qt.MouseButton.LeftButton)
                    original = next(button for button in dialog.page.findChildren(QPushButton))
                    original.click()
                assert len(opened) == 2
                with patch("lithica_drive_sync.media_player.MediaDialog") as player:
                    dialog.tiles[1].click()
                    assert player.call_args.args[1] == "audio"
                    dialog.tiles[2].click()
                    assert player.call_args.args[1] == "video"
                others = next(dialog.stations.item(i) for i in range(dialog.stations.count())
                              if dialog.stations.item(i).text().startswith(Translator(language).text("other_files")))
                dialog.stations.setCurrentItem(others)
                names = [dialog.files.item(i).text() for i in range(dialog.files.count())]
                assert names == ["notes.txt"], names
                dialog.search.setText("EST-12")
                assert not station.isHidden() and others.isHidden()
                dialog.search.setText("no match")
                assert station.isHidden()
                dialog.search.clear()
                assert not station.isHidden()
                shots = os.environ.get("LITHICA_PANEL_SHOTS")
                if shots and language == "es":
                    dialog.stations.setCurrentItem(station)
                    app.processEvents()
                    assert dialog.grab().save(str(Path(shots) / "materials.png"))
                dialog.close()
                del dialog
        print("PyQGIS materials viewer: PASS (readable font, click-to-enlarge, zoom, fit, Spanish/English, search)")
    finally:
        app.exitQgis()


if __name__ == "__main__":
    main()

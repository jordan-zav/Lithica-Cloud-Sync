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
            (root / "observations.json").write_text(json.dumps([{
                "sampleId": "EST-12", "notes": "Fractura", "photos": [{
                    "archiveAssetPath": "photo.png",
                }, {"archiveAssetPath": "voice.m4a", "mediaType": "voice"},
                   {"archiveAssetPath": "video.mp4", "mediaType": "video"}],
            }]), encoding="utf-8")
            project = ExtractedProject("test", "Campo", root, root / "observations.gpkg")
            for language in ("es", "en"):
                dialog = ProjectMaterialsDialog(project, Translator(language))
                assert dialog.font().pointSizeF() >= 12
                dialog.show()
                app.processEvents()
                records = dialog.tree.topLevelItem(1)
                station = records.child(0)
                photo = station.child(0)
                dialog.tree.setCurrentItem(photo)
                assert not dialog.preview.pixmap().isNull()
                assert dialog.open_button.isEnabled()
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
                    QTest.mouseClick(dialog.preview, Qt.MouseButton.LeftButton)
                assert len(opened) == 1
                gallery = dialog.tree.topLevelItem(2)
                others = dialog.tree.topLevelItem(3)
                assert gallery.childCount() == 3
                assert [gallery.child(i).childCount() for i in range(3)] == [1, 1, 1]
                for index in range(3):
                    assert not gallery.child(index).child(0).icon(0).isNull()
                other_names = [others.child(i).text(0) for i in range(others.childCount())]
                assert "notes.txt" in other_names
                assert not any(name.endswith((".png", ".mp4", ".m4a")) for name in other_names)
                with patch("lithica_drive_sync.media_player.MediaDialog") as player:
                    dialog.tree.setCurrentItem(station.child(1))
                    assert not dialog.play_button.isHidden()
                    dialog.play_button.click()
                    assert player.call_args.args[1] == "audio"
                    dialog.tree.setCurrentItem(station.child(2))
                    dialog.play_button.click()
                    assert player.call_args.args[1] == "video"
                dialog.tree.setCurrentItem(photo)
                dialog.search.setText("EST-12")
                assert not station.isHidden()
                assert not photo.isHidden()
                dialog.search.setText("no match")
                assert records.isHidden()
                dialog.search.clear()
                assert not records.isHidden()
                dialog.close()
                del dialog
        print("PyQGIS materials viewer: PASS (readable font, click-to-enlarge, zoom, fit, Spanish/English, search)")
    finally:
        app.exitQgis()


if __name__ == "__main__":
    main()

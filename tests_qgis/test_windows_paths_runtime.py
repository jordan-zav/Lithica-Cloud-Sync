"""Exercise download/extraction and Qt previews beyond Win32 MAX_PATH."""

import json
import os
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from qgis.core import QgsApplication
    from qgis.PyQt.QtGui import QImage, QImageReader
    from lithica_drive_sync.cache import ProjectCache
    from lithica_drive_sync.models import ProjectFile
    from lithica_drive_sync.sync_service import SyncService
    from lithica_drive_sync.materials import local_asset, project_files
    from lithica_drive_sync.materials_dialog import ProjectMaterialsDialog
    from lithica_drive_sync.i18n import Translator

    app = QgsApplication([], True)
    app.initQgis()
    try:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            image = QImage(40, 40, QImage.Format.Format_RGB32)
            image.fill(0xFF009900)
            assert image.save(str(root / "source.png"))
            relative = "assets/media/photo-" + "a" * 170 + ".png"
            source = root / "source.zip"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("manifest.json", json.dumps({
                    "syncSchema": "lithica.drive.sync.v1", "projectId": "p1", "projectName": "Estación 1",
                }))
                archive.writestr("observations.gpkg", b"SQLite format 3\x00")
                archive.writestr("observations.json", json.dumps([{
                    "sampleId": "EST-01", "photos": [{"archiveAssetPath": relative}],
                }]))
                archive.write(root / "source.png", relative)

            class FakeDrive:
                def download(self, token, remote, target):
                    target.write_bytes(source.read_bytes())

            cache = ProjectCache(root / "cache")
            remote = ProjectFile("drive-file", "Estación 1.zip", datetime.now(timezone.utc), source.stat().st_size)
            project = SyncService(FakeDrive(), cache).download_project("unused", remote)
            assert len(str(project.root / relative)) > 260
            attachment = local_asset(project.root, relative)
            assert attachment is not None
            assert relative in dict(project_files(project.root))
            reader = QImageReader(str(attachment))
            assert not reader.read().isNull()
            del reader  # Qt holds the source file open for the reader's lifetime.
            dialog = ProjectMaterialsDialog(project, Translator("es"))
            dialog.tree.setCurrentItem(dialog.tree.topLevelItem(1).child(0).child(0))
            assert not dialog.preview.pixmap().isNull()
            assert dialog.open_button.isEnabled()
            dialog.close()
            del dialog
            # Cache replacement must also remove old long-path media safely.
            SyncService(FakeDrive(), cache).download_project("unused", remote)
            cache.remove_copy(project)
            assert not (project.root / relative).parent.exists()
            print("Long Windows paths: PASS (ZIP download, extraction, promotion, photo preview, replacement)")
    finally:
        app.exitQgis()


if __name__ == "__main__":
    main()

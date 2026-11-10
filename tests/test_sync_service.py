import hashlib
import json
import zipfile
import pytest
from datetime import datetime, timezone

from lithica_drive_sync.cache import ProjectCache
from lithica_drive_sync.models import ProjectFile
from lithica_drive_sync.sync_service import SyncService, SyncError


class FakeDrive:
    def __init__(self, source):
        self.source = source

    def download(self, token, project, target):
        target.write_bytes(self.source.read_bytes())
        return target


def test_download_validate_and_promote(tmp_path):
    source = tmp_path / "remote.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr(
            "manifest.json",
            json.dumps(
                {
                    "syncSchema": "lithica.drive.sync.v1",
                    "projectId": "p1",
                    "projectName": "Project One",
                }
            ),
        )
        archive.writestr("observations.gpkg", b"SQLite format 3\x00")
    checksum = hashlib.md5(source.read_bytes()).hexdigest()
    remote = ProjectFile(
        id="file1",
        name="lithica-project-p1.zip",
        modified_time=datetime(2026, 6, 27, tzinfo=timezone.utc),
        size=source.stat().st_size,
        md5_checksum=checksum,
    )
    service = SyncService(FakeDrive(source), ProjectCache(tmp_path / "cache"))

    local = service.download_project("token", remote)

    assert local.project_id == "p1"
    assert local.geopackage.exists()
    assert local.geopackage.parent.name == "current"


@pytest.mark.parametrize("name,metadata_id", [("Estación 1.zip", None), ("Estación 1.zip", "p1")])
def test_named_explorer_zip_uses_validated_manifest_identity(tmp_path, name, metadata_id):
    source = tmp_path / "remote.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("manifest.json", json.dumps({
            "syncSchema": "lithica.drive.sync.v1", "projectId": "p1", "projectName": "Estación 1",
        }))
        archive.writestr("observations.gpkg", b"SQLite format 3\x00")
        archive.writestr("assets/media/photo.jpg", b"photo")
    remote = ProjectFile("file1", name, datetime.now(timezone.utc), source.stat().st_size,
                         project_id=metadata_id)
    cache = ProjectCache(tmp_path / "cache")
    local = SyncService(FakeDrive(source), cache).download_project("token", remote)
    assert local.project_id == "p1"
    assert local.root == cache.project_root("p1") / "current"
    assert (local.root / "assets/media/photo.jpg").read_bytes() == b"photo"


@pytest.mark.parametrize("name,metadata_id,product", [
    ("lithica-project-other.zip", None, "explorer"),
    ("Estación 1.zip", "other", "explorer"),
    ("Estación 1.zip", None, "mapper"),
])
def test_mismatched_project_identity_or_product_keeps_existing_cache(tmp_path, name, metadata_id, product):
    source = tmp_path / "remote.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("manifest.json", json.dumps({
            "syncSchema": "lithica.drive.sync.v1", "projectId": "p1", "projectName": "Estación 1",
        }))
        archive.writestr("observations.gpkg", b"SQLite format 3\x00")
    cache = ProjectCache(tmp_path / "cache")
    current = cache.project_root("p1") / "current"
    current.mkdir(parents=True)
    (current / "original.txt").write_text("keep", encoding="utf-8")
    remote = ProjectFile("file1", name, datetime.now(timezone.utc), source.stat().st_size,
                         source_product=product, project_id=metadata_id)
    with pytest.raises(SyncError):
        SyncService(FakeDrive(source), cache).download_project("token", remote)
    assert (current / "original.txt").read_text(encoding="utf-8") == "keep"

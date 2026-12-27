import json

import pytest

from lithica_drive_sync.materials import (
    local_asset, media_references, project_files, read_materials, media_kind,
)
from lithica_drive_sync.paths import filesystem_path


def test_explorer_original_and_stamped_photos_stay_linked_to_station(tmp_path):
    media = tmp_path / "assets" / "media"
    media.mkdir(parents=True)
    original = media / "original.jpg"
    original.write_bytes(b"original")
    (media / "stamped.jpg").write_bytes(b"stamped")
    station = {"sampleId": "EST-12", "notes": "Fractura", "photos": [{
        "archiveOriginalAssetPath": "assets/media/original.jpg",
        "archiveAssetPath": "assets/media/original.jpg",
        "archiveStampedAssetPath": "assets/media/stamped.jpg",
        "takenAt": "2026-11-08T10:00:00",
    }]}
    (tmp_path / "observations.json").write_text(json.dumps([station]), encoding="utf-8")
    data = read_materials(tmp_path)
    assert data["observations"][0]["notes"] == "Fractura"
    references = list(media_references(tmp_path, data["observations"][0]))
    assert len(references) == 2
    assert references[0][2] == filesystem_path(original).resolve()
    assert references[1][0] == "archiveStampedAssetPath"
    assert references[1][3]["takenAt"] == "2026-11-08T10:00:00"


@pytest.mark.parametrize("reference", [
    "../outside.jpg", "/outside.jpg", "C:/outside.jpg", "C:outside.jpg",
    "\\\\server\\share\\outside.jpg", "https://example.com/photo.jpg",
    "file:///outside.jpg", "assets/../../outside.jpg", None,
])
def test_attachment_reference_cannot_escape_backup(tmp_path, reference):
    assert local_asset(tmp_path, reference) is None


def test_missing_and_legacy_phone_media_are_visible_but_not_opened(tmp_path):
    station = {"photos": [
        {"archiveAssetPath": "assets/media/missing.jpg"},
        {"fileName": "phone.jpg", "filePath": str(tmp_path / "phone.jpg")},
    ]}
    (tmp_path / "phone.jpg").write_bytes(b"not a portable attachment")
    references = list(media_references(tmp_path, station))
    assert len(references) == 2
    assert all(reference[2] is None for reference in references)


def test_corrupt_observations_do_not_hide_other_project_files(tmp_path):
    (tmp_path / "observations.json").write_text("{broken", encoding="utf-8")
    (tmp_path / "project.json").write_text('{"name":"Campo"}', encoding="utf-8")
    (tmp_path / "field.csv").write_text("station,value\nA,1", encoding="utf-8")
    result = read_materials(tmp_path)
    assert result["project"]["name"] == "Campo"
    assert result["observations"] == []
    assert result["warnings"]
    assert "field.csv" in dict(project_files(tmp_path))


def test_mapper_backup_without_observation_json_is_supported(tmp_path):
    (tmp_path / "manifest.json").write_text('{"product":"mapper"}', encoding="utf-8")
    result = read_materials(tmp_path)
    assert result["manifest"]["product"] == "mapper"
    assert result["observations"] == []
    assert not result["warnings"]


def test_large_or_wrong_shape_observation_json_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr("lithica_drive_sync.materials.MAX_JSON_BYTES", 10)
    (tmp_path / "observations.json").write_text('[{"id":"too large"}]', encoding="utf-8")
    assert read_materials(tmp_path)["warnings"]
    (tmp_path / "observations.json").write_text('[1]', encoding="utf-8")
    assert read_materials(tmp_path)["warnings"]


@pytest.mark.parametrize("filename,record,expected", [
    ("PHOTO.JPG", {}, "photo"), ("video.mp4", {"mediaType": "photo"}, "video"),
    ("voice.m4a", {}, "audio"), ("recording", {"mediaType": "voice"}, "audio"),
    ("form.pdf", {}, "other"), ("map.gpkg", {}, "other"),
    ("notes.json", {}, "other"), ("clip.webm", {}, "video"),
])
def test_file_category_uses_media_extension_and_record_type(filename, record, expected):
    assert media_kind(filename, record) == expected


def test_summary_counts_recordings_once_and_skips_app_data(tmp_path):
    import json

    from lithica_drive_sync.materials import summary

    for name in ("original.jpg", "stamped.jpg", "report.pdf", "layers.json", "map.gpkg", "map.gpkg-wal"):
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "observations.json").write_text(json.dumps([{"photos": [{
        "archiveOriginalAssetPath": "original.jpg", "archiveStampedAssetPath": "stamped.jpg"}]}]),
        encoding="utf-8")
    assert summary(tmp_path, "map.gpkg") == (1, 1)

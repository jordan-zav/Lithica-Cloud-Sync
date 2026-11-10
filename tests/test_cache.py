from pathlib import Path
import json

import pytest

from lithica_drive_sync.cache import CacheError, ProjectCache


def test_promote_replaces_current_atomically(tmp_path):
    cache = ProjectCache(tmp_path)
    pending = cache.prepare_pending("p1")
    (pending / "observations.gpkg").write_bytes(b"new")

    current = cache.promote("p1")

    assert (current / "observations.gpkg").read_bytes() == b"new"
    assert not pending.exists()


def test_clear_rejects_path_outside_cache(tmp_path):
    cache = ProjectCache(tmp_path / "cache")
    outside = tmp_path / "outside"
    outside.mkdir()

    with pytest.raises(CacheError, match="outside"):
        cache.clear_path(outside)


@pytest.mark.parametrize("project_id", [".", "..", "../other", "a/b", "a b", ""])
def test_manifest_identity_cannot_alias_another_cache_path(tmp_path, project_id):
    with pytest.raises(CacheError):
        ProjectCache(tmp_path).project_root(project_id)


def test_project_names_use_downloaded_manifest_not_identifier(tmp_path):
    cache = ProjectCache(tmp_path)
    current = cache.project_root("uuid-project") / "current"
    current.mkdir(parents=True)
    (current / "manifest.json").write_text(json.dumps({"projectName": "Mapa regional"}), encoding="utf-8")
    cache.save_state("uuid-project", {"driveFileId": "drive-file", "projectName": "Old name"})
    assert cache.project_names() == {"drive-file": "Mapa regional"}


def test_broken_cached_manifest_does_not_break_inventory(tmp_path):
    cache = ProjectCache(tmp_path)
    cache.save_state("p1", {"driveFileId": "file1"})
    assert cache.project_names() == {}

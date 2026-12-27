import json
from datetime import datetime, timezone
from errno import ENOSPC
from urllib.error import HTTPError, URLError

from lithica_drive_sync.cache import ProjectCache
from lithica_drive_sync.catalog import same_version, short_name
from lithica_drive_sync.drive_client import DriveError
from lithica_drive_sync.i18n import TEXT, Translator
from lithica_drive_sync.models import LayerError, ProjectFile
from lithica_drive_sync.sync_service import SyncError


def project(**changes):
    values = dict(id="f1", name="Estación 1.zip",
                  modified_time=datetime(2026, 12, 1, tzinfo=timezone.utc), size=10,
                  md5_checksum="abc")
    values.update(changes)
    return ProjectFile(**values)


def test_identical_files_are_recognised():
    assert same_version(project(), project(md5_checksum="ABC"))
    assert not same_version(project(), project(md5_checksum="def"))
    assert same_version(project(md5_checksum=None), project(md5_checksum=None))
    assert not same_version(project(md5_checksum=None), project(md5_checksum=None, size=11))


def test_identifiers_are_shortened_until_a_name_is_known():
    name = "lithica-project-0f8fad5b-d9cb-469f-a165-70867728950e.zip"
    assert short_name(project(name=name)) == "#0f8fad5b"
    assert short_name(project(name=name, project_name="Cerro")) == "Cerro"


def test_every_text_exists_in_both_languages():
    assert set(TEXT["en"]) == set(TEXT["es"])


def test_every_spanish_variant_and_fallback():
    for code in ("es", "es_PE", "es-419", "ES_es"):
        assert Translator(code).locale == "es"
    for code in ("en_GB", "pt_BR", "fr", "est", ""):
        assert Translator(code).locale == "en"


def chained(error, cause):
    error.__cause__ = cause
    return error


def test_failures_are_explained_in_the_panel_language():
    tr = Translator("es")
    cases = (
        (chained(DriveError("x"), HTTPError("u", 403, "no", {}, None)), "forbidden"),
        (chained(DriveError("x"), URLError("offline")), "network_error"),
        (chained(DriveError("x"), OSError(ENOSPC, "full")), "disk_full"),
        (OSError(ENOSPC, "full"), "disk_full"),
        (SyncError("Project identity does not match the Drive filename"), "mismatch"),
        (SyncError("project_in_use"), "project_in_use"),
    )
    for error, key in cases:
        assert tr.error(error) == TEXT["es"][key]
    assert tr.error(LayerError("capa x")).startswith("No se pudieron abrir las capas")


def write_copy(root, identity, state):
    current = root / identity / "current"
    current.mkdir(parents=True)
    (current / "observations.gpkg").write_bytes(b"data")
    (current / "manifest.json").write_text(
        json.dumps({"projectId": identity, "projectName": "P " + identity}), encoding="utf-8")
    (root / identity / "state.json").write_text(json.dumps(state), encoding="utf-8")


def test_inventory_reads_old_copies_and_cleanup_protects_open_projects(tmp_path):
    cache = ProjectCache(tmp_path)
    for identity in ("open", "idle"):
        # State written by 2.0.4 has no size.
        write_copy(cache.root, identity, {"driveFileId": "f-" + identity,
                                          "modifiedTime": "2026-12-01T00:00:00+00:00"})
    write_copy(cache.root, "broken", {})
    assert set(cache.inventory()) == {"f-open", "f-idle"}
    removable = list(cache.removable({"open"}))
    assert [item.project_id for item in removable] == ["idle"]
    cache.remove_copy(removable[0])
    assert set(cache.inventory()) == {"f-open"}
    assert (cache.root / "open" / "current" / "observations.gpkg").is_file()

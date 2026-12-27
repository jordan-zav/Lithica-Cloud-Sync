import sys
from datetime import datetime, timezone

import pytest

from lithica_drive_sync.credential_store import QgisCredentialStore
from lithica_drive_sync.oauth import TokenSet
from lithica_drive_sync.secret_box import WindowsSecretBox


class Settings(dict):
    def value(self, key, default="", type=str):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value

    def remove(self, key):
        self.pop(key, None)


class Config:
    def __init__(self):
        self.data = {}

    def config(self, key):
        return self.data.get(key, "")

    def setConfig(self, key, value):
        self.data[key] = value

    def setName(self, name):
        pass

    def setMethod(self, method):
        pass

    def id(self):
        return "legacy1"


class Manager:
    def __init__(self):
        self.stored = None

    def masterPasswordIsSet(self):
        return self.stored is not None

    def loadAuthenticationConfig(self, config_id, config, full):
        config.data = dict(self.stored.data)
        return True

    def removeAuthenticationConfig(self, config_id):
        self.stored = None


class Box:
    def protect(self, data):
        return data[::-1]

    def unprotect(self, data):
        return data[::-1]


TOKEN = TokenSet(
    access_token="access-value",
    refresh_token="refresh-value",
    expires_at=datetime(2027, 1, 1, tzinfo=timezone.utc),
)


def store(settings, manager, box=Box()):
    return QgisCredentialStore(manager, Config, settings, box)


def test_sign_in_survives_a_restart_without_master_password():
    settings, manager = Settings(), Manager()
    store(settings, manager).save(TOKEN)
    assert store(settings, manager).load() == TOKEN
    assert "refresh-value" not in str(settings)
    store(settings, manager).clear()
    assert store(settings, manager).load() is None


def test_sign_in_from_the_auth_database_is_moved():
    settings, manager = Settings(), Manager()
    manager.stored = Config()
    manager.masterPasswordIsSet = lambda: True
    manager.storeAuthenticationConfig = lambda config: (True, config)
    store(settings, manager, box=None).save(TOKEN)
    manager.stored.data = {
        "password": '{"access_token":"access-value","refresh_token":"refresh-value",'
        '"expires_at":"2027-01-01T00:00:00+00:00",'
        '"scope":"https://www.googleapis.com/auth/drive.readonly"}'
    }
    assert store(settings, manager).load() == TOKEN
    assert manager.stored is None
    assert store(settings, manager).load() == TOKEN


def test_unreadable_saved_value_means_signed_out():
    settings = Settings({QgisCredentialStore.PROTECTED_KEY: "not base64 !"})
    assert store(settings, Manager()).load() is None


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is a Windows service")
def test_windows_encryption_round_trip():
    box = WindowsSecretBox()
    protected = box.protect(b"refresh-value")
    assert b"refresh-value" not in protected
    assert box.unprotect(protected) == b"refresh-value"
    with pytest.raises(OSError):
        box.unprotect(b"not protected data")

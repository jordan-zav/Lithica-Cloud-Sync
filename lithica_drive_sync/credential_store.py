# Copyright (c) 2026 Jordan Zavaleta
# This file is part of lithica-cloud-sync.
# lithica-cloud-sync is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import base64
import json
from abc import ABC, abstractmethod
from datetime import datetime

from .config import DRIVE_FILE_SCOPE
from .oauth import TokenSet
from .secret_box import system_secret_box


class CredentialStore(ABC):
    @abstractmethod
    def load(self) -> TokenSet | None:
        raise NotImplementedError

    @abstractmethod
    def save(self, token: TokenSet) -> None:
        raise NotImplementedError

    @abstractmethod
    def clear(self) -> None:
        raise NotImplementedError


class MemoryCredentialStore(CredentialStore):
    def __init__(self):
        self._token = None

    def load(self) -> TokenSet | None:
        return self._token

    def save(self, token: TokenSet) -> None:
        self._token = token

    def clear(self) -> None:
        self._token = None


def _encode(token: TokenSet) -> str:
    return json.dumps(
        {
            "access_token": token.access_token,
            "refresh_token": token.refresh_token,
            "expires_at": token.expires_at.isoformat(),
            "scope": DRIVE_FILE_SCOPE,
        }
    )


def _decode(text: str) -> TokenSet | None:
    try:
        payload = json.loads(text)
        if payload.get("scope") != DRIVE_FILE_SCOPE:
            return None
        return TokenSet(
            access_token=payload["access_token"],
            refresh_token=payload.get("refresh_token"),
            expires_at=datetime.fromisoformat(payload["expires_at"]),
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


class QgisCredentialStore(CredentialStore):
    """Keeps the Drive sign-in between QGIS sessions.

    On Windows the tokens are encrypted for the current user and saved in the
    QGIS settings, so no QGIS master password is needed. Elsewhere they go to
    the QGIS authentication database.
    """

    SETTINGS_KEY = "lithica_drive_sync/auth_config_id"
    PROTECTED_KEY = "lithica_drive_sync/protected_token"

    def __init__(self, manager=None, config_type=None, settings=None, box=None):
        if settings is None:
            from qgis.core import QgsApplication, QgsAuthMethodConfig, QgsSettings

            manager = QgsApplication.authManager()
            config_type = QgsAuthMethodConfig
            settings = QgsSettings()
            box = system_secret_box()
        self._manager = manager
        self._config_type = config_type
        self._settings = settings
        self._box = box
        self._memory = MemoryCredentialStore()

    def load(self) -> TokenSet | None:
        active = self._memory.load()
        if active is not None:
            return active
        if self._box is not None:
            protected = self._settings.value(self.PROTECTED_KEY, "", type=str)
            if protected:
                try:
                    data = self._box.unprotect(base64.b64decode(protected))
                    return _decode(data.decode("utf-8"))
                except (OSError, ValueError):
                    return None
        token = self._load_from_auth_database()
        if token is not None and self._box is not None:
            self.save(token)
        return token

    def save(self, token: TokenSet) -> None:
        self._memory.save(token)
        if not token.refresh_token:
            return
        if self._box is not None:
            try:
                protected = self._box.protect(_encode(token).encode("utf-8"))
            except OSError:
                pass
            else:
                self._settings.setValue(
                    self.PROTECTED_KEY, base64.b64encode(protected).decode("ascii")
                )
                self._remove_from_auth_database()
                return
        self._save_to_auth_database(token)

    def clear(self) -> None:
        self._memory.clear()
        self._settings.remove(self.PROTECTED_KEY)
        self._remove_from_auth_database()

    def _load_from_auth_database(self) -> TokenSet | None:
        config_id = self._settings.value(self.SETTINGS_KEY, "", type=str)
        if not config_id:
            return None
        config = self._config_type()
        loaded = self._manager.loadAuthenticationConfig(config_id, config, True)
        if isinstance(loaded, tuple):
            loaded, config = loaded
        if not loaded:
            return None
        return _decode(config.config("password"))

    def _save_to_auth_database(self, token: TokenSet) -> None:
        if self._manager.masterPasswordIsSet() is False:
            return
        config = self._config_type()
        config.setName("Lithica Drive Sync OAuth")
        config.setMethod("Basic")
        config.setConfig("username", "oauth")
        config.setConfig("password", _encode(token))
        existing = self._settings.value(self.SETTINGS_KEY, "", type=str)
        if existing:
            config.setId(existing)
            stored = self._manager.updateAuthenticationConfig(config)
        else:
            stored = self._manager.storeAuthenticationConfig(config)
            if isinstance(stored, tuple):
                stored, config = stored
        if stored:
            self._settings.setValue(self.SETTINGS_KEY, config.id())

    def _remove_from_auth_database(self) -> None:
        config_id = self._settings.value(self.SETTINGS_KEY, "", type=str)
        if config_id:
            self._manager.removeAuthenticationConfig(config_id)
        self._settings.remove(self.SETTINGS_KEY)

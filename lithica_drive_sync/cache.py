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

import json
import shutil
from pathlib import Path

from .paths import filesystem_path


class CacheError(ValueError):
    pass


class ProjectCache:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def project_root(self, project_id: str) -> Path:
        safe = "".join(c for c in project_id if c.isalnum() or c in "._-")
        if not safe or safe != project_id or safe in (".", ".."):
            raise CacheError("Invalid project id")
        return self.root / safe

    def prepare_pending(self, project_id: str) -> Path:
        pending = self.project_root(project_id) / "pending"
        if pending.exists():
            shutil.rmtree(filesystem_path(pending))
        pending.mkdir(parents=True)
        return pending

    def promote(self, project_id: str) -> Path:
        project = self.project_root(project_id)
        pending, current = project / "pending", project / "current"
        if not pending.is_dir():
            raise CacheError("Pending project does not exist")
        previous = project / "previous"
        if previous.exists():
            shutil.rmtree(filesystem_path(previous))
        if current.exists():
            current.rename(previous)
        try:
            pending.rename(current)
        except OSError:
            if previous.exists() and not current.exists():
                previous.rename(current)
            raise
        if previous.exists():
            shutil.rmtree(filesystem_path(previous))
        return current

    def save_state(self, project_id: str, state: dict) -> None:
        path = self.project_root(project_id) / "state.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(state, indent=2), encoding="utf-8")
        temp.replace(path)

    def clear_path(self, path: Path) -> None:
        resolved = Path(path).resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise CacheError("Refusing to clear a path outside cache")
        if resolved.exists():
            shutil.rmtree(filesystem_path(resolved), ignore_errors=True)

    def project_names(self) -> dict[str, str]:
        """Resolve private Drive metadata from already downloaded manifests."""
        names = {}
        for state_path in self.root.glob("*/state.json"):
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
                manifest_path = state_path.parent / "current" / "manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                file_id = state.get("driveFileId")
                name = manifest.get("projectName")
                if isinstance(file_id, str) and isinstance(name, str) and name.strip():
                    names[file_id] = name.strip()
            except (OSError, ValueError, AttributeError):
                continue
        return names

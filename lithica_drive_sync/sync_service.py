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

import hashlib
import shutil

from .archive import validate_and_extract
from .cache import ProjectCache
from .config import PROJECT_PREFIX
from .models import ExtractedProject, ProjectFile
from .paths import filesystem_path


class SyncError(RuntimeError):
    pass


class SyncService:
    def __init__(self, drive_client, cache: ProjectCache):
        self.drive_client = drive_client
        self.cache = cache

    def download_project(
        self, access_token: str, remote: ProjectFile, *, progress=None, protected=()
    ) -> ExtractedProject:
        expected_id = remote.project_id
        if not expected_id and remote.name.startswith(PROJECT_PREFIX) and remote.name.endswith(".zip"):
            expected_id = remote.name[len(PROJECT_PREFIX):-4]
        # appProperties can be private to the uploading OAuth application. For
        # named ZIPs without visible metadata, trust the validated manifest ID.
        staging_id = "d-" + hashlib.sha256(remote.id.encode("utf-8")).hexdigest()[:24]
        pending = self.cache.prepare_pending(staging_id)
        canonical_pending = None
        zip_path = pending / "project.zip"
        try:
            if progress:
                self.drive_client.download(access_token, remote, zip_path, progress=progress)
                progress(zip_path.stat().st_size, remote.size, "validating")
            else:
                self.drive_client.download(access_token, remote, zip_path)
            if remote.md5_checksum:
                # Use usedforsecurity=False for Bandit scanner, and # nosec just in case
                checksum = hashlib.md5(usedforsecurity=False)
                with zip_path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        checksum.update(chunk)
                actual = checksum.hexdigest()
                if actual.lower() != remote.md5_checksum.lower():
                    raise SyncError("download_error")
            extracted = validate_and_extract(zip_path, pending / "content")
            if expected_id and extracted.project_id != expected_id:
                raise SyncError("Project identity does not match the Drive filename")
            if extracted.product != remote.source_product:
                raise SyncError("Project product does not match the Drive folder")
            if extracted.project_id in protected:
                raise SyncError("project_in_use")
            if progress:
                progress(remote.size, remote.size, "saving")
            zip_path.unlink(missing_ok=True)
            content = pending / "content"
            canonical_pending = (pending if extracted.project_id == staging_id
                                 else self.cache.prepare_pending(extracted.project_id))
            for child in list(content.iterdir()):
                child.replace(canonical_pending / child.name)
            content.rmdir()
            if pending != canonical_pending:
                pending.rmdir()
            current = self.cache.promote(extracted.project_id)
            self.cache.save_state(
                extracted.project_id,
                {
                    "driveFileId": remote.id,
                    "size": remote.size,
                    "modifiedTime": remote.modified_time.isoformat(),
                    "md5Checksum": remote.md5_checksum,
                    "projectName": extracted.project_name,
                    "product": extracted.product,
                },
            )
            return ExtractedProject(
                project_id=extracted.project_id,
                project_name=extracted.project_name,
                root=current,
                geopackage=current / extracted.geopackage.name,
                product=extracted.product,
            )
        except Exception:
            if pending.exists():
                shutil.rmtree(filesystem_path(pending))
            if canonical_pending is not None and canonical_pending.exists():
                shutil.rmtree(filesystem_path(canonical_pending))
            raise

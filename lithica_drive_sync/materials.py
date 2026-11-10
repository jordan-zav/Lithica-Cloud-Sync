# Copyright (c) 2026 Jordan Zavaleta
# This file is part of lithica-cloud-sync.
# lithica-cloud-sync is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Read acquisition records and resolve attachments from a downloaded backup."""

import json
from pathlib import Path, PureWindowsPath

from .paths import filesystem_path


MAX_JSON_BYTES = 16 * 1024 * 1024
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic", ".heif"}
VIDEO_TYPES = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv", ".3gp"}
AUDIO_TYPES = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac", ".amr"}
MEDIA_PATH_KEYS = (
    "archiveOriginalAssetPath",
    "archiveStampedAssetPath",
    "archiveAssetPath",
)


def media_kind(filename, record=None):
    suffix = Path(str(filename)).suffix.lower()
    for kind, suffixes in (("photo", IMAGE_TYPES), ("video", VIDEO_TYPES), ("audio", AUDIO_TYPES)):
        if suffix in suffixes:
            return kind
    declared = (record or {}).get("mediaType")
    return {"photo": "photo", "video": "video", "voice": "audio", "audio": "audio"}.get(declared, "other")


def local_asset(root: Path, relative) -> Path | None:
    """Never follow device paths, URLs or references outside the backup."""
    if not isinstance(relative, str) or not relative.strip():
        return None
    relative = relative.replace("\\", "/")
    if PureWindowsPath(relative).drive or ":" in relative:
        return None
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        return None
    root = filesystem_path(root).resolve()
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def read_materials(root: Path) -> dict:
    root = Path(root)
    result = {"project": {}, "manifest": {}, "observations": [], "warnings": []}
    for filename, key, expected in (
        ("project.json", "project", dict),
        ("manifest.json", "manifest", dict),
        ("observations.json", "observations", list),
    ):
        path = local_asset(root, filename)
        if path is None:
            continue
        try:
            if path.stat().st_size > MAX_JSON_BYTES:
                raise ValueError("JSON exceeds viewer size limit")
            value = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(value, expected):
                raise ValueError("Unexpected JSON structure")
            if key == "observations" and any(not isinstance(row, dict) for row in value):
                raise ValueError("Invalid observation record")
            result[key] = value
        except (OSError, ValueError, RecursionError) as error:
            result["warnings"].append(f"{filename}: {error}")
    return result


def media_references(root: Path, observation: dict):
    """Keep missing references visible and collapse legacy/original duplicates."""
    photos = observation.get("photos", [])
    if not isinstance(photos, list):
        return
    for photo in photos:
        if not isinstance(photo, dict):
            continue
        seen = set()
        found_reference = False
        for key in MEDIA_PATH_KEYS:
            relative = photo.get(key)
            if not isinstance(relative, str) or not relative or relative in seen:
                continue
            seen.add(relative)
            found_reference = True
            yield key, relative, local_asset(root, relative), photo
        if not found_reference:
            # Old phone filePath values are not portable; do not try to open them.
            yield "archiveAssetPath", str(photo.get("fileName") or photo.get("id") or "?"), None, photo


def project_files(root: Path):
    root = filesystem_path(root).resolve()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        safe_path = local_asset(root, relative)
        if safe_path is not None:
            yield relative, safe_path

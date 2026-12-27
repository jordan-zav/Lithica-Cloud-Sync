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

"""Place Mapper image rasters from their stored four-point homography.

Sources remain read-only. A north-up RGBA GeoTIFF is derived by inverse mapping
each output pixel through the stored projective transform, not by approximating
the controls with an affine fit or by reassigning a CRS to an unlocated image.
"""

import hashlib
import json
import math
import os
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

from .materials import local_asset

MAX_PIXELS = 40_000_000
ALGORITHM_VERSION = 1


class RasterImportError(ValueError):
    pass


def raster_records(extracted):
    with closing(sqlite3.connect(Path(extracted.geopackage).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lithica_raster_layers'").fetchone():
            return []
        records = []
        for identity, value in db.execute("SELECT layer_id,metadata_json FROM lithica_raster_layers ORDER BY draw_order"):
            try:
                metadata = json.loads(value)
                if not isinstance(metadata, dict) or metadata.get("id") != identity:
                    raise ValueError("Raster identity is inconsistent")
                records.append((identity, metadata, None))
            except (ValueError, TypeError) as error:
                records.append((identity, None, str(error)))
        return records


def homography(control_points):
    import numpy as np

    if not isinstance(control_points, list) or len(control_points) != 4:
        raise RasterImportError("Exactly four control points are required")
    try:
        source = np.array([[p["pixelX"], p["pixelY"]] for p in control_points], dtype=float)
        ground = np.array([[p["x"], p["y"]] for p in control_points], dtype=float)
    except (KeyError, TypeError, ValueError) as error:
        raise RasterImportError("Invalid raster control points") from error
    if not np.isfinite(source).all() or not np.isfinite(ground).all():
        raise RasterImportError("Raster control points must be finite")
    order = np.argsort(np.arctan2(*(source - source.mean(axis=0))[:, ::-1].T))
    source, ground = source[order], ground[order]
    for points in (source, ground):
        edges = np.roll(points, -1, axis=0) - points
        turns = edges[:, 0] * np.roll(edges[:, 1], -1) - edges[:, 1] * np.roll(edges[:, 0], -1)
        if not ((turns > 1e-10).all() or (turns < -1e-10).all()):
            raise RasterImportError("Raster controls form a degenerate or folded quadrilateral")

    def normalize(points):
        center = points.mean(axis=0)
        scale = math.sqrt(2) / np.linalg.norm(points - center, axis=1).mean()
        matrix = np.array([[scale, 0, -scale * center[0]], [0, scale, -scale * center[1]], [0, 0, 1]])
        return (points - center) * scale, matrix

    pixels, source_normalization = normalize(source)
    coordinates, ground_normalization = normalize(ground)
    rows, values = [], []
    for (px, py), (x, y) in zip(pixels, coordinates):
        rows.extend(([px, py, 1, 0, 0, 0, -x * px, -x * py],
                     [0, 0, 0, px, py, 1, -y * px, -y * py]))
        values.extend((x, y))
    try:
        if np.linalg.cond(rows) > 1e12:
            raise RasterImportError("Raster homography is ill-conditioned")
        normalized = np.append(np.linalg.solve(rows, values), 1).reshape(3, 3)
        result = np.linalg.inv(ground_normalization) @ normalized @ source_normalization
        result /= result[2, 2]
        if not np.isfinite(result).all():
            raise RasterImportError("Raster homography is not finite")
        return result
    except np.linalg.LinAlgError as error:
        raise RasterImportError("Raster homography is singular") from error


def map_pixels(matrix, points):
    import numpy as np

    points = np.asarray(points, dtype=float)
    mapped = np.column_stack((points, np.ones(len(points)))) @ matrix.T
    if (abs(mapped[:, 2]) < 1e-12).any():
        raise RasterImportError("Raster homography crosses its horizon")
    return mapped[:, :2] / mapped[:, 2:3]


def raster_crs(metadata):
    from qgis.core import QgsCoordinateReferenceSystem

    definition = metadata.get("crs") or {}
    result = QgsCoordinateReferenceSystem(f"{definition.get('authority', '')}:{definition.get('code', '')}")
    if not result.isValid():
        value = definition.get("definition", "")
        if isinstance(value, str) and value.startswith("+proj="):
            result.createFromProj(value)
        elif isinstance(value, str) and value.startswith(("PROJCS[", "PROJCRS[", "GEOGCS[", "GEODCRS[")):
            result.createFromWkt(value)
    if not result.isValid():
        raise RasterImportError("Raster CRS is missing or invalid")
    return result


def derived_cache():
    root = os.environ.get("DEV_RESOURCES_ROOT") or os.environ.get("LITHICA_BUILDS_ROOT")
    if root:
        return Path(root) / "Shared" / "lithica-cloud-sync" / "derived-rasters"
    if os.name == "nt" and Path("D:/DevResources").is_dir():
        return Path("D:/DevResources/Shared/lithica-cloud-sync/derived-rasters")
    from qgis.PyQt.QtCore import QStandardPaths
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)) / "lithica-cloud-sync/derived-rasters"


def derive_raster(extracted, metadata, cache=None):
    from qgis.PyQt.QtCore import QLockFile

    cache = Path(cache) if cache is not None else derived_cache()
    cache.mkdir(parents=True, exist_ok=True)
    lock_key = hashlib.sha256((str(Path(extracted.root).resolve()) + json.dumps(metadata, sort_keys=True)).encode()).hexdigest()
    lease = QLockFile(str(cache / (lock_key + ".lock")))
    lease.setStaleLockTime(0)
    if not lease.tryLock(60000):
        raise RasterImportError("Another process is preparing this raster; retry after it finishes")
    try:
        return _derive_raster_unlocked(extracted, metadata, cache)
    finally:
        lease.unlock()


def _derive_raster_unlocked(extracted, metadata, cache):
    import numpy as np
    from osgeo import gdal

    mode = metadata.get("georeferenceMode", "legacyProjective")
    if mode not in ("legacyProjective", "rectangle"):
        raise RasterImportError(f"Unsupported raster georeferencing mode: {mode}")
    source_path = local_asset(extracted.root, metadata.get("renderedFile"))
    if source_path is None:
        raise RasterImportError("Rendered raster image is missing from this backup")
    crs = raster_crs(metadata)
    matrix = homography(metadata.get("controlPoints"))
    source = gdal.Open(str(source_path), gdal.GA_ReadOnly)
    if source is None:
        raise RasterImportError("Cannot read the raster image")
    width, height = source.RasterXSize, source.RasterYSize
    if width != metadata.get("width") or height != metadata.get("height"):
        raise RasterImportError("Raster dimensions differ from its control-point metadata")
    if width * height > MAX_PIXELS:
        raise RasterImportError("Raster exceeds the supported pixel limit")
    if not 1 <= source.RasterCount <= 4 or any(source.GetRasterBand(i).DataType != gdal.GDT_Byte
                                               for i in range(1, source.RasterCount + 1)):
        raise RasterImportError("Rendered raster must contain one to four byte-valued image bands")
    corners = np.array([[0, 0], [width, 0], [width, height], [0, height]])
    denominators = corners @ matrix[2, :2] + matrix[2, 2]
    if not ((denominators > 1e-9).all() or (denominators < -1e-9).all()):
        raise RasterImportError("Raster homography has a horizon inside the image")
    # Mapper rectangle mode constrains ground coordinates, while image controls
    # can form a perspective quadrilateral. Both modes require the full H.
    footprint = map_pixels(matrix, corners)
    center = map_pixels(matrix, [[width / 2, height / 2], [width / 2 + 1, height / 2], [width / 2, height / 2 + 1]])
    resolution = min(np.linalg.norm(center[1] - center[0]), np.linalg.norm(center[2] - center[0]))
    if not math.isfinite(resolution) or resolution <= 0:
        raise RasterImportError("Raster resolution is not valid")
    minimum, maximum = footprint.min(axis=0), footprint.max(axis=0)
    spans = (maximum - minimum) / resolution
    spans = np.where(np.isclose(spans, np.rint(spans), rtol=0, atol=1e-8), np.rint(spans), spans)
    out_width, out_height = np.ceil(spans).astype(int)
    if min(out_width, out_height) <= 0 or int(out_width) * int(out_height) > MAX_PIXELS:
        raise RasterImportError("Georeferenced raster exceeds the output pixel limit")
    source_hash = hashlib.sha256()
    with source_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            source_hash.update(chunk)
    fingerprint = hashlib.sha256((str(ALGORITHM_VERSION) + source_hash.hexdigest() +
                                 json.dumps(metadata, sort_keys=True)).encode()).hexdigest()
    cache = Path(cache) if cache is not None else derived_cache()
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (fingerprint + ".tif")
    if target.exists():
        existing = gdal.Open(str(target), gdal.GA_ReadOnly)
        if (existing is not None and existing.GetMetadataItem("LITHICA_FINGERPRINT") == fingerprint
                and existing.GetMetadataItem("LITHICA_COMPLETE") == "1"):
            return target
        raise RasterImportError("A previous derived raster is incomplete; source files are unchanged")

    pixels = source.ReadAsArray()
    if pixels is None or pixels.dtype != np.uint8:
        raise RasterImportError("Rendered raster must contain byte-valued image pixels")
    if pixels.ndim == 2:
        table = source.GetRasterBand(1).GetColorTable()
        if table is not None:
            colors = np.zeros((256, 4), dtype=np.uint8)
            for index in range(min(table.GetCount(), 256)):
                colors[index] = table.GetColorEntry(index)
            rgba = colors[pixels].transpose(2, 0, 1)
        else:
            rgba = np.stack((pixels, pixels, pixels, np.full_like(pixels, 255)))
    elif pixels.shape[0] == 2:
        rgba = np.stack((pixels[0], pixels[0], pixels[0], pixels[1]))
    elif pixels.shape[0] == 3:
        rgba = np.concatenate((pixels, np.full((1, height, width), 255, dtype=np.uint8)))
    elif pixels.shape[0] == 4:
        rgba = pixels
    else:
        raise RasterImportError("Unsupported rendered raster band layout")
    source = None
    inverse = np.linalg.inv(matrix)
    temporary = cache / (fingerprint + "." + uuid.uuid4().hex + ".partial.tif")
    output = gdal.GetDriverByName("GTiff").Create(str(temporary), int(out_width), int(out_height), 4, gdal.GDT_Byte,
                                               options=["TILED=YES", "COMPRESS=DEFLATE", "NUM_THREADS=1"])
    if output is None:
        raise RasterImportError("Cannot create the derived GeoTIFF")
    output.SetGeoTransform((float(minimum[0]), resolution, 0, float(maximum[1]), 0, -resolution))
    output.SetProjection(crs.toWkt())
    output.SetMetadataItem("LITHICA_FINGERPRINT", fingerprint)
    output.SetMetadataItem("LITHICA_SOURCE_SHA256", source_hash.hexdigest())
    output.SetMetadataItem("LITHICA_HOMOGRAPHY", json.dumps(matrix.tolist()))
    for band, interpretation in enumerate((gdal.GCI_RedBand, gdal.GCI_GreenBand, gdal.GCI_BlueBand, gdal.GCI_AlphaBand), 1):
        output.GetRasterBand(band).SetColorInterpretation(interpretation)
    for yoff in range(0, int(out_height), 256):
        for xoff in range(0, int(out_width), 256):
            rows, columns = min(256, int(out_height) - yoff), min(256, int(out_width) - xoff)
            xs = minimum[0] + (np.arange(xoff, xoff + columns) + 0.5) * resolution
            ys = maximum[1] - (np.arange(yoff, yoff + rows) + 0.5) * resolution
            x, y = np.meshgrid(xs, ys)
            denominator = inverse[2, 0] * x + inverse[2, 1] * y + inverse[2, 2]
            with np.errstate(divide="ignore", invalid="ignore"):
                px = (inverse[0, 0] * x + inverse[0, 1] * y + inverse[0, 2]) / denominator
                py = (inverse[1, 0] * x + inverse[1, 1] * y + inverse[1, 2]) / denominator
            valid = np.isfinite(px) & np.isfinite(py) & (px >= 0) & (py >= 0) & (px < width) & (py < height)
            u = np.where(valid, px - 0.5, 0)
            v = np.where(valid, py - 0.5, 0)
            ix, iy = np.floor(u).astype(int), np.floor(v).astype(int)
            fx, fy = u - ix, v - iy
            color = np.zeros((3, rows, columns), dtype=np.float64)
            alpha = np.zeros((rows, columns), dtype=np.float64)
            for dx, dy, weight in ((0, 0, (1-fx)*(1-fy)), (1, 0, fx*(1-fy)),
                                   (0, 1, (1-fx)*fy), (1, 1, fx*fy)):
                sample = rgba[:, np.clip(iy + dy, 0, height - 1), np.clip(ix + dx, 0, width - 1)]
                contribution = weight * sample[3]
                alpha += contribution
                color += sample[:3] * (contribution / 255)[None, :, :]
            result = np.zeros((4, rows, columns), dtype=np.uint8)
            opaque = valid & (alpha > 0)
            for band in range(3):
                result[band][opaque] = np.clip(np.rint(color[band][opaque] * 255 / alpha[opaque]), 0, 255)
            result[3][valid] = np.clip(np.rint(alpha[valid]), 0, 255)
            for band in range(4):
                if output.GetRasterBand(band + 1).WriteArray(result[band], xoff, yoff) != 0:
                    raise RasterImportError("Cannot write the derived raster tile")
    output.SetMetadataItem("LITHICA_COMPLETE", "1")
    output.FlushCache()
    output = None
    if target.exists():
        existing = gdal.Open(str(target), gdal.GA_ReadOnly)
        if (existing is not None and existing.GetMetadataItem("LITHICA_FINGERPRINT") == fingerprint
                and existing.GetMetadataItem("LITHICA_COMPLETE") == "1"):
            return target
        raise RasterImportError("Another derived raster occupies the target path")
    try:
        temporary.replace(target)
    except (FileExistsError, PermissionError):
        # A different source path may produce the same content fingerprint.
        # Reuse its completed result instead of replacing an in-use GeoTIFF.
        existing = gdal.Open(str(target), gdal.GA_ReadOnly) if target.exists() else None
        if (existing is None or existing.GetMetadataItem("LITHICA_FINGERPRINT") != fingerprint
                or existing.GetMetadataItem("LITHICA_COMPLETE") != "1"):
            raise
    return target


def prepare_mapper_rasters(extracted, cache=None):
    """Prepare image files in the download worker; create QGIS layers on the UI thread."""
    issues = []
    try:
        records = raster_records(extracted)
    except sqlite3.Error as error:
        return [{"id": None, "reason": str(error)}]
    for identity, metadata, error in records:
        try:
            if error:
                raise RasterImportError(error)
            derive_raster(extracted, metadata, cache)
        except (RasterImportError, OSError, RuntimeError, ImportError, ValueError, KeyError, TypeError) as problem:
            issues.append({"id": identity, "reason": str(problem)})
    return issues


def load_mapper_rasters(extracted, cache=None):
    from qgis.core import QgsRasterLayer

    layers, issues = [], []
    try:
        records = raster_records(extracted)
    except sqlite3.Error as error:
        return [], [{"id": None, "reason": str(error)}]
    for identity, metadata, error in records:
        try:
            if error:
                raise RasterImportError(error)
            path = derive_raster(extracted, metadata, cache)
            layer = QgsRasterLayer(str(path), str(metadata.get("name") or identity), "gdal")
            if not layer.isValid() or not layer.crs().isValid():
                raise RasterImportError("QGIS cannot open the derived raster")
            opacity = float(metadata.get("opacity", 1))
            if not math.isfinite(opacity) or not 0 <= opacity <= 1:
                raise RasterImportError("Invalid raster opacity")
            layer.renderer().setOpacity(opacity)
            layer.setCustomProperty("lithica/rasterId", identity)
            layer.setCustomProperty("lithica/initialVisibility", bool(metadata.get("visible", True)))
            layers.append(layer)
        except (RasterImportError, OSError, RuntimeError, ImportError, ValueError, KeyError, TypeError) as problem:
            issues.append({"id": identity, "reason": str(problem)})
    return layers, issues

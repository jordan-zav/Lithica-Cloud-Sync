"""QGIS --code entry point: open the installed plugin without touching Drive."""

import json
import os
import traceback
from pathlib import Path

from qgis.PyQt.QtCore import QTimer
from qgis.core import Qgis, QgsSettings, QgsProject, QgsRectangle, QgsCoordinateTransform
from qgis import utils


def open_review():
    report = Path(os.environ["LITHICA_REVIEW_REPORT"])
    try:
        name = "lithica_drive_sync"
        if name not in utils.plugins:
            if not utils.loadPlugin(name) or not utils.startPlugin(name):
                raise RuntimeError("QGIS could not load Lithica Cloud Sync")
        QgsSettings().setValue(f"PythonPlugins/{name}", True)
        plugin = utils.plugins[name]
        plugin.show_dock()
        if os.environ.get("LITHICA_REVIEW_CACHED_EXPLORER") == "1":
            from lithica_drive_sync.models import ExtractedProject
            manifests = sorted(plugin.dock.cache.root.glob("*/current/manifest.json"),
                               key=lambda path: path.stat().st_mtime, reverse=True)
            for path in manifests:
                manifest = json.loads(path.read_text(encoding="utf-8"))
                if manifest.get("product", "explorer") != "explorer":
                    continue
                extracted = ExtractedProject(manifest["projectId"], manifest["projectName"],
                                             path.parent, path.parent / "observations.gpkg", "explorer")
                plugin.dock._project_downloaded(extracted)
                project = QgsProject.instance()
                extent = QgsRectangle()
                for layer in project.mapLayers().values():
                    if layer.isSpatial() and (not hasattr(layer, "featureCount") or layer.featureCount() > 0):
                        transform = QgsCoordinateTransform(layer.crs(), project.crs(), project)
                        extent.combineExtentWith(transform.transformBoundingBox(layer.extent()))
                if not extent.isEmpty():
                    utils.iface.mapCanvas().setExtent(extent)
                    utils.iface.mapCanvas().refresh()
                break
        report.write_text(json.dumps({
            "status": "opened",
            "qgis": Qgis.QGIS_VERSION,
            "plugin": str(plugin.plugin_dir),
            "materials_button": plugin.dock.materials_button.text(),
            "materials_enabled": plugin.dock.materials_button.isEnabled(),
            "project_crs": QgsProject.instance().crs().authid(),
            "canvas_crs": utils.iface.mapCanvas().mapSettings().destinationCrs().authid(),
            "layer_crs": sorted({layer.crs().authid() for layer in QgsProject.instance().mapLayers().values()
                                 if layer.isSpatial()}),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        report.write_text(traceback.format_exc(), encoding="utf-8")


QTimer.singleShot(1500, open_review)

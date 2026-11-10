"""Run from QGIS' Python console to apply the reviewed changes in place.

Keeps the current token in memory and restores SVG fills on existing layers.
No credentials are exported and no current project is closed or saved.
"""

import subprocess
from pathlib import Path

from qgis import utils
from qgis.core import QgsApplication, QgsProject


def reload_review():
    name = "lithica_drive_sync"
    old_plugin = utils.plugins.get(name)
    old_dock = old_plugin.dock if old_plugin is not None else None
    if old_dock is not None and not old_dock.connect_button.isEnabled():
        raise RuntimeError("Espera a que termine la descarga o conexion y vuelve a ejecutar.")
    token = old_dock.credentials.load() if old_dock is not None else None
    downloaded = getattr(old_dock, "_downloaded_project", None)
    projects = list(old_dock.projects) if old_dock is not None else []
    script = Path(__file__).resolve().with_name("start-qgis-review.ps1")
    profile = Path(QgsApplication.qgisSettingsDirPath()).name
    subprocess.run([
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
        "-QgisBin", QgsApplication.applicationFilePath(), "-Profile", profile, "-UpdateOnly",
    ], check=True, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if old_plugin is not None:
        utils.reloadPlugin(name)
    elif not utils.loadPlugin(name) or not utils.startPlugin(name):
        raise RuntimeError("No se pudo cargar Lithica Cloud Sync.")
    plugin = utils.plugins[name]
    plugin.show_dock()
    dock = plugin.dock
    if token is not None:
        dock.credentials.save(token)
        dock._update_connection()
    dock._projects_loaded(projects)
    if downloaded is not None:
        dock._downloaded_project = downloaded
        dock.materials_project.setText(downloaded.project_name)
        dock.materials_button.setEnabled(True)
        dock._update_crs_summary()
    from lithica_drive_sync.layers import restore_embedded_svg_fills
    repaired = 0
    for layer in QgsProject.instance().mapLayers().values():
        if layer.customProperty("lithica/projectId", ""):
            repaired += restore_embedded_svg_fills(layer)
    utils.iface.mapCanvas().refresh()
    if token is not None:
        dock.refresh_projects()
    utils.iface.messageBar().pushSuccess(
        "Lithica Cloud Sync", f"Plugin actualizado; texturas restauradas: {repaired}. Inventario de Drive actualizandose."
    )


reload_review()

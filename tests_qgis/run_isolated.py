"""Run one PyQGIS check without touching the real QGIS profile or settings.

Usage: python-qgis run_isolated.py <empty-folder> test_name.py [arguments]
"""

import os
import runpy
import sys
from pathlib import Path


def main():
    root = Path(sys.argv[1]).resolve()
    script = Path(__file__).resolve().parent / sys.argv[2]
    for name in ("profile", "appdata", "temp"):
        (root / name).mkdir(parents=True, exist_ok=True)
    os.environ["QGIS_CUSTOM_CONFIG_PATH"] = str(root / "profile")
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["TEMP"] = os.environ["TMP"] = str(root / "temp")
    os.environ.setdefault("DEVRESOURCES_SESSION", str(root))
    os.environ["LITHICA_INSPECT_CACHED_TEXTURES"] = "0"

    from qgis.PyQt.QtCore import QCoreApplication, QSettings

    # Without this QgsSettings would write to the user's Windows registry.
    QCoreApplication.setOrganizationName("LithicaTest")
    QCoreApplication.setApplicationName("CloudSyncTest")
    ini = QSettings.Format.IniFormat
    QSettings.setDefaultFormat(ini)
    QSettings.setPath(ini, QSettings.Scope.UserScope, str(root / "settings"))
    sys.argv = [str(script), *sys.argv[3:]]
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()

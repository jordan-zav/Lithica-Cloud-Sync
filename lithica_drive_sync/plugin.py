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

from pathlib import Path

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.core import QgsSettings

from .dock import LithicaDriveDock


class LithicaDriveSyncPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = Path(__file__).resolve().parent
        self.action = None
        self.dock = None

    def initGui(self):
        self.action = QAction(
            QIcon(str(self.plugin_dir / "app_logo_no_name.png")),
            "Lithica Cloud Sync",
            self.iface.mainWindow(),
        )
        self.action.triggered.connect(self.show_dock)
        self.iface.addPluginToVectorMenu("Lithica Cloud Sync", self.action)
        self.iface.addToolBarIcon(self.action)

        # Show the dock widget automatically only on first installation/run
        settings = QgsSettings()
        if not settings.value("LithicaDriveSync/has_run_before", False, type=bool):
            self.show_dock()
            settings.setValue("LithicaDriveSync/has_run_before", True)

    def show_dock(self):
        if self.dock is None:
            self.dock = LithicaDriveDock(self.iface, self.plugin_dir)
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.show()
        self.dock.raise_()

    def unload(self):
        if self.action is not None:
            self.iface.removePluginVectorMenu("Lithica Cloud Sync", self.action)
            self.iface.removeToolBarIcon(self.action)
        if self.dock is not None:
            self.dock.cancel_connection()
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None

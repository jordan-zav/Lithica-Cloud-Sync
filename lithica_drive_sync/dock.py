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

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qgis.PyQt.QtCore import QEvent, QLocale, QTimer, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QPixmap
from qgis.PyQt.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsApplication

from .cache import ProjectCache
from .catalog import ProjectCatalog, display_name, with_cached_names
from .config import ConfigError, load_oauth_config
from .credential_store import QgisCredentialStore
from .drive_client import DriveClient
from .flows import connect_and_list
from .i18n import Translator
from .layers import open_project_layers, project_crs, pending_raster_count
from .materials_dialog import ProjectMaterialsDialog
from .oauth import LoginSession, refresh_access_token
from .sync_service import SyncService


class AboutDialog(QDialog):
    def __init__(self, parent=None, plugin_dir=None, tr=None):
        super().__init__(parent)
        self.setWindowTitle(tr.text("about_title"))
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 20)
        layout.setSpacing(15)

        logo_label = QLabel()
        logo_path = str(plugin_dir / "app_logo_no_name.png")
        pixmap = QPixmap(logo_path)
        if not pixmap.isNull():
            logo_label.setPixmap(pixmap.scaledToHeight(80, Qt.TransformationMode.SmoothTransformation))
            logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(logo_label)

        title = QLabel(f"<h2>{tr.text('title')}</h2>")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel(f"{tr.text('developed_by')} <b>GisGeo Dev</b>")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

        links = QLabel(
            f"<a href='https://gisgeo.dev' style='text-decoration: none; color: #1976d2;'>{tr.text('website')}</a><br><br>"
            f"<a href='https://play.google.com/store/apps/details?id=com.gisgeodev.lithicaexplorer' style='text-decoration: none; color: #1976d2;'>{tr.text('download_play')}</a><br><br>"
            f"<a href='https://www.linkedin.com/in/jordan-zav/' style='text-decoration: none; color: #1976d2;'>{tr.text('linkedin')}</a>"
        )
        links.setAlignment(Qt.AlignmentFlag.AlignCenter)
        links.setOpenExternalLinks(True)
        layout.addWidget(links)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

        self.setStyleSheet(
            "QDialog { background-color: white; } QLabel { color: #333; }"
        )


class PanelLogo(QLabel):
    def __init__(self, plugin_dir: Path, parent: QWidget):
        self.plugin_dir = plugin_dir
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setContentsMargins(0, 0, 0, 10)
        self._update_logo()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._update_logo()

    def _update_logo(self):
        dark = self.palette().window().color().lightness() < 128
        filename = "app_logo_dark.png" if dark else "app_logo.png"
        pixmap = QPixmap(str(self.plugin_dir / filename))
        if dark and pixmap.isNull():
            pixmap = QPixmap(str(self.plugin_dir / "app_logo.png"))
        if not pixmap.isNull():
            self.setPixmap(pixmap.scaledToHeight(60, Qt.TransformationMode.SmoothTransformation))


class LithicaDriveDock(QDockWidget):
    def __init__(self, iface, plugin_dir: Path):
        self.iface = iface
        self.plugin_dir = Path(plugin_dir)
        from qgis.core import QgsSettings
        settings = QgsSettings()
        qgis_locale = settings.value("LithicaDriveSync/language")
        if qgis_locale not in ("es", "en"):
            qgis_locale = Translator(QLocale.system().name()).locale
            settings.setValue("LithicaDriveSync/language", qgis_locale)
        self.tr = Translator(qgis_locale)
        super().__init__(self.tr.text("title"), iface.mainWindow())
        cache_root = (
            Path(QgsApplication.qgisSettingsDirPath())
            / "python"
            / "plugins"
            / "lithica_drive_sync"
            / "cache"
        )
        self.credentials = QgisCredentialStore()
        self.drive = DriveClient()
        self.cache = ProjectCache(cache_root)
        self.sync = SyncService(self.drive, self.cache)
        self.projects = []
        self.catalog = ProjectCatalog()
        self._login = None
        self._transfer = None
        self._transfer_timer = QTimer(self)
        self._transfer_timer.setInterval(150)
        self._transfer_timer.timeout.connect(self._check_transfer)
        self._is_connected = False
        self._downloaded_project = None
        self._build_ui()
        from qgis.core import QgsProject
        QgsProject.instance().crsChanged.connect(self._update_crs_summary)
        self._update_connection()

    def _build_ui(self):
        body = QWidget(self)
        layout = QVBoxLayout(body)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 12, 12, 12)

        # Logo
        layout.addWidget(PanelLogo(self.plugin_dir, body))

        # Grupo: Cuenta / Conexión
        group_account = QGroupBox(self.tr.text("account_group"))
        layout_account = QVBoxLayout(group_account)
        layout_account.setSpacing(8)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setObjectName("statusLabel")
        layout_account.addWidget(self.status)

        row_connect = QHBoxLayout()
        self.connect_button = QPushButton(self.tr.text("connect"))
        self.disconnect_button = QPushButton(self.tr.text("disconnect"))
        row_connect.addWidget(self.connect_button)
        row_connect.addWidget(self.disconnect_button)
        self.copy_link = QPushButton(self.tr.text("copy_link"))
        self.cancel_login = QPushButton(self.tr.text("cancel_login"))
        self.copy_link.clicked.connect(self._copy_login_link)
        self.cancel_login.clicked.connect(self.cancel_connection)
        for button in (self.copy_link, self.cancel_login):
            button.hide()
            row_connect.addWidget(button)
        self._login_timer = QTimer(self)
        self._login_timer.setInterval(150)
        self._login_timer.timeout.connect(self._check_login)
        layout_account.addLayout(row_connect)
        layout.addWidget(group_account)

        # Grupo: Proyectos Lithica
        group_projects = QGroupBox(self.tr.text("projects_group"))
        layout_projects = QVBoxLayout(group_projects)
        layout_projects.setSpacing(10)
        self.refresh_button = QPushButton(self.tr.text("refresh"))
        layout_projects.addWidget(self.refresh_button)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(self.tr.text("search_placeholder"))
        self.search_input.setClearButtonEnabled(True)
        layout_projects.addWidget(self.search_input)

        self.project_combo = QComboBox()
        self.project_combo.setMinimumHeight(28)
        layout_projects.addWidget(self.project_combo)

        self.download_button = QPushButton(self.tr.text("download"))
        self.download_button.setObjectName("primaryButton")
        layout_projects.addWidget(self.download_button)
        layout.addWidget(group_projects)

        group_materials = QGroupBox(self.tr.text("materials"))
        materials_layout = QVBoxLayout(group_materials)
        self.materials_project = QLabel(self.tr.text("download_for_materials"))
        self.materials_project.setTextFormat(Qt.TextFormat.PlainText)
        self.materials_project.setWordWrap(True)
        materials_layout.addWidget(self.materials_project)
        self.crs_summary = QLabel()
        self.crs_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.crs_summary.setWordWrap(True)
        materials_layout.addWidget(self.crs_summary)
        self.use_project_crs = QPushButton(self.tr.text("use_project_crs"))
        self.use_project_crs.setEnabled(False)
        self.use_project_crs.clicked.connect(self._use_project_crs)
        materials_layout.addWidget(self.use_project_crs)
        self.materials_button = QPushButton(self.tr.text("view_materials"))
        self.materials_button.setEnabled(False)
        materials_layout.addWidget(self.materials_button)
        layout.addWidget(group_materials)

        # Grupo: Avanzado
        group_advanced = QGroupBox(self.tr.text("advanced_group"))
        layout_advanced = QVBoxLayout(group_advanced)
        self.clear_button = QPushButton(self.tr.text("clear"))
        layout_advanced.addWidget(self.clear_button)
        layout.addWidget(group_advanced)

        layout.addStretch()

        # Botón de créditos
        self.about_button = QPushButton(self.tr.text("about_button"))
        self.about_button.setObjectName("aboutButton")
        self.about_button.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.about_button)

        self.setWidget(body)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self._apply_project_filter)

        self.connect_button.clicked.connect(self.connect_drive)
        self.disconnect_button.clicked.connect(self.disconnect_drive)
        self.refresh_button.clicked.connect(self.refresh_projects)
        self.search_input.textChanged.connect(self._queue_project_filter)
        self.download_button.clicked.connect(self.download_selected)
        self.clear_button.clicked.connect(self.clear_cache)
        self.materials_button.clicked.connect(self.show_materials)
        self.about_button.clicked.connect(self.show_about_dialog)

    def _set_busy(self, busy):
        self.use_project_crs.setEnabled(not busy and self._downloaded_project is not None
                                        and project_crs(self._downloaded_project).isValid())
        self.materials_button.setEnabled(not busy and self._downloaded_project is not None)
        for button in (
            self.connect_button,
            self.disconnect_button,
            self.refresh_button,
            self.download_button,
            self.clear_button,
            self.search_input,
            self.project_combo,
        ):
            button.setEnabled(not busy)
        if busy:
            self.status.setText(self.tr.text("working"))

    def _update_connection(self):
        connected = self.credentials.load() is not None
        self._is_connected = connected
        self.status.setText(
            self.tr.text("connected") if connected else self.tr.text("disconnected")
        )
        self.disconnect_button.setEnabled(connected)
        self.refresh_button.setEnabled(connected)
        self.download_button.setEnabled(
            connected and self.project_combo.currentData() is not None
        )

    def _oauth_config(self):
        return load_oauth_config(self.plugin_dir / "oauth_client.json")

    def _start_transfer(self, remote=None):
        if self._transfer is not None or self._login is not None:
            return
        try:
            # QGIS settings and the authentication manager belong to the GUI thread.
            token = self.credentials.load()
            if token is None or (token.needs_refresh() and not token.refresh_token):
                raise RuntimeError(self.tr.text("auth_expired"))
            config = self._oauth_config() if token.needs_refresh() else None
            worker = ThreadPoolExecutor(max_workers=1)
            try:
                self._transfer = worker.submit(
                    self._transfer_data, self.drive, self.sync, token, config, remote
                )
            finally:
                worker.shutdown(wait=False)
        except Exception as error:
            self.status.setText(str(error))
            return
        self._set_busy(True)
        self.status.setText(self.tr.text("task_list" if remote is None else "task_download"))
        self._transfer_timer.start()

    @staticmethod
    def _transfer_data(drive, sync, token, config, remote):
        if config is not None:
            token = refresh_access_token(config, token.refresh_token)
        if remote is None:
            result = drive.list_projects(token.access_token)
        else:
            from .rasters import prepare_mapper_rasters
            result = sync.download_project(token.access_token, remote)
            prepare_mapper_rasters(result)
        return token if config is not None else None, remote, result

    def _check_transfer(self):
        if self._transfer is None or not self._transfer.done():
            return
        self._transfer_timer.stop()
        future = self._transfer
        try:
            refreshed, remote, result = future.result()
            if refreshed is not None:
                self.credentials.save(refreshed)
            if remote is None:
                self._projects_loaded(result)
                message = self.tr.text("connected" if result else "no_projects")
            else:
                self.status.setText(self.tr.text("opening_project"))
                self.status.repaint()
                self._project_downloaded(result)
                message = self.tr.text("project_opened").format(name=result.project_name)
        except Exception as error:
            message = self.tr.text("transfer_error").format(error=str(error) or type(error).__name__)
        finally:
            self._transfer = None
            self._set_busy(False)
            self.disconnect_button.setEnabled(self._is_connected)
            self.refresh_button.setEnabled(self._is_connected)
            self.download_button.setEnabled(
                self._is_connected and self.project_combo.currentData() is not None
            )
        self.status.setText(message)

    def connect_drive(self):
        if self._login is not None or self._transfer is not None:
            return
        try:
            config = self._oauth_config()
            login = LoginSession(config)
        except ConfigError:
            self.status.setText(self.tr.text("oauth_missing"))
            return
        except OSError as error:
            self.status.setText(str(error))
            return

        # Only the loopback wait and Drive requests run off the GUI thread.
        worker = ThreadPoolExecutor(max_workers=1)
        try:
            self._login_result = worker.submit(connect_and_list, login.authorize, config, self.drive)
        except RuntimeError as error:
            login.server.server_close()
            self.status.setText(str(error))
            return
        finally:
            worker.shutdown(wait=False)

        self._login = login
        self._set_busy(True)
        self.connect_button.hide()
        self.disconnect_button.hide()
        self.copy_link.show()
        self.cancel_login.show()
        self._login_timer.start()
        self.status.setText(self.tr.text("oauth_sign_in"))
        if not QDesktopServices.openUrl(QUrl.fromEncoded(login.url.encode("ascii"))):
            self.status.setText(self.tr.text("browser_failed"))

    def _copy_login_link(self):
        if self._login is not None and not self._login.received.is_set():
            QApplication.clipboard().setText(self._login.url)
            self.status.setText(self.tr.text("link_copied"))

    def _reset_login(self):
        self._login_timer.stop()
        self._login = None
        self._login_result = None
        self.copy_link.hide()
        self.cancel_login.hide()
        self.connect_button.show()
        self.disconnect_button.show()
        self._set_busy(False)
        self._update_connection()

    def cancel_connection(self):
        if self._login is not None:
            self._login.cancelled.set()
            self._reset_login()

    def _check_login(self):
        if self._login is None:
            return
        if not self._login_result.done():
            if self._login.received.is_set() and self.copy_link.isVisible():
                self.copy_link.hide()
                self.status.setText(self.tr.text("task_list"))
            return
        result = self._login_result
        self._reset_login()
        try:
            token, projects = result.result()
            self.credentials.save(token)
            self._update_connection()
            self._projects_loaded(projects)
        except Exception as error:
            self.status.setText(str(error))


    def disconnect_drive(self):
        self.credentials.clear()
        self.projects = []
        self.catalog.clear()
        self._search_timer.stop()
        self.search_input.clear()
        self.project_combo.clear()
        self._update_connection()

    def refresh_projects(self):
        self._start_transfer()

    def _projects_loaded(self, projects):
        self.projects = with_cached_names(projects, self.cache.project_names())
        self.catalog.replace(self.projects)
        self._apply_project_filter()
        if not self.projects:
            self.status.setText(self.tr.text("no_projects"))

    def _queue_project_filter(self, _text):
        self._search_timer.start()

    def _apply_project_filter(self):
        selected = self.project_combo.currentData()
        selected_id = selected.id if selected is not None else None
        projects = self.catalog.search(self.search_input.text())

        self.project_combo.setUpdatesEnabled(False)
        try:
            self.project_combo.clear()
            selected_index = -1
            for index, project in enumerate(projects):
                product = (
                    "Mapper" if project.source_product == "mapper" else "Explorer"
                )
                label = (
                    f"[{product}] {display_name(project)} - "
                    f"{project.modified_time:%Y-%m-%d %H:%M}"
                )
                self.project_combo.addItem(label, project)
                if project.id == selected_id:
                    selected_index = index
            if selected_index >= 0:
                self.project_combo.setCurrentIndex(selected_index)
        finally:
            self.project_combo.setUpdatesEnabled(True)

        self.download_button.setEnabled(
            self._is_connected and bool(projects) and self._transfer is None and self._login is None
        )

    def download_selected(self):
        remote = self.project_combo.currentData()
        if remote is None:
            return
        self._start_transfer(remote)

    def _project_downloaded(self, result):
        open_project_layers(self.iface, result)
        self._downloaded_project = result
        self.materials_project.setText(result.project_name)
        self.materials_button.setEnabled(True)
        self._projects_loaded(self.projects)
        self._update_crs_summary()

    def _update_crs_summary(self):
        from qgis.core import QgsProject
        if self._downloaded_project is None:
            self.crs_summary.clear()
            self.use_project_crs.setEnabled(False)
            return
        declared = project_crs(self._downloaded_project)
        self.use_project_crs.setEnabled(declared.isValid())
        current = QgsProject.instance()
        native = sorted({layer.crs().authid() or layer.crs().description()
                         for layer in current.mapLayers().values()
                         if layer.customProperty("lithica/projectId", "") == self._downloaded_project.project_id
                         and layer.isSpatial()})
        self.crs_summary.setText(self.tr.text("crs_summary").format(
            declared=declared.authid() or declared.description() or self.tr.text("crs_unknown"),
            view=current.crs().authid() or current.crs().description(),
            layers=", ".join(native) or self.tr.text("crs_unknown"),
        ))
        pending = pending_raster_count(self._downloaded_project)
        if pending:
            self.crs_summary.setText(self.crs_summary.text() + "\n" + self.tr.text("pending_rasters").format(count=pending))

    def _use_project_crs(self):
        from qgis.core import QgsProject
        if self._downloaded_project is None:
            return
        declared = project_crs(self._downloaded_project)
        if declared.isValid():
            QgsProject.instance().setCrs(declared)
            self.iface.mapCanvas().refresh()
            self._update_crs_summary()

    def show_materials(self):
        if self._downloaded_project is None:
            return
        try:
            dialog = ProjectMaterialsDialog(self._downloaded_project, self.tr, self)
            dialog.exec()
        except Exception as error:
            self.status.setText(str(error))

    def clear_cache(self):
        self.cache.clear_path(self.cache.root)
        self.cache.root.mkdir(parents=True, exist_ok=True)
        self._downloaded_project = None
        self._update_crs_summary()
        self.materials_button.setEnabled(False)
        self.materials_project.setText(self.tr.text("download_for_materials"))
        self.status.setText(self.tr.text("ready"))

    def show_about_dialog(self):
        dialog = AboutDialog(self, self.plugin_dir, self.tr)
        dialog.exec()

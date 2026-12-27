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

from concurrent.futures import CancelledError
from datetime import datetime
from pathlib import Path

from qgis.PyQt.QtCore import QEvent, QLockFile, QTimer, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QPixmap
from qgis.PyQt.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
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
from qgis.core import QgsApplication, QgsProject, QgsSettings

from .cache import ProjectCache
from .project_picker import ProjectPicker, format_size
from .config import load_oauth_config
from .credential_store import QgisCredentialStore
from .drive_client import DriveClient
from .flows import Transfer, login_and_list, submit
from .i18n import LANGUAGE_KEY, current_translator, language_mode
from .layers import active_project_ids, open_project_layers, project_crs, pending_raster_count, zoom_to_layers
from .materials_dialog import ProjectMaterialsDialog
from .oauth import LoginSession
from .sync_service import SyncService


# Teal and orange from the logo; everything else follows the QGIS palette.
PANEL_STYLE = """
QGroupBox { font-weight: bold; border: 1px solid palette(mid); border-radius: 6px;
            margin-top: 14px; padding-top: 6px; }
QGroupBox:flat { border: none; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
QPushButton#primaryButton { background: #0f7f9d; color: white; font-weight: bold;
                            border: 1px solid #0f7f9d; border-radius: 5px; padding: 6px; }
QPushButton#primaryButton:hover { background: #1297b8; }
QPushButton#primaryButton:disabled { background: palette(button); color: palette(mid);
                                     border-color: palette(mid); }
QListWidget::item { padding: 3px 4px; }
QListWidget::item:selected { background: #0f7f9d; color: white; }
QProgressBar { text-align: center; }
QProgressBar::chunk { background: #f0652b; }
"""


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
            f"<a href='https://gisgeo.dev' style='text-decoration: none; color: #2a9fc0;'>{tr.text('website')}</a><br><br>"
            f"<a href='https://play.google.com/store/apps/details?id=com.gisgeodev.lithicaexplorer' style='text-decoration: none; color: #2a9fc0;'>{tr.text('download_play')}</a><br><br>"
            f"<a href='https://www.linkedin.com/in/jordan-zav/' style='text-decoration: none; color: #2a9fc0;'>{tr.text('linkedin')}</a>"
        )
        links.setAlignment(Qt.AlignmentFlag.AlignCenter)
        links.setOpenExternalLinks(True)
        layout.addWidget(links)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)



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
        self.settings = QgsSettings()
        self.tr = current_translator()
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
        self._login = None
        self._transfer = None
        self._future = None
        self._account = ""
        self._log = []
        self._lock = QLockFile(str(self.cache.root / "transfer.lock"))
        self._lock.setStaleLockTime(0)
        self._timer = QTimer(self)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._poll)
        self._is_connected = False
        self._downloaded_project = None
        self._summary = {}
        self._build_ui()
        QgsProject.instance().crsChanged.connect(self._update_crs_summary)
        self._update_connection()
        self._reload_inventory()
        if self.picker.copies:
            self.picker.source.setCurrentIndex(1)

    def _build_ui(self):
        body = QWidget(self)
        layout = QVBoxLayout(body)
        layout.setSpacing(8)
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
        self.account_label = QLabel()
        self.account_label.setTextFormat(Qt.TextFormat.PlainText)
        self.account_label.setWordWrap(True)
        layout_account.addWidget(self.account_label)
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
        layout_account.addLayout(row_connect)
        layout.addWidget(group_account)

        # Grupo: Proyectos Lithica
        group_projects = QGroupBox(self.tr.text("projects_group"))
        layout_projects = QVBoxLayout(group_projects)
        layout_projects.setSpacing(10)
        self.refresh_button = QPushButton(self.tr.text("refresh"))
        layout_projects.addWidget(self.refresh_button)

        self.picker = ProjectPicker(self.tr, group_projects)
        layout_projects.addWidget(self.picker)
        self.picker.changed.connect(self._update_buttons)
        self.picker.items.itemDoubleClicked.connect(lambda: self.download_selected())
        self.progress = QProgressBar()
        self.progress.hide()
        layout_projects.addWidget(self.progress)
        self.cancel_download = QPushButton(self.tr.text("cancel"))
        self.cancel_download.clicked.connect(self._cancel_transfer)
        self.cancel_download.hide()
        layout_projects.addWidget(self.cancel_download)

        self.download_button = QPushButton(self.tr.text("download"))
        self.download_button.setObjectName("primaryButton")
        self.download_button.setMinimumHeight(34)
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

        self.advanced = QGroupBox(self.tr.text("settings"))
        self.advanced.setCheckable(True)
        settings_layout = QVBoxLayout(self.advanced)
        options = QWidget()
        controls = QVBoxLayout(options)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.addWidget(QLabel(self.tr.text("language")))
        self.language = QComboBox()
        for label, key in ((self.tr.text("auto"), "auto"), ("Español", "es"), ("English", "en")):
            self.language.addItem(label, key)
        self.language.setCurrentIndex(self.language.findData(language_mode(self.settings)))
        self.language.currentIndexChanged.connect(self._change_language)
        controls.addWidget(self.language)
        self.zoom = QCheckBox(self.tr.text("zoom"))
        self.zoom.setChecked(self.settings.value("LithicaDriveSync/zoom", True, type=bool))
        self.zoom.toggled.connect(lambda enabled: self.settings.setValue("LithicaDriveSync/zoom", enabled))
        controls.addWidget(self.zoom)
        self.clear_button = QPushButton(self.tr.text("clear"))
        controls.addWidget(self.clear_button)
        controls.addWidget(QLabel(self.tr.text("diagnostics")))
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setPlaceholderText(self.tr.text("log_empty"))
        self.diagnostics.setPlainText("\n".join(self._log))
        self.diagnostics.setMaximumHeight(112)
        controls.addWidget(self.diagnostics)
        self.about_button = QPushButton(self.tr.text("about_button"))
        controls.addWidget(self.about_button)
        settings_layout.addWidget(options)
        self.advanced.toggled.connect(options.setVisible)
        self.advanced.toggled.connect(lambda shown: self.advanced.setFlat(not shown))
        self.advanced.setChecked(False)
        layout.addWidget(self.advanced)
        layout.addStretch()
        body.setStyleSheet(PANEL_STYLE)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        self.setWidget(scroll)
        self.connect_button.clicked.connect(self.connect_drive)
        self.disconnect_button.clicked.connect(self.disconnect_drive)
        self.refresh_button.clicked.connect(self.refresh_projects)
        self.download_button.clicked.connect(self.download_selected)
        self.clear_button.clicked.connect(self.clear_cache)
        self.materials_button.clicked.connect(self.show_materials)
        self.about_button.clicked.connect(self.show_about_dialog)

    def _change_language(self):
        self.settings.setValue(LANGUAGE_KEY, self.language.currentData())
        self.tr = current_translator()
        source = self.picker.source.currentIndex()
        product = self.picker.product.currentIndex()
        query = self.picker.search.text()
        old = self.widget()
        old.setParent(None)
        old.deleteLater()
        self._build_ui()
        self.advanced.setChecked(True)
        self._reload_inventory()
        self.picker.source.setCurrentIndex(source)
        self.picker.product.setCurrentIndex(product)
        self.picker.search.setText(query)
        self._update_connection()
        self._show_summary()

    def _message(self, key, **values):
        message = self.tr.text(key).format(**values)
        self.status.setText(message)
        self._record(message)

    def _record(self, message):
        line = f"{datetime.now():%H:%M:%S}  {message}"
        self._log = (self._log + [line])[-50:]
        self.diagnostics.setPlainText("\n".join(self._log))
        self.diagnostics.verticalScrollBar().setValue(self.diagnostics.verticalScrollBar().maximum())

    def _error(self, error):
        message = self.tr.error(error)
        self.status.setText(message)
        self._record(f"{type(error).__name__} · {message}")

    def _update_buttons(self):
        busy = self._future is not None
        selected = self.picker.selected()
        local = self.picker.local_copy(selected)
        action = "download"
        if local:
            action = "open_local"
        elif selected and selected.id in self.picker.copies:
            action = "update"
        self.download_button.setText(self.tr.text(action))
        self.download_button.setEnabled(not busy and selected is not None and
                                        (self._is_connected or local is not None))
        self.picker.setEnabled(not busy)
        self.connect_button.setVisible(self._login is None)
        self.disconnect_button.setVisible(self._login is None)
        self.connect_button.setEnabled(not busy)
        self.disconnect_button.setEnabled(not busy and self._is_connected)
        self.refresh_button.setEnabled(not busy and self._is_connected)
        self.clear_button.setEnabled(not busy and bool(self.picker.copies))
        self.language.setEnabled(not busy)
        self.materials_button.setEnabled(not busy and self._downloaded_project is not None)
        self.use_project_crs.setEnabled(not busy and self._downloaded_project is not None
                                        and project_crs(self._downloaded_project).isValid())

    def _update_connection(self):
        self._is_connected = self.credentials.load() is not None
        self.account_label.setText(self._account)
        self.account_label.setVisible(bool(self._account))
        self.status.setText(self.tr.text("connected" if self._is_connected else "disconnected"))
        self._update_buttons()

    def _oauth_config(self):
        return load_oauth_config(self.plugin_dir / "oauth_client.json")

    def _start_job(self, operation, *args):
        self._future = submit(operation, *args)
        self._timer.start()
        self._update_buttons()

    def _finish_job(self):
        self._timer.stop()
        self._future = None
        self._login = None
        self._transfer = None
        if self._lock.isLocked():
            self._lock.unlock()
        for widget in (self.copy_link, self.cancel_login, self.progress, self.cancel_download):
            widget.hide()
        self._update_buttons()

    def connect_drive(self):
        if self._future is not None:
            return
        try:
            config = self._oauth_config()
            self._login = LoginSession(
                config, done_text=self.tr.text("oauth_done"), failed_text=self.tr.text("oauth_failed"))
            self._start_job(login_and_list, self._login, config, self.drive)
        except Exception as error:
            if self._login:
                self._login.server.server_close()
            self._finish_job()
            self._error(error)
            return
        self.copy_link.show()
        self.cancel_login.show()
        self._message("oauth_sign_in")
        if not QDesktopServices.openUrl(QUrl.fromEncoded(self._login.url.encode("ascii"))):
            self._message("browser_failed")

    def _copy_login_link(self):
        if self._login and not self._login.received.is_set():
            QApplication.clipboard().setText(self._login.url)
            self._message("link_copied")

    def cancel_connection(self):
        if self._login:
            self._login.cancelled.set()
            self._finish_job()
            self._message("cancelled")

    def shutdown(self):
        """Stop pending work before the plugin is unloaded or reloaded."""
        self.cancel_connection()
        if self._transfer:
            self._transfer.cancelled.set()
        self._finish_job()

    def disconnect_drive(self):
        self.credentials.clear()
        self._account = ""
        self.projects = []
        self.picker.search.clear()
        self._reload_inventory()
        self.picker.source.setCurrentIndex(1 if self.picker.copies else 0)
        self._update_connection()

    def refresh_projects(self):
        self._start_transfer()

    def download_selected(self):
        file = self.picker.selected()
        if file:
            self._start_transfer(file)

    def _start_transfer(self, file=None):
        if self._future is not None:
            return
        try:
            if file and not self._lock.tryLock(0):
                raise RuntimeError("cache_busy")
            local = self.picker.local_copy(file)
            protected = active_project_ids(self.cache)
            if file and not local and file.id in self.picker.copies:
                if self.picker.copies[file.id][1].project_id in protected:
                    raise RuntimeError("project_in_use")
            token = config = None
            if local is None:
                token = self.credentials.load()
                if token is None or (token.needs_refresh() and not token.refresh_token):
                    raise RuntimeError("auth_expired")
                if token.needs_refresh():
                    config = self._oauth_config()
            self._transfer = Transfer(file, local)
            self._start_job(self._transfer.run, self.sync, token, config, protected)
            self._message("saving" if local else "task_download" if file else "task_list")
            self.progress.setRange(0, 0)
            self.progress.show()
            self.cancel_download.setEnabled(True)
            self.cancel_download.setVisible(file is not None and local is None)
        except Exception as error:
            self._finish_job()
            self._error(error)

    def _cancel_transfer(self):
        if self._transfer and self._transfer.progress[0] != "saving":
            self._transfer.cancelled.set()
            self.cancel_download.setEnabled(False)
            self.status.setText(self.tr.text("cancelling"))

    def _poll(self):
        if self._future is None:
            return
        if not self._future.done():
            if self._login:
                if self._login.received.is_set():
                    self.copy_link.hide()
                    self.status.setText(self.tr.text("task_list"))
                return
            stage, done, total = self._transfer.progress
            if stage == "saving":
                self.cancel_download.hide()
            if not self._transfer.cancelled.is_set():
                self.status.setText(self.tr.text(stage))
            if total and stage == "task_download":
                self.progress.setRange(0, 100)
                self.progress.setValue(min(100, done * 100 // total))
                self.progress.setFormat(f"%p% · {format_size(done)} / {format_size(total)}")
            else:
                self.progress.setRange(0, 0)
            return
        self._timer.stop()
        try:
            token, result, account = self._future.result()
            if token is not None:
                self.credentials.save(token)
            if self._login or self._transfer.remote is None:
                self._account = account
                self._update_connection()
                self._projects_loaded(result)
                self._message("connected" if result else "no_projects")
            else:
                self._message("opening_project")
                self.status.repaint()
                self._project_downloaded(result)
                self._message("project_opened", name=result.project_name)
        except CancelledError:
            self._message("cancelled")
        except Exception as error:
            self._error(error)
        finally:
            self._finish_job()

    def _reload_inventory(self):
        self.picker.copies = self.cache.inventory()
        self.picker.projects = self.projects
        self.picker.history = self.settings.value("LithicaDriveSync/recent", [], type=list)
        self.picker.rebuild()

    def _projects_loaded(self, projects):
        self.projects = projects
        self._reload_inventory()
        self.picker.source.setCurrentIndex(0)

    def _project_downloaded(self, result):
        from .materials import media_kind, project_files

        self._reload_inventory()
        layers = open_project_layers(self.iface, result)
        self._downloaded_project = result
        history = self.picker.history
        for key, (_, copy) in self.picker.copies.items():
            if copy.root == result.root:
                history = [key] + [item for item in history if item != key][:9]
                self.settings.setValue("LithicaDriveSync/recent", history)
                self.picker.history = history
                break
        files = [name for name, _ in project_files(result.root)
                 if name not in ("manifest.json", "project.json", "observations.json",
                                 result.geopackage.name)
                 and not name.startswith(result.geopackage.name + "-")]
        photos = sum(media_kind(name) == "photo" for name in files)
        self._summary = dict(layers=len(layers), photos=photos, files=len(files) - photos)
        self._show_summary()
        if self.zoom.isChecked():
            try:
                zoom_to_layers(self.iface.mapCanvas(), layers)
            except RuntimeError:
                self._record(self.tr.text("zoom_error"))

    def _show_summary(self):
        if self._downloaded_project:
            self.materials_project.setText(self._downloaded_project.project_name + "\n" +
                                           self.tr.text("counts").format(**self._summary))
        else:
            self.materials_project.setText(self.tr.text("download_for_materials"))
        self._update_crs_summary()

    def clear_cache(self):
        from .materials import project_files

        if self._future is not None:
            return
        if not self._lock.tryLock(0):
            self._message("cache_busy")
            return
        try:
            copies = list(self.cache.removable(active_project_ids(self.cache)))
            if not copies:
                self._message("nothing_clear")
                return
            size = sum(path.stat().st_size for copy in copies
                       for _, path in project_files(copy.root))
            prompt = self.tr.text("clear_confirm").format(count=len(copies), size=format_size(size))
            buttons = QMessageBox.StandardButton
            if QMessageBox.question(self, self.tr.text("clear"), prompt,
                                    buttons.Yes | buttons.No, buttons.No) != buttons.Yes:
                return
            active = active_project_ids(self.cache)
            removed = 0
            for copy in copies:
                if copy.project_id not in active:
                    self.cache.remove_copy(copy)
                    removed += 1
            self._message("clear_done", count=removed)
        except Exception as error:
            self._error(error)
        finally:
            self._lock.unlock()
            self._reload_inventory()
            if self._downloaded_project and not self._downloaded_project.geopackage.exists():
                self._downloaded_project = None
                self._show_summary()
                self._update_buttons()

    def _update_crs_summary(self):
        if self._downloaded_project is None:
            self.crs_summary.clear()
            self.use_project_crs.setEnabled(False)
            return
        declared = project_crs(self._downloaded_project)
        self.use_project_crs.setEnabled(self._future is None and declared.isValid())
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
            self._error(error)

    def show_about_dialog(self):
        dialog = AboutDialog(self, self.plugin_dir, self.tr)
        dialog.exec()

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

"""Read-only project acquisition browser hosted by QGIS."""

import json
import re

from qgis.PyQt.QtCore import QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QDesktopServices, QImageReader, QPixmap, QPainter, QIcon
from qgis.PyQt.QtSvg import QSvgRenderer
from qgis.PyQt.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QGraphicsView, QGraphicsScene,
    QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QStyle,
)

from .materials import (local_asset, media_references, project_files, read_materials,
                       media_kind, IMAGE_TYPES, VIDEO_TYPES, AUDIO_TYPES)
from .paths import filesystem_path


OPEN_TYPES = IMAGE_TYPES | VIDEO_TYPES | AUDIO_TYPES | {".pdf", ".txt", ".csv", ".xlsx", ".docx"}
FIELD_LABELS = {
    "sampleId": ("Sample / station", "Muestra / estación"),
    "location": ("Location", "Ubicación"),
    "latitude": ("Latitude", "Latitud"),
    "longitude": ("Longitude", "Longitud"),
    "altitude": ("Altitude", "Altitud"),
    "notes": ("Notes", "Notas"),
    "takenAt": ("Acquired at", "Fecha de adquisición"),
    "recordedAt": ("Recorded at", "Fecha de registro"),
    "title": ("Title", "Título"),
    "lithology": ("Lithology", "Litología"),
    "alteration": ("Alteration", "Alteración"),
    "mineralization": ("Mineralization", "Mineralización"),
    "weathering": ("Weathering", "Meteorización"),
    "sampleType": ("Sample type", "Tipo de muestra"),
    "gpsQuality": ("GPS quality", "Calidad GPS"),
    "templateFields": ("Acquisition form", "Ficha de adquisición"),
    "project": ("Project", "Proyecto"),
    "manifest": ("Backup information", "Información del respaldo"),
    "fileName": ("File name", "Nombre del archivo"),
    "mediaType": ("Media type", "Tipo de archivo multimedia"),
    "createdAt": ("Created at", "Fecha de creación"),
    "updatedAt": ("Updated at", "Última modificación"),
    "exportedAt": ("Backup date", "Fecha del respaldo"),
    "name": ("Name", "Nombre"),
    "description": ("Description", "Descripción"),
    "photos": ("Photos / recordings", "Fotos / grabaciones"),
    "tags": ("Tags", "Etiquetas"),
    "structuralOrientation": ("Structural measurement", "Medición estructural"),
    "discontinuities": ("Discontinuities", "Discontinuidades"),
    "archiveOriginalAssetPath": ("Original", "Original"),
    "archiveStampedAssetPath": ("Stamped", "Rotulada"),
    "archiveAssetPath": ("Attachment", "Adjunto"),
}


class ClickableImage(QLabel):
    clicked = pyqtSignal()

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self._image = QPixmap()
        self._actionable = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def setImage(self, pixmap):
        self._image = pixmap
        self.setActionable(not pixmap.isNull())
        self._resize_image()

    def clear(self):
        self._image = QPixmap()
        self.setActionable(False)
        super().clear()

    def setActionable(self, enabled):
        self._actionable = enabled
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)

    def _resize_image(self):
        if not self._image.isNull():
            self.setPixmap(self._image.scaled(self.contentsRect().size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_image()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._actionable:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self._actionable:
            self.clicked.emit()
            event.accept()
        else:
            super().keyPressEvent(event)


class PhotoView(QGraphicsView):
    def __init__(self, pixmap, parent=None):
        super().__init__(parent)
        scene = QGraphicsScene(self)
        scene.addPixmap(pixmap)
        self.setScene(scene)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self._fit = True

    def fit_image(self):
        self._fit = True
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def zoom(self, factor):
        scale = self.transform().m11() * factor
        if 0.02 <= scale <= 16:
            self._fit = False
            self.scale(factor, factor)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.zoom(1.25 if delta > 0 else 0.8)
            event.accept()
        else:
            super().wheelEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fit:
            self.fit_image()


class PhotoDialog(QDialog):
    def __init__(self, path, tr, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr.text("photo_title"))
        screen = self.screen().availableGeometry()
        self.resize(min(1200, screen.width() - 60), min(850, screen.height() - 80))
        layout = QVBoxLayout(self)
        title = QLabel(path.name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if (not size.isValid() or size.width() * size.height() > 50_000_000
                or path.stat().st_size > 32 * 1024 * 1024):
            raise ValueError(tr.text("preview_too_large"))
        if max(size.width(), size.height()) > 4096:
            reader.setScaledSize(size.scaled(QSize(4096, 4096), Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            raise ValueError(tr.text("photo_read_failed"))
        self.view = PhotoView(QPixmap.fromImage(image), self)
        layout.addWidget(self.view, 1)
        controls = QHBoxLayout()
        self.zoom_out = QPushButton(tr.text("zoom_out"))
        self.zoom_in = QPushButton(tr.text("zoom_in"))
        self.fit_button = QPushButton(tr.text("fit_image"))
        self.zoom_out.clicked.connect(lambda: self.view.zoom(0.8))
        self.zoom_in.clicked.connect(lambda: self.view.zoom(1.25))
        self.fit_button.clicked.connect(self.view.fit_image)
        for button in (self.zoom_out, self.zoom_in, self.fit_button):
            controls.addWidget(button)
        layout.addLayout(controls)
        hint = QLabel(tr.text("photo_zoom_hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr.text("close"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        self.view.fit_image()


class ProjectMaterialsDialog(QDialog):
    def __init__(self, project, tr, parent=None):
        super().__init__(parent)
        font = self.font()
        font.setPointSizeF(max(12.0, font.pointSizeF()))
        self.setFont(font)
        self.project = project
        self.tr = tr
        self._path = None
        self._kind = "other"
        self._icons = {}
        self.setWindowTitle(f"{tr.text('materials')} — {project.project_name}")
        self.resize(1100, 800)
        layout = QVBoxLayout(self)
        intro = QLabel(tr.text("materials_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr.text("materials_search"))
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr.text("materials")])
        self.tree.setIconSize(QSize(24, 24))
        self.tree.setMinimumWidth(310)
        self.tree.setUniformRowHeights(True)
        splitter.addWidget(self.tree)
        right = QWidget()
        details_layout = QVBoxLayout(right)
        self.preview = ClickableImage(tr.text("select_material"))
        self.preview.setTextFormat(Qt.TextFormat.PlainText)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(240, 220)
        self.preview.setMaximumHeight(440)
        self.preview.setToolTip(tr.text("click_photo"))
        self.preview.clicked.connect(self._show_photo)
        details_layout.addWidget(self.preview)
        self.play_button = QPushButton(tr.text("play"))
        self.play_button.hide()
        self.play_button.clicked.connect(self._show_photo)
        details_layout.addWidget(self.play_button)
        self.details = QTreeWidget()
        self.details.setHeaderLabels([tr.text("field"), tr.text("value")])
        details_layout.addWidget(self.details)
        self.open_button = QPushButton(tr.text("open_attachment"))
        self.open_button.setEnabled(False)
        details_layout.addWidget(self.open_button)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([380, 720])
        layout.addWidget(splitter, 1)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.hide()
        layout.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(self.tr.text("close"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.tree.currentItemChanged.connect(self._selected)
        self.tree.itemDoubleClicked.connect(self._activate)
        self.search.textChanged.connect(self._filter)
        self.open_button.clicked.connect(self._open)
        self._populate()

    def _label(self, key):
        key = str(key)
        if key in FIELD_LABELS:
            return FIELD_LABELS[key][self.tr.locale == "es"]
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key).replace("_", " ").capitalize()

    def _icon(self, kind):
        if kind not in self._icons:
            drawings = {
                "photo": '<rect x="2" y="5" width="20" height="16" rx="2"/><circle cx="8" cy="10" r="2"/><path d="M3 19l6-6 4 4 4-6 5 8"/>',
                "video": '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M10 8l6 4-6 4z"/>',
                "audio": '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0014 0v-2M12 19v3M8 22h8"/>',
                "other": '<path d="M5 2h9l5 5v15H5zM14 2v6h5M8 12h8M8 16h8"/>',
            }
            if kind not in drawings:
                self._icons[kind] = self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
            else:
                svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#286b9b" stroke-width="1.8" stroke-linejoin="round">' + drawings[kind] + '</svg>').encode()
                pixmap = QPixmap(48, 48)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                QSvgRenderer(svg).render(painter)
                painter.end()
                pixmap.setDevicePixelRatio(2)
                self._icons[kind] = QIcon(pixmap)
        return self._icons[kind]

    def _item(self, parent, title, data=None, path=None, kind="folder"):
        item = QTreeWidgetItem(parent, [str(title)])
        item.setData(0, Qt.ItemDataRole.UserRole, (data or {}, str(path) if path else None))
        item.setIcon(0, self._icon(kind))
        return item

    def _populate(self):
        data = read_materials(self.project.root)
        overview = self._item(self.tree, self.project.project_name,
                              {"project": data["project"], "manifest": data["manifest"]})
        records = self._item(self.tree, f"{self.tr.text('acquisition')} ({len(data['observations'])})")
        associated = {}
        for index, observation in enumerate(data["observations"], 1):
            title = observation.get("sampleId") or observation.get("id") or str(index)
            item = self._item(records, title, observation)
            for key, relative, path, photo in media_references(self.project.root, observation):
                kind = media_kind(relative, photo)
                associated[relative] = photo
                title = f"{self.tr.text(kind)} · {self._label(key)}: {relative.rsplit('/', 1)[-1]}"
                if path is None:
                    title += f" — {self.tr.text('not_in_backup')}"
                child = self._item(item, title, photo, path, kind)
                child.setToolTip(0, relative)
        gallery = self._item(self.tree, self.tr.text("audiovisual"))
        groups = {kind: self._item(gallery, self.tr.text(kind + "s"), kind=kind)
                  for kind in ("photo", "video", "audio")}
        files = self._item(self.tree, self.tr.text("other_files"))
        for relative, path in project_files(self.project.root):
            metadata = associated.get(relative, {"name": relative})
            kind = media_kind(relative, metadata)
            parent = groups.get(kind, files)
            child = self._item(parent, path.name if kind != "other" else relative, metadata, path, kind)
            child.setToolTip(0, relative)
        for kind, group in groups.items():
            group.setText(0, f"{self.tr.text(kind + 's')} ({group.childCount()})")
            group.setExpanded(True)
        gallery.setExpanded(True)
        overview.setExpanded(True)
        records.setExpanded(True)
        self.tree.setCurrentItem(overview)
        if data["warnings"]:
            self.message.show()
            self.message.setText(self.tr.text("materials_warning") + "\n" + "\n".join(data["warnings"]))
        elif not data["observations"]:
            self.message.show()
            self.message.setText(self.tr.text("no_acquisition"))

    def _fields(self, parent, data, depth=0):
        if depth > 20:
            return
        entries = data.items() if isinstance(data, dict) else enumerate(data, 1)
        for key, value in entries:
            if key in {"filePath", "originalFilePath", "stampedFilePath",
                       "archiveAssetPath", "archiveOriginalAssetPath", "archiveStampedAssetPath"}:
                continue
            nested = isinstance(value, (dict, list))
            text = "" if nested else ("" if value is None else str(value))
            item = QTreeWidgetItem(parent, [self._label(key), text])
            if nested:
                self._fields(item, value, depth + 1)

    def _selected(self, current, previous=None):
        self.details.clear()
        self.preview.clear()
        self.preview.setText(self.tr.text("no_preview"))
        self._path = None
        self._kind = "other"
        self.play_button.hide()
        self.open_button.setEnabled(False)
        if current is None:
            return
        data, path = current.data(0, Qt.ItemDataRole.UserRole)
        self._fields(self.details, data)
        self.details.expandToDepth(1)
        self.details.resizeColumnToContents(0)
        if not path:
            return
        # Revalidate after cache changes, including symlink replacements.
        relative = self._relative(path)
        self._path = local_asset(self.project.root, relative)
        if self._path is None:
            self.preview.setText(self.tr.text("not_in_backup"))
            return
        self.open_button.setEnabled(self._path.suffix.lower() in OPEN_TYPES)
        self._kind = media_kind(self._path.name, data)
        if self._kind in ("video", "audio"):
            self.preview.setText(self.tr.text(self._kind) + "\n\n" + self.tr.text("click_to_play"))
            self.preview.setToolTip(self.tr.text("click_to_play"))
            self.preview.setActionable(True)
            self.play_button.setText(self.tr.text("play_" + self._kind))
            self.play_button.show()
            return
        if self._path.suffix.lower() in IMAGE_TYPES:
            self.preview.setToolTip(self.tr.text("click_photo"))
            reader = QImageReader(str(self._path))
            reader.setAutoTransform(True)
            size = reader.size()
            if (not size.isValid() or size.width() * size.height() > 50_000_000
                    or self._path.stat().st_size > 32 * 1024 * 1024):
                self.preview.setText(self.tr.text("preview_too_large"))
                return
            reader.setScaledSize(size.scaled(QSize(1400, 900), Qt.AspectRatioMode.KeepAspectRatio))
            image = reader.read()
            if not image.isNull():
                self.preview.setImage(QPixmap.fromImage(image))

    def _show_photo(self):
        if self._path is None:
            return
        path = local_asset(self.project.root, self._relative(self._path))
        if path is None:
            return
        try:
            if self._kind in ("video", "audio"):
                from .media_player import MediaDialog
                MediaDialog(path, self._kind, self.tr, self, autoplay=True).exec()
            elif self._kind == "photo":
                PhotoDialog(path, self.tr, self).exec()
        except (OSError, ValueError) as error:
            self.message.setText(str(error))
            self.message.show()

    def _activate(self, item, column):
        self.tree.setCurrentItem(item)
        if self._kind in ("photo", "video", "audio"):
            self._show_photo()

    def _relative(self, path):
        from pathlib import Path
        try:
            return filesystem_path(path).relative_to(filesystem_path(self.project.root).resolve()).as_posix()
        except ValueError:
            return ""

    def _open(self):
        if self._path is None:
            return
        path = local_asset(self.project.root, self._relative(self._path))
        if path is not None and path.suffix.lower() in OPEN_TYPES:
            from .media_player import local_url
            if not QDesktopServices.openUrl(local_url(path)):
                self.message.setText(self.tr.text("attachment_open_failed"))
                self.message.show()

    def _filter(self, text):
        query = text.casefold().strip()

        def visit(item, ancestor_matches=False):
            data, _ = item.data(0, Qt.ItemDataRole.UserRole)
            matches = ancestor_matches or query in (item.text(0) + json.dumps(data, ensure_ascii=False)).casefold()
            child_matches = [visit(item.child(i), matches) for i in range(item.childCount())]
            visible = matches or any(child_matches)
            item.setHidden(not visible)
            if query and child_matches:
                item.setExpanded(True)
            return visible

        for index in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(index))

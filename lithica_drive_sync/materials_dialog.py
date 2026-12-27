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

"""Read-only project browser: stations with their media and recorded data."""

import json

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QDesktopServices, QIcon, QImageReader, QPainter, QPixmap
from qgis.PyQt.QtSvg import QSvgRenderer
from qgis.PyQt.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QGraphicsScene, QGraphicsView, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QScrollArea, QSplitter, QStyle, QToolButton, QVBoxLayout, QWidget,
)

from . import materials_fields
from .materials import (
    AUDIO_TYPES, IMAGE_TYPES, VIDEO_TYPES, attachment_files, local_asset, media_items,
    media_kind, read_materials,
)
from .paths import filesystem_path


OPEN_TYPES = IMAGE_TYPES | VIDEO_TYPES | AUDIO_TYPES | {".pdf", ".txt", ".csv", ".xlsx", ".docx"}
THUMB = QSize(190, 150)
DRAWINGS = {
    "photo": '<rect x="2" y="5" width="20" height="16" rx="2"/><circle cx="8" cy="10" r="2"/><path d="M3 19l6-6 4 4 4-6 5 8"/>',
    "video": '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M10 8l6 4-6 4z"/>',
    "audio": '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0014 0v-2M12 19v3M8 22h8"/>',
    "other": '<path d="M5 2h9l5 5v15H5zM14 2v6h5M8 12h8M8 16h8"/>',
    "line": '<path d="M4 18l6-8 4 4 6-9"/><circle cx="4" cy="18" r="1.5"/><circle cx="20" cy="5" r="1.5"/>',
    "polygon": '<path d="M6 4l13 3-2 12-12-3z"/>',
    "point": '<path d="M12 22s7-7 7-12a7 7 0 10-14 0c0 5 7 12 7 12z"/><circle cx="12" cy="10" r="2.5"/>',
}


def drawn_icon(kind):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           'stroke="#2a9fc0" stroke-width="1.6" stroke-linejoin="round">'
           + DRAWINGS.get(kind, DRAWINGS["other"]) + '</svg>').encode()
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg).render(painter)
    painter.end()
    return QIcon(pixmap)


def thumbnail(path, size):
    """A bounded preview, or None when the image is too large or unreadable."""
    if path is None or path.suffix.lower() not in IMAGE_TYPES:
        return None
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    original = reader.size()
    if (not original.isValid() or original.width() * original.height() > 50_000_000
            or path.stat().st_size > 32 * 1024 * 1024):
        return None
    bound = max(size.width(), size.height()) * 2
    reader.setScaledSize(original.scaled(QSize(bound, bound), Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    return None if image.isNull() else QPixmap.fromImage(image).scaled(
        size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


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
        font.setPointSizeF(max(11.0, font.pointSizeF()))
        self.setFont(font)
        self.project = project
        self.tr = tr
        self.tiles = []
        self.files = None
        self._columns = 3
        self.setWindowTitle(f"{tr.text('materials')} — {project.project_name}")
        self.resize(1100, 760)
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr.text("materials_search"))
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.stations = QListWidget()
        self.stations.setIconSize(QSize(56, 56))
        self.stations.setMinimumWidth(270)
        self.stations.setSpacing(2)
        self.stations.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stations.setTextElideMode(Qt.TextElideMode.ElideRight)
        splitter.addWidget(self.stations)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        splitter.addWidget(self.scroll)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([310, 790])
        layout.addWidget(splitter, 1)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.hide()
        layout.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr.text("close"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.stations.currentItemChanged.connect(self._show)
        self.search.textChanged.connect(self._filter)
        self._populate()

    def _entry(self, text, icon, payload, search=""):
        item = QListWidgetItem(icon, text, self.stations)
        item.setData(Qt.ItemDataRole.UserRole, payload)
        item.setData(Qt.ItemDataRole.UserRole + 1, (text + " " + search).casefold())
        return item

    def _header(self, text):
        item = QListWidgetItem(text, self.stations)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        font = item.font()
        font.setBold(True)
        item.setFont(font)

    def _populate(self):
        data = read_materials(self.project.root)
        self._data = data
        locale = self.tr.locale
        measured, drawn = [], []
        for observation in data["observations"]:
            media = list(media_items(self.project.root, observation))
            is_drawing = observation.get("geometryType") in ("line", "polygon") and not media
            (drawn if is_drawing else measured).append((observation, media))

        first = None
        for title_key, group in (("stations", measured), ("drawings", drawn)):
            if not group:
                continue
            self._header(f"{self.tr.text(title_key)} ({len(group)})")
            for observation, media in group:
                name, detail = materials_fields.heading(observation, locale)
                counts = [f"{self.tr.text(kind + 's')}: {total}" for kind in ("photo", "video", "audio")
                          if (total := sum(entry["kind"] == kind for entry in media))]
                preview = next((picture for entry in media
                                if (picture := thumbnail(entry["path"], QSize(56, 56)))), None)
                short = " · ".join(part for part in (
                    str(observation.get("sampleId") or "") if observation.get("title") else "",
                    materials_fields.short_date(observation.get("recordedAt"))) if part)
                text = "\n".join(filter(None, (name, short, " · ".join(counts))))
                shape = observation.get("geometryType")
                item = self._entry(text, QIcon(preview) if preview else
                                   drawn_icon(shape if shape in ("line", "polygon") else "point"),
                                   ("station", observation, media),
                                   json.dumps(observation, ensure_ascii=False))
                if first is None or (media and not first.data(Qt.ItemDataRole.UserRole)[2]):
                    first = item

        others = list(attachment_files(self.project.root, self.project.geopackage.name,
                                       data["observations"]))
        self._header(self.tr.text("project"))
        project_item = self._entry(self.project.project_name, self.style().standardIcon(
            QStyle.StandardPixmap.SP_DirIcon), ("project", data["project"], data["manifest"]))
        self._entry(f"{self.tr.text('other_files')} ({len(others)})", drawn_icon("other"),
                    ("files", others, None), " ".join(relative for relative, _ in others))
        self.stations.setCurrentItem(first or project_item)
        if data["warnings"]:
            self.message.setText(self.tr.text("materials_warning") + "\n" + "\n".join(data["warnings"]))
            self.message.show()
        elif not data["observations"]:
            self.message.setText(self.tr.text("no_acquisition"))
            self.message.show()

    def _label(self, text, size=0, bold=False):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if size or bold:
            font = label.font()
            font.setBold(bold)
            font.setPointSizeF(font.pointSizeF() + size)
            label.setFont(font)
        return label

    def _card(self, layout, title, values):
        box = QGroupBox(title)
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for name, value in values:
            if name:
                form.addRow(name, self._label(value))
            else:
                form.addRow(self._label(value))
        layout.addWidget(box)

    def _show(self, current, previous=None):
        self.tiles = []
        self.files = None
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)
        if current is not None and current.data(Qt.ItemDataRole.UserRole):
            kind, first, second = current.data(Qt.ItemDataRole.UserRole)
            if kind == "station":
                self._station(layout, first, second)
            elif kind == "files":
                self._files(layout, first)
            else:
                layout.addWidget(self._label(self.project.project_name, 5, True))
                for title, record in (("project", first), ("manifest", second)):
                    values = materials_fields.rows(record, self.tr.locale)
                    if values:
                        self._card(layout, self.tr.text(title), values)
        layout.addStretch()
        self.page = page
        self.scroll.setWidget(page)

    def _station(self, layout, observation, media):
        name, detail = materials_fields.heading(observation, self.tr.locale)
        layout.addWidget(self._label(name, 5, True))
        if detail:
            layout.addWidget(self._label(detail))
        if media:
            box = QGroupBox(self.tr.text("audiovisual"))
            grid = QGridLayout(box)
            grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            for index, entry in enumerate(media):
                grid.addWidget(self._tile(entry, index + 1), index // self._columns, index % self._columns)
            layout.addWidget(box)
        for title, values in materials_fields.sections(observation, self.tr.locale):
            self._card(layout, title, values)

    def _tile(self, entry, number):
        cell = QWidget()
        column = QVBoxLayout(cell)
        column.setContentsMargins(0, 0, 0, 0)
        button = QToolButton()
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setIconSize(THUMB)
        button.setFixedSize(THUMB.width() + 14, THUMB.height() + 40)
        picture = thumbnail(entry["path"], THUMB)
        button.setIcon(QIcon(picture) if picture else drawn_icon(entry["kind"]))
        caption = f"{self.tr.text(entry['kind'])} {number}"
        taken = materials_fields.short_date(entry["record"].get("takenAt"))[11:]
        if taken:
            caption += f" · {taken}"
        if entry["path"] is None:
            caption = self.tr.text("not_in_backup")
            button.setEnabled(False)
        button.setText(caption)
        button.setToolTip(entry["name"])
        button.setProperty("kind", entry["kind"])
        button.clicked.connect(lambda _=False, path=entry["path"]: self.open_media(path, entry["kind"]))
        column.addWidget(button)
        note = str(entry["record"].get("notes") or "").strip()
        if note:
            column.addWidget(self._label(note))
        if entry["original"] is not None:
            original = QPushButton(self.tr.text("view_original"))
            original.setFlat(True)
            original.clicked.connect(
                lambda _=False, path=entry["original"]: self.open_media(path, entry["kind"]))
            column.addWidget(original)
        column.addStretch()
        self.tiles.append(button)
        return cell

    def _files(self, layout, others):
        layout.addWidget(self._label(self.tr.text("other_files"), 5, True))
        self.files = QListWidget()
        self.files.setMinimumHeight(360)
        for relative, path in others:
            item = QListWidgetItem(drawn_icon(media_kind(relative)), relative, self.files)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
        layout.addWidget(self.files)
        button = QPushButton(self.tr.text("open_attachment"))
        button.setEnabled(bool(others))
        button.clicked.connect(self._open_selected_file)
        layout.addWidget(button)
        self.files.itemDoubleClicked.connect(lambda item: self._open_selected_file())
        if others:
            self.files.setCurrentRow(0)

    def _open_selected_file(self):
        item = self.files.currentItem() if self.files else None
        if item:
            path = filesystem_path(item.data(Qt.ItemDataRole.UserRole))
            self.open_media(path, media_kind(path.name))

    def _safe(self, path):
        """Revalidate after cache changes, including symlink replacements."""
        if path is None:
            return None
        try:
            relative = filesystem_path(path).relative_to(
                filesystem_path(self.project.root).resolve()).as_posix()
        except ValueError:
            return None
        return local_asset(self.project.root, relative)

    def open_media(self, path, kind):
        path = self._safe(path)
        if path is None:
            self._warn(self.tr.text("not_in_backup"))
            return
        try:
            if kind in ("video", "audio"):
                from .media_player import MediaDialog
                MediaDialog(path, kind, self.tr, self, autoplay=True).exec()
            elif kind == "photo":
                PhotoDialog(path, self.tr, self).exec()
            elif path.suffix.lower() in OPEN_TYPES:
                from .media_player import local_url
                if not QDesktopServices.openUrl(local_url(path)):
                    self._warn(self.tr.text("attachment_open_failed"))
        except (OSError, ValueError) as error:
            self._warn(str(error))

    def _warn(self, text):
        self.message.setText(text)
        self.message.show()

    def _filter(self, text):
        query = text.casefold().strip()
        for row in range(self.stations.count()):
            item = self.stations.item(row)
            searchable = item.data(Qt.ItemDataRole.UserRole + 1)
            # Group titles stay visible only while there is no search.
            item.setHidden(bool(query) and (searchable is None or query not in searchable))

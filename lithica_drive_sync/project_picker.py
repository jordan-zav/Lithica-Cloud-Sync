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

"""Project browser shared by the Drive inventory, local copies and history."""

from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QVBoxLayout, QWidget,
)

from .catalog import ProjectCatalog, same_version, short_name, with_cached_names


def format_size(size):
    if size < 1024:
        return f"{size} B"
    for unit in ("KB", "MB", "GB"):
        size /= 1024
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"


class ProjectPicker(QWidget):
    changed = pyqtSignal()

    def __init__(self, translator, parent):
        super().__init__(parent)
        self.tr = translator
        self.catalog = ProjectCatalog()
        self.copies = {}
        self.projects = []
        self.history = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        filters = QHBoxLayout()
        self.source = QComboBox()
        self.source.setAccessibleName(self.tr.text("source"))
        self.source.addItem("Google Drive", "drive")
        self.source.addItem(self.tr.text("offline"), "offline")
        self.source.addItem(self.tr.text("recent"), "recent")
        self.product = QComboBox()
        self.product.setAccessibleName(self.tr.text("filter"))
        self.product.addItem(self.tr.text("all"), "")
        self.product.addItem("Explorer", "explorer")
        self.product.addItem("Mapper", "mapper")
        # Long entries must not force the dock wider than the user made it.
        for combo in (self.source, self.product):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
        filters.addWidget(self.source, 1)
        filters.addWidget(self.product, 1)
        layout.addLayout(filters)
        self.search = QLineEdit()
        self.search.setPlaceholderText(self.tr.text("search_placeholder"))
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.items = QListWidget()
        self.items.setMinimumHeight(108)
        self.items.setMaximumHeight(190)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.items.setTextElideMode(Qt.TextElideMode.ElideRight)
        layout.addWidget(self.items)
        self.empty = QLabel()
        layout.addWidget(self.empty)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.filter)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.product.currentIndexChanged.connect(self.filter)
        self.source.currentIndexChanged.connect(self.rebuild)
        self.items.currentItemChanged.connect(lambda: self.changed.emit())

    def rebuild(self):
        source = self.source.currentData()
        if source == "drive":
            names = {key: copy.project_name for key, (_, copy) in self.copies.items()}
            rows = with_cached_names(self.projects, names)
        elif source == "recent":
            rows = [self.copies[key][0] for key in self.history if key in self.copies]
        else:
            rows = sorted((file for file, _ in self.copies.values()),
                          key=lambda file: file.modified_time.timestamp(), reverse=True)
        self.catalog.replace(rows)
        self.filter()

    def selected(self):
        item = self.items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def local_copy(self, file):
        if file and file.id in self.copies:
            local, project = self.copies[file.id]
            if self.source.currentData() != "drive" or same_version(local, file):
                return project
        return None

    def filter(self):
        previous = self.selected()
        product = self.product.currentData()
        self.items.blockSignals(True)
        try:
            self.items.clear()
            index = 0
            for file in self.catalog.search(self.search.text()):
                if product and product != file.source_product:
                    continue
                state = "remote"
                if file.id in self.copies:
                    state = "latest" if self.local_copy(file) else "updated"
                if self.source.currentData() != "drive":
                    state = "offline"
                date = file.modified_time.astimezone().strftime("%Y-%m-%d %H:%M")
                size = f" · {format_size(file.size)}" if file.size else ""
                label = f"{file.source_product.title()} · {short_name(file)}"
                item = QListWidgetItem(f"{label}\n{date}{size} · {self.tr.text(state)}")
                item.setToolTip(file.name)
                item.setData(Qt.ItemDataRole.UserRole, file)
                if previous and previous.id == file.id:
                    index = self.items.count()
                self.items.addItem(item)
            self.items.setCurrentRow(index)
        finally:
            self.items.blockSignals(False)
        empty = self.items.count() == 0
        self.items.setVisible(not empty)
        self.empty.setVisible(empty)
        self.empty.setText(self.tr.text("empty_local" if not self.copies and
                                        self.source.currentData() != "drive" else "no_match"))
        self.changed.emit()

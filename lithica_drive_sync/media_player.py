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

"""Local audio/video playback with an external-player fallback."""

import os

from qgis.PyQt.QtCore import Qt, QUrl, QTimer, QT_VERSION_STR
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout,
)

from .materials import VIDEO_TYPES, AUDIO_TYPES


def local_url(path):
    value = str(path)
    if value.startswith("\\\\?\\UNC\\"):
        value = "\\\\" + value[8:]
    elif value.startswith("\\\\?\\"):
        value = value[4:]
    return QUrl.fromLocalFile(value)


def timestamp(milliseconds):
    seconds = max(0, int(milliseconds)) // 1000
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


class MediaDialog(QDialog):
    def __init__(self, path, kind, tr, parent=None, autoplay=False):
        super().__init__(parent)
        self.tr = tr
        self.path = path
        self.player = None
        self.audio_output = None
        self._qt6 = False
        self._load_timer = QTimer(self)
        self._load_timer.setSingleShot(True)
        self._load_timer.timeout.connect(self._check_ready)
        self.setWindowTitle(tr.text(kind))
        self.resize(950 if kind == "video" else 650, 650 if kind == "video" else 280)
        layout = QVBoxLayout(self)
        title = QLabel(path.name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        self.status = QLabel(tr.text("media_ready"))
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.position = QSlider(Qt.Orientation.Horizontal)
        self.position.setRange(0, 0)
        self.time = QLabel("00:00 / 00:00")
        self.play_button = QPushButton(tr.text("play"))
        self.stop_button = QPushButton(tr.text("stop"))
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(70)

        try:
            from qgis.PyQt.QtMultimedia import QMediaPlayer
            # WMF handles modern phone MP4/M4A formats better than DirectShow.
            # Preserve an explicitly configured backend and never change OS settings.
            preferred = os.environ.get("QT_MULTIMEDIA_PREFERRED_PLUGINS")
            use_wmf = os.name == "nt" and preferred is None and hasattr(QMediaPlayer, "setMedia")
            try:
                if use_wmf:
                    os.environ["QT_MULTIMEDIA_PREFERRED_PLUGINS"] = "windowsmediafoundation"
                self.player = QMediaPlayer(self)
            finally:
                if use_wmf:
                    os.environ.pop("QT_MULTIMEDIA_PREFERRED_PLUGINS", None)
            self._qt6 = hasattr(self.player, "setSource")
            self._playing_state = QMediaPlayer.PlaybackState.PlayingState if self._qt6 else QMediaPlayer.PlayingState
            if self._qt6:
                from qgis.PyQt.QtMultimedia import QAudioOutput
                self.audio_output = QAudioOutput(self)
                self.player.setAudioOutput(self.audio_output)
                self.audio_output.setVolume(0.7)
                self.player.errorOccurred.connect(self._error)
                self.player.playbackStateChanged.connect(self._state_changed)
            else:
                self.player.setVolume(70)
                self.player.error.connect(self._error)
                self.player.stateChanged.connect(self._state_changed)
            if kind == "video":
                try:
                    from qgis.PyQt.QtMultimediaWidgets import QVideoWidget
                except ImportError:
                    # Some QGIS distributions omit this shim while shipping
                    # the matching Qt multimedia widgets in their Python runtime.
                    from importlib import import_module
                    binding = "PyQt6" if QT_VERSION_STR.startswith("6.") else "PyQt5"
                    QVideoWidget = import_module(binding + ".QtMultimediaWidgets").QVideoWidget
                self.video = QVideoWidget(self)
                layout.addWidget(self.video, 1)
                self.player.setVideoOutput(self.video)
            self.player.durationChanged.connect(self._duration)
            self.player.positionChanged.connect(self._position)
            self.position.sliderMoved.connect(self.player.setPosition)
            self.play_button.clicked.connect(self._toggle)
            self.stop_button.clicked.connect(self.player.stop)
            self.volume.valueChanged.connect(self._volume)
            self._set_source(local_url(path))
            if not self.player.isAvailable():
                self._unavailable()
            elif autoplay:
                self.player.play()
            if self.player.isAvailable():
                self._load_timer.start(6000)
        except (ImportError, RuntimeError):
            self._unavailable()

        layout.addWidget(self.position)
        layout.addWidget(self.time)
        controls = QHBoxLayout()
        controls.addWidget(self.play_button)
        controls.addWidget(self.stop_button)
        controls.addWidget(QLabel(tr.text("volume")))
        controls.addWidget(self.volume)
        layout.addLayout(controls)
        external = QPushButton(tr.text("open_attachment"))
        external.setEnabled(path.suffix.lower() in VIDEO_TYPES | AUDIO_TYPES)
        external.clicked.connect(self._external)
        layout.addWidget(external)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr.text("close"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.finished.connect(self._release)

    def _set_source(self, url):
        if self._qt6:
            self.player.setSource(url)
        else:
            from qgis.PyQt.QtMultimedia import QMediaContent
            self.player.setMedia(QMediaContent(url))

    def _unavailable(self):
        self.status.setText(self.tr.text("media_unavailable"))
        for control in (self.play_button, self.stop_button, self.position, self.volume):
            control.setEnabled(False)

    def _error(self, *args):
        if self.player is not None and self.player.error():
            self.status.setText(self.tr.text("media_unavailable"))

    def _check_ready(self):
        if self.player is not None and self.player.duration() == 0:
            self.status.setText(self.tr.text("media_unavailable"))

    def _state_changed(self, state):
        # Qt5 State and Qt6 PlaybackState both use 1 for PlayingState.
        playing = state == self._playing_state
        self.play_button.setText(self.tr.text("pause" if playing else "play"))

    def _toggle(self):
        state = self.player.playbackState() if self._qt6 else self.player.state()
        if state == self._playing_state:
            self.player.pause()
        else:
            self.player.play()

    def _duration(self, duration):
        if duration > 0:
            self._load_timer.stop()
            self.status.setText(self.tr.text("media_ready"))
        self.position.setRange(0, min(int(duration), 2_147_483_647))
        self._position(self.player.position())

    def _position(self, position):
        if not self.position.isSliderDown():
            self.position.setValue(min(int(position), 2_147_483_647))
        self.time.setText(f"{timestamp(position)} / {timestamp(self.player.duration())}")

    def _volume(self, volume):
        if self._qt6:
            self.audio_output.setVolume(volume / 100)
        else:
            self.player.setVolume(volume)

    def _external(self):
        if self.path.suffix.lower() not in VIDEO_TYPES | AUDIO_TYPES:
            return
        if self.player is not None:
            self.player.pause()
        if not self.path.is_file() or not QDesktopServices.openUrl(local_url(self.path)):
            self.status.setText(self.tr.text("attachment_open_failed"))

    def _release(self, *args):
        self._load_timer.stop()
        if self.player is not None:
            self.player.stop()
            self._set_source(QUrl())

"""Check local audio/video playback using a silent WAV and a generated MP4."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

# DirectShow video needs a native window; the offscreen Qt plugin has no video
# surface. Use a real, brief test window on the Windows development machine.
if os.name == "nt":
    os.environ["QT_QPA_PLATFORM"] = "windows"
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from qgis.core import QgsApplication
    from qgis.PyQt.QtTest import QTest
    from lithica_drive_sync.i18n import Translator
    from lithica_drive_sync.media_player import MediaDialog

    app = QgsApplication([], True)
    app.setQuitOnLastWindowClosed(False)
    app.initQgis()
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "silence.wav"
            with wave.open(str(audio), "wb") as stream:
                stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                stream.writeframes(b"\x00\x00" * 16000)
            cases = [(audio, "audio")]
            ffmpeg = shutil.which("ffmpeg") or os.environ.get("LITHICA_TEST_FFMPEG")
            if ffmpeg:
                video = root / "video.mp4"
                subprocess.run([
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
                    "-f", "lavfi", "-i", "color=c=blue:s=160x120:r=5", "-t", "2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video),
                ], check=True, capture_output=True, timeout=30)
                cases.append((video, "video"))
                voice = root / "voice.m4a"
                subprocess.run([
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(audio),
                    "-c:a", "aac", "-b:a", "64k", str(voice),
                ], check=True, capture_output=True, timeout=30)
                cases.append((voice, "audio"))
            for path, kind in cases:
                dialog = MediaDialog(path, kind, Translator("es"))
                dialog.show()
                app.processEvents()
                if dialog.player is None or not dialog.player.isAvailable():
                    assert not dialog.play_button.isEnabled()
                    assert "predeterminada" in dialog.status.text()
                    print(f"{kind}: Qt multimedia unavailable; external-player fallback verified")
                else:
                    dialog.volume.setValue(0)
                    dialog.play_button.click()
                    deadline = time.monotonic() + 8
                    while dialog.player.duration() == 0 and not dialog.player.error() and time.monotonic() < deadline:
                        QTest.qWait(25)
                    assert dialog.player.duration() > 0, (
                        f"{path.suffix}: size={path.stat().st_size}, status={dialog.player.mediaStatus()}, "
                        f"error={dialog.player.errorString()}, player-status={dialog.status.text()}"
                    )
                    QTest.qWait(120)
                    state = dialog.player.playbackState() if dialog._qt6 else dialog.player.state()
                    assert state == dialog._playing_state, dialog.player.errorString()
                    dialog.play_button.click()
                    state = dialog.player.playbackState() if dialog._qt6 else dialog.player.state()
                    assert state != dialog._playing_state
                    assert dialog.position.maximum() > 0
                    if kind == "video":
                        assert dialog.video is not None
                    print(f"{kind} {path.suffix}: actual local playback, pause, duration and controls PASS")
                dialog.reject()
                app.processEvents()
                del dialog
            if not ffmpeg:
                print("Video fixture not generated: FFmpeg unavailable; video dispatch tested separately")
        print("Local media player checks: PASS")
    finally:
        app.exitQgis()


if __name__ == "__main__":
    main()

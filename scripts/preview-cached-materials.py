"""Open the current materials UI using a locally downloaded Explorer backup."""

import json
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from qgis.core import QgsApplication
    from qgis.PyQt.QtCore import QLocale
    from lithica_drive_sync.i18n import Translator
    from lithica_drive_sync.materials_dialog import ProjectMaterialsDialog
    from lithica_drive_sync.models import ExtractedProject

    report = Path(os.environ["LITHICA_REVIEW_REPORT"])
    app = QgsApplication([], True)
    app.initQgis()
    try:
        cache = Path(os.environ["APPDATA"]) / "QGIS/QGIS3/profiles" / os.environ.get("LITHICA_REVIEW_PROFILE", "default") / "python/plugins/lithica_drive_sync/cache"
        candidates = sorted(cache.glob("*/current/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in candidates:
            manifest = json.loads(path.read_text(encoding="utf-8"))
            if manifest.get("product", "explorer") != "explorer":
                continue
            project = ExtractedProject(manifest["projectId"], manifest["projectName"], path.parent,
                                       path.parent / "observations.gpkg", "explorer")
            dialog = ProjectMaterialsDialog(project, Translator(QLocale.system().name()))
            records = dialog.tree.topLevelItem(1)
            # Select an available photo so the updated preview is immediately useful.
            for index in range(records.childCount()):
                station = records.child(index)
                for child_index in range(station.childCount()):
                    child = station.child(child_index)
                    data, attachment = child.data(0, 256)
                    if attachment and Path(attachment).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                        station.setExpanded(True)
                        dialog.tree.setCurrentItem(child)
                        break
                else:
                    continue
                break
            dialog.show()
            app.processEvents()
            screenshot = report.with_suffix(".png")
            dialog.grab().save(str(screenshot))
            report.write_text(json.dumps({"status": "opened", "project": project.project_name,
                                         "font_points": dialog.font().pointSizeF(), "screenshot": str(screenshot)},
                                        ensure_ascii=False, indent=2), encoding="utf-8")
            dialog.exec_()
            del dialog
            return
        raise RuntimeError("No hay un respaldo Explorer descargado para previsualizar.")
    except Exception:
        report.write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        app.exitQgis()


if __name__ == "__main__":
    main()

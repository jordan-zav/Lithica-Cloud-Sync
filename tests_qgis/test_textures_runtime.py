"""Render embedded SVG fills and optionally inspect existing downloaded GPKGs."""

import hashlib
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from qgis.PyQt.QtCore import QSize
    from qgis.core import (
        QgsApplication, QgsFillSymbol, QgsSVGFillSymbolLayer,
        QgsSingleSymbolRenderer, QgsSymbolLayerUtils, QgsVectorLayer, QgsRenderContext,
    )
    from lithica_drive_sync.layers import restore_embedded_svg_fills

    app = QgsApplication([], True)
    app.initQgis()
    try:
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><circle cx="10" cy="10" r="6" fill="#ee1100"/></svg>'
        fill = QgsSVGFillSymbolLayer.create({"data": svg.hex(), "width": "6", "pattern_width_unit": "MM"})
        symbol = QgsFillSymbol.createSimple({"color": "white", "outline_style": "no"})
        symbol.appendSymbolLayer(fill)
        layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "texture", "memory")
        layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        assert restore_embedded_svg_fills(layer) == 1
        assert fill.svgFilePath().startswith("base64:")
        image = QgsSymbolLayerUtils.symbolPreviewPixmap(symbol, QSize(200, 200)).toImage()
        red_pixels = sum(
            image.pixelColor(x, y).red() > 180 and image.pixelColor(x, y).green() < 80
            for x in range(image.width()) for y in range(image.height())
        )
        assert red_pixels > 100, red_pixels
        assert restore_embedded_svg_fills(layer) == 0  # repeated loading is safe
        del fill, symbol, layer
        print("Embedded SVG render: PASS (actual colored motif, no missing-SVG placeholder)")

        if os.environ.get("LITHICA_INSPECT_CACHED_TEXTURES") == "1":
            cache = Path(os.environ["APPDATA"]) / "QGIS/QGIS3/profiles/default/python/plugins/lithica_drive_sync/cache"
            inspected = 0
            for path in cache.glob("*/current/map.gpkg"):
                before = hashlib.sha256(path.read_bytes()).digest()
                layer = QgsVectorLayer(str(path) + "|layername=geological_units", "geology", "ogr")
                if not layer.isValid():
                    continue
                changed = restore_embedded_svg_fills(layer)
                for index, symbol in enumerate(layer.renderer().symbols(QgsRenderContext())):
                    image = QgsSymbolLayerUtils.symbolPreviewPixmap(symbol, QSize(300, 300))
                    target = Path(os.environ["DEVRESOURCES_SESSION"]) / f"cached-texture-{inspected}-{index}.png"
                    assert image.save(str(target))
                assert before == hashlib.sha256(path.read_bytes()).digest()
                inspected += 1
                print(f"Cached GeoPackage: valid; embedded fills restored={changed}; source unchanged")
                del layer
            print(f"Cached GeoPackages inspected: {inspected}")
    finally:
        app.exitQgis()


if __name__ == "__main__":
    main()

from __future__ import annotations

from pathlib import Path
import subprocess
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


root = Path(__file__).resolve().parents[2]
app = QGuiApplication([])
renderer = QSvgRenderer(str(root / "packaging/linux/authqr.svg"))
if not renderer.isValid():
    raise SystemExit("Could not load AuthQR SVG icon")

master = QImage(1024, 1024, QImage.Format.Format_ARGB32_Premultiplied)
master.fill(Qt.GlobalColor.transparent)
painter = QPainter(master)
renderer.render(painter)
painter.end()

iconset = root / "packaging/macos/AuthQR.iconset"
iconset.mkdir(parents=True, exist_ok=True)
for size in (16, 32, 128, 256, 512):
    variants = ((size, ""), (size * 2, "@2x"))
    for pixels, suffix in variants:
        image = master.scaled(
            pixels, pixels,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        image.save(str(iconset / f"icon_{size}x{size}{suffix}.png"), "PNG")

output = root / "packaging/macos/AuthQR.icns"
subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(output)], check=True)

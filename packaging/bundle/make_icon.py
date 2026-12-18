"""Render data/mp-chat.svg for a bundle's icon: make_icon.py OUT.ico (Windows .exe) or
make_icon.py OUT.png (macOS: PyInstaller turns it into the .app's .icns, with Pillow)."""

import sys
from pathlib import Path

from PyQt6.QtGui import QGuiApplication, QIcon

out = Path(sys.argv[1])
app = QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])
icon = QIcon(str(Path(__file__).resolve().parents[2] / "data" / "mp-chat.svg"))
size = 1024 if out.suffix.lower() == ".png" else 256
img = icon.pixmap(size, size).toImage()
if img.isNull() or not img.save(str(out), out.suffix.lstrip(".").upper()):
    sys.exit(f"could not write {out}")

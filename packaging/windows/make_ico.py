"""Render data/mp-chat.svg to a Windows .ico (the .exe's icon): make_ico.py OUT.ico"""

import sys
from pathlib import Path

from PyQt6.QtGui import QGuiApplication, QIcon

app = QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])
icon = QIcon(str(Path(__file__).resolve().parents[2] / "data" / "mp-chat.svg"))
img = icon.pixmap(256, 256).toImage()
if img.isNull() or not img.save(sys.argv[1], "ICO"):
    sys.exit(f"could not write {sys.argv[1]}")

"""One QApplication for every test module (window tests need a full one)."""

import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# keep tests away from the real ~/.config/mp-chat (and the real log folder)
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="mp-chat-test-")
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="mp-chat-test-data-")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from chat import credentials  # noqa: E402

# never read or write the user's real keyring: passwords live in memory only
credentials.keyring = None

APP = QApplication.instance() or QApplication([])

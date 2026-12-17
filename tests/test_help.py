"""Help menu: the user guide is there, opens on F1, and covers what the menus offer."""

import unittest

from tests import APP  # noqa: F401

from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QTextBrowser

from chat.app import ROOT, MainWindow
from chat.settings import Settings

GUIDE = ROOT / "docs" / "USER_GUIDE.md"


class HelpTests(unittest.TestCase):
    longMessage = False

    def setUp(self):
        self.w = MainWindow(Settings())

    def tearDown(self):
        self.w.close()

    def test_f1_opens_the_guide(self):
        guide = self.w.menuBar().actions()[-1].menu().actions()[0]
        self.assertEqual(guide.shortcut(), QKeySequence(QKeySequence.StandardKey.HelpContents))
        guide.trigger()
        text = self.w._mp_user_guide.findChild(QTextBrowser).toPlainText()
        self.assertIn("MP Chat: User Guide", text)

    def test_guide_mentions_every_menu_item(self):
        text = GUIDE.read_text(encoding="utf-8").replace("&", "").lower()
        for menu in self.w.menuBar().actions()[:-1]:
            for a in menu.menu().actions():
                name = a.text().replace("&", "").rstrip("…")
                if name:
                    with self.subTest(item=name):
                        self.assertIn(name.lower(), text, f"the user guide doesn't mention {name!r}")


if __name__ == "__main__":
    unittest.main()

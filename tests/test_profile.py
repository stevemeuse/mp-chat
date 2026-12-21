"""--profile: a second copy with its own settings, history, log folder and window title."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import APP
from chat import chatlog, history, settings_base
from chat.app import MainWindow
from chat.settings import Settings

ROOT = Path(__file__).resolve().parent.parent


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(settings_base.set_profile, "")

    def test_profile_settings_folders_and_title(self):
        Settings(callsign="N1JFU").save()
        logs, hist = chatlog.default_dir(), history.default_dir()
        settings_base.set_profile("club")
        # a .conf file, a registry key or a .plist, by platform
        self.assertIn("mp-chat-club", Settings.qsettings().fileName())
        self.assertEqual(chatlog.default_dir(), logs.with_name("logs-club"))
        self.assertEqual(history.default_dir(), hist.with_name("history-club"))
        s = Settings.load()
        self.assertEqual(s.callsign, "")                       # its own, from the defaults
        w = MainWindow(Settings(callsign="W1AW", rooms="2", replay_history=False))
        self.addCleanup(w.close)
        w.show()
        APP.processEvents()
        self.assertTrue(w.windowTitle().endswith("[club]"), w.windowTitle())
        settings_base.set_profile("")
        self.assertEqual(Settings.load().callsign, "N1JFU")

    def test_bad_name_is_refused(self):
        r = subprocess.run([sys.executable, "-m", "chat", "--profile", "../x"], cwd=ROOT,
                           capture_output=True, text=True, timeout=30,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        self.assertEqual(r.returncode, 2)
        self.assertIn("--profile", r.stderr)


if __name__ == "__main__":
    unittest.main()

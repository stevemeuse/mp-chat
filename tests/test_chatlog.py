"""The daily chat log."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tests import APP  # noqa: F401

from chat.chatlog import ChatLog, room_slug
from chat.kst import ChatMessage


class ChatLogTests(unittest.TestCase):
    def test_writes_one_file_a_day_per_room(self):
        d = Path(tempfile.mkdtemp())
        log = ChatLog(d / "logs")
        log.room = "144/432 MHz"
        day = datetime(2026, 12, 17, 23, 59, tzinfo=timezone.utc)
        self.assertTrue(log.write_message(ChatMessage("2359", "DL1ABC", "Peter", "hi"), day))
        self.assertTrue(log.write_message(ChatMessage("2359", "N1JFU", "Steve", "sked?", "DL1ABC"), day))
        f = d / "logs" / "2026-12-17 144-432 MHz.log"
        self.assertEqual(f.read_text().splitlines(), ["2359Z <DL1ABC> hi", "2359Z <N1JFU> (DL1ABC) sked?"])

    def test_unwritable_folder_reports(self):
        blocker = Path(tempfile.mkdtemp()) / "a-file"
        blocker.write_text("")
        log = ChatLog(blocker / "logs")       # a folder inside a file: fails on every system
        self.assertFalse(log.write_line("x"))
        self.assertIn("Can't write", log.error)

    def test_slug(self):
        self.assertEqual(room_slug("Warc (30,17,12m)"), "Warc (30,17,12m)")
        self.assertEqual(room_slug("50/70 MHz"), "50-70 MHz")


if __name__ == "__main__":
    unittest.main()

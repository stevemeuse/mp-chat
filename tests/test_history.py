"""The private room history and its replay into a new tab."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests import APP  # noqa: F401
from tests.test_window import window

from PyQt6.QtGui import QColor

from chat import colors
from chat.history import KEEP_LINES, History
from chat.kst import ChatMessage
from chat.widgets import ChatView, Notice, Replayed

NOW = datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)


def msg(n: int, text: str = "", to: str = "") -> ChatMessage:
    return ChatMessage(f"{n:04d}", "DL1ABC", "Peter", text or f"line {n}", to)


class HistoryFileTests(unittest.TestCase):
    def setUp(self):
        self.h = History(2, tempfile.mkdtemp())

    def test_round_trip_keeps_name_and_address(self):
        self.h.append(msg(1700, "sked?", "N1JFU"), NOW - timedelta(hours=1))
        [(t, m)] = self.h.recent(NOW)
        self.assertEqual(t, NOW - timedelta(hours=1))
        self.assertEqual(m, msg(1700, "sked?", "N1JFU"))

    def test_only_the_last_12_hours_and_200_lines(self):
        self.h.append(msg(1, "too old"), NOW - timedelta(hours=13))
        for i in range(250):
            self.h.append(msg(i, f"m{i}"), NOW - timedelta(minutes=250 - i))
        got = [m.text for _t, m in self.h.recent(NOW)]
        self.assertEqual(len(got), 200)
        self.assertEqual((got[0], got[-1]), ("m50", "m249"))

    def test_trim_keeps_a_day(self):
        self.h.append(msg(1, "two days ago"), NOW - timedelta(hours=48))
        for i in range(KEEP_LINES + 10):
            self.h.append(msg(i), NOW - timedelta(seconds=KEEP_LINES + 10 - i))
        self.h.trim(NOW)
        lines = self.h.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), KEEP_LINES)
        self.assertNotIn("two days ago", self.h.path.read_text(encoding="utf-8"))

    def test_damaged_lines_are_skipped(self):
        self.h.append(msg(1, "good"), NOW)
        with self.h.path.open("a", encoding="utf-8") as f:
            f.write('{"t": "2026-12-17T17:59:00+00:00", "call": "X"\n')      # cut off mid-write
            f.write("not json\n")
        self.h.append(msg(2, "also good"), NOW)
        self.assertEqual([m.text for _t, m in self.h.recent(NOW)], ["good", "also good"])

    def test_one_json_object_a_line(self):
        self.h.append(msg(1, "Jürgen ☕"), NOW)
        rec = json.loads(self.h.path.read_text(encoding="utf-8"))
        self.assertEqual((rec["call"], rec["text"]), ("DL1ABC", "Jürgen ☕"))

    def test_missing_file_is_empty(self):
        self.assertEqual(History(9, Path(tempfile.mkdtemp()) / "nope").recent(NOW), [])


class ReplayViewTests(unittest.TestCase):
    def test_replayed_lines_are_faded(self):
        v = ChatView()
        v.set_highlights("N1JFU", [])
        v.add(Replayed(msg(1200, "old")))
        v.add(Notice("divider", "", "earlier messages, up to 1200Z"))
        v.add(msg(1201, "new"))
        lines = v.toPlainText().splitlines()
        self.assertEqual(lines, ["12:00 <DL1ABC> old", "──── earlier messages, up to 1200Z ────",
                                 "12:01 <DL1ABC> new"])
        doc = v.document()

        def ink_of(block_no: int, text: str) -> QColor:
            block = doc.findBlockByNumber(block_no)
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.text() == text:
                    return frag.charFormat().foreground().color()
                it += 1
            raise AssertionError(text)

        old, new = ink_of(0, "old"), ink_of(2, "new")
        self.assertLess(colors.contrast(old, v.bg), colors.contrast(new, v.bg))
        self.assertGreaterEqual(colors.contrast(old, v.bg), 3.0)        # faded, still legible


class ReplayWindowTests(unittest.TestCase):
    def test_tab_opens_with_history_then_divider(self):
        w = window(rooms="", replay_history=True, callsign="N1JFU")
        self.addCleanup(w.close)
        h = History(11)                                   # the shared test history folder
        h.path.unlink(missing_ok=True)
        h.append(msg(1700, "QRV 10.368"), datetime.now(timezone.utc) - timedelta(minutes=5))
        h.append(msg(1701, "n1jfu?"), datetime.now(timezone.utc) - timedelta(minutes=4))
        tab = w.join_room(11, connect=False)
        text = tab.view.toPlainText().splitlines()
        self.assertEqual(text[0], "17:00 <DL1ABC> QRV 10.368")
        self.assertTrue(text[2].startswith("──── earlier messages, up to "))
        self.assertEqual(tab.unread, 0)                    # history isn't news

    def test_live_messages_are_recorded_and_replay_can_be_off(self):
        w = window(rooms="", callsign="N1JFU")             # replay off
        self.addCleanup(w.close)
        History(12).path.unlink(missing_ok=True)
        tab = w.join_room(12, connect=False)
        tab.client.message.emit(msg(1800, "live one"))
        self.assertEqual([m.text for _t, m in History(12).recent()], ["live one"])
        w.leave_room(12)
        tab = w.join_room(12, connect=False)
        self.assertEqual(tab.view.toPlainText(), "")       # the setting is off


if __name__ == "__main__":
    unittest.main()

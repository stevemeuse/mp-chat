"""The ON4KST protocol: pure parsing, then the client against a fake server."""

import unittest
from pathlib import Path

from tests import APP  # noqa: F401  (QApplication before any Qt objects)
from tests.fake_kst import FakeKst, wait_for

from chat.kst import (KstClient, decode, encode, parse_chat_line, parse_prompt, parse_user_line,
                      parse_user_list)

DATA = Path(__file__).resolve().parent / "data"


class ParseTests(unittest.TestCase):
    def test_room_message(self):
        m = parse_chat_line("1408Z PA3FYM Rob> QRV 144.300 for MS")
        self.assertEqual((m.time, m.call, m.name, m.text, m.to),
                         ("1408", "PA3FYM", "Rob", "QRV 144.300 for MS", ""))

    def test_name_with_spaces_and_no_name(self):
        m = parse_chat_line("0001Z dl1abc Hans Peter> hi")
        self.assertEqual((m.call, m.name, m.text), ("DL1ABC", "Hans Peter", "hi"))
        m = parse_chat_line("0001Z OK1XYZ> hi")
        self.assertEqual((m.call, m.name, m.text), ("OK1XYZ", "", "hi"))

    def test_gt_in_text_stays_in_text(self):
        m = parse_chat_line("1200Z G4ABC Bob> 5W > 50W now")
        self.assertEqual((m.name, m.text), ("Bob", "5W > 50W now"))

    def test_addressed_message(self):
        m = parse_chat_line("1409Z DL1ABC Peter> (N1JFU) pse sked 144.360")
        self.assertEqual((m.to, m.text), ("N1JFU", "pse sked 144.360"))

    def test_bracketed_text_that_is_not_a_call(self):
        m = parse_chat_line("1409Z DL1ABC Peter> (tnx) 73")
        self.assertEqual((m.to, m.text), ("", "(tnx) 73"))

    def test_not_chat_lines(self):
        for line in ("Login:", "Your choice           :", "DL1ABC JO31AB Peter", ""):
            self.assertIsNone(parse_chat_line(line), line)

    def test_mentions(self):
        m = parse_chat_line("1409Z DL1ABC Peter> cq n1jfu, also N1JFUX and /N1JFU")
        self.assertTrue(m.mentions("N1JFU"))
        self.assertFalse(parse_chat_line("1409Z DL1ABC Peter> N1JFUX").mentions("N1JFU"))

    def test_prompt(self):
        self.assertEqual(parse_prompt("1234Z N1JFU 144/432 MHz chat>", "n1jfu"), "")
        self.assertEqual(parse_prompt("1234Z N1JFU 50/70 MHz chat> leftover", "N1JFU"), "leftover")
        self.assertIsNone(parse_prompt("1234Z DL1ABC 144/432 MHz chat>", "N1JFU"))
        # our own message that happens to end in "chat>" is a message, not a prompt
        self.assertIsNone(parse_prompt("1234Z N1JFU Steve> join the chat>", "N1JFU"))

    def test_user_lines(self):
        u = parse_user_line("DL1ABC     JO31AB Peter 2m 500W")
        self.assertEqual((u.call, u.locator, u.name, u.away), ("DL1ABC", "JO31ab", "Peter 2m 500W", False))
        u = parse_user_line("(G4XYZ) IO91 John")
        self.assertEqual((u.call, u.locator, u.name, u.away), ("G4XYZ", "IO91", "John", True))
        u = parse_user_line("OK1XYZ Pavel no locator")
        self.assertEqual((u.locator, u.name), ("", "Pavel no locator"))
        for header in ("Users connected:", "----", "Total 3 users", ""):
            self.assertIsNone(parse_user_line(header), header)

    def test_user_list_sample(self):
        users = parse_user_list((DATA / "sh_us.txt").read_text(encoding="utf-8").splitlines())
        calls = [u.call for u in users]
        self.assertEqual(calls, ["DL1ABC", "G4XYZ", "OK1XYZ", "N1JFU", "VK3ABC/P"])

    def test_real_user_list_capture(self):
        """/sh us from the live server (50 MHz IARU Region 2, 2026-12-17), trimmed."""
        lines = (DATA / "sh_us_real.txt").read_text(encoding="utf-8").splitlines()
        users = {u.call: u for u in parse_user_list(lines)}
        self.assertEqual(len(users), 15)                  # the two prompt lines are not users
        self.assertEqual((users["EI3KD"].locator, users["EI3KD"].name), ("IO51vw", "Mark 6/2-23/3"))
        self.assertEqual(users["K0GU"].name, "JayK\u2720 IMO")       # &#10016; decoded
        self.assertEqual((users["SWL3860"].locator, users["SWL3860"].name), ("", "Mike"))
        self.assertEqual(users["VK2AZ-2"].name, "VKSpotter Bot")
        self.assertTrue(users["DF7KF"].away)
        self.assertFalse(users["K1CA"].away)

    def test_real_echo_of_own_message(self):
        """Captured live: the server echoes what you send as an ordinary room line."""
        m = parse_chat_line("1636Z N1JFU Steve> test")
        self.assertEqual((m.time, m.call, m.name, m.text, m.to), ("1636", "N1JFU", "Steve", "test", ""))

    def test_real_chat_capture(self):
        """Room messages from the live server (144/432 MHz and others, 2026-12-17)."""
        lines = (DATA / "chat_real.txt").read_text(encoding="utf-8").splitlines()
        msgs = [parse_chat_line(line) for line in lines]
        self.assertTrue(all(msgs), [line for line, m in zip(lines, msgs) if not m])
        by_text = {m.text: m for m in msgs}
        m = by_text["je t'ai perdu en fin de message QSB, amitiés"]
        self.assertEqual((m.call, m.name, m.to), ("F5JMI", "Pat 144/432/1296", "F8DLS"))
        m = by_text["salut patrick qrg ?"]                 # two spaces after "(F5JMI)"
        self.assertEqual((m.call, m.name, m.to), ("F1MCF", "THIERRY", "F5JMI"))
        m = by_text["Weird conditions All strong Es signals are multi trace."]
        self.assertEqual((m.call, m.name, m.to), ("VE1PZ", "Doug", ""))
        self.assertEqual(by_text["Ahoj Vlado! I sent mail... 73&CUL"].to, "OM4CW")
        m = by_text["You can send yourself a /cq message"]    # a reply addressed to us
        self.assertEqual((m.call, m.name, m.to), ("K0GU", "JayK\u2720 IMO", "N1JFU"))
        self.assertEqual(by_text["color Steve?"].to, "N1JFU")
        # the server turns our apostrophes into backticks, and we show what it sent
        self.assertIn("It`s just Python/QT6", by_text)

    def test_html_codes_in_messages(self):
        m = parse_chat_line("1636Z K9MU Justin &#9749;> 6m open K &amp; W9 &#9889;")
        self.assertEqual((m.name, m.text), ("Justin \u2615", "6m open K & W9 \u26a1"))

    def test_decode_encode(self):
        self.assertEqual(decode("Jürgen".encode("latin-1")), "Jürgen")
        self.assertEqual(decode("Jürgen".encode("utf-8")), "Jürgen")
        self.assertEqual(decode(b"a\0b"), "ab")
        self.assertEqual(encode("Jürgen 73"), "Jürgen 73".encode("latin-1") + b"\r\n")
        self.assertEqual(encode("☺"), b"?\r\n")


class FeedTests(unittest.TestCase):
    """The client's line handling, driven without a socket."""

    def setUp(self):
        self.c = KstClient()
        self.c.configure("x", 1, "n1jfu", "pw", 2)
        self.sent = []
        self.c._write = lambda text, mask=False: self.sent.append(text)
        self.msgs, self.infos = [], []
        self.c.message.connect(self.msgs.append)
        self.c.info.connect(self.infos.append)
        self.c.state = KstClient.LOGIN

    def test_login_dialogue(self):
        self.c.feed("This telnet access is reserved to HAM only\r\nLogin:\r\n")
        self.c.feed("Password:\r\n")
        self.c.feed("1 : 50/70 MHz\r\nYour choice           :")      # no line end
        self.assertEqual(self.sent, ["N1JFU", "pw", "2"])
        self.c.feed("\r\n1234Z N1JFU 144/432 MHz chat>\r\n")
        self.assertTrue(self.c.ready)
        self.assertEqual(self.sent[-1], "/sh us")
        self.assertEqual(self.infos, [])          # banner and room menu aren't chat

    def test_split_chat_line(self):
        self.c.state = KstClient.READY
        self.c.feed("1408Z PA3FYM Rob> QRV at:")
        self.assertEqual(self.msgs, [])
        self.c.feed(" 1410\r\n")
        self.assertEqual(self.msgs[0].text, "QRV at: 1410")

    def test_chat_during_user_list(self):
        self.c.state = KstClient.READY
        self.c.request_users()
        self.c.feed("DL1ABC JO31AB Peter\r\n1408Z PA3FYM Rob> hi\r\nG4XYZ IO91 John\r\n")
        self.c.feed("1234Z N1JFU 144/432 MHz chat>\r\n")
        self.assertEqual([m.call for m in self.msgs], ["PA3FYM"])
        self.assertEqual(sorted(self.c.users), ["DL1ABC", "G4XYZ"])

    def test_joins_and_parts_from_list_changes(self):
        self.c.state = KstClient.READY
        joined, left = [], []
        self.c.joined.connect(joined.append)
        self.c.left.connect(left.append)
        self.c._set_users(parse_user_list(["DL1ABC JO31 A", "G4XYZ IO91 B"]))
        self.assertEqual((joined, left), ([], []))        # the first list is not news
        self.c._set_users(parse_user_list(["G4XYZ IO91 B", "OK1XYZ JN79 C"]))
        self.assertEqual([u.call for u in joined], ["OK1XYZ"])
        self.assertEqual([u.call for u in left], ["DL1ABC"])

    def test_stalled_login_retries(self):
        statuses = []
        self.c.status.connect(statuses.append)
        self.c._wanted = True
        self.c.feed("Your account is suspended\r\n")
        self.c._on_command_timeout()
        self.assertEqual(self.c.state, KstClient.OFFLINE)
        self.assertIn("The login didn't finish: Your account is suspended", statuses)
        self.assertTrue(self.c._retry.isActive())
        self.c.stop()

    def test_wrong_password(self):
        failed = []
        self.c.login_failed.connect(failed.append)
        self.c.feed("Wrong password!\r\n")
        self.assertEqual(failed, ["Wrong password!"])
        self.assertFalse(self.c._wanted)


class ServerTests(unittest.TestCase):
    """The whole client against FakeKst over a real local socket."""

    def make(self, password="secret"):
        self.server = FakeKst()
        c = KstClient()
        c.configure("127.0.0.1", self.server.port, "N1JFU", password, 2)
        self.addCleanup(c.stop)
        self.addCleanup(self.server.close)
        return c

    def test_login_chat_and_users(self):
        c = self.make()
        msgs, users = [], []
        c.message.connect(msgs.append)
        c.users_changed.connect(users.append)
        c.start()
        self.assertTrue(wait_for(lambda: c.ready and users))
        self.assertEqual(self.server.room, "2")
        self.assertEqual([u.call for u in users[0]], ["DL1ABC", "G4XYZ"])
        self.assertTrue(c.send("hello all"))
        self.assertTrue(c.send("/cq dl1abc sked?"))
        self.assertTrue(wait_for(lambda: len(msgs) >= 2))
        self.assertEqual((msgs[0].call, msgs[0].text), ("N1JFU", "hello all"))
        self.assertEqual((msgs[1].to, msgs[1].text), ("DL1ABC", "sked?"))

    def test_wrong_password_stops(self):
        c = self.make(password="nope")
        failed = []
        c.login_failed.connect(failed.append)
        c.start()
        self.assertTrue(wait_for(lambda: failed))
        self.assertFalse(c.ready)
        self.assertFalse(c._retry.isActive())

    def test_reconnects_after_drop(self):
        c = self.make()
        c.start()
        self.assertTrue(wait_for(lambda: c.ready))
        self.server.conn.disconnectFromHost()
        self.assertTrue(wait_for(lambda: not c.ready))
        self.assertTrue(c._retry.isActive())

    def test_send_when_offline(self):
        c = self.make()
        self.assertFalse(c.send("hello"))


if __name__ == "__main__":
    unittest.main()

"""The main window: layouts, what the chat shows, and the whole thing against FakeKst."""

import unittest
from pathlib import Path

from tests import APP
from tests.fake_kst import FakeKst, wait_for

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QTabBar

from chat import app as app_mod
from chat import colors, credentials
from chat.app import MainWindow
from chat.kst import ChatMessage, User, parse_chat_line
from chat.settings import Settings
from chat.widgets import (ChatView, EmojiDelegate, Notice, TabCloseButton, emoji_family,
                          emoji_runs)


def window(**kw) -> MainWindow:
    # Replay is off unless a test asks: every window test writes to the shared test
    # history, and replayed lines would otherwise leak from one test into the next.
    kw.setdefault("replay_history", False)
    s = Settings(**kw)
    w = MainWindow(s)
    w.show()
    APP.processEvents()
    return w


class LayoutTests(unittest.TestCase):
    def tearDown(self):
        self.w.close()

    def test_full_shows_user_list(self):
        self.w = window(layout="full")
        tab = self.w.current_tab()
        self.assertTrue(tab.users.isVisible())
        self.assertTrue(tab.input.isVisible())
        self.assertTrue(self.w.statusBar().isVisible())

    def test_compact_hides_user_list(self):
        self.w = window(layout="compact", rooms="1,2")
        for tab in self.w.room_tabs():
            self.assertTrue(tab.users.isHidden())
        tab = self.w.current_tab()
        self.assertTrue(tab.view.isVisible())
        self.assertTrue(tab.input.isVisible())
        self.w.set_layout("full")
        self.assertFalse(any(t.users.isHidden() for t in self.w.room_tabs()))

    def test_title_names_room(self):
        self.w = window(rooms="1")
        self.assertEqual(self.w.windowTitle(), "MP Chat — 50/70 MHz")

    def test_backgrounds_apply_to_every_tab(self):
        self.w = window(rooms="1,2,3")
        for key, _label, value in colors.BACKGROUNDS:
            self.w.set_background(key)
            if value:
                for tab in self.w.room_tabs():
                    self.assertEqual(tab.view.bg, QColor(value))
                    self.assertEqual(tab.users.tree.palette().color(
                        tab.users.tree.backgroundRole()), QColor(value))


    def test_follow_theme_switches_with_the_theme(self):
        """The default background is MP dark in the Dark theme and MP light in the Light one,
        and a theme change redraws every tab."""
        from chat.theme import ThemeManager
        theme = ThemeManager(APP)
        self.addCleanup(theme.set_mode, "system")
        self.w = MainWindow(Settings(rooms="1,2", replay_history=False), theme)
        self.w.show()
        for mode, want in (("dark", colors.BG_COLOR), ("light", colors.MP_LIGHT), ("dark", colors.BG_COLOR)):
            theme.set_mode(mode)
            APP.processEvents()
            for tab in self.w.room_tabs():
                self.assertEqual(tab.view.bg, QColor(want), mode)


    def test_zoom_scales_the_input_and_station_list(self):
        """Bigger / Smaller text changes the chat, the line you type in and the station
        list together, so the input never looks small next to a zoomed chat."""
        self.w = window(rooms="1,2", zoom=0)
        tab = self.w.room_tabs()[0]
        tab.users.set_users([User("N1JFU", "FN42"), User("G4ABC", away=True)])

        def sizes():
            item = tab.users.tree.topLevelItem(0)
            return (tab.view.font().pointSizeF(), tab.input.font().pointSizeF(),
                    tab.users.tree.font().pointSizeF(), item.font(0).pointSizeF())

        normal = sizes()
        self.assertEqual(len(set(normal)), 1, normal)          # all the same to start with
        h = tab.input.sizeHint().height()
        for _ in range(3):
            self.w.zoom(1)
        big = sizes()
        self.assertEqual(len(set(big)), 1, big)
        self.assertGreater(big[0], normal[0])
        self.assertGreater(tab.input.sizeHint().height(), h)    # the box grows with its text
        self.assertTrue(tab.users.tree.topLevelItem(0).font(0).bold()
                        != tab.users.tree.topLevelItem(1).font(0).bold())  # away still shows
        for other in self.w.room_tabs()[1:]:
            self.assertEqual(other.input.font().pointSizeF(), big[1])
        self.w.zoom(0, reset=True)
        self.assertEqual(sizes(), normal)

    def test_zoom_is_applied_at_start_up(self):
        self.w = window(rooms="1", zoom=4)
        tab = self.w.room_tabs()[0]
        self.assertEqual(tab.input.font().pointSizeF(), tab.view.font().pointSizeF())
        self.assertEqual(tab.users.tree.font().pointSizeF(), tab.view.font().pointSizeF())


class RoomTabTests(unittest.TestCase):
    def tearDown(self):
        self.w.close()

    def tab_names(self):
        return [self.w.tabs.tabText(i) for i in range(self.w.tabs.count())]

    def test_tabs_from_settings_in_order(self):
        self.w = window(rooms="4,1,2", current_room=1)
        self.assertEqual(self.tab_names(), ["EME/JT65", "50/70 MHz", "144/432 MHz"])
        self.assertEqual(self.w.current_tab().room, 1)
        self.assertTrue(self.w.room_actions[4].isChecked())
        self.assertFalse(self.w.room_actions[3].isChecked())

    def test_join_and_leave_from_the_room_menu(self):
        self.w = window(rooms="2")
        self.w.room_actions[3].setChecked(True)          # Room > Microwave
        self.assertEqual(self.tab_names(), ["144/432 MHz", "Microwave"])
        self.assertEqual(self.w.current_tab().room, 3)
        self.assertEqual(self.w.settings.rooms, "2,3")
        self.w.room_actions[2].setChecked(False)
        self.assertEqual(self.tab_names(), ["Microwave"])
        self.assertEqual(self.w.settings.rooms, "3")

    def test_join_menu_lists_rooms_and_joins(self):
        self.w = window(rooms="2")
        m = self.w.join_menu()
        names = [a.text() for a in m.actions()]
        self.assertEqual(len(names), 13)
        open_one = m.actions()[1]                         # 144/432 MHz
        self.assertTrue(open_one.isChecked() and not open_one.isEnabled())
        m.actions()[3].trigger()                          # EME/JT65
        self.assertEqual(self.w.current_tab().room, 4)
        self.assertEqual(self.w.settings.rooms, "2,4")

    def test_plus_button_and_ctrl_t(self):
        self.w = window(rooms="2")
        self.assertIs(self.w.tabs.cornerWidget(Qt.Corner.TopRightCorner), self.w.join_button)
        self.assertTrue(self.w.join_button.isVisible())
        keys = {a.shortcut().toString(): a.text() for m in self.w.menuBar().actions()
                for a in m.menu().actions()}
        self.assertEqual(keys["Ctrl+T"].replace("&", ""), "Join a room…")

    def test_empty_window_offers_a_join_button(self):
        self.w = window(rooms="")
        self.assertIs(self.w.stack.currentWidget(), self.w.empty)
        self.assertTrue(self.w.empty_button.isVisible())

    def test_joining_an_open_room_brings_it_forward(self):
        self.w = window(rooms="1,2")
        self.w.join_room(1)
        self.assertEqual(self.w.tabs.count(), 2)
        self.assertEqual(self.w.current_tab().room, 1)

    def test_leaving_the_last_room_shows_the_hint(self):
        self.w = window(rooms="2")
        self.w.leave_current()
        self.assertEqual(self.w.tabs.count(), 0)
        self.assertIs(self.w.stack.currentWidget(), self.w.empty)
        self.assertEqual(self.w.windowTitle(), "MP Chat")
        self.w.join_room(5, connect=False)
        self.assertIs(self.w.stack.currentWidget(), self.w.tabs)

    def test_activity_brightens_the_tab_and_a_message_for_me_adds_a_dot(self):
        self.w = window(rooms="1,2", current_room=1, callsign="N1JFU")
        bar = self.w.tabs.tabBar()
        quiet, normal, activity = self.w._tab_colors()
        other = self.w.tab_for(2)
        i = self.w.tabs.indexOf(other)
        self.assertEqual(bar.tabTextColor(i), quiet)
        self.assertEqual(bar.tabTextColor(0), normal)              # the tab in front
        other.client.message.emit(ChatMessage("1200", "DL1ABC", "", "hi"))
        self.assertEqual(bar.tabTextColor(i), activity)
        self.assertTrue(self.w.tabs.tabIcon(i).isNull())           # no dot for ordinary news
        self.assertEqual(self.w.tabs.tabText(i), "144/432 MHz")    # no count in the name
        other.client.message.emit(ChatMessage("1201", "DL1ABC", "", "n1jfu qrv?"))
        self.assertFalse(self.w.tabs.tabIcon(i).isNull())
        self.assertEqual(self.w.tabs.tabToolTip(i), "2 new messages, one for you")
        self.w.tabs.setCurrentWidget(other)
        self.assertTrue(self.w.tabs.tabIcon(i).isNull())
        self.assertEqual(bar.tabTextColor(0), quiet)               # the one left behind is quiet

    def test_tab_colours_readable_and_distinct_in_both_themes(self):
        from chat.theme import ThemeManager
        self.w = window(rooms="1,2")
        theme = ThemeManager(APP)
        self.addCleanup(theme.set_mode, "system")
        for mode in ("light", "dark"):
            theme.set_mode(mode)
            quiet, normal, activity = self.w._tab_colors()
            bg = self.w.tab_bar.palette().color(self.w.tab_bar.backgroundRole())
            self.assertGreaterEqual(colors.contrast(quiet, bg), 3.0, mode)
            self.assertGreaterEqual(colors.contrast(activity, bg), app_mod.ACTIVITY_CONTRAST, mode)
            self.assertGreater(colors.contrast(activity, bg), colors.contrast(quiet, bg), mode)  # stands out
            self.assertNotEqual(activity.name(), normal.name(), mode)
            self.assertGreater(activity.hsvSaturationF(), 0.3, mode)      # visibly a colour, not grey

    def test_close_button_and_middle_click_leave(self):
        self.w = window(rooms="1,2,3")
        bar = self.w.tabs.tabBar()
        # tabs made while the window is built keep the real button (a lost Python half
        # leaves a plain QAbstractButton that draws nothing)
        import gc
        gc.collect()
        for i in range(bar.count()):
            self.assertIsInstance(bar.tabButton(i, QTabBar.ButtonPosition.RightSide), TabCloseButton)
        btn = bar.tabButton(1, QTabBar.ButtonPosition.RightSide)
        btn.click()
        self.assertEqual(self.tab_names(), ["50/70 MHz", "Microwave"])
        pos = bar.tabRect(0).center()
        QTest.mouseClick(bar, Qt.MouseButton.MiddleButton, pos=pos)
        self.assertEqual(self.tab_names(), ["Microwave"])

    def test_tab_order_is_saved(self):
        self.w = window(rooms="1,2,3")
        self.w.tabs.tabBar().moveTab(0, 2)
        self.assertEqual(self.w.settings.rooms, "2,3,1")

    def test_old_single_room_setting_carries_over(self):
        self.w = window()
        q = Settings.qsettings()
        q.clear()
        q.setValue("room", 4)
        q.sync()
        s = Settings.load()
        self.assertEqual(s.room_list(), [4])
        self.assertFalse(Settings.qsettings().contains("room"))
        q.clear()

    def test_no_callsign_opens_setup(self):
        self.w = window(callsign="")
        opened = []
        self.w.open_setup = lambda: opened.append(True)
        self.w.start()
        APP.processEvents()
        self.assertEqual(opened, [True])


class IdentityTests(unittest.TestCase):
    def test_no_display_name_to_double_the_title(self):
        """Qt appends the display name to window titles: "MP Chat — room" would end up
        "MP Chat — room — MP Chat" (seen on X11 and Windows)."""
        saved = (APP.organizationName(), APP.applicationName(), APP.desktopFileName())
        self.addCleanup(lambda: (APP.setOrganizationName(saved[0]), APP.setApplicationName(saved[1]),
                                 APP.setDesktopFileName(saved[2])))
        app_mod.set_identity(APP)
        self.assertEqual((APP.applicationName(), APP.desktopFileName()), ("mp-chat", "mp-chat"))
        self.assertEqual(APP.applicationDisplayName(), "mp-chat")      # Qt's default: not set


class ChatViewTests(unittest.TestCase):
    def setUp(self):
        self.v = ChatView()
        self.v.set_highlights("N1JFU", ["FN42"])

    def text(self):
        return self.v.toPlainText().splitlines()

    def test_irc_style_line(self):
        self.v.add(ChatMessage("1408", "PA3FYM", "Rob", "QRV 144.300"))
        self.assertEqual(self.text(), ["14:08 <PA3FYM> QRV 144.300"])

    def test_addressed_line(self):
        self.v.add(ChatMessage("1409", "DL1ABC", "Peter", "sked?", "N1JFU"))
        self.assertEqual(self.text(), ["14:09 <DL1ABC> →N1JFU sked?"])

    def test_private_and_mention_detection(self):
        to_me = ChatMessage("1", "DL1ABC", "", "x", "N1JFU")
        from_me = ChatMessage("1", "N1JFU", "", "x", "DL1ABC")
        other = ChatMessage("1", "DL1ABC", "", "x", "G4XYZ")
        mention = ChatMessage("1", "DL1ABC", "", "n1jfu are you qrv")
        word = ChatMessage("1", "DL1ABC", "", "anyone in fn42?")
        self.assertTrue(self.v.is_private(to_me) and self.v.is_private(from_me))
        self.assertFalse(self.v.is_private(other))
        self.assertTrue(self.v.is_for_me(to_me) and self.v.is_for_me(mention) and self.v.is_for_me(word))
        self.assertFalse(self.v.is_for_me(from_me) or self.v.is_for_me(other))

    def test_real_replies_are_for_me(self):
        """Live lines (tests/data/chat_real.txt): replies to N1JFU are for us; our own
        echo and other stations' addressed messages are not."""
        lines = (Path(__file__).parent / "data" / "chat_real.txt").read_text(encoding="utf-8")
        for_me = [m.call for m in map(parse_chat_line, lines.splitlines()) if self.v.is_for_me(m)]
        self.assertEqual(for_me, ["K0GU", "VE7DAY"])

    def test_highlighted_lines_get_a_background(self):
        self.v.add(ChatMessage("1409", "DL1ABC", "", "hi", "N1JFU"))
        self.v.add(ChatMessage("1410", "G4XYZ", "", "plain"))
        doc = self.v.document()
        self.assertEqual(doc.findBlockByNumber(0).blockFormat().background().color(), self.v.private_bg)
        self.assertEqual(doc.findBlockByNumber(1).blockFormat().background().style().name, "NoBrush")

    def test_joins_hidden_until_toggled(self):
        self.v.add(Notice("join", "1200", "", "DL1ABC", "Peter, JO31"))
        self.v.add(ChatMessage("1201", "DL1ABC", "", "hi"))
        self.assertEqual(len(self.text()), 1)
        self.v.set_show_joins(True)
        self.assertEqual(self.text()[0], "12:00 → DL1ABC logged in (Peter, JO31)")

    def test_background_change_keeps_lines(self):
        self.v.add(ChatMessage("1408", "PA3FYM", "Rob", "one"))
        self.v.add(ChatMessage("1409", "PA3FYM", "Rob", "two"))
        self.v.set_background(QColor("#ffffff"))
        self.assertEqual(len(self.text()), 2)
        self.assertGreaterEqual(colors.contrast(self.v.call_color("PA3FYM"), QColor("#ffffff")), 4.5)

    def test_links_and_calls_are_anchors(self):
        self.v.add(ChatMessage("1408", "PA3FYM", "Rob", "see https://example.org/x."))
        html = self.v.toHtml()
        self.assertIn('href="call:PA3FYM"', html)
        self.assertIn('href="https://example.org/x"', html)


class InputTests(unittest.TestCase):
    def test_address_and_complete(self):
        w = window()
        self.addCleanup(w.close)
        tab = w.current_tab()
        tab.users.set_users([User("DL1ABC", "JO31", "Peter"), User("DL1ABD"), User("G4XYZ")])
        tab.input.setText("hello")
        tab.input.address("G4XYZ")
        self.assertEqual(tab.input.text(), "/cq G4XYZ hello")
        tab.input.address("DL1ABC")
        self.assertEqual(tab.input.text(), "/cq DL1ABC hello")
        tab.input.setText("/cq dl")
        tab.input.complete()
        self.assertEqual(tab.input.text(), "/cq DL1AB")
        tab.input.setText("/cq g4")
        tab.input.complete()
        self.assertEqual(tab.input.text(), "/cq G4XYZ ")


class EndToEndTests(unittest.TestCase):
    def test_two_rooms_connect_chat_and_log(self):
        server = FakeKst()
        self.addCleanup(server.close)
        app_mod.PASSWORDS.set_password(app_mod.KEYRING_SERVICE, "N1JFU", "secret")
        app_mod.STAGGER_MS = 50
        w = window(callsign="N1JFU", host="127.0.0.1", port=server.port, rooms="2,3", current_room=2)
        self.addCleanup(w.close)
        w.start()
        self.assertTrue(wait_for(lambda: all(t.ready and t.users.users for t in w.room_tabs())))
        self.assertEqual(sorted(server.rooms), ["2", "3"])
        self.assertEqual(w.conn_label.text(), "Connected")
        tab = w.current_tab()
        self.assertEqual(tab.users.count.text(), "2 stations")
        tab.input.setText("hello all")
        tab.input.returnPressed.emit()
        self.assertTrue(wait_for(lambda: "<N1JFU> hello all" in tab.view.toPlainText()))
        self.assertEqual(tab.input.text(), "")
        self.assertNotIn("hello all", w.tab_for(3).view.toPlainText())
        w.leave_room(3)
        self.assertEqual(w.conn_label.text(), "Connected")


class KeyringIsolationTests(unittest.TestCase):
    def test_keyring_entry_keeps_its_name(self):
        """The saved ON4KST password stays where 0.0.1 put it."""
        self.assertEqual(app_mod.PASSWORDS.keyring_service(app_mod.KEYRING_SERVICE), "mp-chat/on4kst")

    def test_tests_never_touch_the_real_keyring(self):
        self.assertIsNone(credentials.keyring)
        self.assertFalse(credentials.keyring_available())


class ScrollTests(unittest.TestCase):
    def test_stays_at_bottom_through_resize_and_redraw(self):
        v = ChatView()
        v.resize(400, 200)
        v.show()
        for i in range(200):
            v.add(ChatMessage("1200", "DL1ABC", "", f"line {i}"))
        APP.processEvents()
        sb = v.verticalScrollBar()
        self.assertEqual(sb.value(), sb.maximum())
        v.resize(250, 150)
        APP.processEvents()
        self.assertEqual(sb.value(), sb.maximum())
        v.set_background(QColor("#ffffff"))
        APP.processEvents()
        self.assertEqual(sb.value(), sb.maximum())

    def test_reading_back_is_not_disturbed(self):
        v = ChatView()
        v.resize(400, 200)
        v.show()
        for i in range(200):
            v.add(ChatMessage("1200", "DL1ABC", "", f"line {i}"))
        APP.processEvents()
        sb = v.verticalScrollBar()
        sb.setValue(10)
        v.add(ChatMessage("1201", "G4XYZ", "", "new"))
        APP.processEvents()
        self.assertEqual(sb.value(), 10)


@unittest.skipUnless(emoji_family(), "no colour emoji font installed")
class EmojiTests(unittest.TestCase):
    """Symbols in names (``Justin &#9749;``) are drawn with the colour emoji font; left to
    Qt's fallback they'd come from a black-and-white font such as DejaVu Sans."""

    def tearDown(self):
        self.w.close()

    def test_runs(self):
        self.w = window(rooms="1")
        self.assertEqual(emoji_runs("Justin \u2615"), [("Justin ", False), ("\u2615", True)])
        self.assertEqual(emoji_runs("N1JFU #42 *"), [("N1JFU #42 *", False)])   # never digits
        self.assertEqual(emoji_runs("Op \u2720"), [("Op \u2720", False)])       # no colour ✠
        family = "\U0001F468\U0001F3FB\u200d\U0001F4BB"                     # one ZWJ sequence
        self.assertEqual(emoji_runs("a" + family + "b"), [("a", False), (family, True), ("b", False)])

    def test_chat_view(self):
        self.w = window(rooms="1")
        view = self.w.current_tab().view
        view.add(ChatMessage("1200", "N1JFU", "Justin", "good morning \u2615 all"))
        block = view.document().lastBlock()
        fams = {}
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            fams[frag.text()] = frag.charFormat().fontFamilies() or []
            it += 1
        self.assertEqual(fams["\u2615"], [emoji_family()])
        self.assertNotIn(emoji_family(), fams["good morning "])

    def test_station_list_names_use_the_emoji_delegate(self):
        self.w = window(rooms="1", layout="full")
        users = self.w.current_tab().users
        self.assertIsInstance(users.tree.itemDelegateForColumn(2), EmojiDelegate)
        users.set_users([User("N1JFU", "FN42", "Justin \u2615"), User("G4ABC", "IO91", "Bob")])
        users.tree.setCurrentItem(users.tree.topLevelItem(0))      # the selected colours too
        self.assertFalse(users.tree.viewport().grab().isNull())   # drawn without an error

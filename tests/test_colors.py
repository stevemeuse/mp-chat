"""Every callsign stays readable on every background."""

import unittest

from tests import APP  # noqa: F401

from PyQt6.QtGui import QColor

from chat import colors

CALLS = ["N1JFU", "DL1ABC", "G4XYZ", "OK1XYZ", "VK3ABC/P", "PA3FYM", "JA1AAA", "W1AW", "OH2BH",
         "SM5BSZ", "ON4KST", "LZ2ZZ", "9A1A", "EA8ZZ", "K1JT", "F6ABC"] + [f"T{n}ST" for n in range(200)]


class ColorTests(unittest.TestCase):
    def backgrounds(self):
        for key, _label, _value in colors.BACKGROUNDS:
            for base in ("#ffffff", "#2b2b2b"):          # "theme" in a light and a dark theme
                yield key, colors.background_color(key, QColor(base))

    def test_calls_readable_on_every_background(self):
        for key, bg in self.backgrounds():
            for call in CALLS:
                c = colors.call_color(call, bg)
                self.assertGreaterEqual(colors.contrast(c, bg), 4.5, f"{call} on {key} {bg.name()}")

    def test_text_dim_and_own_call_readable(self):
        for key, bg in self.backgrounds():
            self.assertGreaterEqual(colors.contrast(colors.text_color(bg), bg), 7, key)
            self.assertGreaterEqual(colors.contrast(colors.dim_color(bg), bg), 4.5, key)
            own = colors.readable(colors.OWN_CALL_COLOR, bg)
            self.assertGreaterEqual(colors.contrast(own, bg), 4.5, key)

    def test_readable_on_highlight_tints(self):
        for key, bg in self.backgrounds():
            for tint in (colors.MENTION_TINT, colors.PRIVATE_TINT):
                line_bg = colors.mix(bg, tint, colors.TINT_AMOUNT)
                # the chat view re-checks each colour against the tinted line (widgets.ChatView._draw)
                for c in [colors.call_color(call, bg) for call in CALLS[:16]] + [colors.text_color(bg)]:
                    c = colors.readable(c, line_bg)
                    self.assertGreaterEqual(colors.contrast(c, line_bg), 4.5, f"{c.name()} on tinted {key}")

    def test_colour_is_stable_and_varied(self):
        bg = QColor(colors.BG_COLOR)
        self.assertEqual(colors.call_color("n1jfu", bg), colors.call_color("N1JFU ", bg))
        distinct = {colors.call_color(c, bg).name() for c in CALLS[:16]}
        self.assertGreater(len(distinct), 12)

    def test_follow_theme_is_mp_dark_or_mp_light(self):
        self.assertEqual(colors.background_color("theme", QColor("#2b2b2b")), QColor(colors.BG_COLOR))
        self.assertEqual(colors.background_color("theme", QColor("#ffffff")), QColor("#e8eef2"))
        self.assertEqual(colors.background_color("mp-light", QColor("#2b2b2b")), QColor("#e8eef2"))
        # inside out: MP dark's text colour is MP light's background, and the other way round
        self.assertEqual(colors.text_color(QColor(colors.MP_LIGHT)), QColor(colors.BG_COLOR))
        self.assertEqual(colors.text_color(QColor(colors.BG_COLOR)), QColor(colors.MP_LIGHT))

    def test_follow_theme_is_the_default(self):
        from chat.settings import Settings
        self.assertEqual(Settings().background, "theme")

    def test_unknown_background_falls_back(self):
        self.assertEqual(colors.background_color("nope", QColor("white")), QColor(colors.BG_COLOR))


if __name__ == "__main__":
    unittest.main()

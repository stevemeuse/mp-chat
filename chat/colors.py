"""Chat colours: the background presets, and a colour per callsign that stays readable.

Each callsign hashes to a hue, so a station keeps its colour from one session to the next.
The colour's lightness is then pushed away from the background until the WCAG contrast
ratio reaches MIN_CONTRAST, so every callsign can be read on every background: light
callsigns on dark backgrounds, darker ones on light backgrounds.

These colours are the chat pane's own (the user picks the background), so they live
here rather than in the shared style.py palette.
"""

from __future__ import annotations

import colorsys
import zlib

from PyQt6.QtGui import QColor

from .style import BG_COLOR, REC_COLOR, REFLECTED_COLOR, TEXT_COLOR, WARN_COLOR

MIN_CONTRAST = 4.8            # WCAG AA asks 4.5 for body text; a little margin for the tints

# (key, menu label, colour or None). None means "follow the theme": the window palette's
# Base colour, which is light or dark with View > Theme.
# MP light is MP dark turned inside out: the palette's text colour as the background,
# and its canvas colour (BG_COLOR) as the text on it.
MP_LIGHT = QColor(TEXT_COLOR)

BACKGROUNDS = [
    ("theme", "Follow &theme", None),                 # MP dark or MP light, with the theme
    ("canvas", "MP &dark", BG_COLOR.name()),
    ("mp-light", "MP &light", MP_LIGHT.name()),
    ("black", "&Black", "#000000"),
    ("solarized", "&Solarized dark", "#002b36"),     # Ethan Schoonover's Solarized base03
    ("paper", "&Paper", "#fdf6e3"),                   # Solarized base3
    ("white", "&White", "#ffffff"),
]
BACKGROUND_KEYS = [k for k, _, _ in BACKGROUNDS]

DARK_TEXT = QColor(BG_COLOR)           # normal text on a light background
MENTION_TINT = WARN_COLOR              # lines that mention your callsign
PRIVATE_TINT = REFLECTED_COLOR         # messages addressed to you, or by you to someone
OWN_CALL_COLOR = REC_COLOR             # your own callsign ("own station" in the palette)
TINT_AMOUNT = 0.18                     # how much of the tint colour shows over the background


def luminance(c: QColor) -> float:
    """WCAG relative luminance, 0 (black) to 1 (white)."""
    def lin(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c.redF()) + 0.7152 * lin(c.greenF()) + 0.0722 * lin(c.blueF())


def contrast(a: QColor, b: QColor) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def is_dark(bg: QColor) -> bool:
    return luminance(bg) < 0.18


def text_color(bg: QColor) -> QColor:
    return QColor(TEXT_COLOR) if is_dark(bg) else QColor(DARK_TEXT)


def mix(a: QColor, b: QColor, amount: float) -> QColor:
    """``a`` with ``amount`` (0..1) of ``b`` laid over it."""
    return QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * amount,
                           a.greenF() + (b.greenF() - a.greenF()) * amount,
                           a.blueF() + (b.blueF() - a.blueF()) * amount)


def dim_color(bg: QColor) -> QColor:
    """Timestamps and server notices: between the text colour and the background, but
    still above 4.5:1 against it."""
    return readable(mix(text_color(bg), bg, 0.3), bg, 4.5)


def readable(c: QColor, bg: QColor, target: float = MIN_CONTRAST) -> QColor:
    """``c`` with its lightness moved away from ``bg`` until the contrast reaches ``target``
    (hue and saturation kept)."""
    hue, light, sat = colorsys.rgb_to_hls(c.redF(), c.greenF(), c.blueF())
    step = 0.02 if is_dark(bg) else -0.02
    out = QColor(c)
    for _ in range(60):
        if contrast(out, bg) >= target:
            break
        light = min(1.0, max(0.0, light + step))
        r, g, b = colorsys.hls_to_rgb(hue, light, sat)
        out = QColor.fromRgbF(r, g, b)
    return out


def call_color(call: str, bg: QColor) -> QColor:
    """The colour for ``call`` on ``bg``: fixed hue per callsign, readable lightness."""
    n = zlib.crc32(call.strip().upper().encode("utf-8"))
    hue = (n % 360) / 360.0
    sat = 0.55 + ((n >> 9) % 4) * 0.12              # 0.55 .. 0.91, so neighbours differ
    light = 0.62 if is_dark(bg) else 0.38
    r, g, b = colorsys.hls_to_rgb(hue, light, sat)
    return readable(QColor.fromRgbF(r, g, b), bg)


def background_color(key: str, theme_base: QColor) -> QColor:
    """The chat background for a preset key. "theme" is MP dark when ``theme_base`` (the
    theme's base colour) is dark, and MP light when it is light."""
    for k, _label, value in BACKGROUNDS:
        if k == key:
            if value is None:
                return QColor(BG_COLOR) if is_dark(theme_base) else QColor(MP_LIGHT)
            return QColor(value)
    return QColor(BG_COLOR)

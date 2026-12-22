"""Display colors, fonts, and palettes. The only place RGB values live."""
import os
from collections import namedtuple

from .matrix_backend import graphics

RED = graphics.Color(255, 0, 0)
PURPLE = graphics.Color(155, 80, 255)
DATE = graphics.Color(255, 0, 255)
ORANGE = graphics.Color(255, 128, 0)
WHITE = graphics.Color(255, 255, 255)

_BLUE = graphics.Color(77, 166, 255)
_GREEN = graphics.Color(0, 255, 0)
_YELLOW = graphics.Color(255, 255, 0)
_ORANGE_WARM = graphics.Color(255, 127, 0)

# Train line colors keyed by WMATA line code.
RAIL_COLORS = {
    "GR": graphics.Color(0, 255, 0),
    "YL": graphics.Color(255, 255, 0),
    "RD": graphics.Color(255, 0, 0),
    "BL": graphics.Color(0, 0, 255),
}

Fonts = namedtuple("Fonts", "body small")
_fonts = None


def fonts():
    """Load the two panel fonts once, on first use. Deferred so importing
    this module does not hit the filesystem."""
    global _fonts
    if _fonts is None:
        _fonts = Fonts(body=_load("5x8.bdf"), small=_load("5x7.bdf"))
    return _fonts


def _load(filename):
    font = graphics.Font()
    font.LoadFont(os.path.join(os.environ.get("FONTS_DIR", "fonts"), filename))
    return font


def temp_color(temp):
    if temp < 55:
        return _BLUE
    if temp <= 75:
        return _GREEN
    if temp <= 80:
        return _YELLOW
    if temp <= 90:
        return _ORANGE_WARM
    return RED


def humidity_color(humidity):
    return _GREEN if humidity < 55 else _ORANGE_WARM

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

# Airline livery chips keyed by ICAO callsign prefix. Each value is a
# top-to-bottom stack of 2-3 RGB bands rendered as a full-height chip,
# like a tail fin.
_REGIONAL = [(120, 120, 130), (185, 185, 190)]  # neutral silver for feeder ops
AIRLINE_COLORS = {
    "UAL": [(10, 40, 120), (60, 140, 230)],                  # United - navy/blue
    "DAL": [(200, 30, 40), (20, 40, 120)],                   # Delta - red/navy
    "AAL": [(220, 40, 50), (220, 220, 220), (30, 80, 180)],  # American - flag
    "SWA": [(40, 50, 140), (210, 40, 50), (240, 180, 0)],    # Southwest - heart
    "JBU": [(0, 70, 160), (120, 180, 230)],                  # JetBlue - blues
    "FFT": [(0, 150, 70), (230, 230, 230)],                  # Frontier - green/white
    "NKS": [(255, 220, 0), (30, 30, 30)],                    # Spirit - yellow/black
    "ASA": [(0, 90, 130), (0, 140, 110)],                    # Alaska - teal/green
    "UPS": [(90, 50, 20), (210, 160, 40)],                   # UPS - brown/gold
    "FDX": [(120, 40, 180), (255, 110, 0)],                  # FedEx - purple/orange
    # Regional feeders (American Eagle / United Express / Delta Connection).
    # One operator serves several brands, so neutral silver avoids guessing.
    "RPA": _REGIONAL,  # Republic
    "ENY": _REGIONAL,  # Envoy
    "JIA": _REGIONAL,  # PSA
    "SKW": _REGIONAL,  # SkyWest
    "GJS": _REGIONAL,  # GoJet
    "AWI": _REGIONAL,  # Air Wisconsin
}
AIRLINE_DEFAULT = [(100, 100, 100), (160, 160, 160)]  # unknown carrier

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

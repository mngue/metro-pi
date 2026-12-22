# tests/test_theme.py
from metro_display import theme


def test_temp_color_bands():
    assert theme.temp_color(40) is theme.temp_color(54)      # cold band
    assert theme.temp_color(60) is theme.temp_color(75)      # mild band
    assert theme.temp_color(78) is theme.temp_color(80)      # warm band
    assert theme.temp_color(85) is theme.temp_color(90)      # hot band
    assert theme.temp_color(95) is theme.RED                 # extreme


def test_temp_color_boundaries_are_distinct():
    assert theme.temp_color(54) is not theme.temp_color(55)
    assert theme.temp_color(75) is not theme.temp_color(76)
    assert theme.temp_color(80) is not theme.temp_color(81)
    assert theme.temp_color(90) is not theme.temp_color(91)


def test_temp_color_bands_map_to_specific_colors():
    # Anchors each band to its real on-panel RGB value. Self-consistency and
    # boundary-distinctness checks alone would still pass if two bands' colors
    # were swapped (e.g. mild and warm) — this pins what actually gets drawn.
    def rgb(color):
        return (color.red, color.green, color.blue)

    assert rgb(theme.temp_color(40)) == (77, 166, 255)   # cold -> blue
    assert rgb(theme.temp_color(60)) == (0, 255, 0)       # mild -> green
    assert rgb(theme.temp_color(78)) == (255, 255, 0)     # warm -> yellow
    assert rgb(theme.temp_color(85)) == (255, 127, 0)     # hot -> warm orange
    assert rgb(theme.temp_color(95)) == (255, 0, 0)       # extreme -> red


def test_humidity_color_splits_at_55():
    assert theme.humidity_color(54) is not theme.humidity_color(55)
    assert theme.humidity_color(10) is theme.humidity_color(54)
    assert theme.humidity_color(55) is theme.humidity_color(99)


def test_rail_colors_cover_the_four_served_lines():
    assert set(theme.RAIL_COLORS) == {"GR", "YL", "RD", "BL"}


def test_fonts_are_loaded_once_and_cached():
    assert theme.fonts() is theme.fonts()

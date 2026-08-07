"""Drawing for each region of the panel. Every function takes the canvas
explicitly; the ticker functions return the drawn content's pixel width so
the caller's Ticker knows whether it needs to scroll."""
import time

from . import layout, theme
from .flight_ticker import flight_strip_layout
from .matrix_backend import graphics
from .no_alert_animation import (
    ALERT_ANIMATION_Y,
    alert_cat_strip_layout,
    cat_animation_pixels,
    no_alert_animation_pixels,
)


def draw_time(canvas):
    now = time.localtime()
    f = theme.fonts()
    graphics.DrawText(canvas, f.small, 0, layout.DATE_Y, theme.DATE, time.strftime("%m/%d", now))
    graphics.DrawText(
        canvas, f.small, 0, layout.TIME_Y, theme.PURPLE, time.strftime("%I:%M:%S", now).upper()
    )


def draw_weather(canvas, weather):
    f = theme.fonts()
    graphics.DrawText(
        canvas, f.small, layout.TEMP_X, layout.TEMP_Y,
        theme.temp_color(weather["temp"]), f"{weather['temp']}°F",
    )
    graphics.DrawText(
        canvas, f.small, layout.HUMIDITY_X, layout.HUMIDITY_Y,
        theme.humidity_color(weather["humidity"]), f"{weather['humidity']}%",
    )


def draw_headers(canvas):
    f = theme.fonts()
    graphics.DrawText(canvas, f.body, layout.HEADER_LN_X, layout.HEADER_Y, theme.RED, "LN")
    graphics.DrawText(canvas, f.body, layout.HEADER_DEST_X, layout.HEADER_Y, theme.RED, "DEST")
    graphics.DrawText(
        canvas, f.body, canvas.width - layout.HEADER_MIN_OFFSET, layout.HEADER_Y, theme.RED, "MIN"
    )


def draw_trains(canvas, trains):
    f = theme.fonts()
    for index, train in enumerate(trains[: layout.MAX_TRAIN_ROWS]):
        baseline = layout.TRAIN_BASE_Y + (index * layout.TRAIN_ROW_H)
        color = theme.RAIL_COLORS.get(train["line"], theme.WHITE)
        for x in layout.LINE_BAR_X:
            graphics.DrawLine(canvas, x, baseline - 6, x, baseline - 1, color)
        graphics.DrawText(canvas, f.body, 4, baseline, theme.ORANGE, train["destination"])
        arrival = train["arrival"] or "DLY"
        graphics.DrawText(
            canvas, f.body, canvas.width - (layout.CHAR_W * len(arrival)),
            baseline, theme.ORANGE, arrival,
        )


def draw_news(canvas, news, x):
    return graphics.DrawText(
        canvas, theme.fonts().body, x, layout.NEWS_Y, theme.ORANGE, news
    )


def draw_weather_ticker(canvas, weather, x):
    return graphics.DrawText(
        canvas, theme.fonts().small, x, layout.WEATHER_Y, theme.ORANGE, weather_ticker_text(weather)
    )


def weather_ticker_text(weather):
    pollen = f"  Pollen:{weather['pollen']}" if "pollen" in weather else ""
    return f"{weather['weather']}  H:{weather['high']}° L:{weather['low']}°{pollen}"


def draw_info(canvas, text, x):
    return graphics.DrawText(
        canvas, theme.fonts().body, x, layout.INFO_Y, theme.ORANGE, text
    )


def draw_flights(canvas, flights, x):
    """Draws the bottom flight strip; returns its total width."""
    strip = flight_strip_layout(flights, x)
    for segment in strip["segments"]:
        if segment["has_dot"]:
            palette = theme.AIRLINE_COLORS.get(segment["airline"], theme.AIRLINE_DEFAULT)
            _draw_livery_chip(canvas, segment["dot_x"], palette)
        graphics.DrawText(
            canvas, theme.fonts().body, segment["text_x"],
            layout.FLIGHT_TICKER_Y, theme.ORANGE, segment["text"],
        )
    return strip["total_width"]


def draw_alert(canvas, alert, x, now):
    """Draws the alert text flanked by two cats; returns the strip width."""
    strip = alert_cat_strip_layout(x, 0)
    _draw_cat_at(canvas, strip["leading_cat_x"], now)
    alert_width = graphics.DrawText(
        canvas, theme.fonts().body, strip["text_x"], layout.INFO_Y, theme.ORANGE, alert
    )
    strip = alert_cat_strip_layout(x, alert_width)
    _draw_cat_at(canvas, strip["trailing_cat_x"], now)
    return strip["total_width"]


def draw_cat(canvas, animation, now):
    for x, y, r, g, b in no_alert_animation_pixels(animation, now, canvas.width):
        canvas.SetPixel(x, y, r, g, b)


def _draw_cat_at(canvas, x, now):
    for px, py, r, g, b in cat_animation_pixels(
        now, x, ALERT_ANIMATION_Y, canvas.width, mirror=True
    ):
        canvas.SetPixel(px, py, r, g, b)


def _draw_livery_chip(canvas, x, palette):
    """A full-height airline chip: 2-3 stacked color bands, like a tail fin."""
    bands = len(palette)
    for dy in range(layout.FLIGHT_CHIP_H):
        r, g, b = palette[dy * bands // layout.FLIGHT_CHIP_H]
        for dx in range(layout.FLIGHT_CHIP_W):
            canvas.SetPixel(x + dx, layout.FLIGHT_CHIP_Y + dy, r, g, b)

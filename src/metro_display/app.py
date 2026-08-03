#!/usr/bin/env python
import os
import datetime
import time

from dotenv import load_dotenv

load_dotenv()  # must run before any module reads os.environ

from .base import Base
from .matrix_backend import graphics
from .data_store import (
    DataStore,
    TrainsFetcher,
    WeatherFetcher,
    NewsFetcher,
    FlightsFetcher,
    StocksFetcher,
    SportsFetcher,
    GolfFetcher,
)
from .flight_ticker import flight_strip_layout
from .info_rotation import InfoRotation, format_stocks_text, format_sports_text, format_golf_text
from .no_alert_animation import (
    ALERT_ANIMATION_Y,
    alert_cat_strip_layout,
    animation_from_env,
    cat_animation_pixels,
    no_alert_animation_pixels,
)

# --- Display colors ---
red = graphics.Color(255, 0, 0)
purple = graphics.Color(155, 80, 255)
date = graphics.Color(255, 0, 255)
orange = graphics.Color(255, 128, 0)
white = graphics.Color(255, 255, 255)

# Train line colors keyed by WMATA line code (moved from trains.py)
rail_colors = {
    "GR": graphics.Color(0, 255, 0),
    "YL": graphics.Color(255, 255, 0),
    "RD": graphics.Color(255, 0, 0),
    "BL": graphics.Color(0, 0, 255),
}

# Flight ticker layout (freed by dropping train row 6)
FLIGHT_TICKER_Y = 94  # text baseline
FLIGHT_CHIP_Y = 88    # top of the airline livery chip (aligns to glyph ink)
FLIGHT_CHIP_H = 6     # chip height in px (= glyph ink rows y88-93)
FLIGHT_CHIP_W = 4     # chip width in px

# Airline livery chips keyed by ICAO callsign prefix. Each value is a top-to-
# bottom stack of 2-3 RGB bands rendered as a full-height chip (like a tail fin).
_REGIONAL = [(120, 120, 130), (185, 185, 190)]  # neutral silver for feeder ops
airline_colors = {
    "UAL": [(10, 40, 120), (60, 140, 230)],                # United - navy/blue
    "DAL": [(200, 30, 40), (20, 40, 120)],                 # Delta - red/navy
    "AAL": [(220, 40, 50), (220, 220, 220), (30, 80, 180)],  # American - flag
    "SWA": [(40, 50, 140), (210, 40, 50), (240, 180, 0)],  # Southwest - heart
    "JBU": [(0, 70, 160), (120, 180, 230)],                # JetBlue - blues
    "FFT": [(0, 150, 70), (230, 230, 230)],                # Frontier - green/white
    "NKS": [(255, 220, 0), (30, 30, 30)],                  # Spirit - yellow/black
    "ASA": [(0, 90, 130), (0, 140, 110)],                  # Alaska - teal/green
    "UPS": [(90, 50, 20), (210, 160, 40)],                 # UPS - brown/gold
    "FDX": [(120, 40, 180), (255, 110, 0)],                # FedEx - purple/orange
    # Regional feeders (American Eagle / United Express / Delta Connection).
    # One operator serves several brands, so a neutral silver avoids guessing.
    "RPA": _REGIONAL,  # Republic
    "ENY": _REGIONAL,  # Envoy
    "JIA": _REGIONAL,  # PSA
    "SKW": _REGIONAL,  # SkyWest
    "GJS": _REGIONAL,  # GoJet
    "AWI": _REGIONAL,  # Air Wisconsin
}
airline_default = [(100, 100, 100), (160, 160, 160)]  # unknown carrier

# Temperature and humidity color helpers (moved from weather.py)
_blue = graphics.Color(77, 166, 255)
_green = graphics.Color(0, 255, 0)
_yellow = graphics.Color(255, 255, 0)
_orange = graphics.Color(255, 127, 0)


def getTempColor(temp):
    if temp < 55:
        return _blue
    elif temp <= 75:
        return _green
    elif temp <= 80:
        return _yellow
    elif temp <= 90:
        return _orange
    else:
        return red


def getHumidityColor(humidity):
    return _green if humidity < 55 else _orange


def _font_path(filename):
    return os.path.join(os.environ.get("FONTS_DIR", "fonts"), filename)


# --- Fonts ---

title_font = graphics.Font()
title_font.LoadFont(_font_path("5x8.bdf"))

news_font = graphics.Font()
news_font.LoadFont(_font_path("5x8.bdf"))

body_font = graphics.Font()
body_font.LoadFont(_font_path("5x8.bdf"))

b_font = graphics.Font()
b_font.LoadFont(_font_path("5x7.bdf"))

closed_font = graphics.Font()
closed_font.LoadFont(_font_path("9x15.bdf"))

SCROLL_PX_SEC = 30  # pixels per second — tune to taste
TARGET_FPS = SCROLL_PX_SEC  # 1 pixel per frame = smooth scroll at this speed


class MetroDisplay(Base):
    def __init__(self, *args, **kwargs):
        super(MetroDisplay, self).__init__(*args, **kwargs)

    def run(self):
        self.canvas = self.matrix.CreateFrameCanvas()

        data_store = DataStore()
        TrainsFetcher(data_store).start()
        WeatherFetcher(data_store).start()
        NewsFetcher(data_store).start()
        FlightsFetcher(data_store).start()
        StocksFetcher(data_store).start()
        SportsFetcher(data_store).start()
        GolfFetcher(data_store).start()

        weather_x_pos = 0.0
        alert_x_pos = 0.0
        news_x_pos = 0.0
        flight_x_pos = 0.0
        info_x_pos = 0.0
        weather_loop_0 = time.monotonic()
        alert_loop_0 = time.monotonic()
        news_loop_0 = time.monotonic()
        flight_loop_0 = time.monotonic()
        info_loop_0 = time.monotonic()
        dim_loop_0 = time.monotonic()
        last_tick = time.monotonic()
        no_alert_animation = animation_from_env()
        info_rotation = InfoRotation()
        info_prev_type = None

        self._check_dim_time()

        while True:
            try:
                now = time.monotonic()
                scroll_delta = SCROLL_PX_SEC * (now - last_tick)
                last_tick = now

                self.canvas.Clear()
                self._draw_time()

                # Check dim time every 2 minutes (cheap local computation)
                if now - dim_loop_0 >= 120.0:
                    dim_loop_0 = now
                    self._check_dim_time()

                trains, trains_error = data_store.get_trains()
                weather, weather_error = data_store.get_weather()
                news, news_error = data_store.get_news()
                flights, flights_error = data_store.get_flights()

                if weather is not None:
                    self._draw_weather(weather)
                    if weather_error:
                        self._draw_error_dot(44, 1)

                if len(trains) > 0:
                    self._draw_headers()
                    self._draw_trains(trains)
                    if trains_error:
                        self._draw_error_dot(0, 42)

                # Flight ticker (bottom strip)
                flight_width = self._draw_flights(flights, flight_x_pos)
                if flight_width > self.canvas.width:
                    if flight_x_pos >= 0:
                        if now - flight_loop_0 >= 2.0:
                            flight_x_pos -= scroll_delta
                    else:
                        flight_x_pos -= scroll_delta
                else:
                    flight_x_pos = 0.0
                if flights_error:
                    self._draw_error_dot(self.canvas.width - 2, 88)
                if int(flight_x_pos) + flight_width < 0 and flight_width > self.canvas.width:
                    flight_x_pos = 0.0
                    flight_loop_0 = now
                    self._draw_flights(flights, 0)

                # News ticker
                if news:
                    news_len = graphics.DrawText(self.canvas, news_font, int(news_x_pos), 39, orange, news)
                    if news_len > self.canvas.width:
                        if news_x_pos >= 0:
                            if now - news_loop_0 >= 2.0:
                                news_x_pos -= scroll_delta
                        else:
                            news_x_pos -= scroll_delta
                    else:
                        news_x_pos = 0.0
                    if news_error:
                        self._draw_error_dot(0, 34)
                    if int(news_x_pos) + news_len < 0 and news_len > self.canvas.width:
                        news_x_pos = 0.0
                        news_loop_0 = now
                        graphics.DrawText(self.canvas, news_font, 0, 39, orange, news)

                if weather is not None:
                    # Weather description ticker
                    pollen_str = f"  Pollen:{weather['pollen']}" if "pollen" in weather else ""
                    weather_str = (
                        f"{weather['weather']}  H:{weather['high']}° L:{weather['low']}°{pollen_str}"
                    )
                    weather_len = graphics.DrawText(
                        self.canvas, b_font, int(weather_x_pos), 22, orange, weather_str
                    )
                    if weather_len > self.canvas.width:
                        if weather_x_pos >= 0:
                            if now - weather_loop_0 >= 2.0:
                                weather_x_pos -= scroll_delta
                        else:
                            weather_x_pos -= scroll_delta
                    else:
                        weather_x_pos = 0.0
                    if int(weather_x_pos) + weather_len < 0 and weather_len > self.canvas.width:
                        weather_x_pos = 0.0
                        weather_loop_0 = now
                        graphics.DrawText(self.canvas, body_font, 0, 23, orange, weather_str)

                    alert = weather.get("alert", "")
                    if alert:
                        layout = self._draw_alert_ticker(alert, int(alert_x_pos), now)
                        if layout["total_width"] > self.canvas.width:
                            if alert_x_pos >= 0:
                                if now - alert_loop_0 >= 2.0:
                                    alert_x_pos -= scroll_delta
                            else:
                                alert_x_pos -= scroll_delta
                        else:
                            alert_x_pos = 0.0
                        if (
                            int(alert_x_pos) + layout["total_width"] < 0
                            and layout["total_width"] > self.canvas.width
                        ):
                            alert_x_pos = 0.0
                            alert_loop_0 = now
                            self._draw_alert_ticker(alert, 0, now)
                    else:
                        alert_x_pos = 0.0
                        stocks, stocks_error = data_store.get_stocks()
                        sports, sports_error = data_store.get_sports()
                        golf, golf_error = data_store.get_golf()

                        available_types = ["cat"]
                        if stocks:
                            available_types.append("stocks")
                        if sports:
                            available_types.append("sports")
                        if golf:
                            available_types.append("golf")

                        info_type = info_rotation.current(now, available_types)
                        if info_type != info_prev_type:
                            info_x_pos = 0.0
                            info_loop_0 = now
                            info_prev_type = info_type

                        if info_type == "cat":
                            self._draw_no_alert_animation(no_alert_animation, now)
                        else:
                            info_text = {
                                "stocks": format_stocks_text(stocks),
                                "sports": format_sports_text(sports),
                                "golf": format_golf_text(golf),
                            }[info_type]
                            info_len = graphics.DrawText(
                                self.canvas, body_font, int(info_x_pos), 30, orange, info_text
                            )
                            if info_len > self.canvas.width:
                                if info_x_pos >= 0:
                                    if now - info_loop_0 >= 2.0:
                                        info_x_pos -= scroll_delta
                                else:
                                    info_x_pos -= scroll_delta
                            else:
                                info_x_pos = 0.0
                            if int(info_x_pos) + info_len < 0 and info_len > self.canvas.width:
                                info_x_pos = 0.0
                                info_loop_0 = now
                                graphics.DrawText(self.canvas, body_font, 0, 30, orange, info_text)

                        if stocks_error:
                            self._draw_error_dot(10, 34)
                        if sports_error:
                            self._draw_error_dot(13, 34)
                        if golf_error:
                            self._draw_error_dot(16, 34)

                self.canvas = self.matrix.SwapOnVSync(self.canvas)

                elapsed = time.monotonic() - now
                remaining = (1.0 / TARGET_FPS) - elapsed
                if remaining > 0:
                    time.sleep(remaining)

            except Exception as e:
                print(e)

    def _draw_weather(self, wthr):
        temp_str = str(wthr["temp"]) + "°F"
        humidity_str = str(wthr["humidity"]) + "%"
        graphics.DrawText(self.canvas, b_font, 44, 6, getTempColor(wthr["temp"]), temp_str)
        graphics.DrawText(self.canvas, b_font, 47, 14, getHumidityColor(wthr["humidity"]), humidity_str)

    def _draw_time(self):
        t = time.localtime()
        current_date = time.strftime("%m/%d", t)
        current_time = time.strftime("%I:%M:%S", t)
        graphics.DrawText(self.canvas, b_font, 0, 6, date, current_date)
        graphics.DrawText(self.canvas, b_font, 0, 14, purple, current_time.upper())

    def _draw_error_dot(self, x, y):
        """Draw a 2x2 red dot to indicate a background fetch error."""
        for dx in range(2):
            for dy in range(2):
                self.canvas.SetPixel(x + dx, y + dy, 255, 0, 0)

    def _draw_flight_chip(self, x, palette):
        """Draw a full-height airline livery chip: 2-3 stacked color bands."""
        bands = len(palette)
        for dy in range(FLIGHT_CHIP_H):
            r, g, b = palette[dy * bands // FLIGHT_CHIP_H]
            for dx in range(FLIGHT_CHIP_W):
                self.canvas.SetPixel(x + dx, FLIGHT_CHIP_Y + dy, r, g, b)

    def _draw_flights(self, flights, x_pos):
        """Draw the scrolling flight strip; returns total strip width."""
        layout = flight_strip_layout(flights, int(x_pos))
        for seg in layout["segments"]:
            if seg["has_dot"]:
                palette = airline_colors.get(seg["airline"], airline_default)
                self._draw_flight_chip(seg["dot_x"], palette)
            graphics.DrawText(
                self.canvas, body_font, seg["text_x"], FLIGHT_TICKER_Y, orange, seg["text"]
            )
        return layout["total_width"]

    def _draw_no_alert_animation(self, animation, now):
        for x, y, r, g, b in no_alert_animation_pixels(animation, now, self.canvas.width):
            self.canvas.SetPixel(x, y, r, g, b)

    def _draw_alert_ticker(self, alert, x_pos, now):
        layout = alert_cat_strip_layout(x_pos, 0)
        self._draw_alert_cat(layout["leading_cat_x"], now)
        alert_len = graphics.DrawText(self.canvas, body_font, layout["text_x"], 30, orange, alert)
        layout = alert_cat_strip_layout(x_pos, alert_len)
        self._draw_alert_cat(layout["trailing_cat_x"], now)
        return layout

    def _draw_alert_cat(self, x_pos, now):
        for x, y, r, g, b in cat_animation_pixels(
            now,
            x_pos,
            ALERT_ANIMATION_Y,
            self.canvas.width,
            mirror=True,
        ):
            self.canvas.SetPixel(x, y, r, g, b)

    def _draw_headers(self):
        graphics.DrawText(self.canvas, title_font, 1, 48, red, "LN")
        graphics.DrawText(self.canvas, title_font, 15, 48, red, "DEST")
        graphics.DrawText(self.canvas, title_font, self.canvas.width - 15, 48, red, "MIN")

    def _draw_closed(self):
        graphics.DrawLine(
            self.canvas, 4, self.canvas.height / 4, self.canvas.width - 5, self.canvas.height / 4, purple
        )
        graphics.DrawLine(
            self.canvas,
            4,
            self.canvas.height / 2 - 2,
            self.canvas.width - 5,
            self.canvas.height / 2 - 2,
            purple,
        )
        graphics.DrawLine(self.canvas, 3, self.canvas.height / 4 + 1, 3, self.canvas.height / 2 - 3, purple)
        graphics.DrawLine(
            self.canvas,
            self.canvas.width - 4,
            self.canvas.height / 4 + 1,
            self.canvas.width - 4,
            self.canvas.height / 2 - 3,
            purple,
        )
        graphics.DrawText(self.canvas, closed_font, 5, self.canvas.height / 2 - 4, red, "CLOSED")

    def _draw_trains(self, trains):
        height = 55
        for index, train in enumerate(trains[0:5]):
            color = rail_colors.get(train["line"], white)
            graphics.DrawLine(self.canvas, 1, height + (index * 8) - 6, 1, height + (index * 8) - 1, color)
            graphics.DrawLine(self.canvas, 2, height + (index * 8) - 6, 2, height + (index * 8) - 1, color)
            graphics.DrawText(self.canvas, body_font, 4, height + (index * 8), orange, train["destination"])
            arr_time = train["arrival"] if train["arrival"] != "" else "DLY"
            x = self.canvas.width - (5 * len(arr_time))
            graphics.DrawText(self.canvas, body_font, x, height + (index * 8), orange, arr_time)

    def _check_dim_time(self):
        now = datetime.datetime.now()
        now_time = now.time()
        weekday_dim_time = datetime.datetime(2020, 5, 13, 21, 30).time()  # 9:30 PM
        weekend_dim_time = datetime.datetime(2020, 5, 13, 22, 30).time()  # 10:30 PM
        lowlight_start = weekend_dim_time if now.isoweekday() in [5, 6, 7] else weekday_dim_time
        lowlight_end = datetime.datetime(2020, 5, 13, 7, 30).time()  # 7:30 AM
        if now_time > lowlight_start or now_time < lowlight_end:
            self.matrix.brightness = 25
        else:
            self.matrix.brightness = 100


def main():
    metro_display = MetroDisplay()
    metro_display.process()


if __name__ == "__main__":
    main()

#!/usr/bin/env python
import datetime
import time

from dotenv import load_dotenv

load_dotenv()

from . import layout, panels
from .base import Base
from .fetchers import build_store, start_all
from .info_rotation import (
    InfoRotation,
    available_types,
    format_golf_text,
    format_sports_text,
    format_stocks_text,
)
from .no_alert_animation import animation_from_env
from .ticker import Ticker

WEEKDAY_DIM = datetime.time(21, 30)
WEEKEND_DIM = datetime.time(22, 30)
DIM_END = datetime.time(7, 30)
DIM_BRIGHTNESS = 25
FULL_BRIGHTNESS = 100
ERROR_LOG_INTERVAL = 60.0  # frames run at 30fps; don't spew the same fault

INFO_FORMATTERS = {
    "stocks": format_stocks_text,
    "sports": format_sports_text,
    "golf": format_golf_text,
}


class MetroDisplay(Base):
    """Owns the frame loop: read the store, draw each region, advance the
    tickers, swap the canvas. All layout and drawing lives in panels.py."""

    def run(self):
        self.canvas = self.matrix.CreateFrameCanvas()
        store = build_store()
        start_all(store)

        tickers = {
            name: Ticker(layout.TICKER_HOLD)
            for name in ("weather", "news", "flights", "alert", "info")
        }
        animation = animation_from_env()
        rotation = InfoRotation()
        previous_info = None
        last_tick = time.monotonic()
        last_dim_check = 0.0
        last_error_log = 0.0

        self._apply_brightness()

        while True:
            now = time.monotonic()
            try:
                delta = layout.SCROLL_PX_SEC * (now - last_tick)
                last_tick = now

                if now - last_dim_check >= layout.DIM_CHECK_INTERVAL:
                    last_dim_check = now
                    self._apply_brightness()

                self.canvas.Clear()
                panels.draw_time(self.canvas)

                trains, trains_stale = store.trains.get_with_staleness(
                    layout.TRAINS_STALE_THRESHOLD, now
                )
                weather, _ = store.weather.get()
                news, _ = store.news.get()
                flights, _ = store.flights.get()

                if weather is not None:
                    panels.draw_weather(self.canvas, weather)
                if trains and not trains_stale:
                    # Headers are drawn only alongside rows: an empty header
                    # row with no arrival times below it reads as broken,
                    # not informative, so both disappear together -- same
                    # as the ordinary "no trains predicted" case.
                    panels.draw_headers(self.canvas)
                    panels.draw_trains(self.canvas, trains)

                self._scroll(tickers["flights"], now, delta, panels.draw_flights, flights)
                if news:
                    self._scroll(tickers["news"], now, delta, panels.draw_news, news)

                if weather is not None:
                    self._scroll(
                        tickers["weather"], now, delta, panels.draw_weather_ticker, weather
                    )
                    previous_info = self._draw_middle_row(
                        store, weather, tickers, rotation, animation,
                        previous_info, now, delta,
                    )

                self.canvas = self.matrix.SwapOnVSync(self.canvas)

            except Exception as e:
                if now - last_error_log >= ERROR_LOG_INTERVAL:
                    last_error_log = now
                    print(f"render loop error: {e}")
            finally:
                self._sleep_until_next_frame(now)

    def _scroll(self, ticker, now, delta, draw, *content):
        """Draw a strip at the ticker's position and advance it. On a wrap,
        redraw at the origin in the same frame so nothing blanks."""
        width = draw(self.canvas, *content, ticker.x)
        if ticker.advance(now, width, self.canvas.width, delta):
            draw(self.canvas, *content, 0)

    def _draw_middle_row(
        self, store, weather, tickers, rotation, animation, previous_info, now, delta
    ):
        """Row 23-32 shows a weather alert when there is one, otherwise it
        rotates through stocks, sports, golf, and the cat — minus whichever
        of those have nothing to show right now (see available_types)."""
        alert = weather.get("alert", "")
        if alert:
            self._scroll_alert(tickers["alert"], now, delta, alert)
            return previous_info

        tickers["alert"].reset()
        available = available_types(
            {name: store[name].get()[0] for name in InfoRotation.CONTENT_ORDER},
            datetime.datetime.now(),
        )
        info_type = rotation.current(now, available)
        if info_type != previous_info:
            tickers["info"].reset()

        if info_type == "cat":
            panels.draw_cat(self.canvas, animation, now)
        else:
            text = INFO_FORMATTERS[info_type](store[info_type].get()[0])
            self._scroll(tickers["info"], now, delta, panels.draw_info, text)
        return info_type

    def _scroll_alert(self, ticker, now, delta, alert):
        width = panels.draw_alert(self.canvas, alert, ticker.x, now)
        if ticker.advance(now, width, self.canvas.width, delta):
            panels.draw_alert(self.canvas, alert, 0, now)

    def _sleep_until_next_frame(self, frame_start):
        remaining = (1.0 / layout.TARGET_FPS) - (time.monotonic() - frame_start)
        if remaining > 0:
            time.sleep(remaining)

    def _apply_brightness(self):
        """Dim overnight — later on Fri/Sat/Sun nights."""
        now = datetime.datetime.now()
        start = WEEKEND_DIM if now.isoweekday() in (5, 6, 7) else WEEKDAY_DIM
        dimmed = now.time() > start or now.time() < DIM_END
        self.matrix.brightness = DIM_BRIGHTNESS if dimmed else FULL_BRIGHTNESS


def main():
    MetroDisplay().process()


if __name__ == "__main__":
    main()

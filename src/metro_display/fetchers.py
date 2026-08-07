"""Background polling for the data sources.

One generic thread class serves every source. Sources that need setup
express it as a factory: a callable run once on the thread that returns
the actual fetch function. A factory that raises is a permanent failure
— the error flag is set and the thread exits rather than retrying
forever — so factories should only raise for setup that truly cannot
succeed later (a malformed env var, say). Setup that depends on the
network being reachable (resolving station coordinates, say) must NOT
happen in the factory body: at boot, the network may not be up yet, and
a factory failure there would permanently kill the thread with no
retry. Instead, resolve such things lazily inside the returned fetch
closure (caching the result once it succeeds) so a coords failure is
just an ordinary transient fetch failure that the poll loop retries on
its normal interval. See `_flights_factory` and `_weather_factory`.
"""
import os
import threading
import time
from collections import namedtuple

from . import flights, golf, news, sports, stocks, trains, weather
from .store import DataStore


class PollingFetcher(threading.Thread):
    """Polls one source on a fixed interval and writes into its SourceState.

    A fetch that raises flags the error and preserves the last good value;
    the next successful poll clears the flag.
    """

    def __init__(self, name, state, factory, interval):
        super().__init__(daemon=True)
        self._name = name
        self._state = state
        self._factory = factory
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            fetch = self._factory()
        except Exception as e:
            print(f"{self._name}: setup failed, not polling: {e}")
            self._state.set_error()
            return

        while not self._stop_event.is_set():
            try:
                self._state.set(fetch())
            except Exception as e:
                print(f"{self._name}: {e}")
                self._state.set_error()
            self._stop_event.wait(self._interval)


WEATHER_INTERVAL = 120
POLLEN_INTERVAL = 21600  # 6h — pollen barely moves; weather polls far faster
FLIGHT_RADIUS_DEFAULT = 10

Source = namedtuple("Source", "name default factory interval")


def _simple(fetch):
    """Adapt a zero-arg fetch function to the factory protocol."""
    return lambda: fetch


def _flights_factory():
    """Prefers FLIGHT_LAT/FLIGHT_LON (reading env vars cannot fail, so this
    stays eager); otherwise falls back to the station lookup, resolved
    lazily on first fetch and cached, so a coords failure at boot (network
    not up yet) is an ordinary retryable poll failure rather than a
    permanent one."""
    radius = int(os.environ.get("FLIGHT_RADIUS_NM", FLIGHT_RADIUS_DEFAULT))
    state = {"coords": _env_flight_coords()}

    def fetch():
        if state["coords"] is None:
            state["coords"] = trains.get_station_coords()
        return flights.get_nearby(state["coords"], radius)

    return fetch


def _env_flight_coords():
    lat = os.environ.get("FLIGHT_LAT")
    lon = os.environ.get("FLIGHT_LON")
    if lat and lon:
        return [float(lat), float(lon)]
    return None


def _weather_factory(pollen_interval=POLLEN_INTERVAL):
    """Resolves station coords lazily on first fetch and caches them, then
    polls weather on the normal interval while refreshing pollen on a much
    slower cadence. Resolving lazily (rather than in the factory body)
    means a coords failure at boot is an ordinary retryable poll failure
    instead of permanently killing the thread. A pollen failure keeps the
    last known value rather than dropping the field."""
    state = {"coords": None, "pollen": None, "next_pollen": 0.0}

    def fetch():
        if state["coords"] is None:
            state["coords"] = trains.get_station_coords()
        coords = state["coords"]

        now = time.monotonic()
        if now >= state["next_pollen"]:
            try:
                pollen = weather.get_pollen(coords)
                if pollen is not None:
                    state["pollen"] = pollen
            except Exception as e:
                print(f"weather: pollen refresh failed: {e}")
            state["next_pollen"] = now + pollen_interval

        result = weather.get_weather(coords)
        if state["pollen"] is not None:
            result = dict(result, pollen=state["pollen"])
        return result

    return fetch


SOURCES = (
    Source("trains",  [],   _simple(trains.get_predictions),  10),
    Source("weather", None, _weather_factory,                 WEATHER_INTERVAL),
    Source("news",    "",   _simple(news.get_news),           18000),
    Source("flights", [],   _flights_factory,                 30),
    Source("stocks",  [],   _simple(stocks.get_indices),      300),
    Source("sports",  [],   _simple(sports.get_active_teams), 60),
    Source("golf",    {},   _simple(golf.get_leaderboard),    120),
)


def build_store():
    """A DataStore with one SourceState per registered source."""
    return DataStore({s.name: s.default for s in SOURCES})


def start_all(store):
    """Start one daemon PollingFetcher per source. Returns them so the
    caller can stop them; the display never does, but tests do."""
    fetchers = [
        PollingFetcher(s.name, store[s.name], s.factory, s.interval) for s in SOURCES
    ]
    for fetcher in fetchers:
        fetcher.start()
    return fetchers

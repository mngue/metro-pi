# tests/test_fetchers.py
import threading
import time
from unittest.mock import patch

from metro_display.fetchers import PollingFetcher
from metro_display.store import SourceState


def _run_once(fetcher):
    """Start the fetcher, let one poll land, then stop it."""
    done = threading.Event()
    fetcher.start()
    done.wait(0.05)
    fetcher.stop()
    fetcher.join(timeout=1.0)


def test_stores_fetch_result():
    state = SourceState([])
    fetcher = PollingFetcher("trains", state, lambda: (lambda: [{"line": "RD"}]), interval=0.01)
    _run_once(fetcher)
    assert state.get() == ([{"line": "RD"}], False)


def test_fetch_exception_sets_error_and_preserves_stale_data():
    state = SourceState([])
    state.set([{"line": "BL"}])

    def factory():
        def fetch():
            raise RuntimeError("timeout")
        return fetch

    fetcher = PollingFetcher("trains", state, factory, interval=0.01)
    _run_once(fetcher)
    value, error = state.get()
    assert value == [{"line": "BL"}]
    assert error is True


def test_recovery_clears_the_error_flag():
    state = SourceState([])
    calls = []

    def factory():
        def fetch():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("first call fails")
            return ["ok"]
        return fetch

    fetcher = PollingFetcher("trains", state, factory, interval=0.01)
    fetcher.start()
    for _ in range(100):
        if state.get() == (["ok"], False):
            break
        threading.Event().wait(0.01)
    fetcher.stop()
    fetcher.join(timeout=1.0)
    assert state.get() == (["ok"], False)


def test_setup_failure_sets_error_and_stops_the_thread():
    state = SourceState([])

    def factory():
        raise RuntimeError("could not resolve coords")

    fetcher = PollingFetcher("flights", state, factory, interval=0.01)
    fetcher.start()
    fetcher.join(timeout=1.0)
    assert fetcher.is_alive() is False
    assert state.get() == ([], True)


def test_stop_terminates_the_thread_promptly():
    """.stop() must wake the thread mid-wait, not merely set a flag it

    checks at its next natural wakeup. A long interval (30s) makes this
    unambiguous: an interruptible wait (Event.wait) exits immediately, a
    plain sleep-based wait would still be sleeping when the join times out.
    """
    state = SourceState([])
    fetcher = PollingFetcher("trains", state, lambda: (lambda: ["data"]), interval=30)
    fetcher.start()
    threading.Event().wait(0.05)  # let one poll land
    fetcher.stop()
    fetcher.join(timeout=1.0)
    assert fetcher.is_alive() is False


def test_factory_is_called_once_not_per_poll():
    state = SourceState([])
    setups = []

    def factory():
        setups.append(1)
        return lambda: ["data"]

    fetcher = PollingFetcher("trains", state, factory, interval=0.001)
    fetcher.start()
    threading.Event().wait(0.05)
    fetcher.stop()
    fetcher.join(timeout=1.0)
    assert len(setups) == 1


from metro_display.fetchers import SOURCES, build_store, start_all


def test_registry_covers_all_seven_sources():
    assert {s.name for s in SOURCES} == {
        "trains", "weather", "news", "flights", "stocks", "sports", "golf",
    }


def test_registry_intervals_match_source_cadence():
    intervals = {s.name: s.interval for s in SOURCES}
    assert intervals["trains"] == 10
    assert intervals["weather"] == 120
    assert intervals["news"] == 18000
    assert intervals["flights"] == 30
    assert intervals["stocks"] == 300
    assert intervals["sports"] == 60
    assert intervals["golf"] == 120


def test_build_store_creates_a_state_per_source_with_its_default():
    store = build_store()
    assert store.trains.get() == ([], False)
    assert store.weather.get() == (None, False)
    assert store.news.get() == ("", False)
    assert store.flights.get() == ([], False)
    assert store.stocks.get() == ([], False)
    assert store.sports.get() == ([], False)
    assert store.golf.get() == ({}, False)


def test_start_all_returns_one_running_fetcher_per_source():
    """start_all must start one running daemon PollingFetcher per
    registered source, without ever touching the network.

    The real SOURCES factories for trains/news/stocks/sports/golf are
    built with `_simple`, which captures the live fetch function
    (trains.get_predictions, etc.) as a plain value when fetchers.py is
    first imported — long before any test runs. Patching
    `metro_display.trains.get_predictions` and friends afterwards has no
    effect on that already-captured reference (confirmed by hand: it
    still fires a real HTTP call), so the only reliable way to keep this
    test hermetic is to swap out the SOURCES registry that start_all
    reads, not the individual source functions. requests.get is also
    guarded so any real network path that slipped through fails loudly
    instead of quietly succeeding against the internet.
    """
    calls = []

    def _stub_factory():
        def fetch():
            calls.append(1)
            return ["stub"]
        return fetch

    # Same names/intervals as the real registry (so "one fetcher per
    # source" stays a meaningful assertion) but a network-free factory.
    stub_sources = tuple(s._replace(factory=_stub_factory) for s in SOURCES)

    store = build_store()
    with patch("metro_display.fetchers.SOURCES", stub_sources):
        with patch("requests.get", side_effect=AssertionError("unexpected network call")):
            fetchers = start_all(store)
            try:
                assert len(fetchers) == len(SOURCES)
                assert all(f.daemon for f in fetchers)
                assert all(f.is_alive() for f in fetchers)

                # Every fetcher must actually be polling, not just
                # "started": PollingFetcher.run() calls fetch() once
                # immediately, before its first interval wait.
                deadline = time.monotonic() + 1.0
                while len(calls) < len(fetchers) and time.monotonic() < deadline:
                    threading.Event().wait(0.01)
                assert len(calls) >= len(fetchers)
            finally:
                for f in fetchers:
                    f.stop()
                for f in fetchers:
                    f.join(timeout=1.0)
                assert all(f.is_alive() is False for f in fetchers)


def test_flights_factory_prefers_env_coords_over_station(monkeypatch):
    monkeypatch.setenv("FLIGHT_LAT", "38.5")
    monkeypatch.setenv("FLIGHT_LON", "-77.5")
    source = next(s for s in SOURCES if s.name == "flights")
    with patch("metro_display.flights.get_nearby", return_value=[]) as mock_nearby:
        fetch = source.factory()
        fetch()
    assert mock_nearby.call_args[0][0] == [38.5, -77.5]


def test_weather_factory_resolves_station_coords_once(monkeypatch):
    source = next(s for s in SOURCES if s.name == "weather")
    with patch("metro_display.trains.get_station_coords", return_value=[38.9, -77.0]) as mock_coords:
        with patch("metro_display.weather.get_weather", return_value={"temp": 70}):
            with patch("metro_display.weather.get_pollen", return_value="LOW"):
                fetch = source.factory()
                fetch()
                fetch()
    assert mock_coords.call_count == 1


def test_weather_fetch_attaches_pollen_and_reuses_it_between_refreshes():
    source = next(s for s in SOURCES if s.name == "weather")
    with patch("metro_display.trains.get_station_coords", return_value=[38.9, -77.0]):
        with patch("metro_display.weather.get_weather", return_value={"temp": 70}):
            with patch("metro_display.weather.get_pollen", return_value="HIGH") as mock_pollen:
                fetch = source.factory()
                first = fetch()
                second = fetch()
    assert first["pollen"] == "HIGH"
    assert second["pollen"] == "HIGH"
    assert mock_pollen.call_count == 1  # 6h cadence, not once per weather poll


def test_weather_fetch_survives_pollen_failure_and_keeps_stale_pollen():
    source = next(s for s in SOURCES if s.name == "weather")
    pollen_results = ["MODERATE", Exception("pollen down")]

    def pollen_side_effect(_coords):
        result = pollen_results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    with patch("metro_display.trains.get_station_coords", return_value=[38.9, -77.0]):
        with patch("metro_display.weather.get_weather", return_value={"temp": 70}):
            with patch("metro_display.weather.get_pollen", side_effect=pollen_side_effect):
                fetch = source.factory(pollen_interval=0)
                first = fetch()
                second = fetch()
    assert first["pollen"] == "MODERATE"
    assert second["pollen"] == "MODERATE"  # stale value preserved


def test_weather_factory_coords_failure_does_not_raise_from_factory_body():
    """The factory body itself must never touch the network: it must return
    without resolving anything, so PollingFetcher.run() never sees the
    factory raise and never treats a boot-time coords outage as permanent."""
    source = next(s for s in SOURCES if s.name == "weather")
    with patch(
        "metro_display.trains.get_station_coords",
        side_effect=RuntimeError("network not up yet"),
    ):
        fetch = source.factory()  # must not raise
    assert callable(fetch)


def test_weather_fetch_survives_first_coords_failure_and_retries_on_next_poll():
    """Reproduces the boot race from F1: the first coords lookup fails
    (network not up yet), which must surface as an ordinary transient fetch
    failure — not kill the thread — and a later attempt must succeed and
    resume normal polling."""
    source = next(s for s in SOURCES if s.name == "weather")
    coords_calls = []

    def coords_side_effect():
        coords_calls.append(1)
        if len(coords_calls) == 1:
            raise RuntimeError("network not up yet")
        return [38.9, -77.0]

    with patch("metro_display.trains.get_station_coords", side_effect=coords_side_effect):
        with patch("metro_display.weather.get_weather", return_value={"temp": 70}):
            with patch("metro_display.weather.get_pollen", return_value=None):
                state = SourceState(None)
                fetcher = PollingFetcher("weather", state, source.factory, interval=0.01)
                fetcher.start()
                for _ in range(200):
                    if state.get() == ({"temp": 70}, False):
                        break
                    threading.Event().wait(0.01)
                assert fetcher.is_alive()  # first failure did not kill the thread
                fetcher.stop()
                fetcher.join(timeout=1.0)

    assert state.get() == ({"temp": 70}, False)
    assert len(coords_calls) >= 2  # the failed lookup was retried, not fatal


def test_flights_factory_survives_first_coords_failure_and_retries_on_next_poll(monkeypatch):
    """Same boot-race scenario as weather, for the flights fetcher — the
    other thread F1 identified as permanently killable."""
    monkeypatch.delenv("FLIGHT_LAT", raising=False)
    monkeypatch.delenv("FLIGHT_LON", raising=False)
    source = next(s for s in SOURCES if s.name == "flights")
    coords_calls = []

    def coords_side_effect():
        coords_calls.append(1)
        if len(coords_calls) == 1:
            raise RuntimeError("network not up yet")
        return [38.9, -77.0]

    with patch("metro_display.trains.get_station_coords", side_effect=coords_side_effect):
        with patch(
            "metro_display.flights.get_nearby", return_value=[{"callsign": "AA1"}]
        ):
            state = SourceState([])
            fetcher = PollingFetcher("flights", state, source.factory, interval=0.01)
            fetcher.start()
            for _ in range(200):
                if state.get() == ([{"callsign": "AA1"}], False):
                    break
                threading.Event().wait(0.01)
            assert fetcher.is_alive()  # first failure did not kill the thread
            fetcher.stop()
            fetcher.join(timeout=1.0)

    assert state.get() == ([{"callsign": "AA1"}], False)
    assert len(coords_calls) >= 2  # the failed lookup was retried, not fatal

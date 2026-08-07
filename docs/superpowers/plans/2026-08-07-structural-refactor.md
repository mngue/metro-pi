# Structural Refactor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Split `data_store.py` and `app.py` along single-responsibility lines, replacing seven state-method triplets, six thread subclasses, and five copies of the scroll state machine with one abstraction each.

**Architecture:** A `SourceState` object owns one source's value, error flag, and lock. A `DataStore` holds one per registered source, exposed by name. A single generic `PollingFetcher` thread replaces all six fetcher subclasses, driven by a registry of source descriptors. On the render side, a `Ticker` class owns the hold/scroll/wrap state machine, and `app.py` shrinks to wiring plus the frame loop while `theme.py`, `layout.py`, and `panels.py` take the constants and drawing.

**Tech Stack:** Python 3.9, `pytest`, `requests`, `python-dotenv`, `rgbmatrix` (Pi) / `RGBMatrixEmulator` (Mac dev).

## Global Constraints

- **Never import `rgbmatrix` or `RGBMatrixEmulator` in a data-layer module.** Those are Pi-only C++ extensions; the tests run on Mac. Display code reaches matrix APIs only through `metro_display/matrix_backend.py`.
- **`store.py` must not import any source module.** It stays dependency-free so the state layer is testable in isolation. The registry lives in `fetchers.py`.
- **Source modules must not import each other.** Cross-source composition (weather needing the station's coords) happens in `fetchers.py`, the data layer's composition root.
- **Empty is not failure.** Sources return empty values for legitimately empty results and raise only on fetch/parse failure. See the failure-semantics table in the spec.
- Run tests with `venv/bin/pytest`. A single test: `venv/bin/pytest tests/test_x.py::test_name -v`.
- Baseline before Task 1: **122 passing, 8 failing**. After Task 1 and every task thereafter: **0 failing**.
- Commit after every task. Each task must leave the suite green.

---

## File Structure

| File | Responsibility | Task |
|---|---|---|
| `src/metro_display/store.py` | **Create.** `SourceState`, `DataStore`. No source imports. | 2 |
| `src/metro_display/fetchers.py` | **Create.** `PollingFetcher`, `Source`, `SOURCES`, `build_store`, `start_all`. Data-layer composition root. | 3, 5 |
| `src/metro_display/data_store.py` | **Delete.** Replaced by the two above. | 5 |
| `src/metro_display/trains.py` etc. (7 files) | **Modify.** Class-of-staticmethods → module functions. Raise on failure. Call-time env reads. | 4 |
| `src/metro_display/ticker.py` | **Create.** `Ticker` scroll state machine. | 6 |
| `src/metro_display/theme.py` | **Create.** Colors, lazy fonts, rail colors, airline liveries, temp/humidity mapping. | 7 |
| `src/metro_display/layout.py` | **Create.** Y-coordinates and geometry constants. | 7 |
| `src/metro_display/panels.py` | **Create.** `draw_*` free functions over `(canvas, ...)`. | 7 |
| `src/metro_display/app.py` | **Modify.** 425 lines → ~90. Wiring + frame loop only. | 1, 8 |
| `AGENTS.md` | **Modify.** Rewrite for the seven-source architecture. | 9 |

---

### Task 1: Cleanup — dead code, committed swap file, stale tests

Pure deletion. No behavior change. Gets the suite green so later tasks have a trustworthy signal.

**Files:**
- Delete: `src/metro_display/.no_alert_animation.py.swp`
- Modify: `.gitignore`
- Modify: `src/metro_display/app.py` (remove `_draw_closed`, `closed_font`)
- Modify: `tests/test_no_alert_animation.py` (remove 8 stale tests)

**Interfaces:**
- Consumes: nothing.
- Produces: a green baseline (130 tests collected → 122 pass, 0 fail after 8 deletions).

- [ ] **Step 1: Remove the committed vim swap file and ignore the pattern**

```bash
git rm --cached src/metro_display/.no_alert_animation.py.swp
rm -f src/metro_display/.no_alert_animation.py.swp
```

Append to `.gitignore`:

```
*.swp
*.swo
```

- [ ] **Step 2: Delete the dead `_draw_closed` method and its font**

In `src/metro_display/app.py`, delete the entire `_draw_closed` method (currently lines 372-393) and the `closed_font` definition:

```python
closed_font = graphics.Font()
closed_font.LoadFont(_font_path("9x15.bdf"))
```

Verify nothing else references either:

```bash
grep -rn "_draw_closed\|closed_font" src/ tests/
```

Expected: no output.

- [ ] **Step 3: Delete the 8 stale animation tests**

`tests/test_no_alert_animation.py` has 13 tests. Delete exactly these 8 — they assert animation art that was intentionally removed (sleeping-cat frames, a 4-position walk cycle, row y=24):

- `test_cat_animation_walks_right_to_left_across_alert_row`
- `test_cat_head_has_pointed_ears_with_clear_gap_from_weather`
- `test_cat_animation_reads_as_cat_not_fish`
- `test_cat_tail_points_up_and_flicks_slightly`
- `test_cat_walk_uses_four_leg_positions`
- `test_sleeping_cat_stays_centered_and_cycles_zzz`
- `test_sleeping_cat_uses_four_breathing_frames`
- `test_sleeping_cat_is_large_face_with_closed_eyes`

Keep these 5: `test_animation_from_env_defaults_to_cat`, `test_alert_cat_is_mirrored_to_face_scroll_direction`, `test_alert_cat_strip_layout_places_text_between_two_cats`, `test_weather_animation_cycles_tiny_weather_icons`, `test_off_animation_draws_nothing`.

Also delete the `_bounds` helper if no surviving test references it:

```bash
grep -n "_bounds" tests/test_no_alert_animation.py
```

- [ ] **Step 4: Run the full suite**

Run: `venv/bin/pytest -q`
Expected: `122 passed`, zero failures.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "chore: remove dead code, committed swap file, and stale animation tests"
```

---

### Task 2: SourceState and DataStore

**Files:**
- Create: `src/metro_display/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `SourceState(default)` — `.get() -> (value, error_bool)`, `.set(value) -> None`, `.set_error() -> None`
  - `DataStore(defaults: dict)` — one `SourceState` per key, exposed as an attribute of that name; `__getitem__(name) -> SourceState`; `.names() -> tuple[str, ...]`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_store.py`:

```python
# tests/test_store.py
import threading
from metro_display.store import DataStore, SourceState


def test_source_state_default_has_no_error():
    state = SourceState([])
    assert state.get() == ([], False)


def test_set_stores_value_and_clears_error():
    state = SourceState([])
    state.set_error()
    state.set([1, 2])
    assert state.get() == ([1, 2], False)


def test_set_error_preserves_stale_value():
    state = SourceState(None)
    state.set({"temp": 72})
    state.set_error()
    value, error = state.get()
    assert value == {"temp": 72}
    assert error is True


def test_concurrent_reads_and_writes_do_not_corrupt():
    state = SourceState([])
    errors = []

    def writer():
        for i in range(500):
            state.set([i])

    def reader():
        for _ in range(500):
            value, _error = state.get()
            if not isinstance(value, list):
                errors.append(value)

    threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []


def test_data_store_exposes_each_source_by_name():
    store = DataStore({"trains": [], "weather": None})
    assert store.trains.get() == ([], False)
    assert store.weather.get() == (None, False)


def test_data_store_sources_are_independent():
    store = DataStore({"trains": [], "weather": None})
    store.trains.set_error()
    assert store.trains.get()[1] is True
    assert store.weather.get()[1] is False


def test_data_store_getitem_returns_same_state_as_attribute():
    store = DataStore({"trains": []})
    assert store["trains"] is store.trains


def test_data_store_names_lists_registered_sources():
    store = DataStore({"trains": [], "weather": None})
    assert set(store.names()) == {"trains", "weather"}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_store.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'metro_display.store'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/store.py`:

```python
"""Thread-safe shared state for the display's data sources.

No source-module imports live here — the state layer knows nothing about
where data comes from. The registry that names the sources lives in
fetchers.py.
"""
import threading


class SourceState:
    """One data source's value and error flag, guarded by one lock.

    `set` records a successful fetch and clears the error flag. `set_error`
    flags a failure while preserving the last good value, so the render loop
    keeps drawing stale data rather than blanking the panel.
    """

    def __init__(self, default):
        self._lock = threading.Lock()
        self._value = default
        self._error = False

    def get(self):
        """Returns (value, error_bool) in a single lock acquisition."""
        with self._lock:
            return self._value, self._error

    def set(self, value):
        with self._lock:
            self._value = value
            self._error = False

    def set_error(self):
        with self._lock:
            self._error = True


class DataStore:
    """Holds one SourceState per registered source, reachable by name:

        store.trains.get()      -> (data, error)
        store.weather.set(data)
        store.golf.set_error()

    Built from a {name: default_value} mapping so adding a source is one
    registry entry rather than a new lock, field, and three methods.
    """

    def __init__(self, defaults):
        self._states = {name: SourceState(default) for name, default in defaults.items()}
        for name, state in self._states.items():
            setattr(self, name, state)

    def __getitem__(self, name):
        return self._states[name]

    def names(self):
        return tuple(self._states)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_store.py -q`
Expected: `8 passed`

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/store.py tests/test_store.py
git commit -m "feat: add SourceState and DataStore to replace per-source state triplets"
```

---

### Task 3: PollingFetcher

The generic thread. Setup that can fail (coords resolution) runs inside `run()` via a factory, so a permanent setup failure flags the error and exits the thread instead of retrying forever.

**Files:**
- Create: `src/metro_display/fetchers.py`
- Test: `tests/test_fetchers.py`

**Interfaces:**
- Consumes: `SourceState` from Task 2.
- Produces: `PollingFetcher(name, state, factory, interval)` — `.start()` (inherited from `threading.Thread`), `.stop() -> None`. `factory` is a zero-arg callable returning the zero-arg fetch function.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_fetchers.py`:

```python
# tests/test_fetchers.py
import threading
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_fetchers.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'metro_display.fetchers'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/fetchers.py` with just the thread class for now (the registry lands in Task 5):

```python
"""Background polling for the data sources.

One generic thread class serves every source. Sources that need setup
(resolving station coordinates, say) express it as a factory: a callable
run once on the thread that returns the actual fetch function. A factory
that raises is a permanent failure — the error flag is set and the thread
exits rather than retrying forever.
"""
import threading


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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_fetchers.py -q`
Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/fetchers.py tests/test_fetchers.py
git commit -m "feat: add generic PollingFetcher to replace six thread subclasses"
```

---

### Task 4: Normalize the seven source modules

Each becomes plain module functions that raise on failure. This is where the error-flag bug gets fixed.

**Files:**
- Modify: `src/metro_display/trains.py`, `news.py`, `weather.py`, `flights.py`, `stocks.py`, `sports.py`, `golf.py`
- Modify: `tests/test_trains.py`, `test_news.py`, `test_weather.py`, `test_flights.py`, `test_stocks.py`, `test_sports.py`, `test_golf.py`

**Interfaces:**
- Consumes: nothing.
- Produces (all module-level functions, all raising on fetch/parse failure):
  - `trains.get_station_coords() -> [lat, lon]`
  - `trains.get_predictions() -> list[dict]` — keys `line`, `destination`, `arrival`
  - `news.get_news() -> str`
  - `weather.get_weather(coords) -> dict` — keys `temp`, `humidity`, `weather`, `alert`, `high`, `low`
  - `weather.get_pollen(coords) -> str | None` — `None` when the response carries no index values (not a failure)
  - `flights.get_nearby(coords, radius_nm) -> list[dict]`
  - `stocks.get_indices() -> list[dict]` — keys `label`, `pct_change`
  - `sports.get_active_teams() -> list[dict]`
  - `golf.get_leaderboard() -> dict` — `{}` when no active tournament (not a failure)

- [ ] **Step 1: Rewrite `trains.py`**

Drop the `Trains` class, read env at call time, let exceptions propagate:

```python
#!/usr/bin/env python
import os
import requests

BASE_URL = "https://api.wmata.com"
_TIMEOUT = 10


def _station_code():
    return os.environ.get("WMATA_STATION_CODE", "E02")


def _headers():
    return {"api_key": os.environ.get("WMATA_KEY")}


def get_station_coords():
    """Returns [lat, lon] for the configured station. Raises on failure."""
    response = requests.get(
        f"{BASE_URL}/Rail.svc/json/jStationInfo",
        params={"StationCode": _station_code()},
        headers=_headers(),
        timeout=_TIMEOUT,
    ).json()
    return [response["Lat"], response["Lon"]]


def get_predictions():
    """Returns [{line, destination, arrival}, ...]. Raises on failure.

    An empty list means no trains are predicted, which is not a failure.
    """
    response = requests.get(
        f"{BASE_URL}/StationPrediction.svc/json/GetPrediction/{_station_code()}",
        headers=_headers(),
        timeout=_TIMEOUT,
    ).json()
    return [
        {"line": t["Line"], "destination": t["Destination"], "arrival": t["Min"]}
        for t in response["Trains"]
        if t["Line"] not in ("No", "--")
    ]
```

- [ ] **Step 2: Update `tests/test_trains.py`**

Replace the class import and flip the two sentinel tests to expect a raise:

```python
# tests/test_trains.py
import pytest
from unittest.mock import patch
from metro_display import trains


def test_get_predictions_returns_line_code_not_color_object():
    mock_response = {
        'Trains': [
            {'Line': 'RD', 'DestinationName': 'Shady Grove', 'Destination': 'Shdy Gr', 'Min': '3'},
            {'Line': 'BL', 'DestinationName': 'Largo Town Center', 'Destination': 'Largo', 'Min': '6'},
            {'Line': 'No', 'DestinationName': 'No Passenger', 'Destination': 'No Psngr', 'Min': ''},
        ]
    }
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = trains.get_predictions()

    assert len(result) == 2  # 'No' line filtered out
    assert result[0] == {'line': 'RD', 'destination': 'Shdy Gr', 'arrival': '3'}
    assert result[1] == {'line': 'BL', 'destination': 'Largo', 'arrival': '6'}
    assert 'color' not in result[0]
    assert isinstance(result[0]['line'], str)


def test_get_predictions_raises_on_fetch_failure():
    with patch('metro_display.trains.requests.get', side_effect=Exception("timeout")):
        with pytest.raises(Exception, match="timeout"):
            trains.get_predictions()


def test_get_predictions_returns_empty_list_when_no_trains():
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = {'Trains': []}
        assert trains.get_predictions() == []


def test_get_station_coords_returns_lat_lon():
    mock_response = {'Lat': 38.897, 'Lon': -77.007, 'Name': 'Foggy Bottom'}
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        assert trains.get_station_coords() == [38.897, -77.007]


def test_get_station_coords_raises_on_fetch_failure():
    with patch('metro_display.trains.requests.get', side_effect=Exception("timeout")):
        with pytest.raises(Exception, match="timeout"):
            trains.get_station_coords()


def test_station_code_is_read_at_call_time(monkeypatch):
    monkeypatch.setenv("WMATA_STATION_CODE", "A01")
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = {'Trains': []}
        trains.get_predictions()
    assert "A01" in mock_get.call_args[0][0]
```

Run: `venv/bin/pytest tests/test_trains.py -q` → Expected: `6 passed`

- [ ] **Step 3: Rewrite `news.py` and its test**

```python
#!/usr/bin/env python
import os
import requests

API_URL = "https://newsapi.org/v2/top-headlines"
_TIMEOUT = 10


def get_news():
    """Returns headlines joined into one ticker string. Raises on failure."""
    response = requests.get(
        API_URL,
        params={"country": "us", "apiKey": os.environ.get("NEWS_KEY")},
        headers={"User-Agent": "curl/7.61.0"},
        timeout=_TIMEOUT,
    )
    return ". ".join(
        article["title"].encode("latin-1", "replace").decode("latin-1")
        for article in response.json()["articles"]
    )
```

In `tests/test_news.py`, change `from metro_display.news import News` to `from metro_display import news`, change `News.get_news()` to `news.get_news()`, and replace `test_get_news_returns_empty_string_on_exception` with:

```python
def test_get_news_raises_on_fetch_failure():
    with patch('metro_display.news.requests.get', side_effect=Exception("503")):
        with pytest.raises(Exception, match="503"):
            news.get_news()
```

Add `import pytest` at the top. Run: `venv/bin/pytest tests/test_news.py -q` → Expected: `2 passed`

- [ ] **Step 4: Rewrite `weather.py` and its test**

Drop the `Weather` class (it was instance-based but stateless). Keep `_parse_google_pollen` as-is.

```python
#!/usr/bin/env python
import os
import requests

WEATHER_URL = "https://api.openweathermap.org/data/3.0/onecall"
POLLEN_URL = "https://pollen.googleapis.com/v1/forecast:lookup"
_TIMEOUT = 10
_ALERT_CHARS = 200


def get_weather(coords):
    """Returns {temp, humidity, weather, alert, high, low}. Raises on failure."""
    response = requests.get(
        WEATHER_URL,
        params={
            "lat": coords[0],
            "lon": coords[1],
            "appid": os.environ.get("OPENWEATHER_KEY"),
            "units": "imperial",
            "exclude": "minutely,hourly",
        },
        timeout=_TIMEOUT,
    ).json()

    conditions = response["current"]["weather"]
    weather = ". ".join(item["description"] for item in conditions) if conditions else ""

    alerts = response.get("alerts", [])
    alert = ". ".join(
        f"{item['event']}: {_truncate(item['description'])}" for item in alerts
    ) if alerts else ""

    today = response.get("daily", [{}])[0]
    return {
        "temp": round(response["current"]["temp"]),
        "humidity": round(response["current"]["humidity"]),
        "weather": weather,
        "alert": alert,
        "high": round(today.get("temp", {}).get("max", 0)),
        "low": round(today.get("temp", {}).get("min", 0)),
    }


def get_pollen(coords):
    """Returns the highest pollen category as an uppercase string, or None
    when the response carries no index values. Raises on fetch failure."""
    response = requests.get(
        POLLEN_URL,
        params={
            "key": os.environ.get("POLLEN_KEY"),
            "location.latitude": coords[0],
            "location.longitude": coords[1],
            "days": 1,
        },
        timeout=_TIMEOUT,
    ).json()
    return _parse_google_pollen(response)


def _truncate(description):
    return description[:_ALERT_CHARS] + (description[_ALERT_CHARS:] and "..")


def _parse_google_pollen(response):
    daily_info = response.get("dailyInfo", [])
    if not daily_info:
        return None

    indexed_types = []
    for pollen_type in daily_info[0].get("pollenTypeInfo", []):
        index_info = pollen_type.get("indexInfo", {})
        value = index_info.get("value")
        category = index_info.get("category")
        if value is not None and category:
            indexed_types.append((value, category))

    if not indexed_types:
        return None

    _value, category = max(indexed_types, key=lambda item: item[0])
    return category.upper()
```

In `tests/test_weather.py`: change `from metro_display.weather import Weather` to `from metro_display import weather`, replace every `Weather().get_weather(` with `weather.get_weather(` and `Weather().get_pollen(` with `weather.get_pollen(`, add `import pytest`, and replace `test_get_weather_returns_none_on_exception` with:

```python
def test_get_weather_raises_on_fetch_failure():
    with patch('metro_display.weather.requests.get', side_effect=Exception("503")):
        with pytest.raises(Exception, match="503"):
            weather.get_weather([38.897, -77.007])
```

Note `test_get_pollen_returns_none_when_google_has_no_index_values` stays as-is — a response with no index values is legitimately empty, not a failure.

Run: `venv/bin/pytest tests/test_weather.py -q` → Expected: all pass.

- [ ] **Step 5: Rewrite `stocks.py` and its test**

The per-index loop already tolerates individual failures. Change only the all-failed case from `return None` to a raise:

```python
    if not results:
        raise RuntimeError("all indices failed to fetch")
    return results
```

Drop the `Stocks` class wrapper — make `get_indices()` a module function. Keep `INDICES`, `API_URL`, and `_HEADERS` as they are.

In `tests/test_stocks.py`: change `from metro_display.stocks import Stocks, INDICES` to `from metro_display.stocks import get_indices, INDICES`, replace `Stocks.get_indices()` with `get_indices()`, add `import pytest`, and replace `test_get_indices_returns_none_when_all_fail` with:

```python
def test_get_indices_raises_when_all_fail():
    with patch('metro_display.stocks.requests.get', side_effect=Exception("429")):
        with pytest.raises(RuntimeError, match="all indices failed"):
            get_indices()
```

Run: `venv/bin/pytest tests/test_stocks.py -q` → Expected: all pass.

- [ ] **Step 6: Rewrite `sports.py` and `golf.py` and their tests**

For `sports.py`: drop the `Sports` class, make `get_active_teams()` a module function. Its per-team `try/except` stays — one team's request failing should still just omit that team. `[]` (no live games) remains a success.

For `golf.py`: drop the `Golf` class, make `get_leaderboard()` a module function. **Remove the outer `try/except` so fetch failures raise**, but keep returning `{}` when `events` is empty — no tournament this week is legitimately empty:

```python
def get_leaderboard():
    """Returns {"tournament": str, "leaders": [...]} for the top TOP_N.
    Returns {} when there is no active tournament this week. Raises on
    fetch or parse failure."""
    response = requests.get(LEADERBOARD_URL, timeout=10).json()
    events = response.get("events", [])
    if not events:
        return {}
    event = events[0]
    competitors = sorted(event["competitions"][0]["competitors"], key=lambda c: c["order"])[:TOP_N]
    leaders = [
        {
            "position": c["order"],
            "name": _short_player_name(c["athlete"]["fullName"]),
            "score": c["score"],
        }
        for c in competitors
    ]
    return {"tournament": _shorten_name(event.get("name", "")), "leaders": leaders}
```

In the tests: swap class imports for module-function imports as in the prior steps. Keep `test_get_leaderboard_returns_empty_dict_when_no_active_tournament` and `..._on_missing_events_key` (legitimately empty). Replace `test_get_leaderboard_returns_empty_dict_on_exception` with:

```python
def test_get_leaderboard_raises_on_fetch_failure():
    with patch('metro_display.golf.requests.get', side_effect=Exception("503")):
        with pytest.raises(Exception, match="503"):
            get_leaderboard()
```

Keep `test_get_active_teams_skips_team_whose_request_fails` unchanged.

Run: `venv/bin/pytest tests/test_sports.py tests/test_golf.py -q` → Expected: all pass.

- [ ] **Step 7: Rewrite `flights.py` and its test**

Drop the `Flights` class; `get_nearby(coords, radius_nm)` becomes a module function. Remove the outer `try/except` so failures raise. `[]` (no aircraft overhead) remains a success. `compass_direction`, `haversine_miles`, and `format_altitude` are already module functions — leave them.

In `tests/test_flights.py`: change the import to pull `get_nearby` directly, replace `Flights.get_nearby(` with `get_nearby(`, add `import pytest`, and replace `test_get_nearby_returns_empty_list_on_exception` with:

```python
def test_get_nearby_raises_on_fetch_failure():
    with patch('metro_display.flights.requests.get', side_effect=Exception("timeout")):
        with pytest.raises(Exception, match="timeout"):
            get_nearby([38.897, -77.007], 10)
```

Run: `venv/bin/pytest tests/test_flights.py -q` → Expected: all pass.

- [ ] **Step 8: Verify no stale class references remain**

```bash
grep -rn "Trains\.\|News\.\|Weather()\|Flights\.\|Stocks\.\|Sports\.\|Golf\." src/ tests/
```

Expected: only hits inside `data_store.py`, which Task 5 deletes.

- [ ] **Step 9: Commit**

```bash
git add src/metro_display/ tests/
git commit -m "refactor: normalize source modules to functions that raise on failure

Classes holding only staticmethods become plain module functions, and env
vars move from import time to call time. Sources now raise on genuine fetch
failure instead of each returning its own sentinel ([], '', None, {}).

Fixes a real bug: trains, sports, and golf failures were recorded as
successful empty results, which cleared the error flag and wiped the last
good data instead of preserving it."
```

---

### Task 5: Source registry — wire it up and delete `data_store.py`

**Files:**
- Modify: `src/metro_display/fetchers.py` (add registry + builders)
- Delete: `src/metro_display/data_store.py`
- Delete: `tests/test_data_store.py` (replaced by `test_store.py`, `test_fetchers.py`, and the registry tests here)
- Modify: `tests/test_fetchers.py` (add registry tests)
- Modify: `src/metro_display/app.py` (swap imports)

**Interfaces:**
- Consumes: `PollingFetcher` (Task 3), `DataStore` (Task 2), the source functions (Task 4).
- Produces:
  - `Source` — namedtuple `(name, default, factory, interval)`
  - `SOURCES: tuple[Source, ...]` — the seven sources
  - `build_store() -> DataStore`
  - `start_all(store) -> list[PollingFetcher]`

- [ ] **Step 1: Write the failing registry tests**

Append to `tests/test_fetchers.py`:

```python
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
    store = build_store()
    fetchers = start_all(store)
    try:
        assert len(fetchers) == len(SOURCES)
        assert all(f.daemon for f in fetchers)
    finally:
        for f in fetchers:
            f.stop()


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
```

Add `from unittest.mock import patch` to the imports at the top of the file.

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_fetchers.py -q`
Expected: FAIL — `ImportError: cannot import name 'SOURCES'`

- [ ] **Step 3: Add the registry to `fetchers.py`**

First extend the imports at the **top** of the file so it reads:

```python
import os
import threading
import time
from collections import namedtuple

from . import flights, golf, news, sports, stocks, trains, weather
from .store import DataStore
```

Then append the registry below `PollingFetcher`:

```python
WEATHER_INTERVAL = 120
POLLEN_INTERVAL = 21600  # 6h — pollen barely moves; weather polls far faster
FLIGHT_RADIUS_DEFAULT = 10

Source = namedtuple("Source", "name default factory interval")


def _simple(fetch):
    """Adapt a zero-arg fetch function to the factory protocol."""
    return lambda: fetch


def _flights_factory():
    """Resolves coords once, then polls aircraft within the configured radius."""
    radius = int(os.environ.get("FLIGHT_RADIUS_NM", FLIGHT_RADIUS_DEFAULT))
    coords = _flight_coords()
    if not coords:
        raise RuntimeError("no coordinates available for flights")
    return lambda: flights.get_nearby(coords, radius)


def _flight_coords():
    lat = os.environ.get("FLIGHT_LAT")
    lon = os.environ.get("FLIGHT_LON")
    if lat and lon:
        return [float(lat), float(lon)]
    return trains.get_station_coords()


def _weather_factory(pollen_interval=POLLEN_INTERVAL):
    """Resolves station coords once, then polls weather on the normal
    interval while refreshing pollen on a much slower cadence. A pollen
    failure keeps the last known value rather than dropping the field."""
    coords = trains.get_station_coords()
    state = {"pollen": None, "next_pollen": 0.0}

    def fetch():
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_fetchers.py -q`
Expected: `13 passed`

- [ ] **Step 5: Point `app.py` at the new module and delete the old one**

In `src/metro_display/app.py`, replace the `data_store` import block (lines 12-21) with:

```python
from .fetchers import build_store, start_all
```

and replace the seven `XFetcher(data_store).start()` lines in `run()` with:

```python
        data_store = build_store()
        start_all(data_store)
```

Then update the seven read sites in `run()` from `data_store.get_trains()` to `data_store.trains.get()` (and likewise for weather, news, flights, stocks, sports, golf).

Delete the old files:

```bash
git rm src/metro_display/data_store.py tests/test_data_store.py
```

- [ ] **Step 6: Run the full suite**

Run: `venv/bin/pytest -q`
Expected: all pass, zero failures. Confirm `data_store` is gone:

```bash
grep -rn "data_store" src/ tests/
```

Expected: only local-variable uses inside `app.py`, no module imports.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "refactor: replace data_store.py with store.py and fetchers.py

Seven get/set/set_error triplets collapse to one SourceState per source,
and six near-identical thread subclasses collapse to one PollingFetcher
driven by a source registry. 384 lines become roughly 150."
```

---

### Task 6: Ticker

**Files:**
- Create: `src/metro_display/ticker.py`
- Test: `tests/test_ticker.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `Ticker(hold=2.0)` — `.x -> int` (integer draw position), `.advance(now, content_width, canvas_width, delta) -> bool` (True means it just wrapped and the caller should redraw at x=0 this frame), `.reset() -> None`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_ticker.py`:

```python
# tests/test_ticker.py
from metro_display.ticker import Ticker

CANVAS = 64
WIDE = 200      # wider than the canvas — scrolls
NARROW = 40     # narrower than the canvas — stays pinned


def test_starts_at_origin():
    assert Ticker().x == 0


def test_content_narrower_than_canvas_stays_pinned():
    ticker = Ticker()
    for step in range(10):
        ticker.advance(now=float(step), content_width=NARROW, canvas_width=CANVAS, delta=5.0)
        assert ticker.x == 0


def test_holds_at_origin_before_scrolling():
    ticker = Ticker(hold=2.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == 0
    ticker.advance(now=1.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == 0


def test_scrolls_left_after_the_hold_elapses():
    ticker = Ticker(hold=2.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    ticker.advance(now=2.5, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == -5


def test_keeps_scrolling_once_past_the_origin():
    ticker = Ticker(hold=2.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    ticker.advance(now=2.5, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    ticker.advance(now=2.6, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == -10


def test_wraps_and_reports_it_once_fully_off_screen():
    ticker = Ticker(hold=0.0)
    wrapped = False
    for step in range(100):
        wrapped = ticker.advance(
            now=float(step), content_width=WIDE, canvas_width=CANVAS, delta=10.0
        )
        if wrapped:
            break
    assert wrapped is True
    assert ticker.x == 0


def test_hold_restarts_after_a_wrap():
    ticker = Ticker(hold=2.0)
    for step in range(100):
        if ticker.advance(now=float(step), content_width=WIDE, canvas_width=CANVAS, delta=10.0):
            wrap_time = float(step)
            break
    ticker.advance(now=wrap_time + 0.5, content_width=WIDE, canvas_width=CANVAS, delta=10.0)
    assert ticker.x == 0  # still holding


def test_narrow_content_never_reports_a_wrap():
    ticker = Ticker(hold=0.0)
    results = [
        ticker.advance(now=float(s), content_width=NARROW, canvas_width=CANVAS, delta=10.0)
        for s in range(50)
    ]
    assert not any(results)


def test_reset_returns_to_origin_and_restarts_the_hold():
    ticker = Ticker(hold=2.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    ticker.advance(now=5.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x < 0
    ticker.reset()
    assert ticker.x == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_ticker.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'metro_display.ticker'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/ticker.py`:

```python
"""Horizontal scroll state for one ticker strip.

Every scrolling strip on the panel follows the same cycle: sit at the
origin for a beat so the start is readable, scroll left at the frame's
pixel delta, then snap back once the content has fully cleared the left
edge. Content narrower than the canvas never scrolls at all.
"""

DEFAULT_HOLD = 2.0


class Ticker:
    """Owns one strip's scroll position.

    Call `advance` once per frame after drawing at `x`. It returns True on
    the frame it wraps, so the caller can redraw at the origin immediately
    and avoid showing a blank frame.
    """

    def __init__(self, hold=DEFAULT_HOLD):
        self._hold = hold
        self._x = 0.0
        self._loop_start = None

    @property
    def x(self):
        """Integer draw position for this frame."""
        return int(self._x)

    def reset(self):
        self._x = 0.0
        self._loop_start = None

    def advance(self, now, content_width, canvas_width, delta):
        """Advance one frame. Returns True if the strip just wrapped."""
        if content_width <= canvas_width:
            self._x = 0.0
            return False

        if self._loop_start is None:
            self._loop_start = now

        # Hold at the origin so the first characters stay readable, then
        # scroll continuously once moving.
        if self._x >= 0:
            if now - self._loop_start >= self._hold:
                self._x -= delta
        else:
            self._x -= delta

        if int(self._x) + content_width < 0:
            self._x = 0.0
            self._loop_start = now
            return True
        return False
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_ticker.py -q`
Expected: `9 passed`

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/ticker.py tests/test_ticker.py
git commit -m "feat: add Ticker to replace five copies of the scroll state machine"
```

---

### Task 7: theme, layout, and panels

**Files:**
- Create: `tests/conftest.py`, `src/metro_display/theme.py`, `src/metro_display/layout.py`, `src/metro_display/panels.py`
- Test: `tests/test_theme.py`

**Interfaces:**
- Consumes: `graphics` from `matrix_backend`; `flight_strip_layout` from `flight_ticker`; `alert_cat_strip_layout`, `cat_animation_pixels`, `no_alert_animation_pixels`, `ALERT_ANIMATION_Y` from `no_alert_animation`.
- Produces:
  - `theme.RED`, `.PURPLE`, `.DATE`, `.ORANGE`, `.WHITE` — `graphics.Color`
  - `theme.RAIL_COLORS: dict[str, Color]`, `theme.AIRLINE_COLORS: dict[str, list]`, `theme.AIRLINE_DEFAULT: list`
  - `theme.temp_color(temp) -> Color`, `theme.humidity_color(humidity) -> Color`
  - `theme.fonts() -> Fonts` — namedtuple with `.body` (5x8) and `.small` (5x7); loaded once on first call
  - `layout.*` — the constants listed in Step 2
  - `panels.draw_time(canvas)`, `.draw_weather(canvas, weather)`, `.draw_headers(canvas)`, `.draw_trains(canvas, trains)`, `.draw_flights(canvas, flights, x) -> int`, `.draw_news(canvas, news, x) -> int`, `.draw_weather_ticker(canvas, weather, x) -> int`, `.draw_alert(canvas, alert, x, now) -> int`, `.draw_info(canvas, text, x) -> int`, `.draw_cat(canvas, animation, now)`

- [ ] **Step 1: Add `tests/conftest.py` to force the emulator backend**

This is required before any test can import a display module. `theme.py`
calls `graphics.Color(...)` at module scope, which reaches `matrix_backend`,
which imports the Pi-only `rgbmatrix` C++ extension unless
`METRO_DISPLAY_EMULATOR=1` is set **before** the import. pytest imports every
test module during collection, so the env var has to be set in `conftest.py`
— setting it at the top of an individual test file is too late if any other
module got there first.

There is no `conftest.py` today. Create `tests/conftest.py`:

```python
"""Suite-wide test setup.

rgbmatrix is a Pi-only C++ extension that does not exist on Mac, so any
module importing matrix_backend must resolve to RGBMatrixEmulator. This
env var has to be set before pytest imports the test modules, which is
why it lives here rather than in an individual test file.
"""
import os
import sys

import pytest

os.environ.setdefault("METRO_DISPLAY_EMULATOR", "1")


@pytest.fixture(autouse=True)
def _restore_matrix_backend():
    """test_matrix_backend.py deliberately reloads the backend against fake
    modules and pops it from sys.modules. Snapshot and restore it so a
    later test that imports it lazily gets the real emulator-backed module
    rather than the leftover fakes."""
    saved = sys.modules.get("metro_display.matrix_backend")
    yield
    if saved is not None:
        sys.modules["metro_display.matrix_backend"] = saved
    else:
        sys.modules.pop("metro_display.matrix_backend", None)
```

Run: `venv/bin/pytest -q`
Expected: still all passing — this changes nothing yet, it just makes the
next step possible.

- [ ] **Step 2: Write the failing theme tests**

Create `tests/test_theme.py`:

```python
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


def test_humidity_color_splits_at_55():
    assert theme.humidity_color(54) is not theme.humidity_color(55)
    assert theme.humidity_color(10) is theme.humidity_color(54)
    assert theme.humidity_color(55) is theme.humidity_color(99)


def test_rail_colors_cover_the_four_served_lines():
    assert set(theme.RAIL_COLORS) == {"GR", "YL", "RD", "BL"}


def test_airline_default_is_used_for_unknown_carriers():
    assert theme.AIRLINE_COLORS.get("ZZZ", theme.AIRLINE_DEFAULT) is theme.AIRLINE_DEFAULT


def test_regional_feeders_share_one_neutral_palette():
    regionals = ["RPA", "ENY", "JIA", "SKW", "GJS", "AWI"]
    palettes = {id(theme.AIRLINE_COLORS[code]) for code in regionals}
    assert len(palettes) == 1


def test_fonts_are_loaded_once_and_cached():
    assert theme.fonts() is theme.fonts()
```

- [ ] **Step 3: Create `layout.py`**

Every y-coordinate and geometry constant currently sitting as a bare literal in `app.py`:

```python
"""Panel geometry. The physical display is three 64x32 panels stacked
vertically via V-mapper, addressed as one 64x96 canvas.

Row map, top to bottom:
    0-15    clock/date (left) and temp/humidity (right)
    22      weather conditions ticker
    23-32   alert ticker / rotating info slot / cat animation
    39      news ticker
    48      train column headers
    49-88   up to five train rows
    88-94   flight ticker
"""

# Header block
DATE_Y = 6
TIME_Y = 14
TEMP_X, TEMP_Y = 44, 6
HUMIDITY_X, HUMIDITY_Y = 47, 14

# Tickers
WEATHER_Y = 22
INFO_Y = 30
NEWS_Y = 39

# Trains
HEADER_Y = 48
TRAIN_BASE_Y = 55
TRAIN_ROW_H = 8
MAX_TRAIN_ROWS = 5
LINE_BAR_X = (1, 2)          # two 1px columns forming the line-color bar
HEADER_LN_X = 1
HEADER_DEST_X = 15
HEADER_MIN_OFFSET = 15       # from the right edge

# Flight ticker
FLIGHT_TICKER_Y = 94         # text baseline
FLIGHT_CHIP_Y = 88           # top of the airline livery chip
FLIGHT_CHIP_H = 6            # chip height, matching glyph ink rows 88-93
FLIGHT_CHIP_W = 4

# Text metrics
CHAR_W = 5                   # both fonts are 5px wide, fixed

# Frame timing
SCROLL_PX_SEC = 30           # 1px per frame at TARGET_FPS
TARGET_FPS = SCROLL_PX_SEC
TICKER_HOLD = 2.0            # seconds a strip sits at the origin
DIM_CHECK_INTERVAL = 120.0
```

- [ ] **Step 4: Create `theme.py`**

Move the colors, rail colors, airline liveries, and temp/humidity mapping out of `app.py`. Fonts go behind a cached accessor so importing `theme` does not touch the filesystem:

```python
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
```

- [ ] **Step 5: Run the theme tests**

Run: `venv/bin/pytest tests/test_theme.py -q`
Expected: `7 passed`

- [ ] **Step 6: Create `panels.py`**

The `_draw_*` methods become free functions taking a canvas. They never needed `self` — they needed somewhere to draw.

```python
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
```

**Note the bug fix:** `draw_weather_ticker` uses `fonts().small` at `layout.WEATHER_Y` (22). The old code drew with `b_font`/y=22 but its hand-copied wrap-redraw used `body_font`/y=23. With one call site the mismatch cannot recur.

- [ ] **Step 7: Run the full suite**

Run: `venv/bin/pytest -q`
Expected: all pass. `app.py` still has its own copies of these constants at this point — that is fine; Task 8 removes them.

- [ ] **Step 8: Commit**

```bash
git add src/metro_display/theme.py src/metro_display/layout.py src/metro_display/panels.py tests/test_theme.py tests/conftest.py
git commit -m "refactor: extract theme, layout, and panels from app.py

Fonts now load lazily, so importing theme no longer touches the filesystem.
Collapses title_font/news_font/body_font, which were three handles on the
same 5x8 face, into one."
```

---

### Task 8: Thin `app.py`

**Files:**
- Modify: `src/metro_display/app.py` (425 lines → ~90)

**Interfaces:**
- Consumes: everything from Tasks 2-7.
- Produces: `MetroDisplay` (extends `Base`), `main()`.

- [ ] **Step 1: Rewrite `app.py`**

Replace the entire file:

```python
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

                trains, _ = store.trains.get()
                weather, _ = store.weather.get()
                news, _ = store.news.get()
                flights, _ = store.flights.get()

                if weather is not None:
                    panels.draw_weather(self.canvas, weather)
                if trains:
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
                self._sleep_until_next_frame(now)

            except Exception as e:
                if now - last_error_log >= ERROR_LOG_INTERVAL:
                    last_error_log = now
                    print(f"render loop error: {e}")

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
        rotates through stocks, sports, golf, and the cat."""
        alert = weather.get("alert", "")
        if alert:
            self._scroll_alert(tickers["alert"], now, delta, alert)
            return previous_info

        tickers["alert"].reset()
        available = ["cat"] + [
            name for name in ("stocks", "sports", "golf") if store[name].get()[0]
        ]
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
```

Note `_scroll` passes `x` as the final positional argument, which matches every `panels.draw_*` ticker signature: `draw_news(canvas, news, x)`, `draw_flights(canvas, flights, x)`, `draw_weather_ticker(canvas, weather, x)`, `draw_info(canvas, text, x)`.

- [ ] **Step 2: Verify the file shrank and holds no stray constants**

```bash
wc -l src/metro_display/app.py
grep -n "graphics\.\|Color(\|LoadFont\|_font_path" src/metro_display/app.py
```

Expected: roughly 130 lines, and no output from the grep — all drawing and color work now lives in `panels.py` and `theme.py`.

- [ ] **Step 3: Run the full suite**

Run: `venv/bin/pytest -q`
Expected: all pass, zero failures.

- [ ] **Step 4: Verify it actually renders**

Run: `make run-local`

Open `http://localhost:8888/` and confirm:
- Clock, date, temp, and humidity in the header block.
- Train rows with colored line bars, headers above them.
- The news ticker scrolls, pauses at the start, and wraps cleanly.
- The weather ticker scrolls **without the one-frame jump on wrap** that the old code had.
- The flight ticker scrolls along the bottom with livery chips.
- The middle row rotates between the cat and the stocks/sports/golf slots.

Stop with Ctrl-C.

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/app.py
git commit -m "refactor: reduce app.py to wiring and the frame loop

425 lines to ~130. Five copies of the scroll state machine become one
_scroll helper over Ticker, which also fixes the weather ticker drawing
its wrap frame with the wrong font at the wrong baseline.

Render-loop errors are now rate-limited; a persistent fault previously
printed at 30fps."
```

---

### Task 9: Rewrite AGENTS.md

**Files:**
- Modify: `AGENTS.md` (`CLAUDE.md` is a symlink to it — do not edit separately)

**Interfaces:**
- Consumes: the final architecture from Tasks 1-8.
- Produces: docs matching the code.

- [ ] **Step 1: Verify the symlink before editing**

```bash
ls -la CLAUDE.md
```

Expected: `CLAUDE.md -> AGENTS.md`. Edit only `AGENTS.md`.

- [ ] **Step 2: Rewrite the Architecture section**

It currently documents three data sources and three threads. Replace it with content covering:

**The key constraint** (keep, unchanged): `rgbmatrix` is a Pi-only C++ extension unavailable on Mac. Data modules never import it; display code reaches matrix APIs only through `matrix_backend.py`, which selects real hardware by default and `RGBMatrixEmulator` when `METRO_DISPLAY_EMULATOR=1`.

**Two-layer design:**

| Layer | Modules | Responsibility |
|---|---|---|
| Data | `trains` `weather` `news` `flights` `stocks` `sports` `golf` | Pure HTTP fetching. Plain dicts and lists out. No display concerns, no knowledge of each other. |
| State | `store.py` | `SourceState` (value + error + lock) and `DataStore` (one state per source, by name). Imports no source module. |
| Wiring | `fetchers.py` | `PollingFetcher`, the `SOURCES` registry, `build_store()`, `start_all()`. The data layer's composition root — the only place cross-source dependencies live. |
| Display | `app.py` `panels.py` `theme.py` `layout.py` `ticker.py` | Frame loop, drawing, colors/fonts, geometry, scroll state. |
| Pure logic | `info_rotation` `flight_ticker` `no_alert_animation` | Formatting and geometry with no I/O and no matrix imports. |

**The seven sources:**

| Source | Interval | Returns | Empty means |
|---|---|---|---|
| `trains` | 10s | `[{line, destination, arrival}]` | No trains predicted |
| `weather` | 120s | `{temp, humidity, weather, alert, high, low, pollen?}` | — (`None` until first fetch) |
| `news` | 5h | joined headline string | — |
| `flights` | 30s | `[{callsign, airline, altitude, direction, distance_mi}]` | No aircraft overhead |
| `stocks` | 300s | `[{label, pct_change}]` | — (raises when all indices fail) |
| `sports` | 60s | `[{code, status, opponent, score, period, clock}]` | No live games |
| `golf` | 120s | `{tournament, leaders}` | No tournament this week |

Pollen rides the weather fetcher on a separate 6-hour cadence, since it barely moves.

**Failure semantics** (this is the part most worth writing down):

> Sources **raise** on genuine fetch or parse failure. `PollingFetcher` catches, prints, and calls `set_error()`, which flags the error while **preserving the last good value** — so the panel keeps showing stale data rather than blanking. The next successful poll clears the flag.
>
> **Empty is not failure.** No live games, no tournament this week, and no aircraft overhead are legitimate empty results returned normally. Only a broken fetch raises. This distinction is what makes the error flag meaningful.
>
> A factory that raises during setup (unresolvable coordinates, say) is a permanent failure: the error flag is set and that thread exits rather than retrying forever.
>
> The render loop never draws error state. It reads only the data half of `get()` and keeps rendering the last good values. Check the process or service logs to see fetch failures.

**Adding a data source** — one registry entry:

```python
# 1. Write src/metro_display/mysource.py with a function that raises on failure.
# 2. Add one line to SOURCES in fetchers.py:
Source("mysource", default=[], factory=_simple(mysource.get_data), interval=60)
# 3. Read it in the render loop: store.mysource.get()
```

**Tickers** — every scrolling strip uses `Ticker`: hold at the origin for `TICKER_HOLD` seconds, scroll left at the frame delta, wrap once fully off-screen. `advance()` returns `True` on the wrap frame so the caller redraws at the origin immediately and no blank frame shows. Content narrower than the canvas never scrolls.

**Panel layout** — the physical display is three 64x32 panels stacked vertically via V-mapper, addressed as one 64x96 canvas. The row map lives in `layout.py`'s module docstring; keep the two in sync.

- [ ] **Step 3: Update the Commands section**

Add the single-test example pointing at a file that now exists (the current example references the deleted `tests/test_data_store.py`):

```bash
venv/bin/pytest tests/test_store.py::test_set_error_preserves_stale_value -v
```

- [ ] **Step 4: Update the Environment section**

Document the keys the code actually reads: `WMATA_KEY`, `OPENWEATHER_KEY`, `NEWS_KEY`, `POLLEN_KEY` (optional — pollen is simply omitted without it), `WMATA_STATION_CODE` (default `E02`), `FONTS_DIR`, `NO_ALERT_ANIMATION`, `FLIGHT_LAT`, `FLIGHT_LON`, `FLIGHT_RADIUS_NM`.

Note that `POLLEN_KEY` is missing from `.env.example` — add it there too.

Also record that env vars are now read at **call time**, so `load_dotenv()` ordering is no longer load-bearing.

- [ ] **Step 5: Verify the docs match the code**

```bash
grep -n "data_store\|TrainsFetcher\|WeatherFetcher\|NewsFetcher" AGENTS.md
```

Expected: no output — those names no longer exist.

- [ ] **Step 6: Run the full suite one final time**

Run: `venv/bin/pytest -q`
Expected: all pass, zero failures.

- [ ] **Step 7: Commit**

```bash
git add AGENTS.md .env.example
git commit -m "docs: rewrite architecture for the seven-source design

AGENTS.md documented three sources and three threads; there are seven of
each. Adds the source table, failure semantics, the ticker contract, and
how to add a source."
```

---

## Verification

After Task 9:

- [ ] `venv/bin/pytest -q` — all pass, zero failures.
- [ ] `make run-local` renders every region correctly in the emulator.
- [ ] `wc -l src/metro_display/*.py` — no file over ~200 lines.
- [ ] `grep -rn "rgbmatrix\|RGBMatrixEmulator" src/metro_display/{trains,weather,news,flights,stocks,sports,golf,store,fetchers}.py` returns nothing.

**Not verifiable in this environment:** rendering on real Pi hardware. The panel-level visual check on the physical display is the user's.

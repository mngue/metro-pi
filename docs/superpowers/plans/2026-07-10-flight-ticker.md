# Flight Ticker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a bottom-strip scrolling ticker of nearby aircraft (airline-colored dot + orange text) by freeing space via dropping one train row (6 → 5).

**Architecture:** Follows the existing two-layer design. A pure data module (`flights.py`) fetches from the adsb.fi free API and returns plain dicts. A pure geometry module (`flight_ticker.py`) lays out ticker segments (testable on Mac). `DataStore` + a new `FlightsFetcher` daemon thread feed the render loop. `app.py` draws the strip, reusing the established scroll pattern.

**Tech Stack:** Python 3, `requests`, `pytest`, `unittest.mock`, rgbmatrix `graphics` (Pi-only, kept out of tested code).

---

## File Structure

- **Create** `src/metro_display/flights.py` — HTTP fetch + pure data transforms (compass, distance, altitude, callsign/airline). No display imports. Returns `list[dict]`, `[]` on failure.
- **Create** `src/metro_display/flight_ticker.py` — pure ticker geometry/text: builds positioned segments from a flights list. No `graphics`/`rgbmatrix` imports.
- **Create** `tests/test_flights.py` — unit tests for `flights.py`.
- **Create** `tests/test_flight_ticker.py` — unit tests for `flight_ticker.py`.
- **Modify** `src/metro_display/data_store.py` — add flights slot + `FlightsFetcher`.
- **Modify** `tests/test_data_store.py` — add `FlightsFetcher` tests.
- **Modify** `src/metro_display/app.py` — 5 trains, `airline_colors`, `_draw_flights`, wire fetcher + scroll.
- **Modify** `.env.example` — flight config keys.
- **Modify** `README.md` — adsb.fi attribution.

Run tests with `make test` (which is `venv/bin/pytest`). Single test: `venv/bin/pytest tests/test_flights.py::test_name -v`.

---

## Task 1: Flight data module (`flights.py`)

**Files:**
- Create: `src/metro_display/flights.py`
- Test: `tests/test_flights.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_flights.py`:

```python
# tests/test_flights.py
from unittest.mock import patch
from metro_display.flights import (
    Flights,
    compass_direction,
    haversine_miles,
    format_altitude,
)


def test_compass_direction_maps_track_to_eight_points():
    assert compass_direction(0) == "N"
    assert compass_direction(45) == "NE"
    assert compass_direction(90) == "E"
    assert compass_direction(135) == "SE"
    assert compass_direction(180) == "S"
    assert compass_direction(225) == "SW"
    assert compass_direction(270) == "W"
    assert compass_direction(315) == "NW"
    assert compass_direction(360) == "N"
    assert compass_direction(20) == "N"    # inside first bucket
    assert compass_direction(23) == "NE"   # crossed 22.5 boundary


def test_compass_direction_returns_none_for_missing_track():
    assert compass_direction(None) is None


def test_format_altitude_handles_ground_and_numbers():
    assert format_altitude("ground") == "GND"
    assert format_altitude(35000) == "35000"
    assert format_altitude(4500.0) == "4500"


def test_haversine_zero_distance():
    assert haversine_miles(38.90, -77.04, 38.90, -77.04) == 0


def test_haversine_one_degree_latitude_is_about_69_miles():
    d = haversine_miles(38.0, -77.0, 39.0, -77.0)
    assert 68 < d < 70


def test_get_nearby_parses_sorts_and_caps():
    mock_response = {
        "ac": [
            {"hex": "a1", "flight": "UAL245 ", "alt_baro": 35000, "track": 225,
             "lat": 38.95, "lon": -77.04},
            {"hex": "b2", "flight": "DAL88  ", "alt_baro": 12000, "track": 45,
             "lat": 38.99, "lon": -77.04},
            {"hex": "c3", "flight": "", "alt_baro": "ground", "track": 0,
             "lat": 38.90, "lon": -77.04},
        ]
    }
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Flights.get_nearby([38.90, -77.04], 15)

    # nearest-first: c3 (same point) < a1 < b2
    assert [f["callsign"] for f in result] == ["c3", "UAL245", "DAL88"]
    # blank callsign falls back to hex, non-alpha prefix -> airline None
    assert result[0] == {"callsign": "c3", "airline": None,
                         "altitude": "GND", "direction": "N",
                         "distance_mi": result[0]["distance_mi"]}
    assert result[0]["distance_mi"] == 0
    # airline is the 3-letter alpha prefix
    assert result[1]["airline"] == "UAL"
    assert result[1]["altitude"] == "35000"
    assert result[1]["direction"] == "SW"


def test_get_nearby_caps_at_eight():
    ac = [
        {"hex": f"h{i}", "flight": f"UAL{i} ", "alt_baro": 30000, "track": 90,
         "lat": 38.90 + i * 0.01, "lon": -77.04}
        for i in range(12)
    ]
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = {"ac": ac}
        result = Flights.get_nearby([38.90, -77.04], 50)
    assert len(result) == 8


def test_get_nearby_returns_empty_list_on_exception():
    with patch("metro_display.flights.requests.get", side_effect=Exception("timeout")):
        result = Flights.get_nearby([38.90, -77.04], 15)
    assert result == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_flights.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'metro_display.flights'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/flights.py`:

```python
#!/usr/bin/env python
import math
import requests

API_URL = "https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{dist}"
MAX_AIRCRAFT = 8
_EARTH_RADIUS_MI = 3958.8
_COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def compass_direction(track):
    """Map a heading in degrees to an 8-point compass string, or None."""
    if track is None:
        return None
    index = int((float(track) % 360) / 45 + 0.5) % 8
    return _COMPASS[index]


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in statute miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return _EARTH_RADIUS_MI * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def format_altitude(alt_baro):
    """adsb.fi alt_baro is feet as int, or the string 'ground'."""
    if isinstance(alt_baro, str) and alt_baro.lower() == "ground":
        return "GND"
    return str(int(alt_baro))


class Flights:
    @staticmethod
    def get_nearby(coords, radius_nm):
        """Return nearest-first list of nearby aircraft dicts, [] on failure.

        coords is [lat, lon]. Each dict: callsign, airline, altitude,
        direction, distance_mi.
        """
        try:
            home_lat, home_lon = coords[0], coords[1]
            url = API_URL.format(lat=home_lat, lon=home_lon, dist=radius_nm)
            response = requests.get(url, timeout=10).json()
            flights = []
            for ac in response.get("ac", []):
                callsign = (ac.get("flight") or "").strip() or ac.get("hex", "")
                prefix = callsign[:3]
                airline = prefix if len(prefix) == 3 and prefix.isalpha() else None
                lat, lon = ac.get("lat"), ac.get("lon")
                if lat is None or lon is None:
                    continue
                flights.append({
                    "callsign": callsign,
                    "airline": airline,
                    "altitude": format_altitude(ac.get("alt_baro", 0)),
                    "direction": compass_direction(ac.get("track")),
                    "distance_mi": haversine_miles(home_lat, home_lon, lat, lon),
                })
            flights.sort(key=lambda f: f["distance_mi"])
            return flights[:MAX_AIRCRAFT]
        except Exception as e:
            print(e)
            return []
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_flights.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/flights.py tests/test_flights.py
git commit -m "feat: add flights data module (adsb.fi nearby aircraft)"
```

---

## Task 2: Ticker geometry module (`flight_ticker.py`)

Pure layout: converts a flights list into positioned segments the renderer draws. Assumes the fixed 5px-wide body font (`app.py` already assumes 5px/char).

**Files:**
- Create: `src/metro_display/flight_ticker.py`
- Test: `tests/test_flight_ticker.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_flight_ticker.py`:

```python
# tests/test_flight_ticker.py
from metro_display.flight_ticker import (
    format_flight_entry,
    flight_strip_layout,
    EMPTY_TEXT,
    CHAR_W,
    DOT_WIDTH,
    ENTRY_GAP,
)


def _flight(callsign="UAL245", airline="UAL", altitude="35000", direction="SW"):
    return {"callsign": callsign, "airline": airline,
            "altitude": altitude, "direction": direction, "distance_mi": 1.0}


def test_format_flight_entry_compact():
    assert format_flight_entry(_flight()) == "UAL245 35000ft SW"


def test_format_flight_entry_omits_missing_direction():
    assert format_flight_entry(_flight(direction=None)) == "UAL245 35000ft"


def test_layout_empty_shows_no_flights_message():
    layout = flight_strip_layout([], 0)
    seg = layout["segments"][0]
    assert seg["text"] == EMPTY_TEXT
    assert seg["has_dot"] is False
    assert layout["total_width"] == len(EMPTY_TEXT) * CHAR_W


def test_layout_positions_dot_before_text():
    layout = flight_strip_layout([_flight()], 10)
    seg = layout["segments"][0]
    assert seg["has_dot"] is True
    assert seg["airline"] == "UAL"
    assert seg["dot_x"] == 10
    assert seg["text_x"] == 10 + DOT_WIDTH


def test_layout_two_flights_are_spaced_by_gap():
    a, b = _flight(callsign="AAA1"), _flight(callsign="BBB2")
    layout = flight_strip_layout([a, b], 0)
    seg_a, seg_b = layout["segments"]
    text_a = format_flight_entry(a)
    expected_b_dot = DOT_WIDTH + len(text_a) * CHAR_W + ENTRY_GAP
    assert seg_a["dot_x"] == 0
    assert seg_b["dot_x"] == expected_b_dot
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_flight_ticker.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'metro_display.flight_ticker'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/flight_ticker.py`:

```python
"""Pure geometry for the bottom flight ticker. No display/rgbmatrix imports."""

CHAR_W = 5          # body font is 5px wide fixed
DOT_WIDTH = 4       # 3px airline dot + 1px gap before text
ENTRY_GAP = 5       # blank space between flight entries
EMPTY_TEXT = "No flights overhead"


def format_flight_entry(flight):
    """Compact 'CALLSIGN ALTITUDEft DIR', dropping DIR when unknown."""
    text = f"{flight['callsign']} {flight['altitude']}ft"
    if flight.get("direction"):
        text += f" {flight['direction']}"
    return text


def _entries(flights):
    """List of (airline, text, has_dot). Empty flights -> the idle message."""
    if not flights:
        return [(None, EMPTY_TEXT, False)]
    return [(f["airline"], format_flight_entry(f), True) for f in flights]


def flight_strip_layout(flights, x_pos):
    """Return {'segments': [...], 'total_width': int}.

    Each segment: {airline, has_dot, dot_x, text_x, text}. x positions are
    offset by x_pos so the caller can scroll the whole strip.
    """
    segments = []
    cursor = x_pos
    for airline, text, has_dot in _entries(flights):
        text_x = cursor + (DOT_WIDTH if has_dot else 0)
        segments.append({
            "airline": airline,
            "has_dot": has_dot,
            "dot_x": cursor if has_dot else None,
            "text_x": text_x,
            "text": text,
        })
        cursor = text_x + len(text) * CHAR_W + ENTRY_GAP
    total_width = (cursor - x_pos - ENTRY_GAP) if segments else 0
    return {"segments": segments, "total_width": total_width}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_flight_ticker.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/flight_ticker.py tests/test_flight_ticker.py
git commit -m "feat: add pure flight ticker layout module"
```

---

## Task 3: DataStore slot + FlightsFetcher

**Files:**
- Modify: `src/metro_display/data_store.py`
- Test: `tests/test_data_store.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_data_store.py`:

```python
# --- Flights ---

def test_get_flights_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_flights()
    assert data == []
    assert error == False


def test_set_flights_stores_data_and_clears_error():
    ds = DataStore()
    flights = [{'callsign': 'UAL245', 'airline': 'UAL',
                'altitude': '35000', 'direction': 'SW', 'distance_mi': 1.0}]
    ds.set_flights_error()
    ds.set_flights(flights)
    data, error = ds.get_flights()
    assert data == flights
    assert error == False


def test_set_flights_error_preserves_stale_data():
    ds = DataStore()
    flights = [{'callsign': 'UAL245', 'airline': 'UAL',
                'altitude': '35000', 'direction': 'SW', 'distance_mi': 1.0}]
    ds.set_flights(flights)
    ds.set_flights_error()
    data, error = ds.get_flights()
    assert data == flights
    assert error == True


def test_flights_fetcher_stores_result_on_success():
    ds = DataStore()
    coords = [38.897, -77.007]
    flights = [{'callsign': 'UAL245', 'airline': 'UAL',
                'altitude': '35000', 'direction': 'SW', 'distance_mi': 1.0}]

    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Flights.get_nearby', return_value=flights):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_flights()
    assert data == flights
    assert error == False


def test_flights_fetcher_sets_error_on_exception():
    ds = DataStore()
    coords = [38.897, -77.007]

    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Flights.get_nearby', side_effect=Exception("API down")):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_flights()
    assert error == True


def test_flights_fetcher_clears_error_on_recovery():
    ds = DataStore()
    coords = [38.897, -77.007]
    flights = [{'callsign': 'UAL245', 'airline': 'UAL',
                'altitude': '35000', 'direction': 'SW', 'distance_mi': 1.0}]

    side_effects = [Exception("timeout"), flights]
    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Flights.get_nearby', side_effect=side_effects):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_flights()
    assert data == flights
    assert error == False


def test_flights_fetcher_prefers_env_coords_over_station():
    ds = DataStore()
    flights = []
    captured = {}

    def capture(coords, radius):
        captured['coords'] = coords
        return flights

    with patch.dict('os.environ', {'FLIGHT_LAT': '40.0', 'FLIGHT_LON': '-75.0'}), \
         patch('metro_display.data_store.Trains.get_station_coords') as mock_coords, \
         patch('metro_display.data_store.Flights.get_nearby', side_effect=capture):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    assert captured['coords'] == [40.0, -75.0]
    mock_coords.assert_not_called()


def test_flights_fetcher_sets_error_when_no_coords():
    ds = DataStore()

    with patch.dict('os.environ', {}, clear=False) as _env, \
         patch('metro_display.data_store.Trains.get_station_coords', return_value=[]):
        import os
        os.environ.pop('FLIGHT_LAT', None)
        os.environ.pop('FLIGHT_LON', None)
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_flights()
    assert error == True
```

- [ ] **Step 2: Update the import line in the test file**

In `tests/test_data_store.py`, change the import (currently line 5):

```python
from metro_display.data_store import DataStore, TrainsFetcher, WeatherFetcher, NewsFetcher
```

to:

```python
from metro_display.data_store import DataStore, TrainsFetcher, WeatherFetcher, NewsFetcher, FlightsFetcher
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_data_store.py -k flights -v`
Expected: FAIL with `ImportError: cannot import name 'FlightsFetcher'`

- [ ] **Step 4: Add the flights slot to `DataStore`**

In `src/metro_display/data_store.py`, add imports at the top (after the existing `from .weather import Weather`):

```python
import os
from .flights import Flights
```

In `DataStore.__init__`, after the news fields, add:

```python
        self._flights_lock = threading.Lock()
        self._flights = []
        self._flights_error = False
```

After the `# --- News ---` methods block, add:

```python
    # --- Flights ---

    def get_flights(self):
        """Returns (flights_list, error_bool)."""
        with self._flights_lock:
            return self._flights, self._flights_error

    def set_flights(self, data):
        with self._flights_lock:
            self._flights = data
            self._flights_error = False

    def set_flights_error(self):
        with self._flights_lock:
            self._flights_error = True
```

- [ ] **Step 5: Add `FlightsFetcher`**

At the end of `src/metro_display/data_store.py`, add:

```python
class FlightsFetcher(threading.Thread):
    """Fetches nearby aircraft every `interval` seconds in the background."""

    def __init__(self, data_store, interval=30):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._radius = int(os.environ.get("FLIGHT_RADIUS_NM", 15))
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def _resolve_coords(self):
        lat = os.environ.get("FLIGHT_LAT")
        lon = os.environ.get("FLIGHT_LON")
        if lat and lon:
            return [float(lat), float(lon)]
        return Trains.get_station_coords()

    def run(self):
        try:
            coords = self._resolve_coords()
        except Exception as e:
            print(f"FlightsFetcher: could not resolve coords: {e}")
            self._data_store.set_flights_error()
            return
        if not coords:
            print("FlightsFetcher: no coords available")
            self._data_store.set_flights_error()
            return

        while not self._stop_event.is_set():
            try:
                result = Flights.get_nearby(coords, self._radius)
                self._data_store.set_flights(result)
            except Exception as e:
                print(f"FlightsFetcher error: {e}")
                self._data_store.set_flights_error()
            self._stop_event.wait(self._interval)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_data_store.py -v`
Expected: PASS (all existing + new flights tests)

- [ ] **Step 7: Commit**

```bash
git add src/metro_display/data_store.py tests/test_data_store.py
git commit -m "feat: add flights slot and FlightsFetcher to DataStore"
```

---

## Task 4: Render the flight ticker (`app.py`)

No unit tests here — display drawing runs on Pi hardware only, consistent with the other tickers. Verify via `make run-local`.

**Files:**
- Modify: `src/metro_display/app.py`

- [ ] **Step 1: Import the fetcher and layout**

Change the data_store import (line 12):

```python
from .data_store import DataStore, TrainsFetcher, WeatherFetcher, NewsFetcher
```

to:

```python
from .data_store import DataStore, TrainsFetcher, WeatherFetcher, NewsFetcher, FlightsFetcher
from .flight_ticker import flight_strip_layout
```

- [ ] **Step 2: Add airline colors and strip Y constants**

After the `rail_colors` dict (ends at line 34), add:

```python

# Flight ticker layout (freed by dropping train row 6)
FLIGHT_TICKER_Y = 94  # text baseline
FLIGHT_DOT_Y = 89     # top of the 3x3 airline dot

# Airline dot colors keyed by ICAO callsign prefix (RGB tuples for SetPixel)
airline_colors = {
    "UAL": (30, 90, 220),    # United - blue
    "DAL": (200, 30, 40),    # Delta - red
    "AAL": (0, 150, 210),    # American - blue
    "SWA": (240, 170, 0),    # Southwest - gold
    "JBU": (0, 110, 220),    # JetBlue - blue
    "FFT": (0, 160, 80),     # Frontier - green
    "NKS": (255, 220, 0),    # Spirit - yellow
    "ASA": (0, 120, 150),    # Alaska - teal
    "UPS": (140, 80, 20),    # UPS - brown
    "FDX": (150, 60, 210),   # FedEx - purple
}
airline_default = (160, 160, 160)  # unknown / private aircraft
```

- [ ] **Step 3: Start the fetcher**

In `run()`, after `NewsFetcher(data_store).start()` (line 95), add:

```python
        FlightsFetcher(data_store).start()
```

- [ ] **Step 4: Add ticker scroll state**

In `run()`, after `news_x_pos = 0.0` (line 99), add:

```python
        flight_x_pos = 0.0
```

After `news_loop_0 = time.monotonic()` (line 102), add:

```python
        flight_loop_0 = time.monotonic()
```

- [ ] **Step 5: Read flights each frame**

After `news, news_error = data_store.get_news()` (line 125), add:

```python
                flights, flights_error = data_store.get_flights()
```

- [ ] **Step 6: Drop to 5 train rows**

In `_draw_trains` (line 281), change:

```python
        for index, train in enumerate(trains[0:6]):
```

to:

```python
        for index, train in enumerate(trains[0:5]):
```

- [ ] **Step 7: Draw + scroll the flight ticker**

In `run()`, immediately after the trains block (after line 136, the `self._draw_error_dot(0, 42)` inside `if len(trains) > 0:`), add a new top-level block (same indentation as `if len(trains) > 0:`):

```python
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
```

- [ ] **Step 8: Add the draw methods**

After `_draw_error_dot` (ends line 227), add:

```python
    def _draw_flight_dot(self, x, y, rgb):
        """Draw a 3x3 airline-colored dot for the flight ticker."""
        r, g, b = rgb
        for dx in range(3):
            for dy in range(3):
                self.canvas.SetPixel(x + dx, y + dy, r, g, b)

    def _draw_flights(self, flights, x_pos):
        """Draw the scrolling flight strip; returns total strip width."""
        layout = flight_strip_layout(flights, int(x_pos))
        for seg in layout["segments"]:
            if seg["has_dot"]:
                rgb = airline_colors.get(seg["airline"], airline_default)
                self._draw_flight_dot(seg["dot_x"], FLIGHT_DOT_Y, rgb)
            graphics.DrawText(
                self.canvas, body_font, seg["text_x"], FLIGHT_TICKER_Y, orange, seg["text"]
            )
        return layout["total_width"]
```

- [ ] **Step 9: Verify nothing broke and run the emulator**

Run: `make test`
Expected: PASS (all tests green)

Run: `make run-local`
Expected: Browser at `http://localhost:8888/` shows 5 train rows and a bottom ticker. With no flights nearby it reads "No flights overhead"; otherwise airline-dotted flight entries scroll right→left.

- [ ] **Step 10: Commit**

```bash
git add src/metro_display/app.py
git commit -m "feat: render flight ticker in freed bottom strip (5 train rows)"
```

---

## Task 5: Config and attribution

**Files:**
- Modify: `.env.example`
- Modify: `README.md`

- [ ] **Step 1: Add env keys**

Append to `.env.example`:

```
# Flights (optional; defaults to the WMATA station's coordinates)
FLIGHT_LAT=
FLIGHT_LON=
FLIGHT_RADIUS_NM=15
```

- [ ] **Step 2: Add attribution to README**

Add a short section to `README.md` (adsb.fi terms require crediting them with a link, personal/non-commercial use only):

```markdown
## Attribution

Flight data provided by [adsb.fi](https://adsb.fi/) for personal, non-commercial use.
```

- [ ] **Step 3: Commit**

```bash
git add .env.example README.md
git commit -m "docs: add flight config keys and adsb.fi attribution"
```

---

## Self-Review Notes

- **Spec coverage:** data module (T1), nearest-first + 8-cap + ground/blank-callsign/compass/distance (T1), DataStore + FlightsFetcher + coord resolution (T3), 5 trains + airline dots + orange text + empty state + error dot (T4), env + attribution (T5). All spec sections mapped.
- **Type consistency:** flight dict keys `callsign/airline/altitude/direction/distance_mi` identical across T1, T2, T3. `flight_strip_layout` returns `{segments, total_width}`; segment keys `airline/has_dot/dot_x/text_x/text` used consistently in T2 and T4. `airline_colors` holds RGB tuples (consumed by `SetPixel`), matching `_draw_flight_dot`.
- **Rate limit:** 30s interval vs adsb.fi's 1 req/s allowance; failure path never retries faster than `interval`.

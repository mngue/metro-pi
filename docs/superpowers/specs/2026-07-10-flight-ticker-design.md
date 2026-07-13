# Flight Ticker — Design

**Date:** 2026-07-10
**Status:** Approved for planning

## Goal

Add a scrolling ticker of aircraft currently flying near the display's location,
inspired by commercial "flight radar" LED panels. Free the space for it by
dropping one train row (6 → 5). Each flight entry is prefixed by a small dot in
its airline's brand color; the text itself stays orange to match the rest of the
board (weather, train destinations).

## Non-Goals (YAGNI)

- Route origin → destination, airline names/logos, aircraft type (needs a paid API).
- Radar / map visualization.
- Top-zone (date/time/weather) compression — explicitly deferred.
- Any new hardware (no ADS-B receiver).

## Architecture

Slots into the existing two-layer design and daemon-fetcher model. No new
concepts.

```
FlightsFetcher (daemon thread, ~30s)
   -> Flights.get_nearby(coords, radius)   [pure HTTP, no display imports]
   -> DataStore.set_flights(list)          [own lock]
render loop (app.py, ~30fps)
   -> DataStore.get_flights() -> (list, error_bool)
   -> draws scrolling flight ticker in freed bottom strip
```

### 1. Data layer — `metro_display/flights.py`

New module, mirrors `trains.py` / `news.py` (class with static methods, plain
Python return values, failures → `[]`, no `rgbmatrix`/display imports so it runs
under pytest on Mac).

Data source: **adsb.fi** free community feed (no API key).

```
GET https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{radius_nm}
```

**Rate limits & usage policy** (verified against adsb.fi opendata docs):

- Public endpoints allow **1 request/second**. Our 30s default is ~30× under
  that limit — ample headroom.
- `429` and other `4xx` responses count toward abuse limits and can trigger a
  temporary IP ban. Our failure path returns `[]` and keeps the fixed 30s
  cadence (never retries faster), so even sustained errors stay at 1 req/30s.
- Use is restricted to **personal, non-commercial** purposes (fits this display),
  and the terms require **attribution**: cite adsb.fi with a link to their home
  page. Add a short credit in the project README.

Response contains an `ac` array of aircraft. For each aircraft, produce a dict:

```python
{
    "callsign": "UAL245",   # trimmed 'flight' field; hex fallback if blank
    "airline": "UAL",       # first 3 letters of callsign if alphabetic, else None
    "altitude": "35000",    # alt_baro as string; "GND" when alt_baro == "ground"
    "direction": "SW",      # 8-point compass derived from 'track' (heading)
    "distance_mi": 12.3,    # great-circle distance from home coords
}
```

Rules / edge cases (all covered by unit tests):

- **Nearest-first:** sort the returned list by `distance_mi` ascending.
- **Cap:** return at most the **8 nearest** aircraft (keeps ticker loop bounded).
- **Callsign:** trim whitespace from `flight`. If empty/missing, fall back to the
  aircraft `hex`. Registration-style / private callsigns (e.g. `N412SR`) are kept
  as-is.
- **airline:** the leading 3 characters of the callsign **only if** they are all
  letters (ICAO airline code shape); otherwise `None`. Purely a data
  classification — the code→color mapping is a display concern (see §3).
- **altitude:** `alt_baro` may be the string `"ground"` → render as `"GND"`;
  otherwise stringify the integer feet value.
- **direction:** map `track` degrees to one of N, NE, E, SE, S, SW, W, NW
  (45° buckets). Missing `track` → omit direction from that entry's dict
  (renderer skips it).
- **distance_mi:** haversine from home `coords` (passed in) to aircraft lat/lon.
- **Failure** (HTTP error, bad JSON, timeout): return `[]`, matching `news.py`.

`Flights.get_nearby(coords, radius_nm)` takes the home `[lat, lon]` and radius so
distance can be computed and the module stays free of environment lookups beyond
the request itself.

### 2. Shared state — `metro_display/data_store.py`

Add a flights slot mirroring the others exactly:

- `self._flights_lock`, `self._flights = []`, `self._flights_error = False`.
- `get_flights()` → `(list, error_bool)` in one lock acquisition.
- `set_flights(data)` (clears error), `set_flights_error()` (sets flag, preserves
  stale data).

New `FlightsFetcher(threading.Thread)`, modeled on `WeatherFetcher` (because it
needs station coords):

- Resolves home coords once at startup:
  - If `FLIGHT_LAT` and `FLIGHT_LON` env vars are set, use them.
  - Otherwise call `Trains.get_station_coords()` (same source WeatherFetcher uses).
  - If neither yields coords, set the error flag and exit the thread (ticker shows
    the empty state).
- Loop every `interval` (default **30s**): `Flights.get_nearby(coords, radius)`;
  on success `set_flights(result)`, on exception `set_flights_error()`.
- `radius_nm` from `FLIGHT_RADIUS_NM` env (default **10**).
- Daemon thread, `stop()` via `threading.Event`, started in `app.py` alongside
  the other three fetchers.

### 3. Display layer — `metro_display/app.py`

**Train rows: 6 → 5.** In `_draw_trains`, change `trains[0:6]` to `trains[0:5]`.
Five rows occupy baselines y55–y87, freeing the y88–95 strip.

**Airline color table**, keyed by ICAO code — same shape/spirit as `rail_colors`:

```python
airline_colors = {
    "UAL": graphics.Color(...),  # United  - blue
    "DAL": graphics.Color(...),  # Delta   - red
    "AAL": graphics.Color(...),  # American- light blue
    "SWA": graphics.Color(...),  # Southwest- gold/blue
    "JBU": graphics.Color(...),  # JetBlue - blue
    # ~10-15 common carriers seeded; extend freely
}
airline_default = graphics.Color(160, 160, 160)  # gray: unknown / private
```

**Flight ticker rendering** (baseline **y≈94**). Because each entry needs its own
inline colored dot, this works like the **alert-cat ticker** (per-entry x
positioning) rather than the single-`DrawText` news ticker:

- Build a list of `(dot_color, text)` entries, where
  `text = f"{callsign} {altitude}ft {direction}"` (direction omitted if absent),
  Compact format. Text drawn in **orange** (shared board color).
- Compute each entry's pixel width from the body font; lay entries left-to-right
  with fixed spacing, offset by the scroll position `flight_x_pos`.
- Each frame: for every visible entry, draw a ~3px filled dot in its
  `airline_colors.get(airline, airline_default)` just left of the callsign, then
  draw the entry text.
- Scroll behavior reuses the established pattern: scroll right→left only when the
  total strip width exceeds canvas width; 2s dwell at the start; wrap back to 0
  once fully scrolled off. New state vars `flight_x_pos`, `flight_loop_0`.
- **Empty state** (`flights == []`): scroll the string `No flights overhead`
  (orange, no dot) through the same renderer.
- **Error:** a dedicated `_draw_error_dot(x, y)` at a fixed strip coordinate when
  `flights_error` is true (stale data still drawn).

### 4. Config — `.env.example`

```
# Flights (optional; defaults to WMATA station coords)
FLIGHT_LAT=
FLIGHT_LON=
FLIGHT_RADIUS_NM=10
```

## Testing

All Mac-runnable (no `rgbmatrix`), mirroring the existing suite:

- **`flights.py`:** parse a sample adsb.fi response → list of dicts; nearest-first
  sort; 8-plane cap; blank-callsign → hex fallback; airline extraction (letters
  only, else `None`); `alt_baro=="ground"` → `"GND"`; track→compass buckets;
  haversine distance sanity; HTTP failure → `[]`.
- **`FlightsFetcher`:** clears error flag on recovery; preserves stale data on
  error; coord resolution prefers env vars over station coords; missing coords
  sets error and exits. Follow the style of existing `data_store` tests.

## Defaults Summary

| Setting            | Default |
|--------------------|---------|
| Data source        | adsb.fi (free, no key) |
| Refresh interval   | 30 s |
| Radius             | 10 nm |
| Max aircraft       | 8 (nearest) |
| Ticker text color  | orange (board-wide) |
| Airline dot        | brand color; gray for unknown/private |
| Ticker baseline    | y ≈ 94 (freed by dropping train row 6) |
| Empty state        | "No flights overhead" |

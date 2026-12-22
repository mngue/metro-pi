# AGENTS.md

Shared instructions for AI coding agents working in this repository.

## Commands

```bash
# Install deps (Mac/dev)
make install

# Set up a fresh Pi: system packages, rgbmatrix, boot config, systemd service
bash scripts/setup-pi.sh              # --dry-run previews, --verify-only checks imports

# Install deps into a venv on the Pi (not used by `make run` or the service)
make install-pi

# Run all tests
make test

# Run a single test
venv/bin/pytest tests/test_store.py::test_set_error_preserves_stale_value -v

# Run locally with RGBMatrixEmulator
make run-local

# Run locally with RGBMatrixEmulator and restart on file changes
make run-local-reload

# Run on the Pi
make run

# Systemd service management
make service-install
make service-status
make service-logs
make service-uninstall
```

CI (`.github/workflows/tests.yml`) runs `make install` and `make test` on Python 3.11 and 3.13 for pushes to `main` and for pull requests. Tests must pass without hardware, API keys, or network access.

## Architecture

**The key constraint:** `rgbmatrix` is a Pi-only C++ extension unavailable on Mac. Data modules never import it; they return plain Python dicts/lists. Display code reaches matrix APIs only through `metro_display/matrix_backend.py`, which selects real Pi hardware by default and `RGBMatrixEmulator` when `METRO_DISPLAY_EMULATOR=1`.

**Layers:**

| Layer | Modules | Responsibility |
|---|---|---|
| Data | `trains.py` `weather.py` `news.py` `stocks.py` `sports.py` `golf.py` | Pure HTTP fetching. Plain dicts/lists out. No display concerns, and no source module imports another. |
| State | `store.py` | `SourceState` (value + error flag + last-success timestamp, one lock) and `DataStore` (one `SourceState` per source, reachable by name). Imports no source module. |
| Wiring | `fetchers.py` | `PollingFetcher`, the `SOURCES` registry, `build_store()`, `start_all()`. This is the data layer's composition root — the only place cross-source dependencies (e.g. weather wanting the WMATA station's coordinates from `trains`) are allowed to live. |
| Display | `app.py` `panels.py` `theme.py` `layout.py` `ticker.py` | Frame loop, drawing, colors/fonts, geometry, scroll state. |
| Pure logic | `info_rotation.py` `no_alert_animation.py` | Formatting and geometry with no I/O and no matrix imports — easy to unit test on Mac. |

**Threading model:** One `PollingFetcher` daemon thread per registered source (six total; see `SOURCES` in `fetchers.py`), each polling on its own interval and writing into its own `SourceState`. The render loop in `app.py` reads from the shared `DataStore` at `TARGET_FPS` without blocking on network. `SourceState.get()` returns `(value, error_bool)` in one lock acquisition.

**The six sources** (name, poll interval, return shape, what empty means — read from `SOURCES` in `fetchers.py`, not from memory, since intervals change):

| Source | Interval | Returns | Empty/default means |
|---|---|---|---|
| `trains` | 10s | `[{line, destination, arrival}]` | No trains predicted right now |
| `weather` | 120s | `{temp, humidity, weather, alert, high, low, pollen?}` | Store default is `None` until the first successful fetch; `pollen` is present only once a pollen fetch has succeeded |
| `news` | 5h (18000s) | headline string, `". "`-joined | Store default is `""` |
| `stocks` | 300s | `[{label, pct_change}]` | The fetcher itself raises if every index fails, so an empty list is never returned normally — a partial result (one or two indices down) is a shorter, non-empty list. Polling continues on weekends, but `info_rotation.available_types` drops stocks from the rotation Sat/Sun so the display never shows Friday's close as if it were current. |
| `sports` | 60s | `[{code, status, opponent, score, period, clock}]` | The fetcher itself raises if every team's request fails, so an empty list is never returned for a total ESPN outage — a genuinely empty result means every tracked team's request succeeded and simply found no live game |
| `golf` | 120s | `{tournament, leaders}` or `{}` | No tournament being played right now — none this week, already final, the field not populated yet, or outside the event's own start→end window (Thu-Sun for a standard event) |

Pollen (`weather.get_pollen`) rides the weather `PollingFetcher` on its own much slower cadence (`POLLEN_INTERVAL`, 6h) rather than getting its own thread, since it barely moves; see `_weather_factory` in `fetchers.py`. A pollen refresh failure keeps the last known value rather than dropping the field or erroring the whole weather fetch.

**Failure semantics** (the part most worth internalizing):

Source functions **raise** on a genuine fetch or parse failure. `PollingFetcher.run()` catches the exception, prints it, and calls `state.set_error()`, which sets the error flag while **preserving the last good value** — the render loop keeps showing stale data instead of blanking the panel. The next successful poll calls `state.set()`, which clears the flag.

**Empty is not failure.** No live games (`sports`), no tournament this week (`golf`), no trains predicted (`trains`) are all legitimate results returned normally, with no error flag set. Only a genuinely broken fetch (bad response shape, network error, HTTP failure) raises. This distinction is what makes the error flag meaningful — it was previously *not* upheld: `trains`, `golf`, and `sports` failures used to get recorded as ordinary empty results, which is the bug this refactor fixed for those sources.

**`sports` mirrors `stocks`'s per-item tolerance.** `sports.get_active_teams()` and `stocks.get_indices()` both wrap each item's request in its own `try/except` so that one team's or one index's outage just omits that item — a partial outage never blanks the whole ticker. But both track failure counts and raise `RuntimeError` when *every* item's request failed, so a total outage (ESPN or the market-data API entirely down) still sets the error flag instead of masquerading as an ordinary empty result. The distinction that matters: a team reporting "no live game" is a success that contributes nothing to the list, not a failure — six teams all successfully reporting no game (the normal off-season case) still returns `[]` without raising. Only six *exceptions* constitute total failure.

A factory that raises during setup is a **permanent** failure: `PollingFetcher.run()` sets the error flag once and the thread returns without ever entering its poll loop — no retries. Because of this, factories must not perform setup that depends on the network being reachable (resolving station coordinates, say) — at boot the network may not be up yet, and a factory failure there would permanently kill the thread with no way to recover short of a process restart. `_weather_factory` instead resolves station coordinates lazily, inside the returned fetch closure, caching the result once it succeeds; a coords failure there is just an ordinary transient poll failure that `state.set_error()` records and the next poll retries. Reserve a factory-level raise for setup that genuinely cannot succeed on a later attempt (a malformed env var, say).

The render loop never draws error state on the panel. For five of the six sources (`weather`, `news`, `stocks`, `sports`, `golf`) it reads only the value half of `get()` and keeps rendering the last good data, however old. Check process/service logs (`print()` output) to see fetch failures.

**`trains` is the one exception**, and deliberately so: a stale arrival prediction is actively harmful in a way stale weather or a stale headline is not. Someone reads "Branch Av 3 min", walks to the platform, and the train left long ago if WMATA's API has actually been down for ten minutes. Wrong information is worse than no information here, so `app.py`'s render loop calls `store.trains.get_with_staleness(layout.TRAINS_STALE_THRESHOLD, now)` instead of plain `get()`, and hides both the train rows and their column headers (`draw_trains`/`draw_headers`) whenever the result is stale — the same blank appearance as the ordinary "no trains predicted right now" case, so a real outage looks identical to a quiet period rather than like a broken panel. `SourceState` tracks `_last_success`, a `time.monotonic()` timestamp set by `set()` and left untouched by `set_error()`; `get_with_staleness()` computes `error and (now - last_success) > max_age` under the same lock acquisition that reads the value, so a caller can never pair a value from one moment with a staleness verdict from another. `TRAINS_STALE_THRESHOLD` (`layout.py`, 60s against a 10s poll interval) tolerates a few transient WMATA hiccups without flapping the panel, while still hiding the rows well before a real outage's data goes meaningfully out of date. Always `time.monotonic()`, never `time.time()`, for this comparison — the Pi has no RTC, and NTP stepping the wall clock at boot would make a fresh fetch look ancient or an ancient one look fresh.

**Adding a data source** — one registry line. `Source` is a plain positional `namedtuple("Source", "name default factory interval")`:

```python
# 1. Write src/metro_display/mysource.py with a function that raises on failure.
# 2. Add one line to SOURCES in fetchers.py (positional args: name, default, factory, interval):
Source("mysource", [], _simple(mysource.get_data), 60),
# 3. Read it in the render loop: store.mysource.get()
```

`_simple(fetch)` adapts a zero-arg fetch function to the factory protocol (`factory()` is called once on the polling thread and must return the actual per-poll callable). Sources that need setup beyond that write their own factory instead, like `_weather_factory`. Setup that cannot fail (reading env vars) is fine to do eagerly in the factory body; setup that depends on the network (resolving station coordinates) belongs inside the returned fetch closure instead, resolved lazily and cached — see the failure-semantics note above.

**The `Ticker` contract** (`ticker.py`): every scrolling strip holds at the origin for `TICKER_HOLD` seconds so the start is readable, then scrolls left at the frame's pixel delta, then wraps once the content has fully cleared the left edge. Content narrower than the canvas never scrolls. `advance()` returns `True` on the exact frame it wraps, so the caller (`app.py`'s `_scroll`) redraws at the origin *in that same frame* — no blank frame is ever shown mid-wrap.

**Panel layout** — the physical display is three 64x32 panels stacked vertically via a V-mapper, addressed by software as one 64x96 canvas. `layout.py`'s module docstring carries the authoritative row map; keep it and this section in sync if either changes:

```
0-15    clock/date (left) and temp/humidity (right)
22      weather conditions ticker
23-32   alert ticker / rotating info slot / cat animation
39      news ticker
48      train column headers
49-95   up to six train rows
```

**`metro_display/base.py`** - thin wrapper around `RGBMatrix` that parses all CLI `--led-*` flags and calls `self.run()`. `MetroDisplay` (in `app.py`) extends it; `python -m metro_display` is the entry point. It is adapted from `samplebase.py` in `rpi-rgb-led-matrix`, which is why this project is GPL-2.0-or-later; keep the attribution in its docstring.

**Font loading** uses `FONTS_DIR` env var, defaulting to the bundled `fonts/` directory. Override in `.env` if fonts live elsewhere. `theme.fonts()` loads lazily on first call so importing `theme` doesn't hit the filesystem. Only the two fonts it loads, `5x7.bdf` and `5x8.bdf`, are bundled. Both are public domain; check the license before adding another.

## Local Emulator

Use `make run-local` to run the app with `RGBMatrixEmulator` instead of Pi hardware. The browser emulator serves at `http://localhost:8888/`.

Use `make run-local-reload` during layout work. It watches `src/`, `fonts/`, `.env`, and `emulator_config.json`, then restarts the local display process when watched files change.

The local emulator uses a 64x96 logical canvas (`--led-rows=96 --led-cols=64`) to match the vertically stacked Pi panel layout without relying on Pi-only pixel mapping.

## Environment

Copy `.env.example` to `.env`. Env vars are read at call time (`os.environ.get(...)` inside each function, not at import time), so `load_dotenv()` ordering relative to other imports is not load-bearing — it only has to run before the first fetch, which `app.py` already guarantees by calling it before importing anything that fetches.

Required: `WMATA_KEY`, `OPENWEATHER_KEY`, `NEWS_KEY`.

Optional:
- `WMATA_STATION_CODE` — default `E02`.
- `POLLEN_KEY` — Google Pollen API key. If unset, the API returns an error body with no `dailyInfo`, so `weather.get_pollen` returns `None` and pollen is left out of the weather ticker; the rest of weather is unaffected.
- `FONTS_DIR` — defaults to the bundled `fonts/` directory.
- `NO_ALERT_ANIMATION` — `cat` (default), `sleeping-cat`, `weather`, or `off`.
- `METRO_DISPLAY_EMULATOR` — set to `1` to load `RGBMatrixEmulator` instead of Pi hardware. `make run-local` sets this for you; `tests/conftest.py` sets it before any test module imports, since `theme.py` calls `graphics.Color(...)` at module scope and would crash importing the real `rgbmatrix` on Mac otherwise. Don't delete that line in `conftest.py` — the failure mode if you do is an import-time crash on the first test that touches `theme`, `panels`, or `app`, not an obviously-related error.

`make run` loads `.env` and runs `sudo -E env PYTHONPATH=src python3 -m metro_display` to preserve the environment through privilege escalation and make the `src/` package importable. The systemd service uses `EnvironmentFile=` and `PYTHONPATH` for the same reason.

## Pi Deployment

`scripts/setup-pi.sh` bootstraps a fresh Raspberry Pi OS image (Bookworm or newer, not a Pi 5) and is safe to re-run. `make run` and the systemd service both use the *system* `python3`, not the venv, so a new runtime dependency must be added to the script's apt packages and its `verify` import list as well as to `pyproject.toml`.

The Pi requires `sudo` for GPIO access. When running manually from a checkout, preserve the environment and point Python at `src/`:

```bash
sudo -E env PYTHONPATH=src python3 -m metro_display --led-gpio-mapping adafruit-hat
```

`make run` handles this automatically.

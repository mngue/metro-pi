# LED Panel Display — Background Threading & Repo Setup

**Date:** 2026-05-25  
**Status:** Approved

---

## Context

The `metro-display.py` render loop targets ~71fps (`time.sleep(0.014)`). Currently all three data fetches happen synchronously inside the loop:

- `Trains.get_predictions()` — every 10s (WMATA HTTP request)
- `wthr.get_weather()` — every 120s (OpenWeatherMap HTTP request)
- `News.get_news()` — every 18000s (NewsAPI HTTP request)

Each fetch blocks the render loop for the duration of the HTTP round-trip (typically 200–600ms on a Pi 2W over home WiFi), causing visible stuttering. Additionally, API keys are hardcoded in source files, making the project unsafe to commit to version control.

---

## Goals

1. Move all data fetching to background threads so the render loop never blocks on I/O
2. Show last known good data while a fetch is in progress
3. Show a small error indicator (red dot) alongside stale data when a fetch fails
4. Set up a git repo with API keys in a `.env` file so the project is safe to push and easy to sync with the Pi
5. Decouple `trains.py`, `weather.py`, and `news.py` from `rgbmatrix` — data modules should return plain Python data, not hardware rendering objects

---

## Architecture

One Python process, four threads total:

```
┌─────────────────────────────────────────────────────┐
│  Main Thread (render loop ~71fps)                   │
│  reads: trains, weather, news + error flags         │
└────────────────┬────────────────────────────────────┘
                 │ reads (lock → copy → unlock, ~1µs)
    ┌────────────┼────────────┐
    ▼            ▼            ▼
┌────────┐  ┌─────────┐  ┌────────┐
│Trains  │  │Weather  │  │News    │
│Thread  │  │Thread   │  │Thread  │
│every   │  │every    │  │every   │
│10s     │  │120s     │  │18000s  │
└────────┘  └─────────┘  └────────┘
  writes       writes       writes
  (lock ~1µs)
```

All three fetcher threads are **daemon threads** — they die automatically when the main process exits.

---

## DataStore

A new `DataStore` class holds the three shared data variables and their error flags. Each source has its own `threading.Lock`. The render loop never holds a lock for more than ~1µs (just copying a reference).

```python
class DataStore:
    trains        # list of train dicts ([] if none)
    trains_error  # bool: True if last fetch failed
    weather       # dict or None
    weather_error # bool
    news          # str
    news_error    # bool

    # Methods: get_trains(), set_trains(data), set_trains_error()
    #          get_weather(), set_weather(data), set_weather_error()
    #          get_news(), set_news(data), set_news_error()
```

A successful `set_*()` call always clears the corresponding error flag. A failed fetch calls `set_*_error()`, which sets the flag without touching the data (stale data is preserved).

---

## Fetcher Threads

Each fetcher follows this pattern:

```python
class TrainsFetcher(threading.Thread):
    def __init__(self, data_store):
        super().__init__(daemon=True)
        self.data_store = data_store

    def run(self):
        while True:
            try:
                result = Trains.get_predictions()
                self.data_store.set_trains(result)
            except Exception as e:
                print(f"TrainsFetcher error: {e}")
                self.data_store.set_trains_error()
            time.sleep(10)
```

`WeatherFetcher` and `NewsFetcher` follow the same pattern with their respective fetch functions and intervals (120s and 18000s).

**Startup:** Each thread does its first fetch immediately on `thread.start()` before sleeping. The render loop starts in parallel with `None`/empty defaults — existing `if weather is not None:` guards already handle this gracefully.

---

## Error Indicators

When a source's error flag is set, the render loop draws a small red dot (2×2 pixels) near that section:

| Source | Indicator position |
|---|---|
| Trains | Left of the "LN" header |
| Weather | Left of the temp display |
| News | Leading edge of the news ticker row |

The dot disappears automatically on the next successful fetch.

---

## Changes to metro-display.py

**Removed:**
- `short_loop_0`, `long_loop_0`, `fivehour_loop_0` timer variables and their `if elapsed >= N` blocks
- All inline calls to `Trains.get_predictions()`, `wthr.get_weather()`, `News.get_news()`
- Blocking initial fetches before the loop

**Added:**
- `getTempColor(temp)`, `getHumidityColor(humidity)` functions (moved from `weather.py`)
- `rail_colors` dict keyed by line code string (moved from `trains.py`, already partially present)
- Create `DataStore` instance, start three fetcher threads in `run()`
- Read from `data_store.get_trains()` etc. in the render loop
- `_draw_error_dot(x, y)` method and error indicator drawing
- `_draw_weather()` updated to format strings and compute colors from raw ints
- `_draw_trains()` updated to look up color from `rail_colors[train['line']]`

---

## Data Contracts

After decoupling, data modules return plain Python data with no `rgbmatrix` dependency:

**`trains.py` — `Trains.get_predictions()`**
```python
[{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}, ...]
# 'line' is the WMATA line code: 'RD', 'BL', 'GR', 'YL'
# 'arrival' is minutes as a string, or 'BRD', 'ARR', 'DLY'
```

**`weather.py` — `Weather.get_weather(coords)`**
```python
{'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}
# temp and humidity are plain ints — metro-display.py computes colors
```

**`news.py` — `News.get_news()`**
```python
"Headline one. Headline two. Headline three."
# unchanged — was already a plain string
```

Color logic (`getTempColor`, `getHumidityColor`, `rail_colors`) moves into `metro-display.py` where it belongs.

---

## File Structure

```
data_store.py          ← new: DataStore class + 3 fetcher thread classes
metro-display.py       ← modified: run(), color logic, _draw_weather(), _draw_trains()
trains.py              ← modified: remove rgbmatrix, return line code not Color object
weather.py             ← modified: remove rgbmatrix, return raw ints not Color objects
news.py                ← modified: remove unused rgbmatrix import
base.py                ← unchanged
.env                   ← new, gitignored: real API keys
.env.example           ← new, committed: placeholder key names
.gitignore             ← new: ignores .env, __pycache__, venv/
pyproject.toml         ← new: setuptools config, runtime + dev deps
```

---

## API Keys / Repo Setup

API keys move out of source files into a `.env` file loaded via `python-dotenv`.

**.env** (gitignored):
```
WMATA_KEY=your_real_key_here
OPENWEATHER_KEY=your_real_key_here
NEWS_KEY=your_real_key_here
```

**.env.example** (committed):
```
WMATA_KEY=
OPENWEATHER_KEY=
NEWS_KEY=
```

`load_dotenv()` is called once at the top of `metro-display.py` (the entry point). Each module then reads its key via `os.environ.get('WMATA_KEY')` with a logged error if the key is missing.

**Git workflow with the Pi:**
```bash
# On Mac: edit code, then
git add . && git commit -m "..." && git push

# On Pi: deploy
git pull
```

The `.env` file is created once on each machine and never committed.

---

## Dependencies & Packaging

A `pyproject.toml` (setuptools backend) consolidates all dependencies. A `venv` is used for local development.

**`pyproject.toml`** declares:
- Runtime deps: `requests`, `Pillow`, `python-dotenv`
- Pi deps (`[pi]` extra): `rgbmatrix @ git+https://github.com/hzeller/rpi-rgb-led-matrix` — pip-installable as of Feb 2026, requires `python-dev-is-python3 cython3` system packages on Pi
- Dev deps (`[dev]` extra): `pytest`

**Venv setup:**
```bash
# Mac (tests only — no hardware):
pip install -e ".[dev]"

# Pi (full install):
sudo apt-get install python-dev-is-python3 python3-pil cython3
pip install -e ".[pi,dev]"
```

**Running on the Pi requires `sudo`** (GPIO access). Since `sudo` drops to system Python by default, use the venv Python explicitly:
```bash
sudo venv/bin/python3 metro-display.py --led-gpio-mapping adafruit-hat
```

**New dependency added:** `python-dotenv` (was not previously in requirements)

---

## Out of Scope

- Retry-with-backoff logic (the natural fetch interval serves as retry cadence)
- asyncio refactor
- Any changes to the LED rendering logic beyond adding error dot indicators

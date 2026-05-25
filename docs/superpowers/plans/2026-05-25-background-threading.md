# Background Threading & Repo Setup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move all data fetching off the render loop into background daemon threads, decouple data modules from `rgbmatrix`, and set up a git repo with API keys in `.env`.

**Architecture:** Data modules (`trains.py`, `weather.py`, `news.py`) are stripped of `rgbmatrix` and return plain Python data. A new `data_store.py` holds a thread-safe `DataStore` and three daemon fetcher threads. `metro-display.py` owns all color logic and reads from the store instead of fetching inline.

**Tech Stack:** Python 3 stdlib `threading`, `python-dotenv`, `pytest`, existing `rgbmatrix`/`requests` stack

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `trains.py` | **Modify** | Remove `rgbmatrix`; return `{'line': 'RD', ...}` not `{'color': Color(...), ...}` |
| `weather.py` | **Modify** | Remove `rgbmatrix` and color functions; return `{'temp': 72, 'humidity': 55, ...}` |
| `news.py` | **Modify** | Remove unused `rgbmatrix` import |
| `data_store.py` | **Create** | `DataStore` + `TrainsFetcher`, `WeatherFetcher`, `NewsFetcher` |
| `metro-display.py` | **Modify** | Add color logic moved from data modules; wire up threads; add error dots |
| `tests/test_trains.py` | **Create** | Unit tests for `Trains` — no mocking needed |
| `tests/test_weather.py` | **Create** | Unit tests for `Weather` — no mocking needed |
| `tests/test_data_store.py` | **Create** | Unit tests for `DataStore` and fetcher threads |
| `.env` | **Create** | Real API keys — gitignored |
| `.env.example` | **Create** | Placeholder key names — committed |
| `.gitignore` | **Create** | Ignore `.env`, `venv/`, `__pycache__`, etc. |
| `pyproject.toml` | **Create** | Setuptools config; `requests`, `Pillow`, `python-dotenv` + `pytest` dev dep |

---

## Task 1: Git Repo & Environment Setup

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Create: `.env`
- Create: `pyproject.toml`

- [ ] **Step 1: Initialize git repo**

```bash
cd /Users/michaelnguyen/dev/test
git init
```

Expected: `Initialized empty Git repository in .../`

- [ ] **Step 2: Create `.gitignore`**

```
.env
venv/
__pycache__/
*.pyc
*.pyo
.DS_Store
*.egg-info/
dist/
build/
```

- [ ] **Step 3: Create `.env.example`**

```
# .env.example — copy to .env and fill in real values
WMATA_KEY=
OPENWEATHER_KEY=
NEWS_KEY=
```

- [ ] **Step 4: Create `.env` with real keys**

```
WMATA_KEY=REDACTED
OPENWEATHER_KEY=REDACTED
NEWS_KEY=REDACTED
```

- [ ] **Step 5: Create `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.backends.legacy:build"

[project]
name = "metro-display"
version = "0.1.0"
description = "Raspberry Pi LED panel display — metro arrivals, weather, and news"
requires-python = ">=3.7"
dependencies = [
    "requests",
    "Pillow",
    "python-dotenv",
]

[project.optional-dependencies]
# Pi hardware deps — only installable on the Pi (requires GPIO headers)
# Before installing: sudo apt-get install python-dev-is-python3 python3-pil cython3
pi = [
    "rgbmatrix @ git+https://github.com/hzeller/rpi-rgb-led-matrix",
]
dev = [
    "pytest",
]

# Running the display requires sudo for GPIO access.
# Use the venv Python explicitly since sudo drops PATH:
#   sudo venv/bin/python3 metro-display.py --led-gpio-mapping adafruit-hat

[tool.setuptools.packages.find]
where = ["."]
include = ["*.py"]
```

- [ ] **Step 6: Create venv and install dependencies**

**On Mac (dev/test — no Pi hardware):**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
```

**On Pi (full install including rgbmatrix):**
```bash
sudo apt-get install python-dev-is-python3 python3-pil cython3
python3 -m venv venv
source venv/bin/activate
pip install -e ".[pi,dev]"
```

Verify on Mac:
```bash
python -c "import dotenv; import pytest; print('OK')"
```
Expected: `OK`

- [ ] **Step 7: Initial commit**

```bash
git add .gitignore .env.example pyproject.toml
git commit -m "chore: init repo with gitignore, env template, and pyproject.toml"
```

Verify `.env` and `venv/` are NOT staged:
```bash
git status
```
Expected: `.env` and `venv/` listed under "Untracked files" (or not listed at all due to `.gitignore`).

---

## Task 2: Decouple Data Modules from rgbmatrix

`trains.py`, `weather.py`, and `news.py` currently import `rgbmatrix` and return hardware rendering objects mixed into data structs. This task removes that dependency so these modules are plain Python with no hardware requirement.

**Files:**
- Modify: `trains.py`
- Modify: `weather.py`
- Modify: `news.py`
- Create: `tests/test_trains.py`
- Create: `tests/test_weather.py`

- [ ] **Step 1: Write failing tests for `Trains`**

```python
# tests/test_trains.py
from unittest.mock import patch
from trains import Trains


def test_get_predictions_returns_line_code_not_color_object():
    mock_response = {
        'Trains': [
            {'Line': 'RD', 'DestinationName': 'Shady Grove', 'Destination': 'Shdy Gr', 'Min': '3'},
            {'Line': 'BL', 'DestinationName': 'Largo Town Center', 'Destination': 'Largo', 'Min': '6'},
            {'Line': 'No', 'DestinationName': 'No Passenger', 'Destination': 'No Psngr', 'Min': ''},
        ]
    }
    with patch('trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Trains.get_predictions()

    assert len(result) == 2  # 'No' line filtered out
    assert result[0] == {'line': 'RD', 'destination': 'Shdy Gr', 'arrival': '3'}
    assert result[1] == {'line': 'BL', 'destination': 'Largo', 'arrival': '6'}
    # Confirm no rgbmatrix Color objects in result
    assert 'color' not in result[0]
    assert isinstance(result[0]['line'], str)


def test_get_predictions_returns_empty_list_on_exception():
    with patch('trains.requests.get', side_effect=Exception("timeout")):
        result = Trains.get_predictions()
    assert result == []


def test_get_station_coords_returns_lat_lon():
    mock_response = {'Lat': 38.897, 'Lon': -77.007, 'Name': 'Foggy Bottom'}
    with patch('trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Trains.get_station_coords()
    assert result == [38.897, -77.007]


def test_get_station_coords_returns_empty_list_on_exception():
    with patch('trains.requests.get', side_effect=Exception("timeout")):
        result = Trains.get_station_coords()
    assert result == []
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/test_trains.py -v
```

Expected: ImportError or AssertionError — `trains.py` still returns `color` key with `graphics.Color` object.

- [ ] **Step 3: Rewrite `trains.py`**

```python
#!/usr/bin/env python
import os
import requests

station_code = "E02"

WMATA_KEY = os.environ.get('WMATA_KEY')
if not WMATA_KEY:
    print("WARNING: WMATA_KEY not set in environment")


class Trains:
    def get_station_coords():
        try:
            print("getting station")
            response = requests.get(
                "https://api.wmata.com/Rail.svc/json/jStationInfo?StationCode=" + station_code,
                headers={'api_key': WMATA_KEY},
            ).json()
            return [response['Lat'], response['Lon']]
        except Exception as e:
            print(e)
            return []

    def get_predictions():
        try:
            response = requests.get(
                "https://api.wmata.com/StationPrediction.svc/json/GetPrediction/" + station_code,
                headers={'api_key': WMATA_KEY},
            ).json()
            trains = []
            for i in response['Trains']:
                if i['Line'] not in ["No", "--"]:
                    trains.append({
                        'line': i['Line'],
                        'destination': i['Destination'],
                        'arrival': i['Min'],
                    })
            return trains
        except Exception as e:
            print(e)
            return []
```

- [ ] **Step 4: Run trains tests — verify they pass**

```bash
pytest tests/test_trains.py -v
```

Expected: all 4 tests PASS.

- [ ] **Step 5: Write failing tests for `Weather`**

```python
# tests/test_weather.py
from unittest.mock import patch
from weather import Weather


def test_get_weather_returns_plain_ints_not_color_objects():
    mock_response = {
        'current': {
            'temp': 72.4,
            'humidity': 54,
            'weather': [{'description': 'clear sky'}],
        }
    }
    with patch('weather.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Weather().get_weather([38.897, -77.007])

    assert result == {
        'temp': 72,
        'humidity': 54,
        'weather': 'clear sky',
        'alert': '',
    }
    assert isinstance(result['temp'], int)
    assert isinstance(result['humidity'], int)
    assert 'tempColor' not in result
    assert 'humidityColor' not in result


def test_get_weather_includes_alert_when_present():
    mock_response = {
        'current': {
            'temp': 95.1,
            'humidity': 80,
            'weather': [{'description': 'thunderstorm'}],
        },
        'alerts': [{'event': 'Tornado Warning', 'description': 'Take shelter immediately.'}],
    }
    with patch('weather.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Weather().get_weather([38.897, -77.007])

    assert result['alert'] == 'Tornado Warning: Take shelter immediately.'


def test_get_weather_returns_none_on_exception():
    with patch('weather.requests.get', side_effect=Exception("timeout")):
        result = Weather().get_weather([38.897, -77.007])
    assert result is None
```

- [ ] **Step 6: Run weather tests — verify they fail**

```bash
pytest tests/test_weather.py -v
```

Expected: AssertionError — `weather.py` still returns `tempColor`/`humidityColor` keys.

- [ ] **Step 7: Rewrite `weather.py`**

```python
#!/usr/bin/env python
import os
import requests

OPENWEATHER_KEY = os.environ.get('OPENWEATHER_KEY')
if not OPENWEATHER_KEY:
    print("WARNING: OPENWEATHER_KEY not set in environment")


class Weather:
    def __init__(self):
        self.weather = ''
        self.alerts = ''

    def get_weather(self, coords):
        try:
            print("getting weather")
            response = requests.get(
                "https://api.openweathermap.org/data/3.0/onecall",
                params={
                    'lat': coords[0],
                    'lon': coords[1],
                    'appid': OPENWEATHER_KEY,
                    'units': 'imperial',
                    'exclude': 'minutely,hourly,daily',
                },
            ).json()
            if len(response['current']['weather']) > 0:
                self.weather = '. '.join(
                    item['description'] for item in response['current']['weather']
                )
            else:
                self.weather = ''
            if len(response.get('alerts', [])) > 0:
                self.alerts = '. '.join(
                    f"{item['event']}: {item['description'][:200] + (item['description'][200:] and '..')}"
                    for item in response['alerts']
                )
            else:
                self.alerts = ''
            return {
                'temp': round(response['current']['temp']),
                'humidity': round(response['current']['humidity']),
                'weather': self.weather,
                'alert': self.alerts,
            }
        except Exception as e:
            print(e)
            return None
```

- [ ] **Step 8: Run weather tests — verify they pass**

```bash
pytest tests/test_weather.py -v
```

Expected: all 3 tests PASS.

- [ ] **Step 9: Remove unused rgbmatrix import from `news.py`**

Replace the top of `news.py`:

```python
#!/usr/bin/env python
import os
import requests

NEWS_KEY = os.environ.get('NEWS_KEY')
if not NEWS_KEY:
    print("WARNING: NEWS_KEY not set in environment")


class News:
    def get_news():
        try:
            print("getting news")
            response = requests.get(
                f'https://newsapi.org/v2/top-headlines?country=us&apiKey={NEWS_KEY}',
                headers={"User-Agent": "curl/7.61.0"},
            )
            return ". ".join(
                x['title'].encode('latin-1', 'replace').decode('latin-1')
                for x in response.json()['articles']
            )
        except Exception as e:
            print(e)
            return ''
```

- [ ] **Step 10: Run all tests**

```bash
pytest tests/ -v
```

Expected: all 7 tests PASS.

- [ ] **Step 11: Commit**

```bash
git add trains.py weather.py news.py tests/test_trains.py tests/test_weather.py
git commit -m "refactor: decouple data modules from rgbmatrix, return plain Python data"
```

---

## Task 3: DataStore Class

**Files:**
- Create: `data_store.py` (DataStore only — no fetchers yet)
- Create: `tests/test_data_store.py`

- [ ] **Step 1: Write failing tests for DataStore**

```python
# tests/test_data_store.py
import threading
import pytest
from data_store import DataStore


# --- Trains ---

def test_get_trains_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_trains()
    assert data == []
    assert error == False


def test_set_trains_stores_data_and_clears_error():
    ds = DataStore()
    trains = [{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}]
    ds.set_trains_error()
    ds.set_trains(trains)
    data, error = ds.get_trains()
    assert data == trains
    assert error == False


def test_set_trains_error_preserves_stale_data():
    ds = DataStore()
    trains = [{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}]
    ds.set_trains(trains)
    ds.set_trains_error()
    data, error = ds.get_trains()
    assert data == trains
    assert error == True


# --- Weather ---

def test_get_weather_default_is_none():
    ds = DataStore()
    data, error = ds.get_weather()
    assert data is None
    assert error == False


def test_set_weather_stores_data_and_clears_error():
    ds = DataStore()
    weather = {'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}
    ds.set_weather_error()
    ds.set_weather(weather)
    data, error = ds.get_weather()
    assert data == weather
    assert error == False


def test_set_weather_error_preserves_stale_data():
    ds = DataStore()
    weather = {'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}
    ds.set_weather(weather)
    ds.set_weather_error()
    data, error = ds.get_weather()
    assert data == weather
    assert error == True


# --- News ---

def test_get_news_default_is_empty_string():
    ds = DataStore()
    data, error = ds.get_news()
    assert data == ""
    assert error == False


def test_set_news_stores_data_and_clears_error():
    ds = DataStore()
    ds.set_news_error()
    ds.set_news("Headline one. Headline two.")
    data, error = ds.get_news()
    assert data == "Headline one. Headline two."
    assert error == False


def test_set_news_error_preserves_stale_data():
    ds = DataStore()
    ds.set_news("Headline one. Headline two.")
    ds.set_news_error()
    data, error = ds.get_news()
    assert data == "Headline one. Headline two."
    assert error == True


# --- Thread safety ---

def test_concurrent_train_reads_and_writes_do_not_corrupt():
    ds = DataStore()
    failures = []

    def writer():
        for i in range(200):
            ds.set_trains([{'line': 'RD', 'destination': 'test', 'arrival': str(i)}])

    def reader():
        for _ in range(200):
            data, _ = ds.get_trains()
            if not isinstance(data, list):
                failures.append(f"Expected list, got {type(data)}")

    t1 = threading.Thread(target=writer)
    t2 = threading.Thread(target=reader)
    t1.start(); t2.start()
    t1.join(); t2.join()

    assert failures == []
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/test_data_store.py -v
```

Expected: `ModuleNotFoundError: No module named 'data_store'`

- [ ] **Step 3: Implement `DataStore` in `data_store.py`**

```python
# data_store.py
import threading


class DataStore:
    """Thread-safe shared state for trains, weather, and news data.

    Each source has its own lock. get_* methods return (data, error_bool)
    so the render loop reads data and error flag in a single lock acquisition.
    """

    def __init__(self):
        self._trains_lock = threading.Lock()
        self._weather_lock = threading.Lock()
        self._news_lock = threading.Lock()

        self._trains = []
        self._trains_error = False

        self._weather = None
        self._weather_error = False

        self._news = ""
        self._news_error = False

    # --- Trains ---

    def get_trains(self):
        """Returns (trains_list, error_bool)."""
        with self._trains_lock:
            return self._trains, self._trains_error

    def set_trains(self, data):
        with self._trains_lock:
            self._trains = data
            self._trains_error = False

    def set_trains_error(self):
        with self._trains_lock:
            self._trains_error = True

    # --- Weather ---

    def get_weather(self):
        """Returns (weather_dict_or_None, error_bool)."""
        with self._weather_lock:
            return self._weather, self._weather_error

    def set_weather(self, data):
        with self._weather_lock:
            self._weather = data
            self._weather_error = False

    def set_weather_error(self):
        with self._weather_lock:
            self._weather_error = True

    # --- News ---

    def get_news(self):
        """Returns (news_str, error_bool)."""
        with self._news_lock:
            return self._news, self._news_error

    def set_news(self, data):
        with self._news_lock:
            self._news = data
            self._news_error = False

    def set_news_error(self):
        with self._news_lock:
            self._news_error = True
```

- [ ] **Step 4: Run DataStore tests — verify they pass**

```bash
pytest tests/test_data_store.py -v
```

Expected: all 10 tests PASS.

- [ ] **Step 5: Run full test suite**

```bash
pytest tests/ -v
```

Expected: all 17 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add data_store.py tests/test_data_store.py
git commit -m "feat: add DataStore with per-source locks and error flags"
```

---

## Task 4: Background Fetcher Threads

**Files:**
- Modify: `data_store.py` — append fetcher classes
- Modify: `tests/test_data_store.py` — append fetcher tests

- [ ] **Step 1: Append failing fetcher tests to `tests/test_data_store.py`**

```python
# Append to tests/test_data_store.py
import time
from unittest.mock import patch
from data_store import TrainsFetcher, WeatherFetcher, NewsFetcher


# --- TrainsFetcher ---

def test_trains_fetcher_stores_result_on_success():
    ds = DataStore()
    trains = [{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}]

    with patch('data_store.Trains.get_predictions', return_value=trains):
        fetcher = TrainsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_trains()
    assert data == trains
    assert error == False


def test_trains_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('data_store.Trains.get_predictions', side_effect=Exception("API down")):
        fetcher = TrainsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_trains()
    assert error == True


def test_trains_fetcher_clears_error_on_recovery():
    ds = DataStore()
    trains = [{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}]

    side_effects = [Exception("timeout"), trains]
    with patch('data_store.Trains.get_predictions', side_effect=side_effects):
        fetcher = TrainsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_trains()
    assert data == trains
    assert error == False


# --- WeatherFetcher ---

def test_weather_fetcher_stores_result_on_success():
    ds = DataStore()
    coords = [38.897, -77.007]
    weather = {'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}

    with patch('data_store.Trains.get_station_coords', return_value=coords), \
         patch('data_store.Weather.get_weather', return_value=weather):
        fetcher = WeatherFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_weather()
    assert data == weather
    assert error == False


def test_weather_fetcher_sets_error_when_get_weather_returns_none():
    ds = DataStore()
    coords = [38.897, -77.007]

    with patch('data_store.Trains.get_station_coords', return_value=coords), \
         patch('data_store.Weather.get_weather', return_value=None):
        fetcher = WeatherFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_weather()
    assert error == True


def test_weather_fetcher_sets_error_when_coords_fail():
    ds = DataStore()

    with patch('data_store.Trains.get_station_coords', side_effect=Exception("no coords")):
        fetcher = WeatherFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_weather()
    assert error == True


# --- NewsFetcher ---

def test_news_fetcher_stores_result_on_success():
    ds = DataStore()
    headlines = "Headline one. Headline two."

    with patch('data_store.News.get_news', return_value=headlines):
        fetcher = NewsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_news()
    assert data == headlines
    assert error == False


def test_news_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('data_store.News.get_news', side_effect=Exception("503")):
        fetcher = NewsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_news()
    assert error == True
```

- [ ] **Step 2: Run new tests — verify they fail**

```bash
pytest tests/test_data_store.py -v -k "fetcher"
```

Expected: `ImportError: cannot import name 'TrainsFetcher'`

- [ ] **Step 3: Append fetcher classes to `data_store.py`**

```python
# Append to data_store.py
import time
from trains import Trains
from weather import Weather
from news import News


class TrainsFetcher(threading.Thread):
    """Fetches train predictions every `interval` seconds in the background."""

    def __init__(self, data_store, interval=10):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = Trains.get_predictions()
                self._data_store.set_trains(result)
            except Exception as e:
                print(f"TrainsFetcher error: {e}")
                self._data_store.set_trains_error()
            self._stop_event.wait(self._interval)


class WeatherFetcher(threading.Thread):
    """Fetches weather every `interval` seconds. Gets station coords once at startup."""

    def __init__(self, data_store, interval=120):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            coords = Trains.get_station_coords()
        except Exception as e:
            print(f"WeatherFetcher: could not get station coords: {e}")
            self._data_store.set_weather_error()
            return  # can't proceed without coords

        wthr = Weather()
        while not self._stop_event.is_set():
            try:
                result = wthr.get_weather(coords)
                if result is not None:
                    self._data_store.set_weather(result)
                else:
                    self._data_store.set_weather_error()
            except Exception as e:
                print(f"WeatherFetcher error: {e}")
                self._data_store.set_weather_error()
            self._stop_event.wait(self._interval)


class NewsFetcher(threading.Thread):
    """Fetches news headlines every `interval` seconds (default 5 hours)."""

    def __init__(self, data_store, interval=18000):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = News.get_news()
                self._data_store.set_news(result)
            except Exception as e:
                print(f"NewsFetcher error: {e}")
                self._data_store.set_news_error()
            self._stop_event.wait(self._interval)
```

- [ ] **Step 4: Run full test suite — all tests must pass**

```bash
pytest tests/ -v
```

Expected: all 25 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add data_store.py tests/test_data_store.py
git commit -m "feat: add TrainsFetcher, WeatherFetcher, NewsFetcher daemon threads"
```

---

## Task 5: Update metro-display.py

Color logic moves here from the data modules. The `run()` method is rewired to use the DataStore.

**Files:**
- Modify: `metro-display.py`

- [ ] **Step 1: Replace the import block and add color logic at the top of `metro-display.py`**

```python
#!/usr/bin/env python
from dotenv import load_dotenv
load_dotenv()  # must run before any module reads os.environ

from base import Base
from rgbmatrix import graphics
import time
import datetime
from trains import Trains
from weather import Weather
from news import News
from data_store import DataStore, TrainsFetcher, WeatherFetcher, NewsFetcher
from PIL import Image

# --- Display colors ---
red     = graphics.Color(255, 0, 0)
purple  = graphics.Color(155, 80, 255)
date    = graphics.Color(255, 0, 255)
orange  = graphics.Color(255, 128, 0)
white   = graphics.Color(255, 255, 255)

# Train line colors — keyed by WMATA line code
rail_colors = {
    "GR": graphics.Color(0, 255, 0),
    "YL": graphics.Color(255, 255, 0),
    "RD": graphics.Color(255, 0, 0),
    "BL": graphics.Color(0, 0, 255),
}

# --- Color helpers (moved from weather.py) ---
_blue   = graphics.Color(77, 166, 255)
_green  = graphics.Color(0, 255, 0)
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

# --- Fonts ---
time_font = graphics.Font()
time_font.LoadFont("../../fonts/6x9.bdf")

title_font = graphics.Font()
title_font.LoadFont("../../fonts/5x8.bdf")

news_font = graphics.Font()
news_font.LoadFont("../../fonts/5x8.bdf")

body_font = graphics.Font()
body_font.LoadFont("../../fonts/5x8.bdf")

b_font = graphics.Font()
b_font.LoadFont("../../fonts/5x7.bdf")

arr_font = graphics.Font()
arr_font.LoadFont("../../fonts/tom-thumb.bdf")

closed_font = graphics.Font()
closed_font.LoadFont("../../fonts/9x15.bdf")
```

- [ ] **Step 2: Replace `run()` with the non-blocking version**

Replace the entire `run()` method:

```python
def run(self):
    self.canvas = self.matrix.CreateFrameCanvas()

    data_store = DataStore()
    TrainsFetcher(data_store).start()
    WeatherFetcher(data_store).start()
    NewsFetcher(data_store).start()

    weather_x_pos = 0
    alert_x_pos = 0
    news_x_pos = 0
    weather_loop_0 = time.time()
    alert_loop_0 = time.time()
    news_loop_0 = time.time()
    dim_loop_0 = time.time()

    self._check_dim_time()

    while True:
        try:
            self.canvas.Clear()
            self._draw_time()

            # Check dim time every 2 minutes (cheap local computation)
            dim_loop_1 = time.time()
            if dim_loop_1 - dim_loop_0 >= 120.0:
                dim_loop_0 = dim_loop_1
                self._check_dim_time()

            trains, trains_error = data_store.get_trains()
            weather, weather_error = data_store.get_weather()
            news, news_error = data_store.get_news()

            if weather is not None:
                self._draw_weather(weather)
                if weather_error:
                    self._draw_error_dot(44, 1)

            if len(trains) > 0:
                self._draw_headers()
                self._draw_trains(trains)
                if trains_error:
                    self._draw_error_dot(0, 42)

            # News ticker
            news_len = graphics.DrawText(self.canvas, news_font, news_x_pos, 39, orange, news)
            if news_len > self.canvas.width:
                if news_x_pos == 0:
                    news_loop_1 = time.time()
                    if news_loop_1 - news_loop_0 >= 2.0:
                        news_x_pos -= 1
                else:
                    news_x_pos -= 1
            else:
                news_x_pos = 0
            if news_error:
                self._draw_error_dot(0, 34)
            if news_x_pos + news_len < 0 and news_len > self.canvas.width:
                news_x_pos = 0
                news_loop_0 = time.time()
                graphics.DrawText(self.canvas, news_font, news_x_pos, 39, orange, news)

            if weather is not None:
                # Weather description ticker
                weather_len = graphics.DrawText(
                    self.canvas, body_font, weather_x_pos, 23, orange, weather['weather']
                )
                if weather_len > self.canvas.width:
                    if weather_x_pos == 0:
                        weather_loop_1 = time.time()
                        if weather_loop_1 - weather_loop_0 >= 2.0:
                            weather_x_pos -= 1
                    else:
                        weather_x_pos -= 1
                else:
                    weather_x_pos = 0
                if weather_x_pos + weather_len < 0 and weather_len > self.canvas.width:
                    weather_x_pos = 0
                    weather_loop_0 = time.time()
                    graphics.DrawText(self.canvas, body_font, weather_x_pos, 23, orange, weather['weather'])

                # Alert ticker
                alert_len = graphics.DrawText(
                    self.canvas, body_font, alert_x_pos, 30, orange, weather['alert']
                )
                if alert_len > self.canvas.width:
                    if alert_x_pos == 0:
                        alert_loop_1 = time.time()
                        if alert_loop_1 - alert_loop_0 >= 2.0:
                            alert_x_pos -= 1
                    else:
                        alert_x_pos -= 1
                else:
                    alert_x_pos = 0
                if alert_x_pos + alert_len < 0 and alert_len > self.canvas.width:
                    alert_x_pos = 0
                    alert_loop_0 = time.time()
                    graphics.DrawText(self.canvas, body_font, alert_x_pos, 30, orange, weather['alert'])

            time.sleep(0.014)
            self.canvas = self.matrix.SwapOnVSync(self.canvas)

        except Exception as e:
            print(e)
```

- [ ] **Step 3: Update `_draw_weather()` to accept plain int data**

```python
def _draw_weather(self, wthr):
    temp_str = str(wthr['temp']) + "°F"
    humidity_str = str(wthr['humidity']) + "%"
    graphics.DrawText(self.canvas, b_font, 44, 7, getTempColor(wthr['temp']), temp_str)
    graphics.DrawText(self.canvas, b_font, 47, 15, getHumidityColor(wthr['humidity']), humidity_str)
```

- [ ] **Step 4: Update `_draw_trains()` to look up color from `rail_colors`**

```python
def _draw_trains(self, trains):
    height = 55
    for index, train in enumerate(trains[0:6]):
        color = rail_colors.get(train['line'], white)
        graphics.DrawLine(self.canvas, 1, height + (index * 8) - 6, 1, height + (index * 8) - 1, color)
        graphics.DrawLine(self.canvas, 2, height + (index * 8) - 6, 2, height + (index * 8) - 1, color)
        graphics.DrawText(
            self.canvas, body_font, 4, height + (index * 8), orange, train['destination']
        )
        arr_time = train['arrival'] if train['arrival'] != "" else "DLY"
        graphics.DrawText(
            self.canvas, body_font, self.canvas.width - 15, height + (index * 8), orange, arr_time
        )
```

- [ ] **Step 5: Add `_draw_error_dot()` method**

```python
def _draw_error_dot(self, x, y):
    """Draw a 2x2 red dot to indicate a background fetch error."""
    for dx in range(2):
        for dy in range(2):
            self.canvas.SetPixel(x + dx, y + dy, 255, 0, 0)
```

- [ ] **Step 6: Commit**

```bash
git add metro-display.py
git commit -m "feat: wire up DataStore threads, move color logic from data modules"
```

---

## Task 6: Deploy to Pi and Verify

- [ ] **Step 1: Push to remote**

```bash
git remote add origin git@github.com:YOUR_USERNAME/YOUR_REPO.git
git push -u origin main
```

- [ ] **Step 2: On the Pi — pull latest**

```bash
cd /path/to/project
git pull
```

- [ ] **Step 3: On the Pi — create `.env` if this is a fresh clone**

```bash
cp .env.example .env
nano .env   # paste in real key values
```

- [ ] **Step 4: On the Pi — install system deps and create venv**

```bash
sudo apt-get install python-dev-is-python3 python3-pil cython3
python3 -m venv venv
source venv/bin/activate
pip install -e ".[pi,dev]"
```

This installs everything including `rgbmatrix` from GitHub via pip (the modern approach — no manual compilation needed).

- [ ] **Step 5: Run the display**

```bash
# sudo is required for GPIO; use venv Python explicitly since sudo drops PATH
sudo venv/bin/python3 metro-display.py --led-gpio-mapping adafruit-hat
```

Expected behavior:
- Display starts immediately with no blocking fetch at startup
- Train arrivals appear within ~10s (TrainsFetcher completes first fetch)
- Weather temp/humidity appear within ~10s (WeatherFetcher gets coords + weather)
- News ticker fills in shortly after
- Display renders smoothly — no freezes during data refreshes
- Disconnect WiFi: display keeps showing last known data, red error dots appear
- Reconnect WiFi: red dots disappear on next successful fetch

- [ ] **Step 6: Verify no API keys in git history**

```bash
git log -p | grep -E "(49725f91|887c43a7|174a12e8)"
```

Expected: no output.

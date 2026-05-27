# Pollen Count Display Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fetch pollen level from Open-Meteo Air Quality API and append it to the scrolling weather ticker as a label (LOW / MEDIUM / HIGH / VERY HIGH).

**Architecture:** A second `requests.get` call is added inside `Weather.get_weather()` immediately after the existing OpenWeatherMap call. Pollen index is the max across six pollen types at the current UTC hour, mapped to a label string and added to the returned dict as `'pollen'`. If the call fails the key is simply absent. `app.py` conditionally appends `  Pollen:<label>` to the ticker string when the key is present.

**Tech Stack:** Python 3, `requests`, Open-Meteo Air Quality API (free, no key), `unittest.mock`

---

### Task 1: Update existing weather tests to handle two `requests.get` calls

The existing tests mock a single `requests.get` call. Adding a second call to Open-Meteo means each test must supply two mock responses via `side_effect`. This task updates those tests so they continue to pass after the new implementation.

**Files:**
- Modify: `tests/test_weather.py`

- [ ] **Step 1: Update `test_get_weather_returns_plain_ints_not_color_objects`**

Replace the existing test with this version that supplies two mock responses and includes the `pollen` key in the expected result:

```python
def test_get_weather_returns_plain_ints_not_color_objects():
    owm_response = {
        'current': {
            'temp': 72.4,
            'humidity': 54,
            'weather': [{'description': 'clear sky'}],
        },
        'daily': [{'temp': {'max': 80.6, 'min': 61.2}}],
    }
    pollen_response = {
        'hourly': {
            'grass_pollen':   [0] * 24,
            'birch_pollen':   [0] * 24,
            'alder_pollen':   [0] * 24,
            'mugwort_pollen': [0] * 24,
            'olive_pollen':   [0] * 24,
            'ragweed_pollen': [0] * 24,
        }
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = pollen_response

    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        result = Weather().get_weather([38.897, -77.007])

    assert result['temp'] == 72
    assert result['humidity'] == 54
    assert result['weather'] == 'clear sky'
    assert result['alert'] == ''
    assert result['high'] == 81
    assert result['low'] == 61
    assert result['pollen'] == 'LOW'
    assert isinstance(result['temp'], int)
    assert isinstance(result['humidity'], int)
    assert 'tempColor' not in result
    assert 'humidityColor' not in result
```

Add `from unittest.mock import MagicMock` to the imports at the top of the file (keep the existing `patch` import):

```python
from unittest.mock import patch, MagicMock
```

- [ ] **Step 2: Update `test_get_weather_includes_alert_when_present`**

```python
def test_get_weather_includes_alert_when_present():
    owm_response = {
        'current': {
            'temp': 95.1,
            'humidity': 80,
            'weather': [{'description': 'thunderstorm'}],
        },
        'daily': [{'temp': {'max': 98.0, 'min': 75.0}}],
        'alerts': [{'event': 'Tornado Warning', 'description': 'Take shelter immediately.'}],
    }
    pollen_response = {
        'hourly': {
            'grass_pollen':   [5] * 24,
            'birch_pollen':   [0] * 24,
            'alder_pollen':   [0] * 24,
            'mugwort_pollen': [0] * 24,
            'olive_pollen':   [0] * 24,
            'ragweed_pollen': [0] * 24,
        }
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = pollen_response

    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        result = Weather().get_weather([38.897, -77.007])

    assert result['alert'] == 'Tornado Warning: Take shelter immediately.'
```

- [ ] **Step 3: Update `test_get_weather_includes_high_low`**

```python
def test_get_weather_includes_high_low():
    owm_response = {
        'current': {
            'temp': 70.0,
            'humidity': 50,
            'weather': [{'description': 'partly cloudy'}],
        },
        'daily': [{'temp': {'max': 78.9, 'min': 55.1}}],
    }
    pollen_response = {
        'hourly': {
            'grass_pollen':   [0] * 24,
            'birch_pollen':   [0] * 24,
            'alder_pollen':   [0] * 24,
            'mugwort_pollen': [0] * 24,
            'olive_pollen':   [0] * 24,
            'ragweed_pollen': [0] * 24,
        }
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = pollen_response

    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        result = Weather().get_weather([38.897, -77.007])

    assert result['high'] == 79
    assert result['low'] == 55
    assert isinstance(result['high'], int)
    assert isinstance(result['low'], int)
```

- [ ] **Step 4: Leave `test_get_weather_returns_none_on_exception` unchanged**

This test patches `requests.get` with `side_effect=Exception("timeout")` on the very first call (the OWM call), so `get_weather` returns `None` before ever reaching the pollen call. It needs no changes.

- [ ] **Step 5: Run the existing tests to confirm they now fail for the right reason**

```bash
cd /Users/michaelnguyen/dev/metro-pi && venv/bin/pytest tests/test_weather.py -v
```

Expected: tests fail because `get_weather` doesn't yet make the second call (no `pollen` key in result). The `test_get_weather_returns_none_on_exception` test should still pass.

---

### Task 2: Add new pollen-specific tests

**Files:**
- Modify: `tests/test_weather.py`

- [ ] **Step 1: Add pollen label mapping tests**

Append these tests to `tests/test_weather.py`:

```python
def _make_pollen_response(value):
    """Return an Open-Meteo pollen response where grass_pollen is `value` and all others are 0."""
    return {
        'hourly': {
            'grass_pollen':   [value] * 24,
            'birch_pollen':   [0] * 24,
            'alder_pollen':   [0] * 24,
            'mugwort_pollen': [0] * 24,
            'olive_pollen':   [0] * 24,
            'ragweed_pollen': [0] * 24,
        }
    }


def _owm_response():
    return {
        'current': {'temp': 70.0, 'humidity': 50, 'weather': [{'description': 'clear sky'}]},
        'daily': [{'temp': {'max': 75.0, 'min': 55.0}}],
    }


def _call_get_weather(pollen_value):
    owm_mock = MagicMock()
    owm_mock.json.return_value = _owm_response()
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = _make_pollen_response(pollen_value)
    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        return Weather().get_weather([38.897, -77.007])


def test_pollen_low():
    result = _call_get_weather(0)
    assert result['pollen'] == 'LOW'

def test_pollen_low_boundary():
    result = _call_get_weather(10)
    assert result['pollen'] == 'LOW'

def test_pollen_medium():
    result = _call_get_weather(11)
    assert result['pollen'] == 'MEDIUM'

def test_pollen_medium_boundary():
    result = _call_get_weather(30)
    assert result['pollen'] == 'MEDIUM'

def test_pollen_high():
    result = _call_get_weather(31)
    assert result['pollen'] == 'HIGH'

def test_pollen_high_boundary():
    result = _call_get_weather(100)
    assert result['pollen'] == 'HIGH'

def test_pollen_very_high():
    result = _call_get_weather(101)
    assert result['pollen'] == 'VERY HIGH'


def test_pollen_uses_max_across_types():
    """If one pollen type is high while others are low, the label reflects the highest."""
    owm_mock = MagicMock()
    owm_mock.json.return_value = _owm_response()
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = {
        'hourly': {
            'grass_pollen':   [5]  * 24,
            'birch_pollen':   [50] * 24,   # this dominates
            'alder_pollen':   [2]  * 24,
            'mugwort_pollen': [0]  * 24,
            'olive_pollen':   [1]  * 24,
            'ragweed_pollen': [3]  * 24,
        }
    }
    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        result = Weather().get_weather([38.897, -77.007])
    assert result['pollen'] == 'HIGH'


def test_pollen_absent_when_open_meteo_fails():
    """If the Open-Meteo call raises, 'pollen' is not in the result and no exception propagates."""
    owm_mock = MagicMock()
    owm_mock.json.return_value = _owm_response()

    def side_effects(*args, **kwargs):
        # First call (OWM) succeeds; second call (Open-Meteo) raises
        if 'openweathermap' in args[0]:
            return owm_mock
        raise Exception("network error")

    with patch('metro_display.weather.requests.get', side_effect=side_effects):
        result = Weather().get_weather([38.897, -77.007])

    assert result is not None
    assert 'pollen' not in result
```

- [ ] **Step 2: Run new tests to confirm they fail**

```bash
cd /Users/michaelnguyen/dev/metro-pi && venv/bin/pytest tests/test_weather.py -v
```

Expected: the seven new pollen tests and the `test_pollen_absent_when_open_meteo_fails` test all FAIL. `test_get_weather_returns_none_on_exception` still passes.

---

### Task 3: Implement pollen fetch in `weather.py`

**Files:**
- Modify: `src/metro_display/weather.py`

- [ ] **Step 1: Add `datetime` import and pollen fetch logic**

Replace the entire `weather.py` with this implementation:

```python
#!/usr/bin/env python
import datetime
import os
import requests

OPENWEATHER_KEY = os.environ.get('OPENWEATHER_KEY')
if not OPENWEATHER_KEY:
    print("WARNING: OPENWEATHER_KEY not set in environment")

_POLLEN_TYPES = [
    'grass_pollen', 'birch_pollen', 'alder_pollen',
    'mugwort_pollen', 'olive_pollen', 'ragweed_pollen',
]


def _pollen_label(index):
    if index <= 10:
        return 'LOW'
    elif index <= 30:
        return 'MEDIUM'
    elif index <= 100:
        return 'HIGH'
    else:
        return 'VERY HIGH'


class Weather:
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
                    'exclude': 'minutely,hourly',
                },
            ).json()
            if len(response['current']['weather']) > 0:
                weather = '. '.join(
                    item['description'] for item in response['current']['weather']
                )
            else:
                weather = ''
            if len(response.get('alerts', [])) > 0:
                alerts = '. '.join(
                    f"{item['event']}: {item['description'][:200] + (item['description'][200:] and '..')}"
                    for item in response['alerts']
                )
            else:
                alerts = ''
            today = response.get('daily', [{}])[0]
            result = {
                'temp': round(response['current']['temp']),
                'humidity': round(response['current']['humidity']),
                'weather': weather,
                'alert': alerts,
                'high': round(today.get('temp', {}).get('max', 0)),
                'low': round(today.get('temp', {}).get('min', 0)),
            }
        except Exception as e:
            print(e)
            return None

        try:
            hour_idx = datetime.datetime.utcnow().hour
            pollen_resp = requests.get(
                "https://air-quality-api.open-meteo.com/v1/air-quality",
                params={
                    'latitude': coords[0],
                    'longitude': coords[1],
                    'hourly': ','.join(_POLLEN_TYPES),
                    'forecast_days': 1,
                },
            ).json()
            hourly = pollen_resp.get('hourly', {})
            values = [hourly.get(t, [0] * 24)[hour_idx] or 0 for t in _POLLEN_TYPES]
            result['pollen'] = _pollen_label(max(values))
        except Exception as e:
            print(f"pollen fetch error: {e}")

        return result
```

- [ ] **Step 2: Run all weather tests**

```bash
cd /Users/michaelnguyen/dev/metro-pi && venv/bin/pytest tests/test_weather.py -v
```

Expected: all tests pass.

- [ ] **Step 3: Commit**

```bash
cd /Users/michaelnguyen/dev/metro-pi && git add src/metro_display/weather.py tests/test_weather.py
git commit -m "feat: fetch pollen level from Open-Meteo and include in weather dict

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 4: Update weather ticker string in `app.py`

**Files:**
- Modify: `src/metro_display/app.py:145`

There are no unit tests for `app.py` (it imports `rgbmatrix` which is Pi-only), so this is a code-only change verified by running the full test suite.

- [ ] **Step 1: Update the ticker string construction**

Find this block in `app.py` (around line 145):

```python
                    weather_str = f"{weather['weather']}  H:{weather['high']}° L:{weather['low']}°"
```

Replace it with:

```python
                    pollen_str = f"  Pollen:{weather['pollen']}" if 'pollen' in weather else ""
                    weather_str = f"{weather['weather']}  H:{weather['high']}° L:{weather['low']}°{pollen_str}"
```

- [ ] **Step 2: Run the full test suite to confirm nothing is broken**

```bash
cd /Users/michaelnguyen/dev/metro-pi && venv/bin/pytest tests/ -v
```

Expected: all tests pass.

- [ ] **Step 3: Commit**

```bash
cd /Users/michaelnguyen/dev/metro-pi && git add src/metro_display/app.py
git commit -m "feat: append pollen level label to weather ticker

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

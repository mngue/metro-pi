# Pollen Refresh Cadence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Split weather and Google Pollen fetch cadence so weather refreshes every 120 seconds while pollen refreshes every 6 hours by default.

**Architecture:** Keep a single `WeatherFetcher` thread that fetches weather on its normal interval and conditionally refreshes pollen based on a separate timestamp. Move Google Pollen parsing into `Weather.get_pollen(coords)` so weather tests and fetcher tests can verify the two data paths independently.

**Tech Stack:** Python, pytest, `requests`, existing `DataStore`/fetcher threading model.

---

### Task 1: Google Pollen Parser

**Files:**
- Modify: `tests/test_weather.py`
- Modify: `src/metro_display/weather.py`

- [ ] **Step 1: Add tests for Google Pollen responses**

Add a test using the provided Google response shape:

```python
def test_get_pollen_parses_google_category_from_highest_index():
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = {
        "dailyInfo": [{
            "pollenTypeInfo": [
                {"code": "GRASS", "indexInfo": {"value": 1, "category": "Very Low"}},
                {"code": "TREE"},
                {"code": "WEED"},
            ]
        }]
    }
    with patch("metro_display.weather.requests.get", return_value=pollen_mock):
        assert Weather().get_pollen([38.897, -77.007]) == "VERY LOW"
```

Add a test for missing indexed pollen:

```python
def test_get_pollen_returns_none_when_google_has_no_index_values():
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = {
        "dailyInfo": [{
            "pollenTypeInfo": [
                {"code": "TREE"},
                {"code": "WEED"},
            ]
        }]
    }
    with patch("metro_display.weather.requests.get", return_value=pollen_mock):
        assert Weather().get_pollen([38.897, -77.007]) is None
```

- [ ] **Step 2: Verify tests fail**

Run:

```bash
venv/bin/pytest tests/test_weather.py::test_get_pollen_parses_google_category_from_highest_index tests/test_weather.py::test_get_pollen_returns_none_when_google_has_no_index_values -v
```

Expected: fail because `Weather.get_pollen` is not implemented.

- [ ] **Step 3: Implement `get_pollen`**

Add `Weather.get_pollen(coords)` in `src/metro_display/weather.py` to call Google Pollen, parse `dailyInfo[0].pollenTypeInfo`, and return the uppercase category for the highest indexed pollen type.

- [ ] **Step 4: Verify parser tests pass**

Run:

```bash
venv/bin/pytest tests/test_weather.py::test_get_pollen_parses_google_category_from_highest_index tests/test_weather.py::test_get_pollen_returns_none_when_google_has_no_index_values -v
```

Expected: pass.

### Task 2: Weather Does Not Fetch Pollen Directly

**Files:**
- Modify: `tests/test_weather.py`
- Modify: `src/metro_display/weather.py`

- [ ] **Step 1: Update weather tests to mock one OpenWeather request**

Change weather tests that currently patch `requests.get` with `[owm_mock, pollen_mock]` so they patch only the OpenWeather mock. Add an assertion that `requests.get` was called once in `test_get_weather_returns_plain_ints_not_color_objects`.

- [ ] **Step 2: Verify weather tests fail before implementation cleanup**

Run:

```bash
venv/bin/pytest tests/test_weather.py -v
```

Expected: fail while old pollen assertions still expect `result["pollen"]` from `get_weather`.

- [ ] **Step 3: Remove direct pollen fetch from `get_weather`**

Ensure `Weather.get_weather(coords)` returns only `temp`, `humidity`, `weather`, `alert`, `high`, and `low`.

- [ ] **Step 4: Verify weather tests pass**

Run:

```bash
venv/bin/pytest tests/test_weather.py -v
```

Expected: pass.

### Task 3: Split Fetcher Cadence

**Files:**
- Modify: `tests/test_data_store.py`
- Modify: `src/metro_display/data_store.py`

- [ ] **Step 1: Add fetcher tests**

Add a test that starts `WeatherFetcher` with a short weather interval and long pollen interval, then verifies `get_weather` is called more often than `get_pollen`.

Add a test that makes `get_pollen` fail after one success and verifies stale pollen remains attached to weather results.

- [ ] **Step 2: Verify fetcher tests fail**

Run:

```bash
venv/bin/pytest tests/test_data_store.py::test_weather_fetcher_fetches_pollen_less_often_than_weather tests/test_data_store.py::test_weather_fetcher_preserves_stale_pollen_when_pollen_refresh_fails -v
```

Expected: fail because `WeatherFetcher` has no separate pollen interval yet.

- [ ] **Step 3: Implement split interval logic**

Update `WeatherFetcher.__init__` to accept `pollen_interval=21600`. In `run`, keep `latest_pollen` and `next_pollen_fetch`, call `wthr.get_pollen(coords)` only when due, merge a successful/stale pollen label into successful weather results, and preserve stale pollen on pollen exceptions.

- [ ] **Step 4: Verify fetcher tests pass**

Run:

```bash
venv/bin/pytest tests/test_data_store.py::test_weather_fetcher_fetches_pollen_less_often_than_weather tests/test_data_store.py::test_weather_fetcher_preserves_stale_pollen_when_pollen_refresh_fails -v
```

Expected: pass.

### Task 4: Full Verification

**Files:**
- Verify all changed files.

- [ ] **Step 1: Run full suite**

Run:

```bash
make test
```

Expected: 0 failures.


# Pollen Count in Weather Ticker

**Date:** 2026-05-27  
**Status:** Approved

## Summary

Add a pollen level label to the end of the scrolling weather ticker, after the high/low temperatures.

**Before:**
```
light rain  H:85° L:62°
```

**After:**
```
light rain  H:85° L:62°  Pollen:HIGH
```

## Data Source

[Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api) — free, no API key required.

- Endpoint: `https://air-quality-api.open-meteo.com/v1/air-quality`
- Parameters: `latitude`, `longitude`, `hourly=grass_pollen,birch_pollen,alder_pollen,mugwort_pollen,olive_pollen,ragweed_pollen`, `forecast_days=1`
- The response contains hourly arrays; take the value at the current UTC hour index.
- Compute `max()` across all six pollen types for that hour.

## Pollen Level Mapping

| Index range | Label       |
|-------------|-------------|
| 0–10        | `LOW`       |
| 11–30       | `MEDIUM`    |
| 31–100      | `HIGH`      |
| > 100       | `VERY HIGH` |

## Changes Required

### `src/metro_display/weather.py`

- After the existing OpenWeatherMap call succeeds, make a second GET to the Open-Meteo Air Quality API using the same `coords`.
- Determine the current UTC hour index from `datetime.datetime.utcnow().hour`.
- Extract the six pollen hourly arrays and index them at the current hour.
- Compute `max()` of the six values; map to a label string.
- Add `'pollen': label` to the returned dict.
- If the Open-Meteo call raises any exception, log it and proceed without the `pollen` key (graceful degradation — the weather fetch itself still succeeds).

### `src/metro_display/app.py`

- In the weather ticker string construction (currently line 145), conditionally append `  Pollen:{weather['pollen']}` when the key is present:

```python
pollen_str = f"  Pollen:{weather['pollen']}" if 'pollen' in weather else ""
weather_str = f"{weather['weather']}  H:{weather['high']}° L:{weather['low']}°{pollen_str}"
```

### No other files change

`DataStore`, `WeatherFetcher`, `data_store.py`, `base.py`, and all other modules are untouched.

## Error Handling

- Pollen fetch failure is silent (logged to stdout only) — the weather ticker continues showing temp/high/low without the pollen segment.
- The existing weather error dot at `(44, 1)` is unaffected; pollen failure does not trigger it.

## Testing

- Add a unit test in `tests/test_weather.py` (or equivalent) that mocks both the OpenWeatherMap and Open-Meteo responses and asserts `pollen` is present with the correct label.
- Add a test for graceful degradation: if the Open-Meteo call raises, the returned dict has no `pollen` key and no exception propagates.
- Add a test for the ticker string construction in app logic: when `pollen` is present, it appears after the low temp; when absent, the string ends at `L:xx°`.

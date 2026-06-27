# Pollen Refresh Cadence Design

## Goal

Fetch OpenWeather weather data frequently while fetching Google Pollen data much less often, preserving API quota and keeping the display data shape unchanged.

## Design

- `Weather.get_weather(coords)` fetches only OpenWeather data and returns the existing weather dictionary without pollen.
- `Weather.get_pollen(coords)` fetches Google Pollen data and returns a display label string, or `None` if pollen data cannot be parsed.
- `WeatherFetcher` keeps one thread, one weather interval, and one pollen interval.
- `WeatherFetcher` stores the latest successful pollen label in memory and adds it to each weather result while it remains available.
- Weather failures still set the weather error flag. Pollen failures do not block weather updates and preserve stale pollen.

## Google Pollen Parsing

- Read `dailyInfo[0]["pollenTypeInfo"]`.
- Ignore pollen type entries without `indexInfo.value`.
- Choose the entry with the highest `indexInfo.value`.
- Return `indexInfo.category.upper()`. The example response returns `VERY LOW`.
- If no indexed pollen type exists, return `None`.

## Defaults

- Weather interval remains `120` seconds.
- Pollen interval defaults to `21600` seconds, or 6 hours.

## Tests

- Google Pollen example response parses as `VERY LOW`.
- Missing Google index data returns `None`.
- `Weather.get_weather` no longer calls the pollen API.
- `WeatherFetcher` fetches pollen on startup and then only after the pollen interval elapses.
- Pollen fetch errors preserve stale pollen while weather continues updating.


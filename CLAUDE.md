# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install deps (Mac/dev)
make install

# Install deps (Pi — installs system packages first)
make install-pi

# Run all tests
make test

# Run a single test
venv/bin/pytest tests/test_data_store.py::test_trains_fetcher_clears_error_on_recovery -v

# Run on the Pi
make run

# Systemd service management
make service-install
make service-status
make service-logs
make service-uninstall
```

## Architecture

**The key constraint:** `rgbmatrix` is a Pi-only C++ extension unavailable on Mac. All data modules (`metro_display/trains.py`, `metro_display/weather.py`, `metro_display/news.py`) are deliberately decoupled from it — they return plain Python dicts/lists. Only `metro_display/app.py` and `metro_display/base.py` import `rgbmatrix`, which is why tests run on Mac without mocking the hardware.

**Two-layer design:**
- **Data layer** (`metro_display/trains.py`, `metro_display/weather.py`, `metro_display/news.py`) — pure HTTP fetching, no display concerns. Return plain Python data; failures are represented as empty list/string or `None` depending on the source.
- **Display layer** (`metro_display/app.py`) — owns all `rgbmatrix` imports, color definitions, font loading, and rendering. Reads from `DataStore` each frame.

**Threading model:** Three daemon threads (`TrainsFetcher`, `WeatherFetcher`, `NewsFetcher` in `metro_display/data_store.py`) fetch data on independent intervals (10s / 120s / 18000s) and write to a shared `DataStore`. The render loop in `metro_display/app.py` reads from `DataStore` ~30fps without blocking on network. Each data source has its own `threading.Lock`; `get_*()` returns `(data, error_bool)` in one atomic operation.

**Error visibility:** When a fetcher fails, `set_*_error()` sets the error flag but preserves stale data. The render loop draws a 2×2 red pixel (`_draw_error_dot`) at a fixed coordinate per source to signal the failure without clearing the display.

**`metro_display/base.py`** — thin wrapper around `RGBMatrix` that parses all CLI `--led-*` flags and calls `self.run()`. `MetroDisplay` extends it; `python -m metro_display` is the entry point.

**Font loading** uses `FONTS_DIR` env var, defaulting to the bundled `fonts/` directory. Override in `.env` if fonts live elsewhere.

## Environment

Copy `.env.example` to `.env`. Required keys: `WMATA_KEY`, `OPENWEATHER_KEY`, `NEWS_KEY`. Optional: `WMATA_STATION_CODE` (default `E02`), `FONTS_DIR`.

`make run` loads `.env` and runs `sudo -E env PYTHONPATH=src python3 -m metro_display` to preserve the environment through privilege escalation and make the `src/` package importable. The systemd service uses `EnvironmentFile=` and `PYTHONPATH` for the same reason.

## Pi Deployment

The Pi requires `sudo` for GPIO access. When running manually from a checkout, preserve the environment and point Python at `src/`:

```bash
sudo -E env PYTHONPATH=src python3 -m metro_display --led-gpio-mapping adafruit-hat
```

`make run` handles this automatically.

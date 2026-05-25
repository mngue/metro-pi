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

**The key constraint:** `rgbmatrix` is a Pi-only C++ extension unavailable on Mac. All data modules (`trains.py`, `weather.py`, `news.py`) are deliberately decoupled from it — they return plain Python dicts/lists. Only `metro-display.py` and `base.py` import `rgbmatrix`, which is why tests run on Mac without mocking the hardware.

**Two-layer design:**
- **Data layer** (`trains.py`, `weather.py`, `news.py`) — pure HTTP fetching, no display concerns. Return plain Python data or raise exceptions.
- **Display layer** (`metro-display.py`) — owns all `rgbmatrix` imports, color definitions, font loading, and rendering. Reads from `DataStore` each frame.

**Threading model:** Three daemon threads (`TrainsFetcher`, `WeatherFetcher`, `NewsFetcher` in `data_store.py`) fetch data on independent intervals (10s / 120s / 18000s) and write to a shared `DataStore`. The render loop in `metro-display.py` reads from `DataStore` ~70fps without blocking on network. Each data source has its own `threading.Lock`; `get_*()` returns `(data, error_bool)` in one atomic operation.

**Error visibility:** When a fetcher fails, `set_*_error()` sets the error flag but preserves stale data. The render loop draws a 2×2 red pixel (`_draw_error_dot`) at a fixed coordinate per source to signal the failure without clearing the display.

**`base.py`** — thin wrapper around `RGBMatrix` that parses all CLI `--led-*` flags and calls `self.run()`. `MetroDisplay` extends it; `metro-display.process()` is the entry point.

**Font loading** uses `FONTS_DIR` env var (defaults to `../../fonts` relative to `metro-display.py`, which is the standard `rpi-rgb-led-matrix` install location). Override in `.env` if fonts live elsewhere.

## Environment

Copy `.env.example` to `.env`. Required keys: `WMATA_KEY`, `OPENWEATHER_KEY`, `NEWS_KEY`. Optional: `WMATA_STATION_CODE` (default `E02`), `FONTS_DIR`.

`make run` loads `.env` and runs `sudo -E python3` to preserve the environment through privilege escalation. The systemd service uses `EnvironmentFile=` for the same reason.

## Pi Deployment

The Pi requires `sudo` for GPIO access. `venv/bin/python3` must be used explicitly since `sudo` drops `PATH`:

```bash
sudo venv/bin/python3 src/metro-display.py --led-gpio-mapping adafruit-hat
```

`make run` handles this automatically.

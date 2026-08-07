# AGENTS.md

Shared instructions for AI coding agents working in this repository.

## Commands

```bash
# Install deps (Mac/dev)
make install

# Install deps (Pi - installs system packages first)
make install-pi

# Run all tests
make test

# Run a single test
venv/bin/pytest tests/test_data_store.py::test_trains_fetcher_clears_error_on_recovery -v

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

## Architecture

**The key constraint:** `rgbmatrix` is a Pi-only C++ extension unavailable on Mac. All data modules (`metro_display/trains.py`, `metro_display/weather.py`, `metro_display/news.py`) are deliberately decoupled from it; they return plain Python dicts/lists. Display code imports matrix APIs through `metro_display/matrix_backend.py`, which selects real Pi hardware by default and `RGBMatrixEmulator` when `METRO_DISPLAY_EMULATOR=1`.

**Two-layer design:**
- **Data layer** (`metro_display/trains.py`, `metro_display/weather.py`, `metro_display/news.py`) - pure HTTP fetching, no display concerns. Return plain Python data; failures are represented as empty list/string or `None` depending on the source.
- **Display layer** (`metro_display/app.py`) - owns color definitions, font loading, rendering, and display layout. Reads from `DataStore` each frame.

**Matrix backend:** `metro_display/base.py` imports `RGBMatrix` and `RGBMatrixOptions` from `metro_display/matrix_backend.py`; `metro_display/app.py` imports `graphics` from the same backend. Keep all direct `rgbmatrix` or `RGBMatrixEmulator` imports out of data modules so tests keep running on Mac.

**Threading model:** Three daemon threads (`TrainsFetcher`, `WeatherFetcher`, `NewsFetcher` in `metro_display/data_store.py`) fetch data on independent intervals (10s / 120s / 18000s) and write to a shared `DataStore`. The render loop in `metro_display/app.py` reads from `DataStore` ~30fps without blocking on network. Each data source has its own `threading.Lock`; `get_*()` returns `(data, error_bool)` in one atomic operation.

**Error visibility:** When a fetcher fails, `set_*_error()` sets the error flag but preserves stale data, and the fetcher logs the failure via `print()`. The render loop does not display fetch errors on the panel — it reads only the data half of `get_*()`'s `(data, error_bool)` tuple and keeps rendering the last good data. Check the process/service logs to see fetch failures.

**`metro_display/base.py`** - thin wrapper around `RGBMatrix` that parses all CLI `--led-*` flags and calls `self.run()`. `MetroDisplay` extends it; `python -m metro_display` is the entry point.

**Font loading** uses `FONTS_DIR` env var, defaulting to the bundled `fonts/` directory. Override in `.env` if fonts live elsewhere.

## Local Emulator

Use `make run-local` to run the app with `RGBMatrixEmulator` instead of Pi hardware. The browser emulator serves at `http://localhost:8888/`.

Use `make run-local-reload` during layout work. It watches `src/`, `fonts/`, `.env`, and `emulator_config.json`, then restarts the local display process when watched files change.

The local emulator uses a 64x96 logical canvas (`--led-rows=96 --led-cols=64`) to match the vertically stacked Pi panel layout without relying on Pi-only pixel mapping.

## Environment

Copy `.env.example` to `.env`. Required keys: `WMATA_KEY`, `OPENWEATHER_KEY`, `NEWS_KEY`. Optional: `WMATA_STATION_CODE` (default `E02`), `FONTS_DIR`, `STOCKS_KEY` (free Twelve Data key; without it, stocks silently drop out of the info rotation like any other unavailable source).

`make run` loads `.env` and runs `sudo -E env PYTHONPATH=src python3 -m metro_display` to preserve the environment through privilege escalation and make the `src/` package importable. The systemd service uses `EnvironmentFile=` and `PYTHONPATH` for the same reason.

## Pi Deployment

The Pi requires `sudo` for GPIO access. When running manually from a checkout, preserve the environment and point Python at `src/`:

```bash
sudo -E env PYTHONPATH=src python3 -m metro_display --led-gpio-mapping adafruit-hat
```

`make run` handles this automatically.

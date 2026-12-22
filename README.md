# Metro Pi

[![Tests](https://github.com/mngue/metro-pi/actions/workflows/tests.yml/badge.svg)](https://github.com/mngue/metro-pi/actions/workflows/tests.yml)

A Raspberry Pi LED sign that shows live DC Metro arrivals, along with weather, news, stocks, sports, and golf.

<img src="docs/images/display.jpg" width="600" alt="The LED display on a shelf, showing the date, time, weather, tickers, and four upcoming Green Line trains">

## What it shows

- **Trains:** the next six arrivals at one WMATA station, refreshed every 10 seconds
- **Weather:** temperature, humidity, conditions, and optional pollen level
- **Weather alerts:** scroll across the middle row, flanked by two cats
- **Rotating info row:** when there is no alert, stock indices, live scores for DC and Maryland teams, and the PGA leaderboard take turns, with an occasional cat
- **News:** a ticker of top US headlines

The rotation skips anything with nothing current to show, such as stocks on weekends or golf between tournaments. The panel dims itself overnight.

## Hardware

- A Raspberry Pi (the setup script rejects the Pi 5)
- Three 64x32 RGB LED panels, stacked vertically into one 64x96 display
- An Adafruit RGB Matrix HAT, or wiring that matches its GPIO mapping

If your panels differ, change `LED_FLAGS` in the [Makefile](Makefile). The screen layout assumes a 64x96 canvas.

## Try it without hardware

You need Python 3.11 or newer.

```bash
make install
cp .env.example .env    # then add your API keys
make run-local
```

Open <http://localhost:8888/> to see the display in the browser. `make run-local-reload` does the same and restarts when files change.

<img src="docs/images/emulator.gif" width="256" alt="Animated rendering of the display with scrolling tickers, a walking cat, and six rows of train arrivals">

*Rendered from the app's own frame loop with sample data.*

| Variable | Required | Source |
|---|---|---|
| `WMATA_KEY` | Yes | [WMATA](https://developer.wmata.com/) |
| `OPENWEATHER_KEY` | Yes | [OpenWeather](https://openweathermap.org/api) One Call API 3.0 |
| `NEWS_KEY` | Yes | [NewsAPI](https://newsapi.org/) |
| `POLLEN_KEY` | No | [Google Pollen API](https://developers.google.com/maps/documentation/pollen) |
| `WMATA_STATION_CODE` | No | Defaults to `E02`, Shaw-Howard University |
| `NO_ALERT_ANIMATION` | No | `cat` (default), `sleeping-cat`, `weather`, or `off` |

Stocks, sports, and golf need no key. They use unofficial Yahoo Finance and ESPN endpoints, which may change without notice.

## Run it on a Pi

On Raspberry Pi OS Bookworm or newer, clone the repo, create `.env` as above, then run:

```bash
bash scripts/setup-pi.sh
```

The script installs the system packages, builds the LED matrix bindings, disables onboard audio (which causes flicker), and starts a systemd service. Add `--dry-run` to preview the steps. Reboot when it finishes.

Use `make service-status` and `make service-logs` to check on it.

## How it works

```mermaid
flowchart LR
    APIs[Web APIs] --> Fetchers[One polling thread per source]
    Fetchers --> Store[Thread-safe store]
    Store --> Loop[30 fps render loop]
    Loop --> Backend{Matrix backend}
    Backend --> Panels[LED panels]
    Backend --> Emulator[Browser emulator]
```

- **Network calls never block drawing.** Each source polls on its own thread and interval, and the render loop only reads the latest stored value.
- **Failures keep the last good data.** A failed request sets an error flag but leaves the old value in place, so an outage does not blank the sign.
- **Trains are the exception.** An old arrival time can make someone miss a train, so if the feed is failing and the data is over 60 seconds old, the train rows are hidden.
- **Hardware is isolated.** Only one module imports the Pi-only matrix library, so the app and its tests also run on a laptop.

## Tests

```bash
make test
```

The tests need no hardware or API keys.

## Credits and license

- [rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix) by Henner Zeller drives the panels. `src/metro_display/base.py` is adapted from its Python samples.
- [RGBMatrixEmulator](https://github.com/ty-porter/RGBMatrixEmulator) by Ty Porter powers the browser emulator.
- The bundled fonts are public domain. See [fonts/AUTHORS](fonts/AUTHORS).

Licensed under the [GNU General Public License](LICENSE), version 2 or later.

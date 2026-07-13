# Metro Pi

A Raspberry Pi LED matrix display for nearby WMATA trains, weather, and news.

## Setup

Copy the example environment file and fill in the required API keys:

```bash
cp .env.example .env
```

Required keys:

- `WMATA_KEY`
- `OPENWEATHER_KEY`
- `NEWS_KEY`

Install dependencies:

```bash
make install
```

On a Raspberry Pi, use:

```bash
make install-pi
```

## Run Locally

Run the display with the RGB matrix emulator:

```bash
make run-local
```

The emulator is available at <http://localhost:8888/>.

For local layout work with automatic restarts:

```bash
make run-local-reload
```

## Run on Pi

```bash
make run
```

## Tests

```bash
make test
```

## Attribution

Flight data provided by [adsb.fi](https://adsb.fi/) for personal, non-commercial use.

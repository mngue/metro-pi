# Structural Refactor: Single Responsibility and Encapsulation

**Date:** 2026-08-07
**Status:** Approved

## Problem

The codebase works but has accumulated two large duplication centers and one
correctness bug that the duplication hides.

`data_store.py` (384 lines) is roughly 80% mechanical repetition: seven
identical `get_x` / `set_x` / `set_x_error` triplets over seven separate locks,
plus six Thread subclasses that differ only in which function they call and
their poll interval.

`app.py` (425 lines) puts five responsibilities in one file — color and font
constants, airline livery data, weather color mapping, the render loop, and the
dim schedule — and its `run()` method is ~150 lines containing the same scroll
state machine copy-pasted five times.

Failure signaling is inconsistent across the data layer, and that inconsistency
is a live bug (see "Failure semantics" below).

## Goals

- One responsibility per module; no module holding five unrelated concerns.
- Source state properly encapsulated rather than smeared across 21 methods.
- One fetcher thread class, not six.
- One scroll state machine, not five copies.
- Consistent, meaningful failure signaling across all seven sources.
- AGENTS.md accurately describing the current seven-source architecture.

## Non-goals

- No new features or data sources.
- No change to the panel layout or what renders where (beyond the wrap-glitch
  fix noted below).
- No change to `base.py` (CLI/matrix bootstrap) or `matrix_backend.py`.
- No deep package nesting. The repo is ~1,400 lines of source; a `sources/`
  subpackage would be ceremony.

## Module layout

Flat, one job per file.

| File | Responsibility |
|---|---|
| `app.py` | Wiring and the frame loop. Target ~80 lines, from 425. |
| `store.py` | `SourceState` and `DataStore`. |
| `fetchers.py` | `PollingFetcher` and the source registry. |
| `theme.py` | Colors, lazily-loaded fonts, airline liveries, rail colors, temp/humidity mapping. |
| `layout.py` | Y-coordinates and geometry constants. |
| `ticker.py` | The horizontal scroll state machine. |
| `panels.py` | The `_draw_*` methods, as functions taking `(canvas, ...)`. |
| `trains.py` `weather.py` `news.py` `flights.py` `stocks.py` `sports.py` `golf.py` | Unchanged locations; normalized internals. |
| `info_rotation.py` `flight_ticker.py` `no_alert_animation.py` | Already pure logic. Untouched. |

`store.py` and `fetchers.py` together replace `data_store.py`, which is deleted.

## Design

### SourceState

One object owns the value, the error flag, and the lock that guards them — the
triplet currently spread across three methods per source.

```python
class SourceState:
    def __init__(self, default):
        self._lock = threading.Lock()
        self._value = default
        self._error = False

    def get(self):
        """Returns (value, error_bool) in one lock acquisition."""
        with self._lock:
            return self._value, self._error

    def set(self, value):
        with self._lock:
            self._value = value
            self._error = False

    def set_error(self):
        """Flags an error, preserving the last good value."""
        with self._lock:
            self._error = True
```

`DataStore` builds one `SourceState` per registry entry and exposes them as
named attributes:

```python
store.trains.get()        # -> (data, error)
store.weather.set(data)
store.golf.set_error()
```

Adding a source becomes one registry line instead of ~30 lines of boilerplate.

### Source registry and PollingFetcher

A single registry declares each source's name, default value, fetch callable,
and interval. One generic thread class replaces all six subclasses:

```python
class PollingFetcher(threading.Thread):
    def __init__(self, name, state, fetch, interval): ...

    def run(self):
        while not self._stop.is_set():
            try:
                self._state.set(self._fetch())
            except SourceUnavailable as e:
                # Permanent setup failure — stop polling entirely.
                print(f"{self._name}: {e}")
                self._state.set_error()
                return
            except Exception as e:
                print(f"{self._name}: {e}")
                self._state.set_error()
            self._stop.wait(self._interval)
```

Weather and flights have real extra setup — coords resolution, pollen
sub-cadence, flight radius. That is expressed as a **fetch-function factory**:
a callable that lazily resolves coords on first invocation and thereafter
behaves like any other fetch function. This keeps both on the single generic
thread rather than justifying bespoke classes.

Weather's pollen sub-cadence (fetch pollen every 6h while weather polls every
120s) lives inside its fetch-function closure, which keeps the slower cadence
private to weather instead of leaking into the generic fetcher.

### Failure semantics

**This is the one behavioral fix, and it is the reason the refactor is worth
doing.**

Today, failure is signaled as `[]` (trains, flights), `''` (news), `None`
(weather, stocks), or `{}` (golf). Only the weather and stocks fetchers check
for it. So **a trains, sports, or golf fetch failure currently records
"success with empty data" and clears the error flag** — the stale-data
preservation that `set_error` exists to provide never happens for those three.

After this refactor, source functions **raise on genuine fetch or parse
failure**. `PollingFetcher` converts the exception to `set_error()`, preserving
stale data. The per-source `is None` checks disappear.

The distinction to hold to: **empty is not failure.**

| Result | Meaning | Signal |
|---|---|---|
| Sports `[]` | No live games right now | Empty, success |
| Golf `{}` | No tournament this week | Empty, success |
| Flights `[]` | No aircraft overhead | Empty, success |
| Trains `[]` | No trains predicted | Empty, success |
| Any source | HTTP error, bad JSON, missing expected key | **Raise** |

This is what makes the error flag mean something.

### Ticker

One class owns `(x_pos, loop_start, hold)` and the hold → scroll → wrap
transitions currently hand-copied five times:

```python
class Ticker:
    """Horizontal scroll state for one strip: holds at origin for `hold`
    seconds, scrolls left, wraps when fully off-screen. Content narrower
    than the canvas stays pinned at origin."""

    def __init__(self, hold=2.0): ...
    def advance(self, now, content_width, canvas_width, delta): ...
    @property
    def x(self): ...
    def reset(self): ...
```

Call sites collapse from ~18 lines to two:

```python
width = panels.draw_news(canvas, news, news_ticker.x)
news_ticker.advance(now, width, canvas.width, scroll_delta)
```

The current code redraws at x=0 in the same frame on wrap, so there is no blank
frame. That behavior is preserved — `advance` reports whether a wrap occurred so
the caller can redraw once.

This also erases an existing drift bug: the weather ticker draws with `b_font`
at y=22, but its hand-copied wrap-redraw uses `body_font` at y=23, producing a
one-frame glitch on every wrap. With one call site, the mismatch cannot recur.

### theme, layout, panels

`theme.py` takes the colors, rail colors, airline liveries, and the
temp/humidity color mapping. Fonts move behind a lazy accessor so importing
`theme` does not hit the filesystem — currently `app.py` loads five fonts at
import time as module globals.

`layout.py` takes the y-coordinates and geometry constants presently scattered
through `app.py` as bare literals (y=39 news, y=22 weather, y=30 info, 55 train
base, the flight chip block).

`panels.py` takes the `_draw_*` methods as free functions over `(canvas, ...)`.
They do not need `self`; they need a canvas.

### Incidental cleanup

- Delete `_draw_closed()` (never called) and `closed_font` (exists only for it).
- Delete `src/metro_display/.no_alert_animation.py.swp`, a vim swap file
  committed to the repo. Add `*.swp` to `.gitignore`.
- Move env reads from import time to call time in `trains.py`, `news.py`, and
  `weather.py`, so `load_dotenv()` ordering stops being load-bearing and the
  keys become testable. (`flights.py` already reads at call time.)
- Rate-limit the render loop's exception print. Currently a persistent fault
  prints at 30fps.
- Delete the 8 stale tests in `test_no_alert_animation.py` that assert removed
  animation art (sleeping-cat frames, a 4-position walk cycle, row y=24). The
  file has 13 tests; the other 5 pass and are kept.

## Testing

New unit tests:

- `SourceState` — get/set/set_error, stale-data preservation, concurrent access.
- `PollingFetcher` — success, exception → `set_error`, recovery clears the flag,
  `SourceUnavailable` stops the thread.
- `Ticker` — pinned when narrower than canvas, hold-then-scroll, wrap, reset.

Migrated tests:

- `test_data_store.py` (677 lines) is rewritten against the new API. It shrinks
  substantially: seven near-identical per-source blocks become one parameterized
  set plus the source-specific cases (weather pollen cadence, flights env
  coords).
- Per-source tests asserting sentinel returns on failure
  (e.g. `test_get_nearby_returns_empty_list_on_exception`) flip to asserting a
  raise.

Untouched: `test_flight_ticker.py`, `test_info_rotation.py`,
`test_matrix_backend.py`, `test_dev_reload.py`, and the pure-logic portions of
the per-source tests.

**Baseline:** 122 passing, 8 failing (the stale animation tests). Target: all
passing, with the 8 deleted.

## Verification

- `make test` green.
- `make run-local` under RGBMatrixEmulator, confirming each region still renders
  and each ticker still scrolls and wraps.
- **Not verifiable here:** rendering on real Pi hardware. The panel-level visual
  check is the user's.

## Delivery

Staged commits by layer, each green on its own so the series can be bisected or
stopped partway:

1. Cleanup — swap file, `.gitignore`, dead `_draw_closed`, stale tests.
2. Data layer — `store.py`, `fetchers.py`, source normalization, delete
   `data_store.py`.
3. Render layer — `theme.py`, `layout.py`, `ticker.py`, `panels.py`, thin
   `app.py`.
4. Docs — AGENTS.md rewritten for the seven-source architecture.

## AGENTS.md update

AGENTS.md currently documents three data sources and three threads. There are
seven of each; stocks, sports, golf, flights, and the info rotation are entirely
undocumented. The rewrite covers:

- The seven sources, their intervals, and their return shapes.
- The two-layer split and why `rgbmatrix` must stay out of the data layer.
- The registry + `SourceState` + `PollingFetcher` model, and how to add a source.
- Failure semantics: raise on failure, empty is not failure, stale data is
  preserved and the error flag is set.
- The `Ticker` contract and the panel layout map.

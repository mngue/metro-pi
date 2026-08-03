# Info Rotation (Stocks / Sports / Golf) — Design

**Date:** 2026-08-03
**Status:** Approved for planning

## Goal

The "no alert" cat animation currently occupies the alert row (y≈23-32)
constantly — it draws on every single frame whenever there's no active
weather alert, which is nearly always. That's wasted space. Replace the
constant cat with a **rotation** among the cat and three new informational
sources — stock indices, a handful of specific sports teams, and a PGA
leaderboard — so the row shows something useful most of the time and the cat
still makes an appearance, just not monopolizing the space.

## Non-Goals (YAGNI)

- Configurability of which teams/indices are tracked (hardcoded list, like
  `airline_colors` today).
- Smooth/animated transitions between rotation items — a hard cut when the
  timer expires, same as every other ticker's wraparound today.
- Live play-by-play detail for sports (score + period + clock is enough;
  no drive charts, at-bat detail, etc).
- Historical/postgame recap — once a game is final and no next game is within
  the lookahead window, the team simply drops out of rotation.
- Any new required `.env` keys — all three new sources use free,
  unauthenticated endpoints.

## Architecture

Slots into the existing two-layer design and daemon-fetcher model. No new
concepts — three more data modules, three more fetchers, and one new render
selector.

```
StocksFetcher (daemon thread, 120s) -> Stocks.get_indices()      -> DataStore.set_stocks(list)
SportsFetcher (daemon thread, 60s)  -> Sports.get_active_teams()  -> DataStore.set_sports(list)
GolfFetcher   (daemon thread, 120s) -> Golf.get_leaderboard()     -> DataStore.set_golf(list)

render loop (app.py, ~30fps)
   -> when weather has no alert:
        InfoRotation picks {cat, stocks, sports, golf} from what's available
        -> draws cat sprite, or scrolls the selected text string
```

### 1. Data layer

Three new modules, mirroring `flights.py`/`weather.py` (plain-Python return
values, no `rgbmatrix`/display imports, failures → `[]`).

**`metro_display/stocks.py`** — Yahoo Finance chart API, no key:

```
GET https://query1.finance.yahoo.com/v8/finance/chart/%5EDJI   (Dow)
GET https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC  (S&P 500)
GET https://query1.finance.yahoo.com/v8/finance/chart/%5EIXIC  (Nasdaq)
```

`Stocks.get_indices()` fetches all three and returns:

```python
[
    {"label": "DOW", "price": 34567.12, "pct_change": 0.42},
    {"label": "S&P", "price": 4321.55, "pct_change": -0.11},
    {"label": "NASDAQ", "price": 13456.78, "pct_change": 0.23},
]
```

- `price` from `chart.result[0].meta.regularMarketPrice`.
- `pct_change` computed as `(price - previousClose) / previousClose * 100`,
  using `chart.result[0].meta.previousClose`.
- Any single index's request failing drops just that index from the list
  (partial data is fine); all three failing → `[]`.
- This is an unofficial/undocumented endpoint — wrap requests defensively;
  total failure surfaces as the normal error flag, stale data preserved.

**`metro_display/sports.py`** — ESPN's public site API, no key. Hardcoded
team table:

```python
_TEAMS = [
    {"code": "COM",    "sport": "football", "league": "nfl",                      "team_id": "wsh"},
    {"code": "WIZ",    "sport": "basketball", "league": "nba",                    "team_id": "wsh"},
    {"code": "MYS",    "sport": "basketball", "league": "wnba",                   "team_id": "wsh"},
    {"code": "MD-MBB", "sport": "basketball", "league": "mens-college-basketball", "team_id": "120"},
    {"code": "MD-WBB", "sport": "basketball", "league": "womens-college-basketball", "team_id": "120"},
    {"code": "MD-FB",  "sport": "football", "league": "college-football",        "team_id": "120"},
]
```

ESPN reuses the same numeric school ID (`120` for Maryland) across a
school's teams in most sports, confirmed for men's basketball and football.
The women's basketball ID is assumed identical but not independently
verified — confirm against a live `.../womens-college-basketball/teams/120`
response during implementation before relying on it.

For each team, `GET https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule`,
find the event that is either in progress or the soonest upcoming one within
7 days. `Sports.get_active_teams()` returns only teams with something timely:

```python
[
    {"code": "COM", "status": "live", "opponent": "DAL", "score": "24-17", "period": "Q4", "clock": "2:15"},
    {"code": "MD-MBB", "status": "upcoming", "opponent": "DUKE", "when": "Sun 1:00PM"},
]
```

- **live**: `competitions[0].status.type.state == "in"`. Score from each
  `competitors[]` entry's `score` (own team vs. opponent, keyed by
  `homeAway`); `period` from `status.period`; `clock` from
  `status.displayClock`.
- **upcoming**: nearest event with `state == "pre"` and `date` within 7 days
  of now. `when` is that event's local date/time, formatted short (e.g.
  `Sun 1:00PM`).
- **idle** (no live game, no event within 7 days — off-season, bye week,
  etc.): team omitted from the returned list entirely.
- A single team's request failing just drops that team; doesn't fail the
  whole fetch.

**`metro_display/golf.py`** — ESPN's public site API, no key:

```
GET https://site.api.espn.com/apis/site/v2/sports/golf/pga/scoreboard
```

`Golf.get_leaderboard()`:

- If `events` is empty/missing → no active tournament → return `[]`.
- Otherwise take the current event's `competitions[0].competitors[]`, sorted
  by `order` ascending, top 5:

```python
[
    {"position": 1, "name": "Scheffler", "score": "-18"},
    {"position": 2, "name": "McIlroy", "score": "-15"},
    ...
]
```

- `name` from `athlete.fullName` (last name only — see Display Layer for
  formatting); `score` from the competitor's `score` field as-is (e.g.
  `"-18"`, `"E"`).

### 2. Shared state — `metro_display/data_store.py`

Three new slots, each following the exact existing pattern (own lock,
`get_*` returns `(data, error_bool)`, `set_*` clears error, `set_*_error`
preserves stale data):

- `_stocks_lock` / `_stocks = []` / `_stocks_error`
- `_sports_lock` / `_sports = []` / `_sports_error`
- `_golf_lock` / `_golf = []` / `_golf_error`

Three new fetcher classes, modeled directly on `NewsFetcher` (simple
interval loop, no special coord/pollen handling needed):

- `StocksFetcher(data_store, interval=120)` → `Stocks.get_indices()`
- `SportsFetcher(data_store, interval=60)` → `Sports.get_active_teams()`
- `GolfFetcher(data_store, interval=120)` → `Golf.get_leaderboard()`

All three: daemon thread, `stop()` via `threading.Event`, started in
`app.py` alongside the existing four fetchers.

### 3. Rotation — `metro_display/info_rotation.py`

New module, pure logic (no display imports, testable with injected
clock/random), replacing the constant-cat behavior in the "no alert"
branch.

```python
class InfoRotation:
    def __init__(self, rng=random, min_duration=20.0, max_duration=45.0):
        ...

    def current(self, now, available_types):
        """Returns the currently selected type ('cat'/'stocks'/'sports'/'golf').
        Picks a new type (excluding the current one) whenever the random
        duration for the current selection has elapsed, or the current
        selection is no longer in `available_types`."""
```

- `available_types` is computed each frame in `app.py` from what data is
  present: `cat` is always available (guaranteed fallback); `stocks` if
  `get_stocks()` data is non-empty; `sports` if `get_sports()` data is
  non-empty; `golf` if `get_golf()` data is non-empty.
- Each selection holds for a random duration in `[min_duration,
  max_duration)` seconds (default 20-45s) before picking again.
- The next pick excludes whatever was just showing, so it doesn't repeat
  back-to-back (falls back to repeating only if it's the sole available
  type).
- If the currently-showing type stops being available mid-display (e.g. a
  live game just went final and nothing else is upcoming), it's treated as
  expired immediately and a new type is picked from what remains.

### 4. Display layer — `metro_display/app.py`

The existing branch:

```python
else:
    alert_x_pos = 0.0
    self._draw_no_alert_animation(no_alert_animation, now)
```

becomes: ask `InfoRotation` for the current type, then either draw the cat
(exactly as today, via `_draw_no_alert_animation`) or scroll the
corresponding text string using the **same scroll/wraparound mechanic**
already used for the weather/news/alert tickers (dwell, scroll left,
wrap at 0 once fully off-screen) — one shared set of state vars
(`info_x_pos`, `info_loop_0`), reset whenever the rotation switches types.

Text built per type, single concatenated line, body font, orange (matching
board-wide ticker color):

- **stocks**: `"DOW 34,567 +0.4%   S&P 4,321 -0.1%   NASDAQ 13,456 +0.2%"`.
  Plain orange text, no per-index coloring — matches every other ticker on
  the board.
- **sports**: one entry per active team, joined with gaps —
  `"COM 24-17 Q4 2:15   MD-MBB vs DUKE Sun 1:00PM"`. Live entries show
  score+period+clock; upcoming entries show `vs {opponent} {when}`.
- **golf**: `"1.SCHEFFLER -18  2.MCILROY -15  3.RAHM -14  4.THOMAS -12  5.FINAU -11"`
  — position + last name + score, space-joined.

Error dots: each of the three new sources gets a `_draw_error_dot` call at a
fixed coordinate when its error flag is set (stale data still shown),
consistent with every existing source.

### 5. Config

No new `.env` keys. All endpoints are free and unauthenticated.

## Testing

All Mac-runnable (no `rgbmatrix`), mirroring the existing suite:

- **`tests/test_stocks.py`**: parse a sample Yahoo chart response → correct
  price/pct_change; one index failing doesn't drop the others; all failing
  → `[]`.
- **`tests/test_sports.py`**: live-game parsing (score/period/clock);
  upcoming-game parsing (opponent/when) within the 7-day window; a team
  with no live/near-term game is omitted; one team's request failing
  doesn't affect others.
- **`tests/test_golf.py`**: empty `events` → `[]`; top-5 ordering by
  `order`; name/score field extraction.
- **`test_data_store.py`** additions: `StocksFetcher`/`SportsFetcher`/
  `GolfFetcher` each clear error on recovery and preserve stale data on
  error, following the existing fetcher test style.
- **`tests/test_info_rotation.py`**: with an injected fixed `rng` and
  manually advanced `now`, verify a selection holds for its chosen duration,
  a new pick excludes the just-shown type, and a type dropping out of
  `available_types` forces an immediate re-pick.

## Defaults Summary

| Setting                  | Default |
|--------------------------|---------|
| Stocks data source       | Yahoo Finance chart API (free, no key) |
| Stocks refresh interval  | 120 s |
| Sports data source       | ESPN site API (free, no key) |
| Sports refresh interval  | 60 s |
| Sports lookahead window  | 7 days |
| Golf data source         | ESPN site API (free, no key) |
| Golf refresh interval    | 120 s |
| Golf leaderboard size    | top 5 |
| Rotation hold duration   | random, 20-45 s |
| Rotation row             | y ≈ 23-32 (existing cat/alert row) |
| Ticker text color        | orange (board-wide) |

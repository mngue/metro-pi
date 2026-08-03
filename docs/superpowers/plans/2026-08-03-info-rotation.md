# Info Rotation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the constantly-walking "no alert" cat with a rotation among the cat and three new informational sources — stock indices, a fixed set of sports teams, and a PGA leaderboard — so the alert row shows something useful most of the time.

**Architecture:** Follows the existing two-layer design exactly. Three new pure data modules (`stocks.py`, `sports.py`, `golf.py`) fetch from free/no-key APIs and return plain dicts, mirroring `flights.py`/`weather.py`. Three new daemon fetchers feed `DataStore`. A new pure module `info_rotation.py` holds the random-hold-duration picker and the three text formatters (no display imports, mirrors `flight_ticker.py`). `app.py` reads what's available each frame, asks the rotation which type is current, and either draws the existing cat sprite or scrolls the selected text — reusing the same scroll/wraparound mechanic already used for the weather/news/alert tickers.

**Tech Stack:** Python 3, `requests`, `pytest`, `unittest.mock`, rgbmatrix `graphics` (Pi-only, kept out of tested code).

## Global Constraints

- No new `.env` keys — all three sources are free, unauthenticated endpoints.
- No `rgbmatrix`/`RGBMatrixEmulator` imports in any data or logic module — only `app.py` may import `graphics`.
- Sports lookahead window: 7 days. Teams with no live game and no game within that window are omitted entirely, not shown as "idle."
- Rotation hold duration: random, uniformly distributed in **[20.0, 45.0)** seconds.
- Ticker text color: orange (board-wide convention), body font, drawn at baseline y=30 (existing alert-text baseline).
- A live weather alert still fully overrides the rotation, exactly as it overrides the cat today — no changes to that precedence.

---

## File Structure

- **Create** `src/metro_display/stocks.py` — HTTP fetch of 3 major indices via Yahoo Finance's chart API. No display imports. Returns `list[dict]`, partial/total failure drops entries, never raises.
- **Create** `tests/test_stocks.py`
- **Create** `src/metro_display/sports.py` — HTTP fetch of 6 hardcoded teams' schedules via ESPN's site API; returns only teams with a live or near-term game. No display imports.
- **Create** `tests/test_sports.py`
- **Create** `src/metro_display/golf.py` — HTTP fetch of the PGA leaderboard via ESPN's site API; top 5, `[]` when no active tournament. No display imports.
- **Create** `tests/test_golf.py`
- **Modify** `src/metro_display/data_store.py` — add stocks/sports/golf slots + `StocksFetcher`/`SportsFetcher`/`GolfFetcher`.
- **Modify** `tests/test_data_store.py` — add tests for the three new slots/fetchers.
- **Create** `src/metro_display/info_rotation.py` — pure `InfoRotation` picker class + `format_stocks_text`/`format_sports_text`/`format_golf_text`. No display imports.
- **Create** `tests/test_info_rotation.py`
- **Modify** `src/metro_display/app.py` — start 3 fetchers, replace the no-alert branch with the rotation + scrolling ticker.

Run tests with `make test` (which is `venv/bin/pytest`). Single test: `venv/bin/pytest tests/test_stocks.py::test_name -v`.

---

## Task 1: Stock indices data module (`stocks.py`)

**Files:**
- Create: `src/metro_display/stocks.py`
- Test: `tests/test_stocks.py`

**Interfaces:**
- Produces: `Stocks.get_indices() -> list[dict]`, each dict `{"label": str, "price": float, "pct_change": float}`. `INDICES` module constant: `list[{"label": str, "symbol": str}]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_stocks.py`:

```python
# tests/test_stocks.py
from unittest.mock import patch, MagicMock
from metro_display.stocks import Stocks, INDICES


def _index_response(price, previous_close):
    mock = MagicMock()
    mock.json.return_value = {
        "chart": {"result": [{"meta": {
            "regularMarketPrice": price,
            "previousClose": previous_close,
        }}]}
    }
    return mock


def test_get_indices_returns_price_and_pct_change_for_each_index():
    responses = [
        _index_response(34567.12, 34427.0),
        _index_response(4321.55, 4326.30),
        _index_response(13456.78, 13425.90),
    ]

    with patch("metro_display.stocks.requests.get", side_effect=responses):
        result = Stocks.get_indices()

    assert len(result) == 3
    assert [r["label"] for r in result] == ["DOW", "S&P", "NASDAQ"]
    assert result[0]["price"] == 34567.12
    assert round(result[0]["pct_change"], 3) == round((34567.12 - 34427.0) / 34427.0 * 100, 3)
    assert round(result[1]["pct_change"], 3) == round((4321.55 - 4326.30) / 4326.30 * 100, 3)


def test_get_indices_skips_one_that_fails():
    responses = [
        _index_response(34567.12, 34427.0),
        Exception("timeout"),
        _index_response(13456.78, 13425.90),
    ]

    with patch("metro_display.stocks.requests.get", side_effect=responses):
        result = Stocks.get_indices()

    assert [r["label"] for r in result] == ["DOW", "NASDAQ"]


def test_get_indices_returns_empty_list_when_all_fail():
    with patch("metro_display.stocks.requests.get", side_effect=Exception("down")):
        result = Stocks.get_indices()

    assert result == []


def test_indices_config_has_three_major_indices():
    assert [i["label"] for i in INDICES] == ["DOW", "S&P", "NASDAQ"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_stocks.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'metro_display.stocks'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/stocks.py`:

```python
#!/usr/bin/env python
import requests

API_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
INDICES = [
    {"label": "DOW", "symbol": "%5EDJI"},
    {"label": "S&P", "symbol": "%5EGSPC"},
    {"label": "NASDAQ", "symbol": "%5EIXIC"},
]


class Stocks:
    @staticmethod
    def get_indices():
        """Return [{label, price, pct_change}, ...], one entry per index
        that fetched successfully. [] if every index fails."""
        results = []
        for index in INDICES:
            try:
                url = API_URL.format(symbol=index["symbol"])
                response = requests.get(url, timeout=10).json()
                meta = response["chart"]["result"][0]["meta"]
                price = meta["regularMarketPrice"]
                previous_close = meta.get("previousClose", meta.get("chartPreviousClose"))
                pct_change = (price - previous_close) / previous_close * 100
                results.append({
                    "label": index["label"],
                    "price": price,
                    "pct_change": pct_change,
                })
            except Exception as e:
                print(f"Stocks: {index['label']} fetch error: {e}")
        return results
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_stocks.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/stocks.py tests/test_stocks.py
git commit -m "feat: add stock indices data module (Yahoo Finance, no key)"
```

---

## Task 2: Sports data module (`sports.py`)

**Files:**
- Create: `src/metro_display/sports.py`
- Test: `tests/test_sports.py`

**Interfaces:**
- Produces: `Sports.get_active_teams(now=None) -> list[dict]`. Live entry: `{"code": str, "status": "live", "opponent": str, "score": str, "period": str, "clock": str}`. Upcoming entry: `{"code": str, "status": "upcoming", "opponent": str, "when": str}`. `TEAMS` module constant: `list[{"code", "sport", "league", "team_id"}]`, 6 entries.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_sports.py`:

```python
# tests/test_sports.py
import datetime
from unittest.mock import patch, MagicMock
from metro_display.sports import Sports, TEAMS

NOW = datetime.datetime(2026, 9, 13, 12, 0, tzinfo=datetime.timezone.utc)


def _response(payload):
    mock = MagicMock()
    mock.json.return_value = payload
    return mock


def _idle_response():
    return _response({"team": {"id": "0"}, "events": []})


def _live_response(our_id, our_score, opp_id, opp_abbr, opp_score, period, clock):
    return _response({
        "team": {"id": our_id},
        "events": [{
            "date": "2026-09-13T12:00Z",
            "competitions": [{
                "status": {"type": {"state": "in", "completed": False}, "period": period, "displayClock": clock},
                "competitors": [
                    {"homeAway": "home", "team": {"id": opp_id, "abbreviation": opp_abbr},
                     "score": {"value": float(opp_score), "displayValue": str(opp_score)}},
                    {"homeAway": "away", "team": {"id": our_id, "abbreviation": "US"},
                     "score": {"value": float(our_score), "displayValue": str(our_score)}},
                ],
            }],
        }],
    })


def _upcoming_response(our_id, opp_id, opp_abbr, event_date_iso, state="pre"):
    return _response({
        "team": {"id": our_id},
        "events": [{
            "date": event_date_iso,
            "competitions": [{
                "status": {"type": {"state": state, "completed": False}, "period": 0, "displayClock": "0:00"},
                "competitors": [
                    {"homeAway": "home", "team": {"id": opp_id, "abbreviation": opp_abbr},
                     "score": {"value": 0.0, "displayValue": "0"}},
                    {"homeAway": "away", "team": {"id": our_id, "abbreviation": "US"},
                     "score": {"value": 0.0, "displayValue": "0"}},
                ],
            }],
        }],
    })


def test_get_active_teams_includes_live_game():
    responses = [
        _live_response("28", 24, "21", "PHI", 17, 4, "2:15"),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = Sports.get_active_teams(now=NOW)

    assert len(result) == 1
    entry = result[0]
    assert entry["code"] == TEAMS[0]["code"]
    assert entry["status"] == "live"
    assert entry["opponent"] == "PHI"
    assert entry["score"] == "24-17"
    assert entry["period"] == "Q4"
    assert entry["clock"] == "2:15"


def test_get_active_teams_includes_upcoming_game_within_window():
    event_date_iso = "2026-09-15T18:00Z"
    responses = [
        _upcoming_response("28", "21", "DAL", event_date_iso),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = Sports.get_active_teams(now=NOW)

    assert len(result) == 1
    entry = result[0]
    expected_dt = datetime.datetime(2026, 9, 15, 18, 0, tzinfo=datetime.timezone.utc).astimezone()
    assert entry["status"] == "upcoming"
    assert entry["opponent"] == "DAL"
    assert entry["when"] == expected_dt.strftime("%a %I:%M%p").upper()


def test_get_active_teams_omits_teams_with_no_near_term_game():
    responses = [_idle_response() for _ in TEAMS]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = Sports.get_active_teams(now=NOW)

    assert result == []


def test_get_active_teams_omits_upcoming_game_outside_lookahead_window():
    event_date_iso = "2026-10-01T18:00Z"  # 18 days out, outside the 7-day window
    responses = [
        _upcoming_response("28", "21", "DAL", event_date_iso),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = Sports.get_active_teams(now=NOW)

    assert result == []


def test_get_active_teams_skips_completed_games_when_finding_next_upcoming():
    past_event = {
        "date": "2026-09-06T18:00Z",
        "competitions": [{
            "status": {"type": {"state": "post", "completed": True}, "period": 4, "displayClock": "0:00"},
            "competitors": [
                {"homeAway": "home", "team": {"id": "21", "abbreviation": "PHI"},
                 "score": {"value": 10.0, "displayValue": "10"}},
                {"homeAway": "away", "team": {"id": "28", "abbreviation": "US"},
                 "score": {"value": 20.0, "displayValue": "20"}},
            ],
        }],
    }
    upcoming_event = {
        "date": "2026-09-20T18:00Z",
        "competitions": [{
            "status": {"type": {"state": "pre", "completed": False}, "period": 0, "displayClock": "0:00"},
            "competitors": [
                {"homeAway": "home", "team": {"id": "21", "abbreviation": "DAL"},
                 "score": {"value": 0.0, "displayValue": "0"}},
                {"homeAway": "away", "team": {"id": "28", "abbreviation": "US"},
                 "score": {"value": 0.0, "displayValue": "0"}},
            ],
        }],
    }
    responses = [
        _response({"team": {"id": "28"}, "events": [past_event, upcoming_event]}),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = Sports.get_active_teams(now=NOW)

    assert len(result) == 1
    assert result[0]["opponent"] == "DAL"


def test_get_active_teams_skips_team_whose_request_fails():
    responses = [
        Exception("timeout"),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = Sports.get_active_teams(now=NOW)

    assert result == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_sports.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'metro_display.sports'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/sports.py`:

```python
#!/usr/bin/env python
import datetime
import requests

LOOKAHEAD_DAYS = 7
SCHEDULE_URL = "https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule"

TEAMS = [
    {"code": "COM", "sport": "football", "league": "nfl", "team_id": "wsh"},
    {"code": "WIZ", "sport": "basketball", "league": "nba", "team_id": "wsh"},
    {"code": "MYS", "sport": "basketball", "league": "wnba", "team_id": "wsh"},
    {"code": "MD-MBB", "sport": "basketball", "league": "mens-college-basketball", "team_id": "120"},
    {"code": "MD-WBB", "sport": "basketball", "league": "womens-college-basketball", "team_id": "120"},
    {"code": "MD-FB", "sport": "football", "league": "college-football", "team_id": "120"},
]


class Sports:
    @staticmethod
    def get_active_teams(now=None):
        """Return a list of {code, status, opponent, ...} dicts, one per
        team with a live game or a game within LOOKAHEAD_DAYS. Teams with
        neither (off-season, no near-term game) are omitted. A single
        team's request failing just omits that team."""
        now = now or datetime.datetime.now(datetime.timezone.utc)
        active = []
        for team in TEAMS:
            try:
                entry = _team_status(team, now)
                if entry is not None:
                    active.append(entry)
            except Exception as e:
                print(f"Sports: {team['code']} fetch error: {e}")
        return active


def _team_status(team, now):
    url = SCHEDULE_URL.format(sport=team["sport"], league=team["league"], team_id=team["team_id"])
    response = requests.get(url, timeout=10).json()
    our_id = response.get("team", {}).get("id")
    events = response.get("events", [])

    for event in events:
        competition = event["competitions"][0]
        if competition["status"]["type"]["state"] == "in":
            return _live_entry(team, competition, our_id)

    for event in events:
        competition = event["competitions"][0]
        if competition["status"]["type"]["state"] != "pre":
            continue
        event_date = _parse_espn_date(event["date"])
        if now <= event_date <= now + datetime.timedelta(days=LOOKAHEAD_DAYS):
            return _upcoming_entry(team, competition, our_id, event_date)
        return None  # events are chronological; the nearest "pre" game is too far out

    return None


def _competitors(competition, our_id):
    us = opponent = None
    for competitor in competition["competitors"]:
        if competitor["team"]["id"] == our_id:
            us = competitor
        else:
            opponent = competitor
    return us, opponent


def _live_entry(team, competition, our_id):
    us, opponent = _competitors(competition, our_id)
    status = competition["status"]
    return {
        "code": team["code"],
        "status": "live",
        "opponent": opponent["team"]["abbreviation"],
        "score": f"{us['score']['displayValue']}-{opponent['score']['displayValue']}",
        "period": f"Q{status['period']}",
        "clock": status["displayClock"],
    }


def _upcoming_entry(team, competition, our_id, event_date):
    _us, opponent = _competitors(competition, our_id)
    return {
        "code": team["code"],
        "status": "upcoming",
        "opponent": opponent["team"]["abbreviation"],
        "when": event_date.astimezone().strftime("%a %I:%M%p").upper(),
    }


def _parse_espn_date(date_str):
    """ESPN dates are UTC, either '...T20:25Z' or '...T20:25:00Z'."""
    body = date_str.rstrip("Z")
    fmt = "%Y-%m-%dT%H:%M:%S" if body.count(":") == 2 else "%Y-%m-%dT%H:%M"
    return datetime.datetime.strptime(body, fmt).replace(tzinfo=datetime.timezone.utc)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_sports.py -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/sports.py tests/test_sports.py
git commit -m "feat: add sports data module (ESPN site API, 6 tracked teams)"
```

---

## Task 3: Golf leaderboard data module (`golf.py`)

**Files:**
- Create: `src/metro_display/golf.py`
- Test: `tests/test_golf.py`

**Interfaces:**
- Produces: `Golf.get_leaderboard() -> list[dict]`, each dict `{"position": int, "name": str, "score": str}`, top 5, `[]` when no active tournament or on failure.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_golf.py`:

```python
# tests/test_golf.py
from unittest.mock import patch, MagicMock
from metro_display.golf import Golf


def _response(payload):
    mock = MagicMock()
    mock.json.return_value = payload
    return mock


def test_get_leaderboard_returns_top_5_sorted_by_order():
    competitors = [
        {"order": 3, "athlete": {"fullName": "Jon Rahm"}, "score": "-14"},
        {"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"},
        {"order": 2, "athlete": {"fullName": "Rory McIlroy"}, "score": "-15"},
        {"order": 4, "athlete": {"fullName": "Justin Thomas"}, "score": "-12"},
        {"order": 5, "athlete": {"fullName": "Tony Finau"}, "score": "-11"},
        {"order": 6, "athlete": {"fullName": "Xander Schauffele"}, "score": "-10"},
    ]
    payload = {"events": [{"competitions": [{"competitors": competitors}]}]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = Golf.get_leaderboard()

    assert [p["position"] for p in result] == [1, 2, 3, 4, 5]
    assert [p["name"] for p in result] == ["Scheffler", "McIlroy", "Rahm", "Thomas", "Finau"]
    assert result[0]["score"] == "-18"


def test_get_leaderboard_returns_empty_list_when_no_active_tournament():
    payload = {"events": []}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = Golf.get_leaderboard()

    assert result == []


def test_get_leaderboard_returns_empty_list_on_missing_events_key():
    payload = {}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = Golf.get_leaderboard()

    assert result == []


def test_get_leaderboard_returns_empty_list_on_exception():
    with patch("metro_display.golf.requests.get", side_effect=Exception("timeout")):
        result = Golf.get_leaderboard()

    assert result == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_golf.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'metro_display.golf'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/golf.py`:

```python
#!/usr/bin/env python
import requests

LEADERBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/golf/pga/scoreboard"
TOP_N = 5


class Golf:
    @staticmethod
    def get_leaderboard():
        """Return the top TOP_N players as [{position, name, score}, ...].
        [] when there's no active tournament this week, or on failure."""
        try:
            response = requests.get(LEADERBOARD_URL, timeout=10).json()
            events = response.get("events", [])
            if not events:
                return []
            competitors = events[0]["competitions"][0]["competitors"]
            competitors = sorted(competitors, key=lambda c: c["order"])[:TOP_N]
            return [
                {
                    "position": c["order"],
                    "name": c["athlete"]["fullName"].split()[-1],
                    "score": c["score"],
                }
                for c in competitors
            ]
        except Exception as e:
            print(f"Golf: fetch error: {e}")
            return []
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_golf.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/golf.py tests/test_golf.py
git commit -m "feat: add PGA leaderboard data module (ESPN site API, no key)"
```

---

## Task 4: DataStore slots + fetchers for stocks/sports/golf

**Files:**
- Modify: `src/metro_display/data_store.py`
- Modify: `tests/test_data_store.py`

**Interfaces:**
- Consumes: `Stocks.get_indices()` (Task 1), `Sports.get_active_teams()` (Task 2), `Golf.get_leaderboard()` (Task 3).
- Produces: `DataStore.get_stocks()/set_stocks()/set_stocks_error()`, `.get_sports()/.set_sports()/.set_sports_error()`, `.get_golf()/.set_golf()/.set_golf_error()` — each `get_*` returns `(data, error_bool)`. `StocksFetcher(data_store, interval=120)`, `SportsFetcher(data_store, interval=60)`, `GolfFetcher(data_store, interval=120)`, each a `threading.Thread` subclass with `.start()`/`.stop()`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_data_store.py`:

```python
# --- Stocks ---

def test_get_stocks_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_stocks()
    assert data == []
    assert error == False


def test_set_stocks_stores_data_and_clears_error():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]
    ds.set_stocks_error()
    ds.set_stocks(stocks)
    data, error = ds.get_stocks()
    assert data == stocks
    assert error == False


def test_set_stocks_error_preserves_stale_data():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]
    ds.set_stocks(stocks)
    ds.set_stocks_error()
    data, error = ds.get_stocks()
    assert data == stocks
    assert error == True


def test_stocks_fetcher_stores_result_on_success():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]

    with patch('metro_display.data_store.Stocks.get_indices', return_value=stocks):
        fetcher = StocksFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_stocks()
    assert data == stocks
    assert error == False


def test_stocks_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('metro_display.data_store.Stocks.get_indices', side_effect=Exception("API down")):
        fetcher = StocksFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_stocks()
    assert error == True


def test_stocks_fetcher_clears_error_on_recovery():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]

    side_effects = [Exception("timeout"), stocks]
    with patch('metro_display.data_store.Stocks.get_indices', side_effect=side_effects):
        fetcher = StocksFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_stocks()
    assert data == stocks
    assert error == False


# --- Sports ---

def test_get_sports_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_sports()
    assert data == []
    assert error == False


def test_set_sports_stores_data_and_clears_error():
    ds = DataStore()
    sports = [{'code': 'COM', 'status': 'live', 'opponent': 'DAL', 'score': '24-17', 'period': 'Q4', 'clock': '2:15'}]
    ds.set_sports_error()
    ds.set_sports(sports)
    data, error = ds.get_sports()
    assert data == sports
    assert error == False


def test_set_sports_error_preserves_stale_data():
    ds = DataStore()
    sports = [{'code': 'COM', 'status': 'live', 'opponent': 'DAL', 'score': '24-17', 'period': 'Q4', 'clock': '2:15'}]
    ds.set_sports(sports)
    ds.set_sports_error()
    data, error = ds.get_sports()
    assert data == sports
    assert error == True


def test_sports_fetcher_stores_result_on_success():
    ds = DataStore()
    sports = [{'code': 'COM', 'status': 'live', 'opponent': 'DAL', 'score': '24-17', 'period': 'Q4', 'clock': '2:15'}]

    with patch('metro_display.data_store.Sports.get_active_teams', return_value=sports):
        fetcher = SportsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_sports()
    assert data == sports
    assert error == False


def test_sports_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('metro_display.data_store.Sports.get_active_teams', side_effect=Exception("API down")):
        fetcher = SportsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_sports()
    assert error == True


def test_sports_fetcher_clears_error_on_recovery():
    ds = DataStore()
    sports = [{'code': 'COM', 'status': 'live', 'opponent': 'DAL', 'score': '24-17', 'period': 'Q4', 'clock': '2:15'}]

    side_effects = [Exception("timeout"), sports]
    with patch('metro_display.data_store.Sports.get_active_teams', side_effect=side_effects):
        fetcher = SportsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_sports()
    assert data == sports
    assert error == False


# --- Golf ---

def test_get_golf_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_golf()
    assert data == []
    assert error == False


def test_set_golf_stores_data_and_clears_error():
    ds = DataStore()
    golf = [{'position': 1, 'name': 'Scheffler', 'score': '-18'}]
    ds.set_golf_error()
    ds.set_golf(golf)
    data, error = ds.get_golf()
    assert data == golf
    assert error == False


def test_set_golf_error_preserves_stale_data():
    ds = DataStore()
    golf = [{'position': 1, 'name': 'Scheffler', 'score': '-18'}]
    ds.set_golf(golf)
    ds.set_golf_error()
    data, error = ds.get_golf()
    assert data == golf
    assert error == True


def test_golf_fetcher_stores_result_on_success():
    ds = DataStore()
    golf = [{'position': 1, 'name': 'Scheffler', 'score': '-18'}]

    with patch('metro_display.data_store.Golf.get_leaderboard', return_value=golf):
        fetcher = GolfFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_golf()
    assert data == golf
    assert error == False


def test_golf_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('metro_display.data_store.Golf.get_leaderboard', side_effect=Exception("API down")):
        fetcher = GolfFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_golf()
    assert error == True


def test_golf_fetcher_clears_error_on_recovery():
    ds = DataStore()
    golf = [{'position': 1, 'name': 'Scheffler', 'score': '-18'}]

    side_effects = [Exception("timeout"), golf]
    with patch('metro_display.data_store.Golf.get_leaderboard', side_effect=side_effects):
        fetcher = GolfFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_golf()
    assert data == golf
    assert error == False
```

- [ ] **Step 2: Update the import line in the test file**

In `tests/test_data_store.py`, change (currently line 6):

```python
from metro_display.data_store import DataStore, TrainsFetcher, WeatherFetcher, NewsFetcher, FlightsFetcher
```

to:

```python
from metro_display.data_store import (
    DataStore,
    TrainsFetcher,
    WeatherFetcher,
    NewsFetcher,
    FlightsFetcher,
    StocksFetcher,
    SportsFetcher,
    GolfFetcher,
)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_data_store.py -k "stocks or sports_fetcher or golf" -v`
Expected: FAIL with `ImportError: cannot import name 'StocksFetcher'`

- [ ] **Step 4: Add the imports and DataStore slots**

In `src/metro_display/data_store.py`, change the import block (currently lines 5-8):

```python
from .flights import Flights
from .news import News
from .trains import Trains
from .weather import Weather
```

to:

```python
from .flights import Flights
from .golf import Golf
from .news import News
from .sports import Sports
from .stocks import Stocks
from .trains import Trains
from .weather import Weather
```

In `DataStore.__init__`, after the existing flights fields (`self._flights = []` / `self._flights_error = False`), add:

```python

        self._stocks_lock = threading.Lock()
        self._stocks = []
        self._stocks_error = False

        self._sports_lock = threading.Lock()
        self._sports = []
        self._sports_error = False

        self._golf_lock = threading.Lock()
        self._golf = []
        self._golf_error = False
```

After the `# --- Flights ---` methods block (after `set_flights_error`), add:

```python

    # --- Stocks ---

    def get_stocks(self):
        """Returns (stocks_list, error_bool)."""
        with self._stocks_lock:
            return self._stocks, self._stocks_error

    def set_stocks(self, data):
        with self._stocks_lock:
            self._stocks = data
            self._stocks_error = False

    def set_stocks_error(self):
        with self._stocks_lock:
            self._stocks_error = True

    # --- Sports ---

    def get_sports(self):
        """Returns (sports_list, error_bool)."""
        with self._sports_lock:
            return self._sports, self._sports_error

    def set_sports(self, data):
        with self._sports_lock:
            self._sports = data
            self._sports_error = False

    def set_sports_error(self):
        with self._sports_lock:
            self._sports_error = True

    # --- Golf ---

    def get_golf(self):
        """Returns (golf_list, error_bool)."""
        with self._golf_lock:
            return self._golf, self._golf_error

    def set_golf(self, data):
        with self._golf_lock:
            self._golf = data
            self._golf_error = False

    def set_golf_error(self):
        with self._golf_lock:
            self._golf_error = True
```

- [ ] **Step 5: Add the three fetcher classes**

At the end of `src/metro_display/data_store.py` (after the `FlightsFetcher` class), add:

```python


class StocksFetcher(threading.Thread):
    """Fetches stock indices every `interval` seconds in the background."""

    def __init__(self, data_store, interval=120):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = Stocks.get_indices()
                self._data_store.set_stocks(result)
            except Exception as e:
                print(f"StocksFetcher error: {e}")
                self._data_store.set_stocks_error()
            self._stop_event.wait(self._interval)


class SportsFetcher(threading.Thread):
    """Fetches active-team sports status every `interval` seconds in the background."""

    def __init__(self, data_store, interval=60):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = Sports.get_active_teams()
                self._data_store.set_sports(result)
            except Exception as e:
                print(f"SportsFetcher error: {e}")
                self._data_store.set_sports_error()
            self._stop_event.wait(self._interval)


class GolfFetcher(threading.Thread):
    """Fetches the PGA leaderboard every `interval` seconds in the background."""

    def __init__(self, data_store, interval=120):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = Golf.get_leaderboard()
                self._data_store.set_golf(result)
            except Exception as e:
                print(f"GolfFetcher error: {e}")
                self._data_store.set_golf_error()
            self._stop_event.wait(self._interval)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_data_store.py -v`
Expected: PASS (all existing + new stocks/sports/golf tests)

- [ ] **Step 7: Commit**

```bash
git add src/metro_display/data_store.py tests/test_data_store.py
git commit -m "feat: add stocks/sports/golf slots and fetchers to DataStore"
```

---

## Task 5: Info rotation picker + text formatters (`info_rotation.py`)

**Files:**
- Create: `src/metro_display/info_rotation.py`
- Test: `tests/test_info_rotation.py`

**Interfaces:**
- Consumes: dicts shaped like `Stocks.get_indices()` (Task 1), `Sports.get_active_teams()` (Task 2), `Golf.get_leaderboard()` (Task 3) output — by shape only, no import dependency.
- Produces: `InfoRotation(rng=None, min_duration=20.0, max_duration=45.0)` with `.current(now: float, available_types: list[str]) -> str` (one of `"cat"`, `"stocks"`, `"sports"`, `"golf"`). `format_stocks_text(indices) -> str`, `format_sports_text(teams) -> str`, `format_golf_text(leaders) -> str`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_info_rotation.py`:

```python
# tests/test_info_rotation.py
from metro_display.info_rotation import (
    InfoRotation,
    format_stocks_text,
    format_sports_text,
    format_golf_text,
)


# --- Text formatters ---

def test_format_stocks_text_joins_indices_with_signed_pct():
    indices = [
        {"label": "DOW", "price": 34567.0, "pct_change": 0.42},
        {"label": "S&P", "price": 4321.5, "pct_change": -0.11},
    ]
    assert format_stocks_text(indices) == "DOW 34,567 +0.4%   S&P 4,322 -0.1%"


def test_format_stocks_text_empty_list_is_empty_string():
    assert format_stocks_text([]) == ""


def test_format_sports_text_formats_live_and_upcoming_entries():
    teams = [
        {"code": "COM", "status": "live", "opponent": "DAL", "score": "24-17", "period": "Q4", "clock": "2:15"},
        {"code": "MD-MBB", "status": "upcoming", "opponent": "DUKE", "when": "SUN 01:00PM"},
    ]
    assert format_sports_text(teams) == "COM 24-17 Q4 2:15   MD-MBB vs DUKE SUN 01:00PM"


def test_format_golf_text_joins_position_name_score():
    leaders = [
        {"position": 1, "name": "Scheffler", "score": "-18"},
        {"position": 2, "name": "McIlroy", "score": "-15"},
    ]
    assert format_golf_text(leaders) == "1.Scheffler -18  2.McIlroy -15"


# --- InfoRotation ---

class _FakeRng:
    """Deterministic stand-in for random.Random, queue-driven."""

    def __init__(self, choices, durations):
        self._choices = list(choices)
        self._durations = list(durations)
        self.seqs_seen = []
        self.uniform_args = []

    def choice(self, seq):
        self.seqs_seen.append(list(seq))
        return self._choices.pop(0)

    def uniform(self, a, b):
        self.uniform_args.append((a, b))
        return self._durations.pop(0)


def test_holds_selection_until_duration_elapses():
    rng = _FakeRng(choices=["stocks", "cat"], durations=[10.0, 20.0])
    rotation = InfoRotation(rng=rng, min_duration=5.0, max_duration=15.0)

    assert rotation.current(now=0.0, available_types=["cat", "stocks"]) == "stocks"
    assert rotation.current(now=5.0, available_types=["cat", "stocks"]) == "stocks"
    assert rotation.current(now=10.0, available_types=["cat", "stocks"]) == "cat"


def test_next_pick_excludes_the_current_type():
    rng = _FakeRng(choices=["stocks", "cat"], durations=[10.0, 20.0])
    rotation = InfoRotation(rng=rng)

    rotation.current(now=0.0, available_types=["cat", "stocks", "sports"])
    rotation.current(now=10.0, available_types=["cat", "stocks", "sports"])

    assert "stocks" not in rng.seqs_seen[1]


def test_falls_back_to_repeating_when_only_one_type_available():
    rng = _FakeRng(choices=["cat", "cat"], durations=[1.0, 1.0])
    rotation = InfoRotation(rng=rng)

    assert rotation.current(now=0.0, available_types=["cat"]) == "cat"
    assert rotation.current(now=1.0, available_types=["cat"]) == "cat"
    assert rng.seqs_seen[1] == ["cat"]


def test_unavailable_current_type_forces_immediate_repick():
    rng = _FakeRng(choices=["golf", "cat"], durations=[30.0, 30.0])
    rotation = InfoRotation(rng=rng)

    assert rotation.current(now=0.0, available_types=["cat", "golf"]) == "golf"
    # golf drops out well before its 30s hold would have expired
    assert rotation.current(now=1.0, available_types=["cat", "stocks"]) == "cat"


def test_duration_is_drawn_from_the_configured_range():
    rng = _FakeRng(choices=["stocks"], durations=[7.5])
    rotation = InfoRotation(rng=rng, min_duration=5.0, max_duration=15.0)

    rotation.current(now=0.0, available_types=["cat", "stocks"])

    assert rng.uniform_args == [(5.0, 15.0)]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_info_rotation.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'metro_display.info_rotation'`

- [ ] **Step 3: Write the implementation**

Create `src/metro_display/info_rotation.py`:

```python
"""Pure logic for the rotating info slot (cat / stocks / sports / golf) that
fills the no-alert row. No display/rgbmatrix imports."""
import random

DEFAULT_MIN_DURATION = 20.0
DEFAULT_MAX_DURATION = 45.0


class InfoRotation:
    """Picks which content type occupies the no-alert row, holding each
    selection for a random duration before picking again."""

    def __init__(self, rng=None, min_duration=DEFAULT_MIN_DURATION, max_duration=DEFAULT_MAX_DURATION):
        self._rng = rng if rng is not None else random.Random()
        self._min_duration = min_duration
        self._max_duration = max_duration
        self._current = "cat"
        self._expires_at = None

    def current(self, now, available_types):
        """Return the currently selected type, picking a new one if the
        hold duration has elapsed or the current type is no longer
        available."""
        available_types = list(available_types) or ["cat"]
        if (
            self._expires_at is None
            or now >= self._expires_at
            or self._current not in available_types
        ):
            self._pick_next(now, available_types)
        return self._current

    def _pick_next(self, now, available_types):
        choices = [t for t in available_types if t != self._current] or available_types
        self._current = self._rng.choice(choices)
        self._expires_at = now + self._rng.uniform(self._min_duration, self._max_duration)


def format_stocks_entry(index):
    sign = "+" if index["pct_change"] >= 0 else ""
    return f"{index['label']} {index['price']:,.0f} {sign}{index['pct_change']:.1f}%"


def format_stocks_text(indices):
    return "   ".join(format_stocks_entry(index) for index in indices)


def format_sports_entry(team):
    if team["status"] == "live":
        return f"{team['code']} {team['score']} {team['period']} {team['clock']}"
    return f"{team['code']} vs {team['opponent']} {team['when']}"


def format_sports_text(teams):
    return "   ".join(format_sports_entry(team) for team in teams)


def format_golf_entry(player):
    return f"{player['position']}.{player['name']} {player['score']}"


def format_golf_text(leaders):
    return "  ".join(format_golf_entry(player) for player in leaders)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_info_rotation.py -v`
Expected: PASS (9 tests)

- [ ] **Step 5: Commit**

```bash
git add src/metro_display/info_rotation.py tests/test_info_rotation.py
git commit -m "feat: add info rotation picker and text formatters"
```

---

## Task 6: Wire the rotation into the render loop (`app.py`)

No unit tests here — display drawing runs on Pi/emulator hardware only, consistent with every other ticker in this file. Verify via `make test` (regression) and `make run-local` (visual).

**Files:**
- Modify: `src/metro_display/app.py`

**Interfaces:**
- Consumes: `StocksFetcher`, `SportsFetcher`, `GolfFetcher` (Task 4); `InfoRotation`, `format_stocks_text`, `format_sports_text`, `format_golf_text` (Task 5); `DataStore.get_stocks()/get_sports()/get_golf()` (Task 4).

- [ ] **Step 1: Update imports**

In `src/metro_display/app.py`, change (currently lines 12-13):

```python
from .data_store import DataStore, TrainsFetcher, WeatherFetcher, NewsFetcher, FlightsFetcher
from .flight_ticker import flight_strip_layout
```

to:

```python
from .data_store import (
    DataStore,
    TrainsFetcher,
    WeatherFetcher,
    NewsFetcher,
    FlightsFetcher,
    StocksFetcher,
    SportsFetcher,
    GolfFetcher,
)
from .flight_ticker import flight_strip_layout
from .info_rotation import InfoRotation, format_stocks_text, format_sports_text, format_golf_text
```

- [ ] **Step 2: Start the three new fetchers**

In `run()`, change (currently lines 124-128):

```python
        data_store = DataStore()
        TrainsFetcher(data_store).start()
        WeatherFetcher(data_store).start()
        NewsFetcher(data_store).start()
        FlightsFetcher(data_store).start()
```

to:

```python
        data_store = DataStore()
        TrainsFetcher(data_store).start()
        WeatherFetcher(data_store).start()
        NewsFetcher(data_store).start()
        FlightsFetcher(data_store).start()
        StocksFetcher(data_store).start()
        SportsFetcher(data_store).start()
        GolfFetcher(data_store).start()
```

- [ ] **Step 3: Add rotation state variables**

In `run()`, change (currently lines 130-140):

```python
        weather_x_pos = 0.0
        alert_x_pos = 0.0
        news_x_pos = 0.0
        flight_x_pos = 0.0
        weather_loop_0 = time.monotonic()
        alert_loop_0 = time.monotonic()
        news_loop_0 = time.monotonic()
        flight_loop_0 = time.monotonic()
        dim_loop_0 = time.monotonic()
        last_tick = time.monotonic()
        no_alert_animation = animation_from_env()
```

to:

```python
        weather_x_pos = 0.0
        alert_x_pos = 0.0
        news_x_pos = 0.0
        flight_x_pos = 0.0
        info_x_pos = 0.0
        weather_loop_0 = time.monotonic()
        alert_loop_0 = time.monotonic()
        news_loop_0 = time.monotonic()
        flight_loop_0 = time.monotonic()
        info_loop_0 = time.monotonic()
        dim_loop_0 = time.monotonic()
        last_tick = time.monotonic()
        no_alert_animation = animation_from_env()
        info_rotation = InfoRotation()
        info_prev_type = None
```

- [ ] **Step 4: Replace the no-alert branch with the rotation**

In `run()`, change (currently lines 249-251):

```python
                    else:
                        alert_x_pos = 0.0
                        self._draw_no_alert_animation(no_alert_animation, now)
```

to:

```python
                    else:
                        alert_x_pos = 0.0
                        stocks, stocks_error = data_store.get_stocks()
                        sports, sports_error = data_store.get_sports()
                        golf, golf_error = data_store.get_golf()

                        available_types = ["cat"]
                        if stocks:
                            available_types.append("stocks")
                        if sports:
                            available_types.append("sports")
                        if golf:
                            available_types.append("golf")

                        info_type = info_rotation.current(now, available_types)
                        if info_type != info_prev_type:
                            info_x_pos = 0.0
                            info_loop_0 = now
                            info_prev_type = info_type

                        if info_type == "cat":
                            self._draw_no_alert_animation(no_alert_animation, now)
                        else:
                            info_text = {
                                "stocks": format_stocks_text(stocks),
                                "sports": format_sports_text(sports),
                                "golf": format_golf_text(golf),
                            }[info_type]
                            info_len = graphics.DrawText(
                                self.canvas, body_font, int(info_x_pos), 30, orange, info_text
                            )
                            if info_len > self.canvas.width:
                                if info_x_pos >= 0:
                                    if now - info_loop_0 >= 2.0:
                                        info_x_pos -= scroll_delta
                                else:
                                    info_x_pos -= scroll_delta
                            else:
                                info_x_pos = 0.0
                            if int(info_x_pos) + info_len < 0 and info_len > self.canvas.width:
                                info_x_pos = 0.0
                                info_loop_0 = now
                                graphics.DrawText(self.canvas, body_font, 0, 30, orange, info_text)

                        if stocks_error:
                            self._draw_error_dot(0, 34)
                        if sports_error:
                            self._draw_error_dot(3, 34)
                        if golf_error:
                            self._draw_error_dot(6, 34)
```

- [ ] **Step 5: Verify nothing broke and check the emulator**

Run: `make test`
Expected: PASS (all tests green, including the new stocks/sports/golf/info_rotation suites)

Run: `make run-local`
Expected: Browser at `http://localhost:8888/` shows the alert row cycling between the walking cat and (when data is available) a scrolling stocks/sports/golf line, holding each for roughly 20-45 seconds before switching. A real weather alert (if one is present) still takes over the row exactly as before.

- [ ] **Step 6: Commit**

```bash
git add src/metro_display/app.py
git commit -m "feat: rotate cat/stocks/sports/golf in the no-alert row"
```

---

## Self-Review Notes

- **Spec coverage:** stock indices via Yahoo chart API (T1); 6-team ESPN schedule lookup with live/upcoming/idle-omission logic and 7-day lookahead (T2); PGA top-5 leaderboard with no-tournament empty state (T3); `DataStore` slots + fetchers at the spec'd intervals — 120s/60s/120s (T4); random-hold-duration rotation excluding the just-shown type, with immediate repick on unavailability (T5); render-loop wiring reusing the existing scroll/wraparound mechanic, error dots, and full weather-alert precedence preserved (T6). All spec sections mapped.
- **Type consistency:** `Stocks.get_indices()` dict keys (`label/price/pct_change`) match `format_stocks_entry`'s access in T5. `Sports.get_active_teams()` dict keys (`code/status/opponent/score/period/clock` for live, `code/status/opponent/when` for upcoming) match `format_sports_entry`'s branches in T5. `Golf.get_leaderboard()` dict keys (`position/name/score`) match `format_golf_entry` in T5. `InfoRotation.current(now, available_types)` signature used identically in T5's tests and T6's wiring. Fetcher constructor signature (`data_store, interval=`) matches every existing fetcher in `data_store.py`.
- **Known follow-up (flagged in the design spec, not blocking):** the Maryland women's basketball `team_id` ("120") is assumed identical to men's basketball/football but wasn't independently confirmed against a live response — verify this during Task 2 if the schedule comes back empty/wrong for `MD-WBB` in practice.

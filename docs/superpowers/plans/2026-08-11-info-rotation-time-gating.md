# Info Rotation Time Gating Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop the info rotation from showing a completed golf tournament for days after it ends, and stop it from showing stock indices on weekends.

**Architecture:** Two independent gates. Golf is gated inside `golf.py` by returning `{}` — the existing "no tournament this week" signal — when ESPN reports the event is final or today falls outside the event's own `date`→`endDate` window. Stocks are gated in the pure-logic layer by a new `info_rotation.available_types()` that `app.py` calls in place of its inline availability list comprehension. Neither gate touches the fetcher threads, the store, or the failure semantics.

**Tech Stack:** Python 3.9, `requests`, `pytest`. No new dependencies.

## Global Constraints

- **Python 3.9 floor.** `datetime.fromisoformat` does NOT accept a `Z` suffix before Python 3.11. Every ISO-8601 string from ESPN must have `Z` replaced with `+00:00` before parsing.
- **Returning `{}` from `golf.get_leaderboard()` is a success, not a failure.** It must never raise for "no tournament being played". Only a broken fetch or parse raises. This is what keeps the store's error flag meaningful (see `CLAUDE.md` → Failure semantics).
- **Tests must be timezone-independent.** They run on a developer Mac and on a Pi in US/Eastern. Never hardcode a UTC timestamp and assert on the local date it maps to; build timestamps from local dates using the `_utc_z` helper in Task 1.
- **No new `.env` keys and no new configuration.**
- Run tests with `venv/bin/pytest`, per `CLAUDE.md`.

---

### Task 1: Gate golf on the tournament's live window

**Files:**
- Modify: `src/metro_display/golf.py:10-28`
- Modify: `tests/test_golf.py` (add helper, update existing fixtures, add cases)
- Modify: `CLAUDE.md` (the seven-sources table row for `golf`)

**Interfaces:**
- Consumes: nothing from other tasks.
- Produces: `golf.get_leaderboard(now=None)` — `now` is an optional local
  `datetime.datetime` used only for the date-window comparison, defaulting to
  `datetime.now()`. The zero-argument call in `fetchers.py`
  (`_simple(golf.get_leaderboard)`) must keep working unchanged. Return type
  is unchanged: `{"tournament": str, "leaders": [...]}` or `{}`.

- [ ] **Step 1: Add the timezone-independent test helper and retrofit existing fixtures**

Existing tests build event payloads with no `date`, `endDate`, or `status`
keys. Once the gate lands they would all return `{}` and fail. Add these
helpers at the top of `tests/test_golf.py`, just below `_response`:

```python
from datetime import date, datetime, timezone


def _utc_z(local_date, hour=12):
    """Build the UTC 'Z' timestamp ESPN would send for an event day that
    lands on `local_date` in this machine's timezone. Anchoring at local
    noon means the round trip back through _local_date is exact under any
    UTC offset, so these tests pass on a Mac and on the Pi alike."""
    local_noon = datetime(local_date.year, local_date.month, local_date.day, hour).astimezone()
    return local_noon.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


# A Thu-Sun tournament week, with NOW landing on the Saturday inside it.
START = date(2026, 8, 6)
END = date(2026, 8, 9)
NOW = datetime(2026, 8, 8, 14, 0)
LIVE = {"type": {"state": "in"}}
FINAL = {"type": {"state": "post"}}


def _event(name, competitors, start=START, end=END, status=LIVE):
    return {
        "name": name,
        "date": _utc_z(start),
        "endDate": _utc_z(end),
        "status": status,
        "competitions": [{"competitors": competitors}],
    }
```

Then rewrite each of the seven existing payload-building tests to use
`_event(...)` and pass `now=NOW`. For example,
`test_get_leaderboard_returns_top_5_sorted_by_order` becomes:

```python
def test_get_leaderboard_returns_top_5_sorted_by_order():
    competitors = [
        {"order": 3, "athlete": {"fullName": "Jon Rahm"}, "score": "-14"},
        {"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"},
        {"order": 2, "athlete": {"fullName": "Rory McIlroy"}, "score": "-15"},
        {"order": 4, "athlete": {"fullName": "Justin Thomas"}, "score": "-12"},
        {"order": 5, "athlete": {"fullName": "Tony Finau"}, "score": "-11"},
        {"order": 6, "athlete": {"fullName": "Xander Schauffele"}, "score": "-10"},
    ]
    payload = {"events": [_event("Rocket Classic", competitors)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    leaders = result["leaders"]
    assert len(leaders) == 5
    assert [p["position"] for p in leaders] == [1, 2, 3, 4, 5]
    assert [p["name"] for p in leaders] == ["S Scheffler", "R McIlroy", "J Rahm", "J Thomas", "T Finau"]
    assert leaders[0]["score"] == "-18"
```

Apply the same two edits — `payload = {"events": [_event(<name>, competitors)]}`
and `get_leaderboard(now=NOW)` — to these six tests, leaving their assertions
untouched:

- `test_get_leaderboard_uses_first_initial_and_last_name`
- `test_get_leaderboard_keeps_single_word_name_as_is`
- `test_get_leaderboard_drops_generic_trailing_word`
- `test_get_leaderboard_drops_leading_the_and_generic_trailing_word`
- `test_get_leaderboard_keeps_bare_generic_word_when_nothing_else_remains`
- `test_get_leaderboard_keeps_full_name_when_no_generic_word_to_drop`

Leave `test_get_leaderboard_returns_empty_dict_when_no_active_tournament`,
`test_get_leaderboard_returns_empty_dict_on_missing_events_key`, and
`test_get_leaderboard_raises_on_fetch_failure` exactly as they are — they build
no event and must keep passing unchanged.

- [ ] **Step 2: Run the retrofitted tests to confirm they still pass**

Run: `venv/bin/pytest tests/test_golf.py -v`
Expected: PASS, all 10. The helper adds fields `get_leaderboard` currently
ignores, so behavior is unchanged at this point. If anything fails here, the
retrofit is wrong — fix it before writing the gate, so the next step's failures
are unambiguous.

- [ ] **Step 3: Commit the test retrofit**

```bash
git add tests/test_golf.py
git commit -m "test: build golf fixtures through a helper with date/status fields"
```

- [ ] **Step 4: Write the failing tests for the live-window gate**

Append to `tests/test_golf.py`:

```python
def _one_competitor():
    return [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]


def test_get_leaderboard_returns_empty_dict_when_tournament_is_final():
    payload = {"events": [_event("Wyndham Championship", _one_competitor(), status=FINAL)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result == {}


def test_get_leaderboard_returns_empty_dict_before_the_tournament_starts():
    payload = {"events": [_event("Wyndham Championship", _one_competitor())]}
    wednesday = datetime(2026, 8, 5, 20, 0)

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=wednesday)

    assert result == {}


def test_get_leaderboard_returns_empty_dict_after_the_tournament_window():
    payload = {"events": [_event("Wyndham Championship", _one_competitor())]}
    monday = datetime(2026, 8, 10, 9, 0)

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=monday)

    assert result == {}


def test_get_leaderboard_returns_board_on_the_first_day_of_the_window():
    payload = {"events": [_event("Wyndham Championship", _one_competitor())]}
    thursday = datetime(2026, 8, 6, 8, 0)

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=thursday)

    assert result["tournament"] == "WYNDHAM"


def test_get_leaderboard_returns_board_on_the_final_day_of_the_window():
    payload = {"events": [_event("Wyndham Championship", _one_competitor())]}
    sunday = datetime(2026, 8, 9, 17, 0)

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=sunday)

    assert result["tournament"] == "WYNDHAM"


def test_get_leaderboard_returns_empty_dict_when_dates_are_missing():
    event = _event("Wyndham Championship", _one_competitor())
    del event["date"]
    payload = {"events": [event]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result == {}


def test_get_leaderboard_returns_empty_dict_when_dates_are_malformed():
    event = _event("Wyndham Championship", _one_competitor())
    event["endDate"] = "not-a-date"
    payload = {"events": [event]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result == {}


def test_get_leaderboard_defaults_now_to_the_current_local_time():
    """The fetcher calls get_leaderboard() with no arguments, so the default
    has to produce a usable comparison rather than raising."""
    today = datetime.now().date()
    payload = {"events": [_event("Wyndham Championship", _one_competitor(), start=today, end=today)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard()

    assert result["tournament"] == "WYNDHAM"
```

- [ ] **Step 5: Run the new tests to verify they fail**

Run: `venv/bin/pytest tests/test_golf.py -v`
Expected: seven of the eight new tests FAIL with
`TypeError: get_leaderboard() got an unexpected keyword argument 'now'` —
every one that passes `now=`. The eighth,
`test_get_leaderboard_defaults_now_to_the_current_local_time`, PASSES already;
it calls `get_leaderboard()` with no arguments and exists to catch a later
regression in the default, not to drive this step. The ten tests from Step 1
still pass.

- [ ] **Step 6: Implement the gate in `golf.py`**

Change the import line at the top of `src/metro_display/golf.py`:

```python
#!/usr/bin/env python
from datetime import datetime, timezone

import requests
```

Replace `get_leaderboard` and add the two helpers below it:

```python
def get_leaderboard(now=None):
    """Returns {"tournament": str, "leaders": [...]} for the top TOP_N.
    Returns {} when no tournament is actually being played right now: no
    event this week, the event has already finished, or today falls outside
    the event's own play days. Raises on fetch or parse failure."""
    response = requests.get(LEADERBOARD_URL, timeout=10).json()
    events = response.get("events", [])
    if not events:
        return {}
    event = events[0]
    if not _is_being_played(event, now if now is not None else datetime.now()):
        return {}
    competitors = sorted(event["competitions"][0]["competitors"], key=lambda c: c["order"])[:TOP_N]
    leaders = [
        {
            "position": c["order"],
            "name": _short_player_name(c["athlete"]["fullName"]),
            "score": c["score"],
        }
        for c in competitors
    ]
    return {"tournament": _shorten_name(event.get("name", "")), "leaders": leaders}


def _is_being_played(event, now):
    """ESPN keeps returning the previous week's finished event until the next
    one comes around, so without this a final leaderboard sits on the display
    for days. An event counts as being played when it has not gone final and
    today is one of its own days — Thursday through Sunday for a standard PGA
    event, but read from the event so a Monday weather finish still shows."""
    if event.get("status", {}).get("type", {}).get("state") == "post":
        return False
    start = _local_date(event.get("date"))
    end = _local_date(event.get("endDate"))
    if start is None or end is None:
        return False
    return start <= now.date() <= end


def _local_date(timestamp):
    """'2026-08-06T04:00Z' -> the local date it falls on. ESPN sends UTC with
    a 'Z' suffix, which datetime.fromisoformat rejects before Python 3.11.
    Returns None when the field is missing or unparseable; the caller treats
    that as 'not being played', since a stale board is worse than a blank."""
    if not timestamp:
        return None
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone().date()
```

- [ ] **Step 7: Run the golf tests to verify they pass**

Run: `venv/bin/pytest tests/test_golf.py -v`
Expected: PASS, all 18.

- [ ] **Step 8: Run the full suite to confirm nothing else broke**

Run: `venv/bin/pytest`
Expected: PASS. Pay attention to `tests/test_fetchers.py` — it exercises the
`SOURCES` registry, and `_simple(golf.get_leaderboard)` calls with zero
arguments. If it fails, the `now=None` default is wrong.

- [ ] **Step 9: Update the golf row in `CLAUDE.md`**

In the seven-sources table, change the `golf` row's "Empty/default means"
cell from:

```
No PGA tournament this week
```

to:

```
No tournament being played right now — none this week, already final, or outside the event's own Thu-Sun window
```

- [ ] **Step 10: Commit**

```bash
git add src/metro_display/golf.py tests/test_golf.py CLAUDE.md
git commit -m "fix: hide the golf leaderboard once the tournament is over

ESPN's scoreboard keeps returning the previous week's event with
STATUS_FINAL until the next one starts, so a completed leaderboard sat in
the info rotation for days. Gate on the event's own date window and its
live status, returning {} — the same legitimate-empty signal already used
for 'no tournament this week'."
```

---

### Task 2: Gate stocks to weekdays in the rotation

**Files:**
- Modify: `src/metro_display/info_rotation.py` (add `available_types`)
- Modify: `src/metro_display/app.py:12-17,126-129`
- Modify: `tests/test_info_rotation.py` (add cases)
- Modify: `CLAUDE.md` (the Pure logic layer row, and the stocks source row)

**Interfaces:**
- Consumes: nothing from Task 1. The two tasks are independent and may be done
  in either order.
- Produces: `info_rotation.available_types(values, now)` → `list[str]`.
  `values` is a dict mapping each name in `InfoRotation.CONTENT_ORDER`
  (`"stocks"`, `"sports"`, `"golf"`) to its raw stored value; `now` is a local
  `datetime.datetime`. The returned list always contains `"cat"` first and is
  suitable to pass straight to `InfoRotation.current(now_monotonic, available)`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_info_rotation.py`, and add `available_types` to the
existing import block at the top of the file:

```python
from datetime import datetime

# 2026-08-10 is a Monday, so the 15th is a Saturday and the 16th a Sunday.
MONDAY = datetime(2026, 8, 10, 12, 0)
FRIDAY = datetime(2026, 8, 14, 12, 0)
SATURDAY = datetime(2026, 8, 15, 12, 0)
SUNDAY = datetime(2026, 8, 16, 12, 0)

ALL_PRESENT = {
    "stocks": [{"label": "DOW", "pct_change": 0.4}],
    "sports": [{"code": "COM", "score": "24-17", "period": "Q4", "clock": "2:15"}],
    "golf": {"tournament": "WYNDHAM", "leaders": [{"position": 1, "name": "S Scheffler", "score": "-18"}]},
}


def test_available_types_includes_stocks_on_a_weekday():
    assert available_types(ALL_PRESENT, MONDAY) == ["cat", "stocks", "sports", "golf"]


def test_available_types_includes_stocks_on_friday():
    assert "stocks" in available_types(ALL_PRESENT, FRIDAY)


def test_available_types_excludes_stocks_on_saturday():
    assert available_types(ALL_PRESENT, SATURDAY) == ["cat", "sports", "golf"]


def test_available_types_excludes_stocks_on_sunday():
    assert available_types(ALL_PRESENT, SUNDAY) == ["cat", "sports", "golf"]


def test_available_types_keeps_sports_and_golf_on_the_weekend():
    result = available_types(ALL_PRESENT, SATURDAY)
    assert "sports" in result and "golf" in result


def test_available_types_excludes_empty_values_on_a_weekday():
    values = {"stocks": [], "sports": [], "golf": {}}
    assert available_types(values, MONDAY) == ["cat"]


def test_available_types_always_offers_the_cat():
    assert available_types({}, SATURDAY) == ["cat"]


def test_available_types_orders_content_by_rotation_order():
    """InfoRotation._next_content_type walks CONTENT_ORDER, so the returned
    list must not reorder the types."""
    assert available_types(ALL_PRESENT, MONDAY)[1:] == list(InfoRotation.CONTENT_ORDER)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `venv/bin/pytest tests/test_info_rotation.py -v`
Expected: FAIL at import with
`ImportError: cannot import name 'available_types' from 'metro_display.info_rotation'`.

- [ ] **Step 3: Implement `available_types` in `info_rotation.py`**

Add a module constant next to `DEFAULT_CAT_PROBABILITY`:

```python
SATURDAY = 5  # datetime.weekday(): Monday is 0, Saturday 5, Sunday 6
```

And add this function immediately after the `InfoRotation` class, before
`format_stocks_entry`:

```python
def available_types(values, now):
    """Which rotation types may be selected at wall-clock time `now`.
    `values` maps each name in InfoRotation.CONTENT_ORDER to its raw stored
    value; a falsy value means that source has nothing to show. Stocks
    additionally drop out on weekends — the market is closed, so the numbers
    are just Friday's close sitting there for two days. The cat is always
    available, so the list is never empty."""
    types = ["cat"]
    for name in InfoRotation.CONTENT_ORDER:
        if not values.get(name):
            continue
        if name == "stocks" and now.weekday() >= SATURDAY:
            continue
        types.append(name)
    return types
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `venv/bin/pytest tests/test_info_rotation.py -v`
Expected: PASS.

- [ ] **Step 5: Wire it into `app.py`**

Add `available_types` to the existing import block at `src/metro_display/app.py:12-17`,
keeping the names alphabetical as they are today:

```python
from .info_rotation import (
    InfoRotation,
    available_types,
    format_golf_text,
    format_sports_text,
    format_stocks_text,
)
```

In `_draw_middle_row`, replace the inline availability list:

```python
        tickers["alert"].reset()
        available = ["cat"] + [
            name for name in ("stocks", "sports", "golf") if store[name].get()[0]
        ]
        info_type = rotation.current(now, available)
```

with:

```python
        tickers["alert"].reset()
        available = available_types(
            {name: store[name].get()[0] for name in InfoRotation.CONTENT_ORDER},
            datetime.datetime.now(),
        )
        info_type = rotation.current(now, available)
```

Two things to be careful about here. `now` in this method is
`time.monotonic()` and must keep being passed to `rotation.current()`
unchanged — the weekday check needs wall-clock time, which is why
`datetime.datetime.now()` is called separately, the same way `_apply_brightness`
does it. And `datetime` is the module, already imported at
`src/metro_display/app.py:2`, so it is `datetime.datetime.now()`, not
`datetime.now()`.

Also update the `_draw_middle_row` docstring, which currently reads
"it rotates through stocks, sports, golf, and the cat":

```python
        """Row 23-32 shows a weather alert when there is one, otherwise it
        rotates through stocks, sports, golf, and the cat — minus whichever
        of those have nothing to show right now (see available_types)."""
```

- [ ] **Step 6: Run the full suite**

Run: `venv/bin/pytest`
Expected: PASS.

- [ ] **Step 7: Verify in the emulator**

Run: `make run-local`

Open `http://localhost:8888/`. Confirm the row-23 slot cycles without
error and that the process log shows no render-loop exceptions. Today is a
weekday, so stocks should still appear in the rotation; the golf slot should
now be absent because ESPN's current event is `STATUS_FINAL`. Stop with
Ctrl-C.

To check the weekend path without waiting for Saturday, temporarily change
the `datetime.datetime.now()` argument in `_draw_middle_row` to
`datetime.datetime(2026, 8, 15, 12, 0)`, re-run, confirm stocks never appear,
then revert the line before committing.

- [ ] **Step 8: Update `CLAUDE.md`**

In the layers table, the Pure logic row lists what those modules do. Leave the
module list as is — `info_rotation.py` is already there.

In the seven-sources table, change the `stocks` row's "Empty/default means"
cell to append one sentence after the existing text:

```
The fetcher itself raises if every index fails, so an empty list is never returned normally — a partial result (one or two indices down) is a shorter, non-empty list. Polling continues on weekends, but `info_rotation.available_types` drops stocks from the rotation Sat/Sun so the display never shows Friday's close as if it were current.
```

- [ ] **Step 9: Commit**

```bash
git add src/metro_display/info_rotation.py src/metro_display/app.py tests/test_info_rotation.py CLAUDE.md
git commit -m "fix: keep stocks out of the info rotation on weekends

The market is closed Sat/Sun, so the slot cycled Friday's close for two
days as if it were live. Move app.py's inline availability list into a
pure available_types() in info_rotation.py and gate stocks on weekday.
The fetcher keeps polling so Monday's first frame has data immediately."
```

---

## Verification

After both tasks:

- [ ] `venv/bin/pytest` passes in full.
- [ ] `git log --oneline` shows three commits (test retrofit, golf gate, stocks gate).
- [ ] `grep -n "date\|status" src/metro_display/golf.py` shows the gate is present.
- [ ] `make run-local` starts cleanly and the row-23 slot rotates without a golf entry.

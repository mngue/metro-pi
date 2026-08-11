# Info Rotation Time Gating (Golf / Stocks) — Design

**Date:** 2026-08-11
**Status:** Approved for planning

## Goal

Two entries in the rotating info slot (row 23-32) show content at times when
that content is meaningless:

1. **Golf shows a finished tournament all week.** ESPN's PGA scoreboard keeps
   returning last week's event with `status.type.state == "post"` until the
   next event replaces it. Verified on Tue 2026-08-11: the endpoint still
   returned `Wyndham Championship`, `date` 2026-08-06, `endDate` 2026-08-09,
   `STATUS_FINAL / state "post" / completed true`. `golf.get_leaderboard()`
   parses and returns it, so the display cycles a stale final leaderboard for
   three days after the tournament ends. Golf should appear only during the
   tournament's own play days (Thu-Sun for a standard PGA event) and only
   while it is not yet final.

2. **Stocks show on weekends.** The market is closed Sat/Sun, so the slot
   cycles Friday's closing percentages for two days. Stocks should appear on
   weekdays only.

## Non-Goals (YAGNI)

- US market-holiday calendar for stocks. A hardcoded holiday table needs
  updating every year or two; showing Wednesday's close on Thanksgiving is an
  acceptable cost for not carrying that table.
- Market-hours gating (9:30-16:00 ET). After-hours is often exactly when the
  display is being read, and losing the day's close recap is worse than
  showing it overnight.
- Suspending the weekend stocks poll. The fetcher keeps running so Monday's
  first frame has data immediately instead of blanking for up to 300s. The
  cost is ~576 unseen Yahoo requests per weekend, which is harmless.
- Hardcoding "Thursday through Sunday" as literal weekday numbers for golf.
  The event's own `date`/`endDate` window is authoritative and handles
  non-standard schedules (majors with different day counts, weather-delayed
  Monday finishes) without special-casing.
- Any new `.env` keys or configuration.

## Design

### Part 1 — Golf: gate inside `golf.py`

`get_leaderboard()` already has a "legitimate empty result" path — it returns
`{}` when ESPN reports no events this week — and `app.py` already drops golf
from the rotation when the stored value is falsy. "The tournament is over" and
"the tournament hasn't started" are the same category of result, so they use
the same mechanism rather than new plumbing.

```python
def get_leaderboard(now=None):
    response = requests.get(LEADERBOARD_URL, timeout=10).json()
    events = response.get("events", [])
    if not events:
        return {}
    event = events[0]
    if event.get("status", {}).get("type", {}).get("state") == "post":
        return {}                       # tournament is final
    if not _in_date_window(event, now):
        return {}                       # not one of its play days
    ...                                 # existing leaderboard parse, unchanged
```

`_in_date_window(event, now)` reads `event["date"]` and `event["endDate"]`,
which arrive as UTC ISO-8601 with a `Z` suffix (`2026-08-06T04:00Z`). Python
3.9's `datetime.fromisoformat` does not accept `Z`, so the suffix is
normalized to `+00:00` before parsing. Both timestamps are converted to local
time with `.astimezone()` and reduced to dates; the check is
`start_date <= now.date() <= end_date`, inclusive on both ends.

For Wyndham this yields Thu Aug 6 through Sun Aug 9 local — the Thu-Sun window
we want, derived from the event rather than hardcoded. A missing or
unparseable `date`/`endDate` is treated as "not in window" (return `{}`),
matching the conservative posture that a stale board is worse than a blank
slot.

`now` defaults to the current local time and exists for test injection.
`fetchers.py` wires golf through `_simple(golf.get_leaderboard)`, which calls
with zero arguments, so the default keeps that untouched.

**Failure semantics unchanged.** Returning `{}` is a *success* — no error flag,
no raise — exactly like the existing "no tournament this week" case. Only a
broken fetch or parse still raises.

### Part 2 — Stocks: gate in the rotation, not the fetcher

The weekday rule is a display concern, not a fetch concern, so it lives in the
pure-logic layer. `app.py` currently builds the availability list inline:

```python
available = ["cat"] + [
    name for name in ("stocks", "sports", "golf") if store[name].get()[0]
]
```

That moves into `info_rotation.py` as a pure function, testable on Mac with no
matrix import and no `DataStore`:

```python
def available_types(values, now):
    """values: {"stocks": ..., "sports": ..., "golf": ...} — raw stored values.
    now: local datetime. Returns the types the rotation may select from."""
    types = ["cat"]
    for name in InfoRotation.CONTENT_ORDER:
        if not values.get(name):
            continue
        if name == "stocks" and now.weekday() >= 5:   # Sat=5, Sun=6
            continue
        types.append(name)
    return types
```

`app.py`'s `_draw_middle_row` calls it with a dict comprehension over
`InfoRotation.CONTENT_ORDER` and `datetime.now()`. Iterating `CONTENT_ORDER`
rather than a second hardcoded tuple removes the existing duplication of the
source-name list between `app.py` and `info_rotation.py`.

`InfoRotation.current()` needs no change: it already re-picks when the current
type leaves `available_types`, so stocks disappearing at Friday midnight
advances the rotation on the next frame.

## Testing

New cases in `tests/test_golf.py` (existing fixtures stub `requests.get`):

- Completed event (`state: "post"`) inside its date window returns `{}`.
- In-progress event before its `date` returns `{}`.
- In-progress event inside its window returns the leaderboard.
- In-progress event on the final day (`now.date() == endDate` local) returns
  the leaderboard — confirms the window is inclusive on the right edge.
- `Z`-suffixed timestamps parse without raising on Python 3.9.
- Malformed/missing `date` returns `{}` rather than raising.

New cases in `tests/test_info_rotation.py`:

- `available_types` includes stocks Mon-Fri when the value is non-empty.
- `available_types` excludes stocks Sat and Sun even when the value is
  non-empty.
- Sports and golf are unaffected on weekends.
- Empty values are excluded on every day.
- `["cat"]` is always present.

Both changes are pure-logic and run in the existing Mac test suite with no
matrix or network dependency.

#!/usr/bin/env python
from datetime import datetime, timezone

import requests

LEADERBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/golf/pga/scoreboard"
TOP_N = 5
_LEADING_SKIP = {"the"}
_GENERIC_SUFFIXES = {"championship", "tournament", "classic", "invitational", "open"}


def get_leaderboard(now=None):
    """Returns {"tournament": str, "leaders": [...]} for the top TOP_N.
    Returns {} when no tournament is actually being played right now: no
    event this week, the event has already finished, today falls outside
    the event's own play days, or the event's field has not been populated
    yet (a "pre" state event can carry zero competitors). Raises on fetch
    or parse failure."""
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
    if not leaders:
        return {}
    return {"tournament": _shorten_name(event.get("name", "")), "leaders": leaders}


def _is_being_played(event, now):
    """ESPN keeps returning the previous week's finished event until the next
    one comes around, so without this a final leaderboard sits on the display
    for days. An event counts as being played when it has not gone final and
    today is one of its own days — Thursday through Sunday for a standard PGA
    event. The window is whatever ESPN reports as date/endDate for the event;
    it is not hardcoded to Thu-Sun. A Monday weather finish shows only if
    ESPN extends endDate to cover it — both live payloads checked so far show
    endDate at the scheduled Sunday even when play runs long, so this is not
    guaranteed."""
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
    that as 'not being played', since a stale board is worse than a blank.

    ESPN anchors these timestamps at midnight Eastern (04:00Z in summer,
    05:00Z in winter), so .astimezone().date() lands on the right day only
    when the local machine is in Eastern (true in production, on the Pi).
    On a dev machine west of Eastern (e.g. America/Los_Angeles), the same
    timestamp converts to the previous local day, shifting the whole window
    a day earlier — golf would appear to show up Wednesday and disappear
    before Sunday's final round under make run-local there."""
    if not timestamp:
        return None
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone().date()


def _short_player_name(full_name):
    """'Scottie Scheffler' -> 'S Scheffler'. Names with no separate first
    name (single word) are returned as-is."""
    parts = full_name.split()
    if len(parts) < 2:
        return full_name
    return f"{parts[0][0]} {parts[-1]}"


def _shorten_name(name):
    """Drop a leading 'The' and a single trailing generic word
    (Championship/Tournament/Classic/Invitational/Open) so the
    sponsor/location name that actually identifies the event stands
    alone, e.g. 'Wyndham Championship' -> 'WYNDHAM',
    'PGA Championship' -> 'PGA'. The generic suffix is only dropped
    when at least one other word remains, so a bare 'Open' stays 'OPEN'."""
    words = name.split()
    if words and words[0].lower() in _LEADING_SKIP:
        words = words[1:]
    if len(words) > 1 and words[-1].lower() in _GENERIC_SUFFIXES:
        words = words[:-1]
    return " ".join(words).upper() or name.upper()

#!/usr/bin/env python
import requests

LEADERBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/golf/pga/scoreboard"
TOP_N = 5
_LEADING_SKIP = {"the"}
_GENERIC_SUFFIXES = {"championship", "tournament", "classic", "invitational", "open"}


def get_leaderboard():
    """Returns {"tournament": str, "leaders": [...]} for the top TOP_N.
    Returns {} when there is no active tournament this week. Raises on
    fetch or parse failure."""
    response = requests.get(LEADERBOARD_URL, timeout=10).json()
    events = response.get("events", [])
    if not events:
        return {}
    event = events[0]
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

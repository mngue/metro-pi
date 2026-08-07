#!/usr/bin/env python
import requests

LEADERBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/golf/pga/scoreboard"
TOP_N = 5
_LEADING_SKIP = {"the"}
_GENERIC_SUFFIXES = {"championship", "tournament", "classic", "invitational", "open"}


class Golf:
    @staticmethod
    def get_leaderboard():
        """Return {"tournament": short_name, "leaders": [{position, name, score}, ...]}
        for the top TOP_N players. {} when there's no active tournament this
        week, or on failure."""
        try:
            response = requests.get(LEADERBOARD_URL, timeout=10).json()
            events = response.get("events", [])
            if not events:
                return {}
            event = events[0]
            competitors = event["competitions"][0]["competitors"]
            competitors = sorted(competitors, key=lambda c: c["order"])[:TOP_N]
            leaders = [
                {
                    "position": c["order"],
                    "name": _short_player_name(c["athlete"]["fullName"]),
                    "score": c["score"],
                }
                for c in competitors
            ]
            return {"tournament": _shorten_name(event.get("name", "")), "leaders": leaders}
        except Exception as e:
            print(f"Golf: fetch error: {e}")
            return {}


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

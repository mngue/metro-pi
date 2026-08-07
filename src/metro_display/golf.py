#!/usr/bin/env python
import requests

LEADERBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/golf/pga/scoreboard"
TOP_N = 5
_SKIP_WORDS = {"the", "of", "a", "an", "and", "at", "in"}
_MAX_SHORT_NAME_LEN = 6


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
                    "name": c["athlete"]["fullName"].split()[-1],
                    "score": c["score"],
                }
                for c in competitors
            ]
            return {"tournament": _shorten_name(event.get("name", "")), "leaders": leaders}
        except Exception as e:
            print(f"Golf: fetch error: {e}")
            return {}


def _shorten_name(name):
    """Acronym from initial letters of significant words, e.g.
    'Wyndham Championship' -> 'WC'. Falls back to the full name if it
    contains no usable words."""
    words = [w for w in name.split() if w.lower() not in _SKIP_WORDS]
    letters = [w[0].upper() for w in words if w[0].isalpha()]
    return "".join(letters)[:_MAX_SHORT_NAME_LEN] or name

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

#!/usr/bin/env python
import requests

SCHEDULE_URL = "https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule"

TEAMS = [
    {"code": "COM", "sport": "football", "league": "nfl", "team_id": "wsh"},
    {"code": "WIZ", "sport": "basketball", "league": "nba", "team_id": "wsh"},
    {"code": "MYS", "sport": "basketball", "league": "wnba", "team_id": "wsh"},
    {"code": "MD-MBB", "sport": "basketball", "league": "mens-college-basketball", "team_id": "120"},
    {"code": "MD-WBB", "sport": "basketball", "league": "womens-college-basketball", "team_id": "120"},
    {"code": "MD-FB", "sport": "football", "league": "college-football", "team_id": "120"},
]


def get_active_teams():
    """Return a list of {code, status, opponent, ...} dicts, one per
    team currently playing a live game. Teams with no live game
    (off-season, not yet started, already finished) are omitted. A
    single team's request failing just omits that team. Raises if
    every team's request fails."""
    active = []
    failures = 0
    for team in TEAMS:
        try:
            entry = _team_status(team)
            if entry is not None:
                active.append(entry)
        except Exception as e:
            failures += 1
            print(f"Sports: {team['code']} fetch error: {e}")
    if failures == len(TEAMS):
        raise RuntimeError("all teams failed to fetch")
    return active


def _team_status(team):
    url = SCHEDULE_URL.format(sport=team["sport"], league=team["league"], team_id=team["team_id"])
    response = requests.get(url, timeout=10).json()
    our_id = response.get("team", {}).get("id")
    events = response.get("events", [])

    for event in events:
        competition = event["competitions"][0]
        if competition["status"]["type"]["state"] == "in":
            return _live_entry(team, competition, our_id)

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


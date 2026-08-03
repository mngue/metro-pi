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
        if now <= event_date < now + datetime.timedelta(days=LOOKAHEAD_DAYS + 1):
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

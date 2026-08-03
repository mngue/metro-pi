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

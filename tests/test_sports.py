# tests/test_sports.py
import pytest
from unittest.mock import patch, MagicMock
from metro_display.sports import get_active_teams, TEAMS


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
        result = get_active_teams()

    assert len(result) == 1
    entry = result[0]
    assert entry["code"] == TEAMS[0]["code"]
    assert entry["status"] == "live"
    assert entry["opponent"] == "PHI"
    assert entry["score"] == "24-17"
    assert entry["period"] == "Q4"
    assert entry["clock"] == "2:15"


def test_get_active_teams_omits_teams_with_no_live_game():
    responses = [_idle_response() for _ in TEAMS]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = get_active_teams()

    assert result == []


def test_get_active_teams_omits_teams_with_only_an_upcoming_game():
    responses = [
        _upcoming_response("28", "21", "DAL", "2026-09-15T18:00Z"),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = get_active_teams()

    assert result == []


def test_get_active_teams_omits_teams_with_only_a_completed_game():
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
    responses = [
        _response({"team": {"id": "28"}, "events": [past_event]}),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = get_active_teams()

    assert result == []


def test_get_active_teams_finds_live_game_among_other_events():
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
    live_event = {
        "date": "2026-09-20T18:00Z",
        "competitions": [{
            "status": {"type": {"state": "in", "completed": False}, "period": 2, "displayClock": "5:30"},
            "competitors": [
                {"homeAway": "home", "team": {"id": "21", "abbreviation": "DAL"},
                 "score": {"value": 7.0, "displayValue": "7"}},
                {"homeAway": "away", "team": {"id": "28", "abbreviation": "US"},
                 "score": {"value": 3.0, "displayValue": "3"}},
            ],
        }],
    }
    responses = [
        _response({"team": {"id": "28"}, "events": [past_event, live_event]}),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = get_active_teams()

    assert len(result) == 1
    assert result[0]["opponent"] == "DAL"
    assert result[0]["score"] == "3-7"


def test_get_active_teams_skips_team_whose_request_fails():
    responses = [
        Exception("timeout"),
        _idle_response(), _idle_response(), _idle_response(), _idle_response(), _idle_response(),
    ]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = get_active_teams()

    assert result == []


def test_get_active_teams_raises_when_every_team_fails():
    responses = [Exception("timeout") for _ in TEAMS]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        with pytest.raises(RuntimeError, match="all teams failed to fetch"):
            get_active_teams()


def test_get_active_teams_returns_empty_when_all_teams_succeed_with_no_live_game():
    responses = [_idle_response() for _ in TEAMS]
    with patch("metro_display.sports.requests.get", side_effect=responses):
        result = get_active_teams()

    assert result == []

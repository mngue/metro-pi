# tests/test_golf.py
from unittest.mock import patch, MagicMock
from metro_display.golf import Golf


def _response(payload):
    mock = MagicMock()
    mock.json.return_value = payload
    return mock


def test_get_leaderboard_returns_top_5_sorted_by_order():
    competitors = [
        {"order": 3, "athlete": {"fullName": "Jon Rahm"}, "score": "-14"},
        {"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"},
        {"order": 2, "athlete": {"fullName": "Rory McIlroy"}, "score": "-15"},
        {"order": 4, "athlete": {"fullName": "Justin Thomas"}, "score": "-12"},
        {"order": 5, "athlete": {"fullName": "Tony Finau"}, "score": "-11"},
        {"order": 6, "athlete": {"fullName": "Xander Schauffele"}, "score": "-10"},
    ]
    payload = {"events": [{"name": "Rocket Classic", "competitions": [{"competitors": competitors}]}]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = Golf.get_leaderboard()

    leaders = result["leaders"]
    assert len(leaders) == 5
    assert [p["position"] for p in leaders] == [1, 2, 3, 4, 5]
    assert [p["name"] for p in leaders] == ["Scheffler", "McIlroy", "Rahm", "Thomas", "Finau"]
    assert leaders[0]["score"] == "-18"


def test_get_leaderboard_includes_shortened_tournament_name():
    competitors = [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]
    payload = {"events": [{"name": "Wyndham Championship", "competitions": [{"competitors": competitors}]}]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = Golf.get_leaderboard()

    assert result["tournament"] == "WC"


def test_get_leaderboard_tournament_name_skips_filler_words():
    competitors = [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]
    payload = {"events": [{"name": "The Open Championship", "competitions": [{"competitors": competitors}]}]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = Golf.get_leaderboard()

    assert result["tournament"] == "OC"


def test_get_leaderboard_returns_empty_dict_when_no_active_tournament():
    payload = {"events": []}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = Golf.get_leaderboard()

    assert result == {}


def test_get_leaderboard_returns_empty_dict_on_missing_events_key():
    payload = {}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = Golf.get_leaderboard()

    assert result == {}


def test_get_leaderboard_returns_empty_dict_on_exception():
    with patch("metro_display.golf.requests.get", side_effect=Exception("timeout")):
        result = Golf.get_leaderboard()

    assert result == {}

# tests/test_golf.py
import pytest
from datetime import date, datetime, timezone
from unittest.mock import patch, MagicMock
from metro_display.golf import get_leaderboard


def _response(payload):
    mock = MagicMock()
    mock.json.return_value = payload
    return mock


def _utc_z(local_date, hour=12):
    """Build the UTC 'Z' timestamp ESPN would send for an event day that
    lands on `local_date` in this machine's timezone. Anchoring at local
    noon means the round trip back through _local_date is exact under any
    UTC offset, so these tests pass on a Mac and on the Pi alike."""
    local_noon = datetime(local_date.year, local_date.month, local_date.day, hour).astimezone()
    return local_noon.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


# A Thu-Sun tournament week, with NOW landing on the Saturday inside it.
START = date(2026, 8, 6)
END = date(2026, 8, 9)
NOW = datetime(2026, 8, 8, 14, 0)
LIVE = {"type": {"state": "in"}}
FINAL = {"type": {"state": "post"}}
PRE = {"type": {"state": "pre"}}


def _event(name, competitors, start=START, end=END, status=LIVE):
    return {
        "name": name,
        "date": _utc_z(start),
        "endDate": _utc_z(end),
        "status": status,
        "competitions": [{"competitors": competitors}],
    }


def test_get_leaderboard_returns_top_5_sorted_by_order():
    competitors = [
        {"order": 3, "athlete": {"fullName": "Jon Rahm"}, "score": "-14"},
        {"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"},
        {"order": 2, "athlete": {"fullName": "Rory McIlroy"}, "score": "-15"},
        {"order": 4, "athlete": {"fullName": "Justin Thomas"}, "score": "-12"},
        {"order": 5, "athlete": {"fullName": "Tony Finau"}, "score": "-11"},
        {"order": 6, "athlete": {"fullName": "Xander Schauffele"}, "score": "-10"},
    ]
    payload = {"events": [_event("Rocket Classic", competitors)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    leaders = result["leaders"]
    assert len(leaders) == 5
    assert [p["position"] for p in leaders] == [1, 2, 3, 4, 5]
    assert [p["name"] for p in leaders] == ["S Scheffler", "R McIlroy", "J Rahm", "J Thomas", "T Finau"]
    assert leaders[0]["score"] == "-18"


def test_get_leaderboard_uses_first_initial_and_last_name():
    competitors = [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]
    payload = {"events": [_event("Rocket Classic", competitors)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result["leaders"][0]["name"] == "S Scheffler"


def test_get_leaderboard_keeps_single_word_name_as_is():
    competitors = [{"order": 1, "athlete": {"fullName": "Pepper"}, "score": "-3"}]
    payload = {"events": [_event("Rocket Classic", competitors)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result["leaders"][0]["name"] == "Pepper"


def test_get_leaderboard_drops_generic_trailing_word():
    competitors = [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]
    payload = {"events": [_event("Wyndham Championship", competitors)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result["tournament"] == "WYNDHAM"


def test_get_leaderboard_drops_leading_the_and_generic_trailing_word():
    competitors = [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]
    payload = {"events": [_event("The Open Championship", competitors)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result["tournament"] == "OPEN"


def test_get_leaderboard_keeps_bare_generic_word_when_nothing_else_remains():
    competitors = [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]
    payload = {"events": [_event("Open", competitors)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result["tournament"] == "OPEN"


def test_get_leaderboard_keeps_full_name_when_no_generic_word_to_drop():
    competitors = [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]
    payload = {"events": [_event("AT&T Pebble Beach Pro-Am", competitors)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result["tournament"] == "AT&T PEBBLE BEACH PRO-AM"


def test_get_leaderboard_returns_empty_dict_when_no_active_tournament():
    payload = {"events": []}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard()

    assert result == {}


def test_get_leaderboard_returns_empty_dict_on_missing_events_key():
    payload = {}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard()

    assert result == {}


def test_get_leaderboard_raises_on_fetch_failure():
    with patch('metro_display.golf.requests.get', side_effect=Exception("503")):
        with pytest.raises(Exception, match="503"):
            get_leaderboard()


def _one_competitor():
    return [{"order": 1, "athlete": {"fullName": "Scottie Scheffler"}, "score": "-18"}]


def test_get_leaderboard_returns_empty_dict_when_tournament_is_final():
    payload = {"events": [_event("Wyndham Championship", _one_competitor(), status=FINAL)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result == {}


def test_get_leaderboard_returns_empty_dict_before_the_tournament_starts():
    payload = {"events": [_event("Wyndham Championship", _one_competitor())]}
    wednesday = datetime(2026, 8, 5, 20, 0)

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=wednesday)

    assert result == {}


def test_get_leaderboard_returns_empty_dict_after_the_tournament_window():
    payload = {"events": [_event("Wyndham Championship", _one_competitor())]}
    monday = datetime(2026, 8, 10, 9, 0)

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=monday)

    assert result == {}


def test_get_leaderboard_returns_board_on_the_first_day_of_the_window():
    payload = {"events": [_event("Wyndham Championship", _one_competitor())]}
    thursday = datetime(2026, 8, 6, 8, 0)

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=thursday)

    assert result["tournament"] == "WYNDHAM"


def test_get_leaderboard_returns_board_on_the_final_day_of_the_window():
    payload = {"events": [_event("Wyndham Championship", _one_competitor())]}
    sunday = datetime(2026, 8, 9, 17, 0)

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=sunday)

    assert result["tournament"] == "WYNDHAM"


def test_get_leaderboard_returns_empty_dict_when_field_not_populated_yet():
    """A "pre" state event inside its date window but with no competitors yet
    (ESPN hasn't populated the field) must not render a bare tournament name
    with no leaders."""
    payload = {"events": [_event("Wyndham Championship", [], status=PRE)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result == {}


def test_get_leaderboard_returns_empty_dict_when_dates_are_missing():
    event = _event("Wyndham Championship", _one_competitor())
    del event["date"]
    payload = {"events": [event]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result == {}


def test_get_leaderboard_returns_empty_dict_when_dates_are_malformed():
    event = _event("Wyndham Championship", _one_competitor())
    event["endDate"] = "not-a-date"
    payload = {"events": [event]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard(now=NOW)

    assert result == {}


def test_get_leaderboard_defaults_now_to_the_current_local_time():
    """The fetcher calls get_leaderboard() with no arguments, so the default
    has to produce a usable comparison rather than raising."""
    today = datetime.now().date()
    payload = {"events": [_event("Wyndham Championship", _one_competitor(), start=today, end=today)]}

    with patch("metro_display.golf.requests.get", return_value=_response(payload)):
        result = get_leaderboard()

    assert result["tournament"] == "WYNDHAM"

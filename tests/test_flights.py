# tests/test_flights.py
from unittest.mock import patch
from metro_display.flights import (
    Flights,
    compass_direction,
    haversine_miles,
    format_altitude,
)


def test_compass_direction_maps_track_to_eight_points():
    assert compass_direction(0) == "N"
    assert compass_direction(45) == "NE"
    assert compass_direction(90) == "E"
    assert compass_direction(135) == "SE"
    assert compass_direction(180) == "S"
    assert compass_direction(225) == "SW"
    assert compass_direction(270) == "W"
    assert compass_direction(315) == "NW"
    assert compass_direction(360) == "N"
    assert compass_direction(20) == "N"    # inside first bucket
    assert compass_direction(23) == "NE"   # crossed 22.5 boundary


def test_compass_direction_returns_none_for_missing_track():
    assert compass_direction(None) is None


def test_format_altitude_handles_ground_and_numbers():
    assert format_altitude("ground") == "GND"
    assert format_altitude(35000) == "35000"
    assert format_altitude(4500.0) == "4500"
    assert format_altitude(None) == "?"


def test_get_nearby_reads_v2_aircraft_key():
    # adsb.fi v2 returns the array under "aircraft", not "ac".
    mock_response = {
        "aircraft": [
            {"hex": "a4", "flight": "N372TA ", "alt_baro": 1050, "track": 318,
             "lat": 39.083, "lon": -77.624},
        ]
    }
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Flights.get_nearby([38.912919, -77.022194], 30)

    assert len(result) == 1
    assert result[0]["callsign"] == "N372TA"
    assert result[0]["altitude"] == "1050"


def test_get_nearby_null_altitude_aircraft_is_not_dropped():
    mock_response = {
        "ac": [
            {"hex": "d4", "flight": "SWA10 ", "alt_baro": None, "track": 90,
             "lat": 38.901, "lon": -77.04},
        ]
    }
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Flights.get_nearby([38.90, -77.04], 15)

    assert len(result) == 1
    assert result[0]["callsign"] == "SWA10"
    assert result[0]["altitude"] == "?"


def test_get_nearby_missing_altitude_key_renders_unknown():
    mock_response = {
        "ac": [
            {"hex": "e5", "flight": "SWA11 ", "track": 90,
             "lat": 38.901, "lon": -77.04},
        ]
    }
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Flights.get_nearby([38.90, -77.04], 15)

    assert len(result) == 1
    assert result[0]["altitude"] == "?"


def test_haversine_zero_distance():
    assert haversine_miles(38.90, -77.04, 38.90, -77.04) == 0


def test_haversine_one_degree_latitude_is_about_69_miles():
    d = haversine_miles(38.0, -77.0, 39.0, -77.0)
    assert 68 < d < 70


def test_get_nearby_parses_sorts_and_caps():
    mock_response = {
        "ac": [
            {"hex": "a1", "flight": "UAL245 ", "alt_baro": 35000, "track": 225,
             "lat": 38.95, "lon": -77.04},
            {"hex": "b2", "flight": "DAL88  ", "alt_baro": 12000, "track": 45,
             "lat": 38.99, "lon": -77.04},
            {"hex": "c3", "flight": "", "alt_baro": 500, "track": 0,
             "lat": 38.90, "lon": -77.04},
        ]
    }
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Flights.get_nearby([38.90, -77.04], 15)

    # nearest-first: c3 (same point) < a1 < b2
    assert [f["callsign"] for f in result] == ["c3", "UAL245", "DAL88"]
    # blank callsign falls back to hex, non-alpha prefix -> airline None
    assert result[0] == {"callsign": "c3", "airline": None,
                         "aircraft_type": None, "altitude": "500",
                         "direction": "N",
                         "distance_mi": result[0]["distance_mi"]}
    assert result[0]["distance_mi"] == 0
    # airline is the 3-letter alpha prefix
    assert result[1]["airline"] == "UAL"
    assert result[1]["altitude"] == "35000"
    assert result[1]["direction"] == "SW"


def test_get_nearby_parses_aircraft_type():
    mock_response = {
        "aircraft": [
            {"hex": "a1", "flight": "UAL245 ", "t": "B738", "alt_baro": 35000,
             "track": 225, "lat": 38.95, "lon": -77.04},
            {"hex": "b2", "flight": "N412SR ", "alt_baro": 4500,
             "track": 45, "lat": 38.99, "lon": -77.04},
        ]
    }
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Flights.get_nearby([38.90, -77.04], 15)

    assert result[0]["aircraft_type"] == "B738"
    # missing 't' -> None
    assert result[1]["aircraft_type"] is None


def test_get_nearby_excludes_grounded_aircraft():
    mock_response = {
        "aircraft": [
            {"hex": "g1", "flight": "AAL100 ", "alt_baro": "ground", "track": 0,
             "lat": 38.90, "lon": -77.04},
            {"hex": "a1", "flight": "UAL245 ", "alt_baro": 35000, "track": 225,
             "lat": 38.95, "lon": -77.04},
        ]
    }
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Flights.get_nearby([38.90, -77.04], 15)

    # ground aircraft dropped even though it is nearest
    assert [f["callsign"] for f in result] == ["UAL245"]


def test_get_nearby_caps_at_eight():
    ac = [
        {"hex": f"h{i}", "flight": f"UAL{i} ", "alt_baro": 30000, "track": 90,
         "lat": 38.90 + i * 0.01, "lon": -77.04}
        for i in range(12)
    ]
    with patch("metro_display.flights.requests.get") as mock_get:
        mock_get.return_value.json.return_value = {"ac": ac}
        result = Flights.get_nearby([38.90, -77.04], 50)
    assert len(result) == 8


def test_get_nearby_returns_empty_list_on_exception():
    with patch("metro_display.flights.requests.get", side_effect=Exception("timeout")):
        result = Flights.get_nearby([38.90, -77.04], 15)
    assert result == []

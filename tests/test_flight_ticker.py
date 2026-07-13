# tests/test_flight_ticker.py
from metro_display.flight_ticker import (
    format_flight_entry,
    flight_strip_layout,
    EMPTY_TEXT,
    CHAR_W,
    DOT_WIDTH,
    ENTRY_GAP,
)


def _flight(callsign="UAL245", airline="UAL", altitude="35000",
            direction="SW", aircraft_type=None):
    return {"callsign": callsign, "airline": airline,
            "aircraft_type": aircraft_type, "altitude": altitude,
            "direction": direction, "distance_mi": 1.0}


def test_format_flight_entry_compact():
    assert format_flight_entry(_flight()) == "UAL245 35000ft SW"


def test_format_flight_entry_includes_type():
    assert format_flight_entry(_flight(aircraft_type="B738")) == "UAL245 B738 35000ft SW"


def test_format_flight_entry_omits_missing_direction():
    assert format_flight_entry(_flight(direction=None)) == "UAL245 35000ft"


def test_layout_empty_shows_no_flights_message():
    layout = flight_strip_layout([], 0)
    seg = layout["segments"][0]
    assert seg["text"] == EMPTY_TEXT
    assert seg["has_dot"] is False
    assert layout["total_width"] == len(EMPTY_TEXT) * CHAR_W


def test_layout_positions_dot_before_text():
    layout = flight_strip_layout([_flight()], 10)
    seg = layout["segments"][0]
    assert seg["has_dot"] is True
    assert seg["airline"] == "UAL"
    assert seg["dot_x"] == 10
    assert seg["text_x"] == 10 + DOT_WIDTH


def test_layout_two_flights_are_spaced_by_gap():
    a, b = _flight(callsign="AAA1"), _flight(callsign="BBB2")
    layout = flight_strip_layout([a, b], 0)
    seg_a, seg_b = layout["segments"]
    text_a = format_flight_entry(a)
    expected_b_dot = DOT_WIDTH + len(text_a) * CHAR_W + ENTRY_GAP
    assert seg_a["dot_x"] == 0
    assert seg_b["dot_x"] == expected_b_dot


def test_layout_empty_has_no_dot():
    layout = flight_strip_layout([], 0)
    assert layout["segments"][0]["dot_x"] is None


def test_total_width_is_independent_of_x_pos():
    flights = [_flight(callsign="AAA1"), _flight(callsign="BBB2")]
    w0 = flight_strip_layout(flights, 0)["total_width"]
    w100 = flight_strip_layout(flights, 100)["total_width"]
    assert w0 == w100

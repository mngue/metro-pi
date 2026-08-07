# tests/test_trains.py
import pytest
from unittest.mock import patch
from metro_display import trains


def test_get_predictions_returns_line_code_not_color_object():
    mock_response = {
        'Trains': [
            {'Line': 'RD', 'DestinationName': 'Shady Grove', 'Destination': 'Shdy Gr', 'Min': '3'},
            {'Line': 'BL', 'DestinationName': 'Largo Town Center', 'Destination': 'Largo', 'Min': '6'},
            {'Line': 'No', 'DestinationName': 'No Passenger', 'Destination': 'No Psngr', 'Min': ''},
        ]
    }
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = trains.get_predictions()

    assert len(result) == 2  # 'No' line filtered out
    assert result[0] == {'line': 'RD', 'destination': 'Shdy Gr', 'arrival': '3'}
    assert result[1] == {'line': 'BL', 'destination': 'Largo', 'arrival': '6'}
    assert 'color' not in result[0]
    assert isinstance(result[0]['line'], str)


def test_get_predictions_raises_on_fetch_failure():
    with patch('metro_display.trains.requests.get', side_effect=Exception("timeout")):
        with pytest.raises(Exception, match="timeout"):
            trains.get_predictions()


def test_get_predictions_returns_empty_list_when_no_trains():
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = {'Trains': []}
        assert trains.get_predictions() == []


def test_get_station_coords_returns_lat_lon():
    mock_response = {'Lat': 38.897, 'Lon': -77.007, 'Name': 'Foggy Bottom'}
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        assert trains.get_station_coords() == [38.897, -77.007]


def test_get_station_coords_raises_on_fetch_failure():
    with patch('metro_display.trains.requests.get', side_effect=Exception("timeout")):
        with pytest.raises(Exception, match="timeout"):
            trains.get_station_coords()


def test_station_code_is_read_at_call_time(monkeypatch):
    monkeypatch.setenv("WMATA_STATION_CODE", "A01")
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = {'Trains': []}
        trains.get_predictions()
    assert "A01" in mock_get.call_args[0][0]

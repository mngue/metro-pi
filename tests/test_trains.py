# tests/test_trains.py
from unittest.mock import patch
from metro_display.trains import Trains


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
        result = Trains.get_predictions()

    assert len(result) == 2  # 'No' line filtered out
    assert result[0] == {'line': 'RD', 'destination': 'Shdy Gr', 'arrival': '3'}
    assert result[1] == {'line': 'BL', 'destination': 'Largo', 'arrival': '6'}
    assert 'color' not in result[0]
    assert isinstance(result[0]['line'], str)


def test_get_predictions_returns_empty_list_on_exception():
    with patch('metro_display.trains.requests.get', side_effect=Exception("timeout")):
        result = Trains.get_predictions()
    assert result == []


def test_get_station_coords_returns_lat_lon():
    mock_response = {'Lat': 38.897, 'Lon': -77.007, 'Name': 'Foggy Bottom'}
    with patch('metro_display.trains.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Trains.get_station_coords()
    assert result == [38.897, -77.007]


def test_get_station_coords_returns_empty_list_on_exception():
    with patch('metro_display.trains.requests.get', side_effect=Exception("timeout")):
        result = Trains.get_station_coords()
    assert result == []

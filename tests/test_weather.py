# tests/test_weather.py
from unittest.mock import patch
from weather import Weather


def test_get_weather_returns_plain_ints_not_color_objects():
    mock_response = {
        'current': {
            'temp': 72.4,
            'humidity': 54,
            'weather': [{'description': 'clear sky'}],
        }
    }
    with patch('weather.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Weather().get_weather([38.897, -77.007])

    assert result == {
        'temp': 72,
        'humidity': 54,
        'weather': 'clear sky',
        'alert': '',
    }
    assert isinstance(result['temp'], int)
    assert isinstance(result['humidity'], int)
    assert 'tempColor' not in result
    assert 'humidityColor' not in result


def test_get_weather_includes_alert_when_present():
    mock_response = {
        'current': {
            'temp': 95.1,
            'humidity': 80,
            'weather': [{'description': 'thunderstorm'}],
        },
        'alerts': [{'event': 'Tornado Warning', 'description': 'Take shelter immediately.'}],
    }
    with patch('weather.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Weather().get_weather([38.897, -77.007])

    assert result['alert'] == 'Tornado Warning: Take shelter immediately.'


def test_get_weather_returns_none_on_exception():
    with patch('weather.requests.get', side_effect=Exception("timeout")):
        result = Weather().get_weather([38.897, -77.007])
    assert result is None

# tests/test_weather.py
from unittest.mock import patch
from metro_display.weather import Weather


def test_get_weather_returns_plain_ints_not_color_objects():
    mock_response = {
        'current': {
            'temp': 72.4,
            'humidity': 54,
            'weather': [{'description': 'clear sky'}],
        },
        'daily': [{'temp': {'max': 80.6, 'min': 61.2}}],
    }
    with patch('metro_display.weather.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Weather().get_weather([38.897, -77.007])

    assert result == {
        'temp': 72,
        'humidity': 54,
        'weather': 'clear sky',
        'alert': '',
        'high': 81,
        'low': 61,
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
        'daily': [{'temp': {'max': 98.0, 'min': 75.0}}],
        'alerts': [{'event': 'Tornado Warning', 'description': 'Take shelter immediately.'}],
    }
    with patch('metro_display.weather.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Weather().get_weather([38.897, -77.007])

    assert result['alert'] == 'Tornado Warning: Take shelter immediately.'


def test_get_weather_includes_high_low():
    mock_response = {
        'current': {
            'temp': 70.0,
            'humidity': 50,
            'weather': [{'description': 'partly cloudy'}],
        },
        'daily': [{'temp': {'max': 78.9, 'min': 55.1}}],
    }
    with patch('metro_display.weather.requests.get') as mock_get:
        mock_get.return_value.json.return_value = mock_response
        result = Weather().get_weather([38.897, -77.007])

    assert result['high'] == 79
    assert result['low'] == 55
    assert isinstance(result['high'], int)
    assert isinstance(result['low'], int)


def test_get_weather_returns_none_on_exception():
    with patch('metro_display.weather.requests.get', side_effect=Exception("timeout")):
        result = Weather().get_weather([38.897, -77.007])
    assert result is None

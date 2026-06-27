# tests/test_weather.py
from unittest.mock import patch, MagicMock
from metro_display.weather import Weather


def test_get_pollen_parses_google_category_from_highest_index():
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = {
        "dailyInfo": [{
            "pollenTypeInfo": [
                {"code": "GRASS", "indexInfo": {"value": 1, "category": "Very Low"}},
                {"code": "TREE"},
                {"code": "WEED"},
            ]
        }]
    }

    with patch("metro_display.weather.requests.get", return_value=pollen_mock):
        assert Weather().get_pollen([38.897, -77.007]) == "VERY LOW"


def test_get_pollen_returns_none_when_google_has_no_index_values():
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = {
        "dailyInfo": [{
            "pollenTypeInfo": [
                {"code": "TREE"},
                {"code": "WEED"},
            ]
        }]
    }

    with patch("metro_display.weather.requests.get", return_value=pollen_mock):
        assert Weather().get_pollen([38.897, -77.007]) is None


def test_get_weather_returns_plain_ints_not_color_objects():
    owm_response = {
        'current': {
            'temp': 72.4,
            'humidity': 54,
            'weather': [{'description': 'clear sky'}],
        },
        'daily': [{'temp': {'max': 80.6, 'min': 61.2}}],
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response

    with patch('metro_display.weather.requests.get', return_value=owm_mock) as mock_get:
        result = Weather().get_weather([38.897, -77.007])

    mock_get.assert_called_once()
    assert result['temp'] == 72
    assert result['humidity'] == 54
    assert result['weather'] == 'clear sky'
    assert result['alert'] == ''
    assert result['high'] == 81
    assert result['low'] == 61
    assert 'pollen' not in result
    assert isinstance(result['temp'], int)
    assert isinstance(result['humidity'], int)
    assert 'tempColor' not in result
    assert 'humidityColor' not in result


def test_get_weather_includes_alert_when_present():
    owm_response = {
        'current': {
            'temp': 95.1,
            'humidity': 80,
            'weather': [{'description': 'thunderstorm'}],
        },
        'daily': [{'temp': {'max': 98.0, 'min': 75.0}}],
        'alerts': [{'event': 'Tornado Warning', 'description': 'Take shelter immediately.'}],
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response

    with patch('metro_display.weather.requests.get', return_value=owm_mock):
        result = Weather().get_weather([38.897, -77.007])

    assert result['alert'] == 'Tornado Warning: Take shelter immediately.'


def test_get_weather_includes_high_low():
    owm_response = {
        'current': {
            'temp': 70.0,
            'humidity': 50,
            'weather': [{'description': 'partly cloudy'}],
        },
        'daily': [{'temp': {'max': 78.9, 'min': 55.1}}],
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response

    with patch('metro_display.weather.requests.get', return_value=owm_mock):
        result = Weather().get_weather([38.897, -77.007])

    assert result['high'] == 79
    assert result['low'] == 55
    assert isinstance(result['high'], int)
    assert isinstance(result['low'], int)


def test_get_weather_returns_none_on_exception():
    with patch('metro_display.weather.requests.get', side_effect=Exception("timeout")):
        result = Weather().get_weather([38.897, -77.007])
    assert result is None


def test_pollen_uses_max_across_types():
    """If one pollen type is higher than others, the label reflects the highest Google index."""
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = {
        "dailyInfo": [{
            "pollenTypeInfo": [
                {"code": "GRASS", "indexInfo": {"value": 1, "category": "Very Low"}},
                {"code": "TREE", "indexInfo": {"value": 4, "category": "High"}},
                {"code": "WEED", "indexInfo": {"value": 2, "category": "Low"}},
            ]
        }]
    }

    with patch('metro_display.weather.requests.get', return_value=pollen_mock):
        result = Weather().get_pollen([38.897, -77.007])

    assert result == 'HIGH'


def test_get_pollen_returns_none_when_google_fails():
    """If the Google Pollen call raises, no exception propagates."""
    with patch('metro_display.weather.requests.get', side_effect=Exception("network error")):
        result = Weather().get_pollen([38.897, -77.007])

    assert result is None

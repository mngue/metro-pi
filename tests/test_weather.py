# tests/test_weather.py
from unittest.mock import patch, MagicMock
from metro_display.weather import Weather


def test_get_weather_returns_plain_ints_not_color_objects():
    owm_response = {
        'current': {
            'temp': 72.4,
            'humidity': 54,
            'weather': [{'description': 'clear sky'}],
        },
        'daily': [{'temp': {'max': 80.6, 'min': 61.2}}],
    }
    pollen_response = {
        'hourly': {
            'grass_pollen':   [0] * 24,
            'birch_pollen':   [0] * 24,
            'alder_pollen':   [0] * 24,
            'mugwort_pollen': [0] * 24,
            'olive_pollen':   [0] * 24,
            'ragweed_pollen': [0] * 24,
        }
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = pollen_response

    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        result = Weather().get_weather([38.897, -77.007])

    assert result['temp'] == 72
    assert result['humidity'] == 54
    assert result['weather'] == 'clear sky'
    assert result['alert'] == ''
    assert result['high'] == 81
    assert result['low'] == 61
    assert result['pollen'] == 'LOW'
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
    pollen_response = {
        'hourly': {
            'grass_pollen':   [5] * 24,
            'birch_pollen':   [0] * 24,
            'alder_pollen':   [0] * 24,
            'mugwort_pollen': [0] * 24,
            'olive_pollen':   [0] * 24,
            'ragweed_pollen': [0] * 24,
        }
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = pollen_response

    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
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
    pollen_response = {
        'hourly': {
            'grass_pollen':   [0] * 24,
            'birch_pollen':   [0] * 24,
            'alder_pollen':   [0] * 24,
            'mugwort_pollen': [0] * 24,
            'olive_pollen':   [0] * 24,
            'ragweed_pollen': [0] * 24,
        }
    }
    owm_mock = MagicMock()
    owm_mock.json.return_value = owm_response
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = pollen_response

    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        result = Weather().get_weather([38.897, -77.007])

    assert result['high'] == 79
    assert result['low'] == 55
    assert isinstance(result['high'], int)
    assert isinstance(result['low'], int)


def test_get_weather_returns_none_on_exception():
    with patch('metro_display.weather.requests.get', side_effect=Exception("timeout")):
        result = Weather().get_weather([38.897, -77.007])
    assert result is None


def _make_pollen_response(value):
    """Return an Open-Meteo pollen response where grass_pollen is `value` and all others are 0."""
    return {
        'hourly': {
            'grass_pollen':   [value] * 24,
            'birch_pollen':   [0] * 24,
            'alder_pollen':   [0] * 24,
            'mugwort_pollen': [0] * 24,
            'olive_pollen':   [0] * 24,
            'ragweed_pollen': [0] * 24,
        }
    }


def _owm_response():
    return {
        'current': {'temp': 70.0, 'humidity': 50, 'weather': [{'description': 'clear sky'}]},
        'daily': [{'temp': {'max': 75.0, 'min': 55.0}}],
    }


def _call_get_weather(pollen_value):
    owm_mock = MagicMock()
    owm_mock.json.return_value = _owm_response()
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = _make_pollen_response(pollen_value)
    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        return Weather().get_weather([38.897, -77.007])


def test_pollen_low():
    result = _call_get_weather(0)
    assert result['pollen'] == 'LOW'

def test_pollen_low_boundary():
    result = _call_get_weather(10)
    assert result['pollen'] == 'LOW'

def test_pollen_medium():
    result = _call_get_weather(11)
    assert result['pollen'] == 'MEDIUM'

def test_pollen_medium_boundary():
    result = _call_get_weather(30)
    assert result['pollen'] == 'MEDIUM'

def test_pollen_high():
    result = _call_get_weather(31)
    assert result['pollen'] == 'HIGH'

def test_pollen_high_boundary():
    result = _call_get_weather(100)
    assert result['pollen'] == 'HIGH'

def test_pollen_very_high():
    result = _call_get_weather(101)
    assert result['pollen'] == 'VERY HIGH'


def test_pollen_uses_max_across_types():
    """If one pollen type is high while others are low, the label reflects the highest."""
    owm_mock = MagicMock()
    owm_mock.json.return_value = _owm_response()
    pollen_mock = MagicMock()
    pollen_mock.json.return_value = {
        'hourly': {
            'grass_pollen':   [5]  * 24,
            'birch_pollen':   [50] * 24,   # this dominates
            'alder_pollen':   [2]  * 24,
            'mugwort_pollen': [0]  * 24,
            'olive_pollen':   [1]  * 24,
            'ragweed_pollen': [3]  * 24,
        }
    }
    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        result = Weather().get_weather([38.897, -77.007])
    assert result['pollen'] == 'HIGH'


def test_pollen_absent_when_open_meteo_fails():
    """If the Open-Meteo call raises, 'pollen' is not in the result and no exception propagates."""
    owm_mock = MagicMock()
    owm_mock.json.return_value = _owm_response()

    def side_effects(*args, **kwargs):
        # First call (OWM) succeeds; second call (Open-Meteo) raises
        if 'openweathermap' in args[0]:
            return owm_mock
        raise Exception("network error")

    with patch('metro_display.weather.requests.get', side_effect=side_effects):
        result = Weather().get_weather([38.897, -77.007])

    assert result is not None
    assert 'pollen' not in result


def test_pollen_handles_short_array():
    """Pollen fetch succeeds even if the API returns fewer than 24 hourly values."""
    owm_mock = MagicMock()
    owm_mock.json.return_value = _owm_response()
    pollen_mock = MagicMock()
    # Only 5 values in the array — hour_idx could be > 4
    pollen_mock.json.return_value = {
        'hourly': {
            'grass_pollen':   [5] * 5,
            'birch_pollen':   [],
            'alder_pollen':   [0] * 5,
            'mugwort_pollen': [0] * 5,
            'olive_pollen':   [0] * 5,
            'ragweed_pollen': [0] * 5,
        }
    }
    with patch('metro_display.weather.requests.get', side_effect=[owm_mock, pollen_mock]):
        result = Weather().get_weather([38.897, -77.007])
    # Should not raise; pollen key should be present
    assert result is not None
    assert 'pollen' in result

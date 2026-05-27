#!/usr/bin/env python
import datetime
import os
import requests

OPENWEATHER_KEY = os.environ.get('OPENWEATHER_KEY')
if not OPENWEATHER_KEY:
    print("WARNING: OPENWEATHER_KEY not set in environment")

_POLLEN_TYPES = [
    'grass_pollen', 'birch_pollen', 'alder_pollen',
    'mugwort_pollen', 'olive_pollen', 'ragweed_pollen',
]


def _pollen_label(value):
    if value <= 10:
        return 'LOW'
    elif value <= 30:
        return 'MEDIUM'
    elif value <= 100:
        return 'HIGH'
    else:
        return 'VERY HIGH'


class Weather:
    def get_weather(self, coords):
        try:
            print("getting weather")
            response = requests.get(
                "https://api.openweathermap.org/data/3.0/onecall",
                params={
                    'lat': coords[0],
                    'lon': coords[1],
                    'appid': OPENWEATHER_KEY,
                    'units': 'imperial',
                    'exclude': 'minutely,hourly',
                },
            ).json()
            if len(response['current']['weather']) > 0:
                weather = '. '.join(
                    item['description'] for item in response['current']['weather']
                )
            else:
                weather = ''
            if len(response.get('alerts', [])) > 0:
                alerts = '. '.join(
                    f"{item['event']}: {item['description'][:200] + (item['description'][200:] and '..')}"
                    for item in response['alerts']
                )
            else:
                alerts = ''
            today = response.get('daily', [{}])[0]
            result = {
                'temp': round(response['current']['temp']),
                'humidity': round(response['current']['humidity']),
                'weather': weather,
                'alert': alerts,
                'high': round(today.get('temp', {}).get('max', 0)),
                'low': round(today.get('temp', {}).get('min', 0)),
            }
        except Exception as e:
            print(e)
            return None

        try:
            hour_idx = datetime.datetime.now(datetime.timezone.utc).hour
            pollen_resp = requests.get(
                "https://air-quality-api.open-meteo.com/v1/air-quality",
                params={
                    'latitude': coords[0],
                    'longitude': coords[1],
                    'hourly': ','.join(_POLLEN_TYPES),
                    'forecast_days': 1,  # today only — 24 hourly slots
                },
            ).json()
            hourly = pollen_resp.get('hourly', {})
            values = []
            for t in _POLLEN_TYPES:
                arr = hourly.get(t, [])
                values.append((arr[hour_idx] if hour_idx < len(arr) else 0) or 0)
            result['pollen'] = _pollen_label(max(values or [0]))
        except Exception as e:
            print(f"pollen fetch error: {e}")

        return result

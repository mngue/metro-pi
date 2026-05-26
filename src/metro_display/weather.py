#!/usr/bin/env python
import os
import requests

OPENWEATHER_KEY = os.environ.get('OPENWEATHER_KEY')
if not OPENWEATHER_KEY:
    print("WARNING: OPENWEATHER_KEY not set in environment")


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
            return {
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

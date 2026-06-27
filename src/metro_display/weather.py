#!/usr/bin/env python
import os
import requests

OPENWEATHER_KEY = os.environ.get("OPENWEATHER_KEY")
if not OPENWEATHER_KEY:
    print("WARNING: OPENWEATHER_KEY not set in environment")
POLLEN_KEY = os.environ.get("POLLEN_KEY")
if not POLLEN_KEY:
    print("WARNING: POLLEN_KEY not set in environment")


class Weather:
    def get_weather(self, coords):
        try:
            print("getting weather")
            response = requests.get(
                "https://api.openweathermap.org/data/3.0/onecall",
                params={
                    "lat": coords[0],
                    "lon": coords[1],
                    "appid": OPENWEATHER_KEY,
                    "units": "imperial",
                    "exclude": "minutely,hourly",
                },
            ).json()
            if len(response["current"]["weather"]) > 0:
                weather = ". ".join(item["description"] for item in response["current"]["weather"])
            else:
                weather = ""
            if len(response.get("alerts", [])) > 0:
                alerts = ". ".join(
                    f"{item['event']}: {item['description'][:200] + (item['description'][200:] and '..')}"
                    for item in response["alerts"]
                )
            else:
                alerts = ""
            today = response.get("daily", [{}])[0]
            result = {
                "temp": round(response["current"]["temp"]),
                "humidity": round(response["current"]["humidity"]),
                "weather": weather,
                "alert": alerts,
                "high": round(today.get("temp", {}).get("max", 0)),
                "low": round(today.get("temp", {}).get("min", 0)),
            }
        except Exception as e:
            print(e)
            return None

        return result

    def get_pollen(self, coords):
        try:
            print("getting pollen")
            pollen_resp = requests.get(
                "https://pollen.googleapis.com/v1/forecast:lookup",
                params={
                    "key": POLLEN_KEY,
                    "location.latitude": coords[0],
                    "location.longitude": coords[1],
                    "days": 1,
                },
            ).json()
        except Exception as e:
            print(f"pollen fetch error: {e}")
            return None

        return _parse_google_pollen(pollen_resp)


def _parse_google_pollen(response):
    daily_info = response.get("dailyInfo", [])
    if not daily_info:
        return None

    indexed_types = []
    for pollen_type in daily_info[0].get("pollenTypeInfo", []):
        index_info = pollen_type.get("indexInfo", {})
        value = index_info.get("value")
        category = index_info.get("category")
        if value is not None and category:
            indexed_types.append((value, category))

    if not indexed_types:
        return None

    _value, category = max(indexed_types, key=lambda item: item[0])
    return category.upper()

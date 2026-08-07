#!/usr/bin/env python
import os
import requests

WEATHER_URL = "https://api.openweathermap.org/data/3.0/onecall"
POLLEN_URL = "https://pollen.googleapis.com/v1/forecast:lookup"
_TIMEOUT = 10
_ALERT_CHARS = 200


def get_weather(coords):
    """Returns {temp, humidity, weather, alert, high, low}. Raises on failure."""
    response = requests.get(
        WEATHER_URL,
        params={
            "lat": coords[0],
            "lon": coords[1],
            "appid": os.environ.get("OPENWEATHER_KEY"),
            "units": "imperial",
            "exclude": "minutely,hourly",
        },
        timeout=_TIMEOUT,
    ).json()

    conditions = response["current"]["weather"]
    weather = ". ".join(item["description"] for item in conditions) if conditions else ""

    alerts = response.get("alerts", [])
    alert = ". ".join(
        f"{item['event']}: {_truncate(item['description'])}" for item in alerts
    ) if alerts else ""

    today = response.get("daily", [{}])[0]
    return {
        "temp": round(response["current"]["temp"]),
        "humidity": round(response["current"]["humidity"]),
        "weather": weather,
        "alert": alert,
        "high": round(today.get("temp", {}).get("max", 0)),
        "low": round(today.get("temp", {}).get("min", 0)),
    }


def get_pollen(coords):
    """Returns the highest pollen category as an uppercase string, or None
    when the response carries no index values. Raises on fetch failure."""
    response = requests.get(
        POLLEN_URL,
        params={
            "key": os.environ.get("POLLEN_KEY"),
            "location.latitude": coords[0],
            "location.longitude": coords[1],
            "days": 1,
        },
        timeout=_TIMEOUT,
    ).json()
    return _parse_google_pollen(response)


def _truncate(description):
    return description[:_ALERT_CHARS] + (description[_ALERT_CHARS:] and "..")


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

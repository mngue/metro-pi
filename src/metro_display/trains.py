#!/usr/bin/env python
import os
import requests

BASE_URL = "https://api.wmata.com"
_TIMEOUT = 10


def _station_code():
    return os.environ.get("WMATA_STATION_CODE", "E02")


def _headers():
    return {"api_key": os.environ.get("WMATA_KEY")}


def get_station_coords():
    """Returns [lat, lon] for the configured station. Raises on failure."""
    response = requests.get(
        f"{BASE_URL}/Rail.svc/json/jStationInfo",
        params={"StationCode": _station_code()},
        headers=_headers(),
        timeout=_TIMEOUT,
    ).json()
    return [response["Lat"], response["Lon"]]


def get_predictions():
    """Returns [{line, destination, arrival}, ...]. Raises on failure.

    An empty list means no trains are predicted, which is not a failure.
    """
    response = requests.get(
        f"{BASE_URL}/StationPrediction.svc/json/GetPrediction/{_station_code()}",
        headers=_headers(),
        timeout=_TIMEOUT,
    ).json()
    return [
        {"line": t["Line"], "destination": t["Destination"], "arrival": t["Min"]}
        for t in response["Trains"]
        if t["Line"] not in ("No", "--")
    ]

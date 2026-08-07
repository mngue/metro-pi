#!/usr/bin/env python
import os
import requests

API_URL = "https://newsapi.org/v2/top-headlines"
_TIMEOUT = 10


def get_news():
    """Returns headlines joined into one ticker string. Raises on failure."""
    response = requests.get(
        API_URL,
        params={"country": "us", "apiKey": os.environ.get("NEWS_KEY")},
        headers={"User-Agent": "curl/7.61.0"},
        timeout=_TIMEOUT,
    )
    return ". ".join(
        article["title"].encode("latin-1", "replace").decode("latin-1")
        for article in response.json()["articles"]
    )

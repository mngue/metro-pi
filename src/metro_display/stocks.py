#!/usr/bin/env python
import os
import requests

API_URL = "https://api.twelvedata.com/quote"
STOCKS_KEY = os.environ.get("STOCKS_KEY")
if not STOCKS_KEY:
    print("WARNING: STOCKS_KEY not set in environment")

INDICES = [
    {"label": "DOW", "symbol": "DJI"},
    {"label": "S&P", "symbol": "SPX"},
    {"label": "NASDAQ", "symbol": "IXIC"},
]


class Stocks:
    @staticmethod
    def get_indices():
        """Return [{label, price, pct_change}, ...], one entry per index
        present in the response. None if the request fails entirely or
        the response has no usable data for any tracked index."""
        try:
            print("getting stocks")
            symbols = ",".join(index["symbol"] for index in INDICES)
            response = requests.get(
                API_URL,
                params={"symbol": symbols, "apikey": STOCKS_KEY},
                timeout=10,
            ).json()
            results = []
            for index in INDICES:
                quote = response.get(index["symbol"])
                if not quote or "close" not in quote or "percent_change" not in quote:
                    continue
                results.append({
                    "label": index["label"],
                    "price": float(quote["close"]),
                    "pct_change": float(quote["percent_change"]),
                })
            if not results:
                print(f"Stocks: no usable quotes in response: {response}")
                return None
            return results
        except Exception as e:
            print(f"Stocks: fetch error: {e}")
            return None

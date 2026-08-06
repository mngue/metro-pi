#!/usr/bin/env python
import requests

API_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
INDICES = [
    {"label": "DOW", "symbol": "%5EDJI"},
    {"label": "S&P", "symbol": "%5EGSPC"},
    {"label": "NASDAQ", "symbol": "%5EIXIC"},
]


class Stocks:
    @staticmethod
    def get_indices():
        """Return [{label, price, pct_change}, ...], one entry per index
        that fetched successfully. None if every index fails."""
        results = []
        for index in INDICES:
            try:
                url = API_URL.format(symbol=index["symbol"])
                response = requests.get(url, timeout=10).json()
                meta = response["chart"]["result"][0]["meta"]
                price = meta["regularMarketPrice"]
                previous_close = meta.get("previousClose", meta.get("chartPreviousClose"))
                pct_change = (price - previous_close) / previous_close * 100
                results.append({
                    "label": index["label"],
                    "price": price,
                    "pct_change": pct_change,
                })
            except Exception as e:
                print(f"Stocks: {index['label']} fetch error: {e}")
        if not results:
            return None
        return results

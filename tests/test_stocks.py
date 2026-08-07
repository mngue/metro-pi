# tests/test_stocks.py
from unittest.mock import patch, MagicMock
from metro_display.stocks import Stocks, INDICES


def _quote_response(quotes):
    mock = MagicMock()
    mock.json.return_value = quotes
    return mock


def test_get_indices_returns_price_and_pct_change_for_each_index():
    response = _quote_response({
        "DJI": {"close": "34567.12", "percent_change": "0.42"},
        "SPX": {"close": "4321.55", "percent_change": "-0.11"},
        "IXIC": {"close": "13456.78", "percent_change": "0.23"},
    })

    with patch("metro_display.stocks.requests.get", return_value=response) as mock_get:
        result = Stocks.get_indices()

    mock_get.assert_called_once()
    assert result == [
        {"label": "DOW", "price": 34567.12, "pct_change": 0.42},
        {"label": "S&P", "price": 4321.55, "pct_change": -0.11},
        {"label": "NASDAQ", "price": 13456.78, "pct_change": 0.23},
    ]


def test_get_indices_requests_all_symbols_in_one_batched_call():
    response = _quote_response({
        "DJI": {"close": "1", "percent_change": "0"},
        "SPX": {"close": "1", "percent_change": "0"},
        "IXIC": {"close": "1", "percent_change": "0"},
    })

    with patch("metro_display.stocks.requests.get", return_value=response) as mock_get:
        Stocks.get_indices()

    assert mock_get.call_count == 1
    params = mock_get.call_args.kwargs["params"]
    assert params["symbol"] == "DJI,SPX,IXIC"


def test_get_indices_skips_index_missing_from_response():
    response = _quote_response({
        "DJI": {"close": "34567.12", "percent_change": "0.42"},
        "IXIC": {"close": "13456.78", "percent_change": "0.23"},
    })

    with patch("metro_display.stocks.requests.get", return_value=response):
        result = Stocks.get_indices()

    assert [r["label"] for r in result] == ["DOW", "NASDAQ"]


def test_get_indices_returns_none_when_response_has_no_usable_data():
    response = _quote_response({"code": 400, "status": "error", "message": "bad request"})

    with patch("metro_display.stocks.requests.get", return_value=response):
        result = Stocks.get_indices()

    assert result is None


def test_get_indices_returns_none_on_exception():
    with patch("metro_display.stocks.requests.get", side_effect=Exception("timeout")):
        result = Stocks.get_indices()

    assert result is None


def test_indices_config_has_three_major_indices():
    assert [i["label"] for i in INDICES] == ["DOW", "S&P", "NASDAQ"]

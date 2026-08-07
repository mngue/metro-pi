# tests/test_stocks.py
import pytest
from unittest.mock import patch, MagicMock
from metro_display.stocks import get_indices, INDICES


def _index_response(price, previous_close):
    mock = MagicMock()
    mock.json.return_value = {
        "chart": {"result": [{"meta": {
            "regularMarketPrice": price,
            "previousClose": previous_close,
        }}]}
    }
    return mock


def test_get_indices_returns_pct_change_for_each_index():
    responses = [
        _index_response(34567.12, 34427.0),
        _index_response(4321.55, 4326.30),
        _index_response(13456.78, 13425.90),
    ]

    with patch("metro_display.stocks.requests.get", side_effect=responses) as mock_get:
        result = get_indices()

    assert mock_get.call_count == 3
    assert mock_get.call_args.kwargs["headers"]["User-Agent"]
    assert len(result) == 3
    assert [r["label"] for r in result] == ["DOW", "S&P", "NASDAQ"]
    assert "price" not in result[0]
    assert round(result[0]["pct_change"], 3) == round((34567.12 - 34427.0) / 34427.0 * 100, 3)
    assert round(result[1]["pct_change"], 3) == round((4321.55 - 4326.30) / 4326.30 * 100, 3)


def test_get_indices_skips_one_that_fails():
    responses = [
        _index_response(34567.12, 34427.0),
        Exception("timeout"),
        _index_response(13456.78, 13425.90),
    ]

    with patch("metro_display.stocks.requests.get", side_effect=responses):
        result = get_indices()

    assert [r["label"] for r in result] == ["DOW", "NASDAQ"]


def test_get_indices_raises_when_all_fail():
    with patch('metro_display.stocks.requests.get', side_effect=Exception("429")):
        with pytest.raises(RuntimeError, match="all indices failed"):
            get_indices()


def test_indices_config_has_three_major_indices():
    assert [i["label"] for i in INDICES] == ["DOW", "S&P", "NASDAQ"]

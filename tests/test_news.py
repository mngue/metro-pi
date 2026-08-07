# tests/test_news.py
import pytest
from unittest.mock import patch, MagicMock
from metro_display import news


def test_get_news_returns_joined_headlines():
    mock_articles = [
        {'title': 'Headline one'},
        {'title': 'Headline two'},
    ]
    mock_response = MagicMock()
    mock_response.json.return_value = {'articles': mock_articles}

    with patch('metro_display.news.requests.get', return_value=mock_response):
        result = news.get_news()

    assert result == 'Headline one. Headline two'


def test_get_news_raises_on_fetch_failure():
    with patch('metro_display.news.requests.get', side_effect=Exception("503")):
        with pytest.raises(Exception, match="503"):
            news.get_news()

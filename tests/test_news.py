# tests/test_news.py
from unittest.mock import patch, MagicMock
from metro_display.news import News


def test_get_news_returns_joined_headlines():
    mock_articles = [
        {'title': 'Headline one'},
        {'title': 'Headline two'},
    ]
    mock_response = MagicMock()
    mock_response.json.return_value = {'articles': mock_articles}

    with patch('metro_display.news.requests.get', return_value=mock_response):
        result = News.get_news()

    assert result == 'Headline one. Headline two'


def test_get_news_returns_empty_string_on_exception():
    with patch('metro_display.news.requests.get', side_effect=Exception("503")):
        result = News.get_news()
    assert result == ''

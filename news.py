#!/usr/bin/env python
import os
import requests

NEWS_KEY = os.environ.get('NEWS_KEY')
if not NEWS_KEY:
    print("WARNING: NEWS_KEY not set in environment")


class News:
    @staticmethod
    def get_news():
        try:
            print("getting news")
            response = requests.get(
                f'https://newsapi.org/v2/top-headlines?country=us&apiKey={NEWS_KEY}',
                headers={"User-Agent": "curl/7.61.0"},
            )
            return ". ".join(
                x['title'].encode('latin-1', 'replace').decode('latin-1')
                for x in response.json()['articles']
            )
        except Exception as e:
            print(e)
            return ''

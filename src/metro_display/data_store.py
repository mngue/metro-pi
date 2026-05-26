# data_store.py
import threading
import time
from metro_display.news import News
from metro_display.trains import Trains
from metro_display.weather import Weather


class DataStore:
    """Thread-safe shared state for trains, weather, and news data.

    Each source has its own lock. get_* methods return (data, error_bool)
    so the render loop reads data and error flag in a single lock acquisition.
    """

    def __init__(self):
        self._trains_lock = threading.Lock()
        self._weather_lock = threading.Lock()
        self._news_lock = threading.Lock()

        self._trains = []
        self._trains_error = False

        self._weather = None
        self._weather_error = False

        self._news = ""
        self._news_error = False

    # --- Trains ---

    def get_trains(self):
        """Returns (trains_list, error_bool)."""
        with self._trains_lock:
            return self._trains, self._trains_error

    def set_trains(self, data):
        with self._trains_lock:
            self._trains = data
            self._trains_error = False

    def set_trains_error(self):
        with self._trains_lock:
            self._trains_error = True

    # --- Weather ---

    def get_weather(self):
        """Returns (weather_dict_or_None, error_bool)."""
        with self._weather_lock:
            return self._weather, self._weather_error

    def set_weather(self, data):
        with self._weather_lock:
            self._weather = data
            self._weather_error = False

    def set_weather_error(self):
        with self._weather_lock:
            self._weather_error = True

    # --- News ---

    def get_news(self):
        """Returns (news_str, error_bool)."""
        with self._news_lock:
            return self._news, self._news_error

    def set_news(self, data):
        with self._news_lock:
            self._news = data
            self._news_error = False

    def set_news_error(self):
        with self._news_lock:
            self._news_error = True


class TrainsFetcher(threading.Thread):
    """Fetches train predictions every `interval` seconds in the background."""

    def __init__(self, data_store, interval=10):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = Trains.get_predictions()
                self._data_store.set_trains(result)
            except StopIteration:
                return
            except Exception as e:
                print(f"TrainsFetcher error: {e}")
                self._data_store.set_trains_error()
            self._stop_event.wait(self._interval)


class WeatherFetcher(threading.Thread):
    """Fetches weather every `interval` seconds. Gets station coords once at startup."""

    def __init__(self, data_store, interval=120):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            coords = Trains.get_station_coords()
        except Exception as e:
            print(f"WeatherFetcher: could not get station coords: {e}")
            self._data_store.set_weather_error()
            return  # can't proceed without coords

        wthr = Weather()
        while not self._stop_event.is_set():
            try:
                result = wthr.get_weather(coords)
                if result is not None:
                    self._data_store.set_weather(result)
                else:
                    self._data_store.set_weather_error()
            except Exception as e:
                print(f"WeatherFetcher error: {e}")
                self._data_store.set_weather_error()
            self._stop_event.wait(self._interval)


class NewsFetcher(threading.Thread):
    """Fetches news headlines every `interval` seconds (default 5 hours)."""

    def __init__(self, data_store, interval=18000):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = News.get_news()
                self._data_store.set_news(result)
            except Exception as e:
                print(f"NewsFetcher error: {e}")
                self._data_store.set_news_error()
            self._stop_event.wait(self._interval)

# data_store.py
import os
import threading
import time
from .flights import Flights
from .golf import Golf
from .news import News
from .sports import Sports
from .stocks import Stocks
from .trains import Trains
from .weather import Weather


class DataStore:
    """Thread-safe shared state for trains, weather, and news data.

    Each source has its own lock. get_* methods return (data, error_bool)
    so the render loop reads data and error flag in a single lock acquisition.
    """

    def __init__(self):
        self._trains_lock = threading.Lock()
        self._weather_lock = threading.Lock()
        self._news_lock = threading.Lock()
        self._flights_lock = threading.Lock()

        self._trains = []
        self._trains_error = False

        self._weather = None
        self._weather_error = False

        self._news = ""
        self._news_error = False

        self._flights = []
        self._flights_error = False

        self._stocks_lock = threading.Lock()
        self._stocks = []
        self._stocks_error = False

        self._sports_lock = threading.Lock()
        self._sports = []
        self._sports_error = False

        self._golf_lock = threading.Lock()
        self._golf = {}
        self._golf_error = False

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

    # --- Flights ---

    def get_flights(self):
        """Returns (flights_list, error_bool)."""
        with self._flights_lock:
            return self._flights, self._flights_error

    def set_flights(self, data):
        with self._flights_lock:
            self._flights = data
            self._flights_error = False

    def set_flights_error(self):
        with self._flights_lock:
            self._flights_error = True

    # --- Stocks ---

    def get_stocks(self):
        """Returns (stocks_list, error_bool)."""
        with self._stocks_lock:
            return self._stocks, self._stocks_error

    def set_stocks(self, data):
        with self._stocks_lock:
            self._stocks = data
            self._stocks_error = False

    def set_stocks_error(self):
        with self._stocks_lock:
            self._stocks_error = True

    # --- Sports ---

    def get_sports(self):
        """Returns (sports_list, error_bool)."""
        with self._sports_lock:
            return self._sports, self._sports_error

    def set_sports(self, data):
        with self._sports_lock:
            self._sports = data
            self._sports_error = False

    def set_sports_error(self):
        with self._sports_lock:
            self._sports_error = True

    # --- Golf ---

    def get_golf(self):
        """Returns (golf_dict, error_bool). golf_dict is {} when there's no
        active tournament, else {"tournament": str, "leaders": list}."""
        with self._golf_lock:
            return self._golf, self._golf_error

    def set_golf(self, data):
        with self._golf_lock:
            self._golf = data
            self._golf_error = False

    def set_golf_error(self):
        with self._golf_lock:
            self._golf_error = True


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
    """Fetches weather frequently and pollen on a slower cadence."""

    def __init__(self, data_store, interval=120, pollen_interval=21600):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._pollen_interval = pollen_interval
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
        latest_pollen = None
        next_pollen_fetch = 0.0
        while not self._stop_event.is_set():
            now = time.monotonic()
            if now >= next_pollen_fetch:
                try:
                    pollen = wthr.get_pollen(coords)
                    if pollen is not None:
                        latest_pollen = pollen
                except Exception as e:
                    print(f"WeatherFetcher pollen error: {e}")
                next_pollen_fetch = now + self._pollen_interval

            try:
                result = wthr.get_weather(coords)
                if result is not None:
                    if latest_pollen is not None:
                        result = dict(result)
                        result["pollen"] = latest_pollen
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


class FlightsFetcher(threading.Thread):
    """Fetches nearby aircraft every `interval` seconds in the background."""

    def __init__(self, data_store, interval=30):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def _resolve_coords(self):
        lat = os.environ.get("FLIGHT_LAT")
        lon = os.environ.get("FLIGHT_LON")
        if lat and lon:
            return [float(lat), float(lon)]
        return Trains.get_station_coords()

    def run(self):
        radius = int(os.environ.get("FLIGHT_RADIUS_NM", 10))
        try:
            coords = self._resolve_coords()
        except Exception as e:
            print(f"FlightsFetcher: could not resolve coords: {e}")
            self._data_store.set_flights_error()
            return
        if not coords:
            print("FlightsFetcher: no coords available")
            self._data_store.set_flights_error()
            return

        while not self._stop_event.is_set():
            try:
                result = Flights.get_nearby(coords, radius)
                print(f"FlightsFetcher: {len(result)} aircraft overhead")
                self._data_store.set_flights(result)
            except StopIteration:
                return
            except Exception as e:
                print(f"FlightsFetcher error: {e}")
                self._data_store.set_flights_error()
            self._stop_event.wait(self._interval)


class StocksFetcher(threading.Thread):
    """Fetches stock indices every `interval` seconds in the background."""

    def __init__(self, data_store, interval=300):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = Stocks.get_indices()
                if result is None:
                    self._data_store.set_stocks_error()
                else:
                    print(f"StocksFetcher: {len(result)} indices fetched")
                    self._data_store.set_stocks(result)
            except StopIteration:
                return
            except Exception as e:
                print(f"StocksFetcher error: {e}")
                self._data_store.set_stocks_error()
            self._stop_event.wait(self._interval)


class SportsFetcher(threading.Thread):
    """Fetches active-team sports status every `interval` seconds in the background."""

    def __init__(self, data_store, interval=60):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = Sports.get_active_teams()
                self._data_store.set_sports(result)
            except StopIteration:
                return
            except Exception as e:
                print(f"SportsFetcher error: {e}")
                self._data_store.set_sports_error()
            self._stop_event.wait(self._interval)


class GolfFetcher(threading.Thread):
    """Fetches the PGA leaderboard every `interval` seconds in the background."""

    def __init__(self, data_store, interval=120):
        super().__init__(daemon=True)
        self._data_store = data_store
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            try:
                result = Golf.get_leaderboard()
                self._data_store.set_golf(result)
            except StopIteration:
                return
            except Exception as e:
                print(f"GolfFetcher error: {e}")
                self._data_store.set_golf_error()
            self._stop_event.wait(self._interval)

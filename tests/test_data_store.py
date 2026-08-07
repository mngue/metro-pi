# tests/test_data_store.py
import os
import threading
import time
from unittest.mock import patch
from metro_display.data_store import (
    DataStore,
    TrainsFetcher,
    WeatherFetcher,
    NewsFetcher,
    FlightsFetcher,
    StocksFetcher,
    SportsFetcher,
    GolfFetcher,
)


# --- Trains ---

def test_get_trains_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_trains()
    assert data == []
    assert error == False


def test_set_trains_stores_data_and_clears_error():
    ds = DataStore()
    trains = [{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}]
    ds.set_trains_error()
    ds.set_trains(trains)
    data, error = ds.get_trains()
    assert data == trains
    assert error == False


def test_set_trains_error_preserves_stale_data():
    ds = DataStore()
    trains = [{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}]
    ds.set_trains(trains)
    ds.set_trains_error()
    data, error = ds.get_trains()
    assert data == trains
    assert error == True


# --- Weather ---

def test_get_weather_default_is_none():
    ds = DataStore()
    data, error = ds.get_weather()
    assert data is None
    assert error == False


def test_set_weather_stores_data_and_clears_error():
    ds = DataStore()
    weather = {'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}
    ds.set_weather_error()
    ds.set_weather(weather)
    data, error = ds.get_weather()
    assert data == weather
    assert error == False


def test_set_weather_error_preserves_stale_data():
    ds = DataStore()
    weather = {'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}
    ds.set_weather(weather)
    ds.set_weather_error()
    data, error = ds.get_weather()
    assert data == weather
    assert error == True


# --- News ---

def test_get_news_default_is_empty_string():
    ds = DataStore()
    data, error = ds.get_news()
    assert data == ""
    assert error == False


def test_set_news_stores_data_and_clears_error():
    ds = DataStore()
    ds.set_news_error()
    ds.set_news("Headline one. Headline two.")
    data, error = ds.get_news()
    assert data == "Headline one. Headline two."
    assert error == False


def test_set_news_error_preserves_stale_data():
    ds = DataStore()
    ds.set_news("Headline one. Headline two.")
    ds.set_news_error()
    data, error = ds.get_news()
    assert data == "Headline one. Headline two."
    assert error == True


# --- Thread safety ---

def test_concurrent_train_reads_and_writes_do_not_corrupt():
    ds = DataStore()
    failures = []

    def writer():
        for i in range(200):
            ds.set_trains([{'line': 'RD', 'destination': 'test', 'arrival': str(i)}])

    def reader():
        for _ in range(200):
            data, _ = ds.get_trains()
            if not isinstance(data, list):
                failures.append(f"Expected list, got {type(data)}")

    t1 = threading.Thread(target=writer)
    t2 = threading.Thread(target=reader)
    t1.start(); t2.start()
    t1.join(); t2.join()

    assert failures == []


# --- TrainsFetcher ---

def test_trains_fetcher_stores_result_on_success():
    ds = DataStore()
    trains = [{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}]

    with patch('metro_display.data_store.Trains.get_predictions', return_value=trains):
        fetcher = TrainsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_trains()
    assert data == trains
    assert error == False


def test_trains_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('metro_display.data_store.Trains.get_predictions', side_effect=Exception("API down")):
        fetcher = TrainsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_trains()
    assert error == True


def test_trains_fetcher_clears_error_on_recovery():
    ds = DataStore()
    trains = [{'line': 'RD', 'destination': 'Shady Grove', 'arrival': '3'}]

    side_effects = [Exception("timeout"), trains]
    with patch('metro_display.data_store.Trains.get_predictions', side_effect=side_effects):
        fetcher = TrainsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_trains()
    assert data == trains
    assert error == False


# --- WeatherFetcher ---

def test_weather_fetcher_stores_result_on_success():
    ds = DataStore()
    coords = [38.897, -77.007]
    weather = {'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}

    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Weather.get_weather', return_value=weather), \
         patch('metro_display.data_store.Weather.get_pollen', return_value=None):
        fetcher = WeatherFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_weather()
    assert data == weather
    assert error == False


def test_weather_fetcher_sets_error_when_get_weather_returns_none():
    ds = DataStore()
    coords = [38.897, -77.007]

    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Weather.get_weather', return_value=None), \
         patch('metro_display.data_store.Weather.get_pollen', return_value=None):
        fetcher = WeatherFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_weather()
    assert error == True


def test_weather_fetcher_sets_error_when_coords_fail():
    ds = DataStore()

    with patch('metro_display.data_store.Trains.get_station_coords', side_effect=Exception("no coords")):
        fetcher = WeatherFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_weather()
    assert error == True


def test_weather_fetcher_fetches_pollen_less_often_than_weather():
    ds = DataStore()
    coords = [38.897, -77.007]
    weather = {'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}

    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Weather.get_weather', return_value=weather) as mock_weather, \
         patch('metro_display.data_store.Weather.get_pollen', return_value='VERY LOW') as mock_pollen:
        fetcher = WeatherFetcher(ds, interval=0.02, pollen_interval=1.0)
        fetcher.start()
        time.sleep(0.12)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_weather()
    assert error == False
    assert data['pollen'] == 'VERY LOW'
    assert mock_weather.call_count > 1
    assert mock_pollen.call_count == 1


def test_weather_fetcher_preserves_stale_pollen_when_pollen_refresh_fails():
    ds = DataStore()
    coords = [38.897, -77.007]
    weather = {'temp': 72, 'humidity': 55, 'weather': 'clear sky', 'alert': ''}

    def get_pollen(_coords):
        if get_pollen.calls == 0:
            get_pollen.calls += 1
            return 'LOW'
        get_pollen.calls += 1
        raise Exception("pollen down")

    get_pollen.calls = 0

    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Weather.get_weather', return_value=weather), \
         patch('metro_display.data_store.Weather.get_pollen', side_effect=get_pollen) as mock_pollen:
        fetcher = WeatherFetcher(ds, interval=0.02, pollen_interval=0.05)
        fetcher.start()
        time.sleep(0.14)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_weather()
    assert error == False
    assert data['pollen'] == 'LOW'
    assert mock_pollen.call_count >= 2


# --- NewsFetcher ---

def test_news_fetcher_stores_result_on_success():
    ds = DataStore()
    headlines = "Headline one. Headline two."

    with patch('metro_display.data_store.News.get_news', return_value=headlines):
        fetcher = NewsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_news()
    assert data == headlines
    assert error == False


def test_news_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('metro_display.data_store.News.get_news', side_effect=Exception("503")):
        fetcher = NewsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_news()
    assert error == True


# --- Flights ---

def test_get_flights_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_flights()
    assert data == []
    assert error == False


def test_set_flights_stores_data_and_clears_error():
    ds = DataStore()
    flights = [{'callsign': 'UAL245', 'airline': 'UAL',
                'altitude': '35000', 'direction': 'SW', 'distance_mi': 1.0}]
    ds.set_flights_error()
    ds.set_flights(flights)
    data, error = ds.get_flights()
    assert data == flights
    assert error == False


def test_set_flights_error_preserves_stale_data():
    ds = DataStore()
    flights = [{'callsign': 'UAL245', 'airline': 'UAL',
                'altitude': '35000', 'direction': 'SW', 'distance_mi': 1.0}]
    ds.set_flights(flights)
    ds.set_flights_error()
    data, error = ds.get_flights()
    assert data == flights
    assert error == True


def test_flights_fetcher_stores_result_on_success():
    ds = DataStore()
    coords = [38.897, -77.007]
    flights = [{'callsign': 'UAL245', 'airline': 'UAL',
                'altitude': '35000', 'direction': 'SW', 'distance_mi': 1.0}]

    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Flights.get_nearby', return_value=flights):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_flights()
    assert data == flights
    assert error == False


def test_flights_fetcher_sets_error_on_exception():
    ds = DataStore()
    coords = [38.897, -77.007]

    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Flights.get_nearby', side_effect=Exception("API down")):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_flights()
    assert error == True


def test_flights_fetcher_clears_error_on_recovery():
    ds = DataStore()
    coords = [38.897, -77.007]
    flights = [{'callsign': 'UAL245', 'airline': 'UAL',
                'altitude': '35000', 'direction': 'SW', 'distance_mi': 1.0}]

    side_effects = [Exception("timeout"), flights]
    with patch('metro_display.data_store.Trains.get_station_coords', return_value=coords), \
         patch('metro_display.data_store.Flights.get_nearby', side_effect=side_effects):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_flights()
    assert data == flights
    assert error == False


def test_flights_fetcher_prefers_env_coords_over_station():
    ds = DataStore()
    flights = []
    captured = {}

    def capture(coords, radius):
        captured['coords'] = coords
        return flights

    with patch.dict('os.environ', {'FLIGHT_LAT': '40.0', 'FLIGHT_LON': '-75.0'}), \
         patch('metro_display.data_store.Trains.get_station_coords') as mock_coords, \
         patch('metro_display.data_store.Flights.get_nearby', side_effect=capture):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    assert captured['coords'] == [40.0, -75.0]
    mock_coords.assert_not_called()


def test_flights_fetcher_sets_error_when_no_coords():
    ds = DataStore()
    env_without_coords = {k: v for k, v in os.environ.items()
                          if k not in ('FLIGHT_LAT', 'FLIGHT_LON')}

    with patch.dict('os.environ', env_without_coords, clear=True), \
         patch('metro_display.data_store.Trains.get_station_coords', return_value=[]):
        fetcher = FlightsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_flights()
    assert error == True


# --- Stocks ---

def test_get_stocks_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_stocks()
    assert data == []
    assert error == False


def test_set_stocks_stores_data_and_clears_error():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]
    ds.set_stocks_error()
    ds.set_stocks(stocks)
    data, error = ds.get_stocks()
    assert data == stocks
    assert error == False


def test_set_stocks_error_preserves_stale_data():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]
    ds.set_stocks(stocks)
    ds.set_stocks_error()
    data, error = ds.get_stocks()
    assert data == stocks
    assert error == True


def test_stocks_fetcher_stores_result_on_success():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]

    with patch('metro_display.data_store.Stocks.get_indices', return_value=stocks):
        fetcher = StocksFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_stocks()
    assert data == stocks
    assert error == False


def test_stocks_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('metro_display.data_store.Stocks.get_indices', side_effect=Exception("API down")):
        fetcher = StocksFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_stocks()
    assert error == True


def test_stocks_fetcher_sets_error_and_preserves_stale_data_when_result_is_none():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]
    ds.set_stocks(stocks)

    with patch('metro_display.data_store.Stocks.get_indices', return_value=None):
        fetcher = StocksFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_stocks()
    assert error == True
    assert data == stocks


def test_stocks_fetcher_clears_error_on_recovery():
    ds = DataStore()
    stocks = [{'label': 'DOW', 'price': 34567.12, 'pct_change': 0.4}]

    side_effects = [Exception("timeout"), stocks]
    with patch('metro_display.data_store.Stocks.get_indices', side_effect=side_effects):
        fetcher = StocksFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_stocks()
    assert data == stocks
    assert error == False


# --- Sports ---

def test_get_sports_default_is_empty_list():
    ds = DataStore()
    data, error = ds.get_sports()
    assert data == []
    assert error == False


def test_set_sports_stores_data_and_clears_error():
    ds = DataStore()
    sports = [{'code': 'COM', 'status': 'live', 'opponent': 'DAL', 'score': '24-17', 'period': 'Q4', 'clock': '2:15'}]
    ds.set_sports_error()
    ds.set_sports(sports)
    data, error = ds.get_sports()
    assert data == sports
    assert error == False


def test_set_sports_error_preserves_stale_data():
    ds = DataStore()
    sports = [{'code': 'COM', 'status': 'live', 'opponent': 'DAL', 'score': '24-17', 'period': 'Q4', 'clock': '2:15'}]
    ds.set_sports(sports)
    ds.set_sports_error()
    data, error = ds.get_sports()
    assert data == sports
    assert error == True


def test_sports_fetcher_stores_result_on_success():
    ds = DataStore()
    sports = [{'code': 'COM', 'status': 'live', 'opponent': 'DAL', 'score': '24-17', 'period': 'Q4', 'clock': '2:15'}]

    with patch('metro_display.data_store.Sports.get_active_teams', return_value=sports):
        fetcher = SportsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_sports()
    assert data == sports
    assert error == False


def test_sports_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('metro_display.data_store.Sports.get_active_teams', side_effect=Exception("API down")):
        fetcher = SportsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_sports()
    assert error == True


def test_sports_fetcher_clears_error_on_recovery():
    ds = DataStore()
    sports = [{'code': 'COM', 'status': 'live', 'opponent': 'DAL', 'score': '24-17', 'period': 'Q4', 'clock': '2:15'}]

    side_effects = [Exception("timeout"), sports]
    with patch('metro_display.data_store.Sports.get_active_teams', side_effect=side_effects):
        fetcher = SportsFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_sports()
    assert data == sports
    assert error == False


# --- Golf ---

def test_get_golf_default_is_empty_dict():
    ds = DataStore()
    data, error = ds.get_golf()
    assert data == {}
    assert error == False


def test_set_golf_stores_data_and_clears_error():
    ds = DataStore()
    golf = {'tournament': 'WC', 'leaders': [{'position': 1, 'name': 'Scheffler', 'score': '-18'}]}
    ds.set_golf_error()
    ds.set_golf(golf)
    data, error = ds.get_golf()
    assert data == golf
    assert error == False


def test_set_golf_error_preserves_stale_data():
    ds = DataStore()
    golf = {'tournament': 'WC', 'leaders': [{'position': 1, 'name': 'Scheffler', 'score': '-18'}]}
    ds.set_golf(golf)
    ds.set_golf_error()
    data, error = ds.get_golf()
    assert data == golf
    assert error == True


def test_golf_fetcher_stores_result_on_success():
    ds = DataStore()
    golf = {'tournament': 'WC', 'leaders': [{'position': 1, 'name': 'Scheffler', 'score': '-18'}]}

    with patch('metro_display.data_store.Golf.get_leaderboard', return_value=golf):
        fetcher = GolfFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_golf()
    assert data == golf
    assert error == False


def test_golf_fetcher_sets_error_on_exception():
    ds = DataStore()

    with patch('metro_display.data_store.Golf.get_leaderboard', side_effect=Exception("API down")):
        fetcher = GolfFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.15)
        fetcher.stop()
        fetcher.join(timeout=1)

    _, error = ds.get_golf()
    assert error == True


def test_golf_fetcher_clears_error_on_recovery():
    ds = DataStore()
    golf = {'tournament': 'WC', 'leaders': [{'position': 1, 'name': 'Scheffler', 'score': '-18'}]}

    side_effects = [Exception("timeout"), golf]
    with patch('metro_display.data_store.Golf.get_leaderboard', side_effect=side_effects):
        fetcher = GolfFetcher(ds, interval=0.05)
        fetcher.start()
        time.sleep(0.25)
        fetcher.stop()
        fetcher.join(timeout=1)

    data, error = ds.get_golf()
    assert data == golf
    assert error == False

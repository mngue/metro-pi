# tests/test_store.py
import threading
from metro_display.store import DataStore, SourceState


def test_source_state_default_has_no_error():
    state = SourceState([])
    assert state.get() == ([], False)


def test_set_stores_value_and_clears_error():
    state = SourceState([])
    state.set_error()
    state.set([1, 2])
    assert state.get() == ([1, 2], False)


def test_set_error_preserves_stale_value():
    state = SourceState(None)
    state.set({"temp": 72})
    state.set_error()
    value, error = state.get()
    assert value == {"temp": 72}
    assert error is True


def test_concurrent_reads_and_writes_do_not_corrupt():
    state = SourceState([])
    errors = []

    def writer():
        for i in range(500):
            state.set([i])

    def reader():
        for _ in range(500):
            value, _error = state.get()
            if not isinstance(value, list):
                errors.append(value)

    threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []


def test_data_store_exposes_each_source_by_name():
    store = DataStore({"trains": [], "weather": None})
    assert store.trains.get() == ([], False)
    assert store.weather.get() == (None, False)


def test_data_store_sources_are_independent():
    store = DataStore({"trains": [], "weather": None})
    store.trains.set_error()
    assert store.trains.get()[1] is True
    assert store.weather.get()[1] is False


def test_data_store_getitem_returns_same_state_as_attribute():
    store = DataStore({"trains": []})
    assert store["trains"] is store.trains


def test_data_store_names_lists_registered_sources():
    store = DataStore({"trains": [], "weather": None})
    assert set(store.names()) == {"trains", "weather"}

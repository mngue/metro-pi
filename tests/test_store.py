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


def test_get_acquires_lock_exactly_once():
    """Verify that get() takes the lock in a single critical section.

    If get() acquires the lock twice (once for value, once for error),
    or if there's no locking at all, this test fails.
    """
    state = SourceState(None)

    # Create a counting proxy for the lock
    class LockCounter:
        def __init__(self, lock):
            self._lock = lock
            self.acquisitions = 0

        def __enter__(self):
            self.acquisitions += 1
            return self._lock.__enter__()

        def __exit__(self, *args):
            return self._lock.__exit__(*args)

    counter = LockCounter(state._lock)
    state._lock = counter

    # Set initial value (will acquire lock once via set())
    state.set({"temp": 72})
    # Reset counter before testing get()
    counter.acquisitions = 0
    # get() should acquire the lock exactly once
    value, error = state.get()
    assert counter.acquisitions == 1
    assert value == {"temp": 72}
    assert error is False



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

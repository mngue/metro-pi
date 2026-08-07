"""Thread-safe shared state for the display's data sources.

No source-module imports live here — the state layer knows nothing about
where data comes from. The registry that names the sources lives in
fetchers.py.
"""
import threading


class SourceState:
    """One data source's value and error flag, guarded by one lock.

    `set` records a successful fetch and clears the error flag. `set_error`
    flags a failure while preserving the last good value, so the render loop
    keeps drawing stale data rather than blanking the panel.

    Invariant: `get()` returns the stored value BY REFERENCE, not a copy.
    This is safe only because every producer publishes a freshly constructed
    object on each `set()` and no consumer mutates what it got back. Both
    sides must keep upholding this: a producer must build a NEW object and
    hand it to `set()` rather than mutating an object it has already
    published, and a consumer must treat whatever `get()` returns as
    read-only. Breaking either side (e.g. `state.get()[0].sort()` or an
    in-place `.append()`) introduces a data race between the fetcher thread
    and the render loop that no test here would catch.
    """

    def __init__(self, default):
        self._lock = threading.Lock()
        self._value = default
        self._error = False

    def get(self):
        """Returns (value, error_bool) in a single lock acquisition."""
        with self._lock:
            return self._value, self._error

    def set(self, value):
        with self._lock:
            self._value = value
            self._error = False

    def set_error(self):
        with self._lock:
            self._error = True


class DataStore:
    """Holds one SourceState per registered source, reachable by name:

        store.trains.get()      -> (data, error)
        store.weather.set(data)
        store.golf.set_error()

    Built from a {name: default_value} mapping so adding a source is one
    registry entry rather than a new lock, field, and three methods.
    """

    def __init__(self, defaults):
        self._states = {name: SourceState(default) for name, default in defaults.items()}
        for name, state in self._states.items():
            setattr(self, name, state)

    def __getitem__(self, name):
        return self._states[name]

    def names(self):
        return tuple(self._states)

"""Thread-safe shared state for the display's data sources.

No source-module imports live here — the state layer knows nothing about
where data comes from. The registry that names the sources lives in
fetchers.py.
"""
import threading
import time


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
        self._last_success = None  # time.monotonic() of the last set(); None if never

    def get(self):
        """Returns (value, error_bool) in a single lock acquisition."""
        with self._lock:
            return self._value, self._error

    def set(self, value):
        with self._lock:
            self._value = value
            self._error = False
            self._last_success = time.monotonic()

    def set_error(self):
        with self._lock:
            self._error = True

    def get_with_staleness(self, max_age, now=None):
        """Returns (value, stale_bool) in a single lock acquisition.

        `stale` is True only when the error flag is set AND either no fetch
        has ever succeeded, or more than `max_age` seconds (per
        time.monotonic()) have elapsed since the last one. A single
        transient failure right after a good fetch is NOT stale — this is
        what stops one dropped poll from blanking a panel.

        Value and staleness are computed together under one lock
        acquisition so a caller can never read a value from one moment and
        a staleness verdict computed from a different one (e.g. a set()
        landing on another thread between two separate calls).

        `now` defaults to time.monotonic() and exists so tests can inject a
        fixed reading instead of sleeping for `max_age` seconds. Always
        time.monotonic(), never time.time() — the Pi has no RTC and NTP can
        step the wall clock at boot.
        """
        if now is None:
            now = time.monotonic()
        with self._lock:
            if not self._error:
                stale = False
            elif self._last_success is None:
                stale = True
            else:
                stale = (now - self._last_success) > max_age
            return self._value, stale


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

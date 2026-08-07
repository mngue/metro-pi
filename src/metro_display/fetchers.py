"""Background polling for the data sources.

One generic thread class serves every source. Sources that need setup
(resolving station coordinates, say) express it as a factory: a callable
run once on the thread that returns the actual fetch function. A factory
that raises is a permanent failure — the error flag is set and the thread
exits rather than retrying forever.
"""
import threading


class PollingFetcher(threading.Thread):
    """Polls one source on a fixed interval and writes into its SourceState.

    A fetch that raises flags the error and preserves the last good value;
    the next successful poll clears the flag.
    """

    def __init__(self, name, state, factory, interval):
        super().__init__(daemon=True)
        self._name = name
        self._state = state
        self._factory = factory
        self._interval = interval
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            fetch = self._factory()
        except Exception as e:
            print(f"{self._name}: setup failed, not polling: {e}")
            self._state.set_error()
            return

        while not self._stop_event.is_set():
            try:
                self._state.set(fetch())
            except Exception as e:
                print(f"{self._name}: {e}")
                self._state.set_error()
            self._stop_event.wait(self._interval)

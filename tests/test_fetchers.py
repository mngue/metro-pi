# tests/test_fetchers.py
import threading
from metro_display.fetchers import PollingFetcher
from metro_display.store import SourceState


def _run_once(fetcher):
    """Start the fetcher, let one poll land, then stop it."""
    done = threading.Event()
    fetcher.start()
    done.wait(0.05)
    fetcher.stop()
    fetcher.join(timeout=1.0)


def test_stores_fetch_result():
    state = SourceState([])
    fetcher = PollingFetcher("trains", state, lambda: (lambda: [{"line": "RD"}]), interval=0.01)
    _run_once(fetcher)
    assert state.get() == ([{"line": "RD"}], False)


def test_fetch_exception_sets_error_and_preserves_stale_data():
    state = SourceState([])
    state.set([{"line": "BL"}])

    def factory():
        def fetch():
            raise RuntimeError("timeout")
        return fetch

    fetcher = PollingFetcher("trains", state, factory, interval=0.01)
    _run_once(fetcher)
    value, error = state.get()
    assert value == [{"line": "BL"}]
    assert error is True


def test_recovery_clears_the_error_flag():
    state = SourceState([])
    calls = []

    def factory():
        def fetch():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("first call fails")
            return ["ok"]
        return fetch

    fetcher = PollingFetcher("trains", state, factory, interval=0.01)
    fetcher.start()
    for _ in range(100):
        if state.get() == (["ok"], False):
            break
        threading.Event().wait(0.01)
    fetcher.stop()
    fetcher.join(timeout=1.0)
    assert state.get() == (["ok"], False)


def test_setup_failure_sets_error_and_stops_the_thread():
    state = SourceState([])

    def factory():
        raise RuntimeError("could not resolve coords")

    fetcher = PollingFetcher("flights", state, factory, interval=0.01)
    fetcher.start()
    fetcher.join(timeout=1.0)
    assert fetcher.is_alive() is False
    assert state.get() == ([], True)


def test_stop_terminates_the_thread_promptly():
    """.stop() must wake the thread mid-wait, not merely set a flag it

    checks at its next natural wakeup. A long interval (30s) makes this
    unambiguous: an interruptible wait (Event.wait) exits immediately, a
    plain sleep-based wait would still be sleeping when the join times out.
    """
    state = SourceState([])
    fetcher = PollingFetcher("trains", state, lambda: (lambda: ["data"]), interval=30)
    fetcher.start()
    threading.Event().wait(0.05)  # let one poll land
    fetcher.stop()
    fetcher.join(timeout=1.0)
    assert fetcher.is_alive() is False


def test_factory_is_called_once_not_per_poll():
    state = SourceState([])
    setups = []

    def factory():
        setups.append(1)
        return lambda: ["data"]

    fetcher = PollingFetcher("trains", state, factory, interval=0.001)
    fetcher.start()
    threading.Event().wait(0.05)
    fetcher.stop()
    fetcher.join(timeout=1.0)
    assert len(setups) == 1

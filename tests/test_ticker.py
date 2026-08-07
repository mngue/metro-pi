# tests/test_ticker.py
from metro_display.ticker import Ticker

CANVAS = 64
WIDE = 200      # wider than the canvas — scrolls
NARROW = 40     # narrower than the canvas — stays pinned


def test_starts_at_origin():
    assert Ticker().x == 0


def test_content_narrower_than_canvas_stays_pinned():
    ticker = Ticker()
    for step in range(10):
        ticker.advance(now=float(step), content_width=NARROW, canvas_width=CANVAS, delta=5.0)
        assert ticker.x == 0


def test_holds_at_origin_before_scrolling():
    ticker = Ticker(hold=2.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == 0
    ticker.advance(now=1.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == 0


def test_scrolls_left_after_the_hold_elapses():
    ticker = Ticker(hold=2.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    ticker.advance(now=2.5, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == -5


def test_keeps_scrolling_once_past_the_origin():
    ticker = Ticker(hold=2.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    ticker.advance(now=2.5, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    ticker.advance(now=2.6, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == -10


def test_wraps_and_reports_it_once_fully_off_screen():
    ticker = Ticker(hold=0.0)
    wrapped = False
    for step in range(100):
        wrapped = ticker.advance(
            now=float(step), content_width=WIDE, canvas_width=CANVAS, delta=10.0
        )
        if wrapped:
            break
    assert wrapped is True
    assert ticker.x == 0


def test_hold_restarts_after_a_wrap():
    ticker = Ticker(hold=2.0)
    for step in range(100):
        if ticker.advance(now=float(step), content_width=WIDE, canvas_width=CANVAS, delta=10.0):
            wrap_time = float(step)
            break
    ticker.advance(now=wrap_time + 0.5, content_width=WIDE, canvas_width=CANVAS, delta=10.0)
    assert ticker.x == 0  # still holding


def test_narrow_content_never_reports_a_wrap():
    ticker = Ticker(hold=0.0)
    results = [
        ticker.advance(now=float(s), content_width=NARROW, canvas_width=CANVAS, delta=10.0)
        for s in range(50)
    ]
    assert not any(results)


def test_reset_returns_to_origin_and_restarts_the_hold():
    ticker = Ticker(hold=2.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    ticker.advance(now=5.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x < 0
    ticker.reset()
    assert ticker.x == 0

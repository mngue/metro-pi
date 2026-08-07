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
    # Verify the hold period was restarted, not just the position. The
    # original _loop_start was 0.0 with hold=2.0, so now=5.0 is well past
    # the original hold window: against a stale _loop_start this would
    # already be scrolling (elapsed 5.0 - 0.0 = 5.0 >= hold), but against a
    # correctly cleared _loop_start the fresh window starts at 5.0, so
    # elapsed is 0 and the ticker still holds at the origin.
    ticker.advance(now=5.0, content_width=WIDE, canvas_width=CANVAS, delta=5.0)
    assert ticker.x == 0  # still holding with the restarted hold period


def test_fractional_delta_accumulates_without_drift():
    # Float accumulation is load-bearing: fractional deltas lose precision if
    # truncated every frame. With delta=0.4 (common in real frame loops), three
    # frames should accumulate to -1.2, yielding .x == -1, not 0.
    ticker = Ticker(hold=0.0)
    ticker.advance(now=0.0, content_width=WIDE, canvas_width=CANVAS, delta=0.4)
    assert ticker.x == 0  # -0.4 truncates to 0
    ticker.advance(now=1.0, content_width=WIDE, canvas_width=CANVAS, delta=0.4)
    assert ticker.x == 0  # -0.8 truncates to 0
    ticker.advance(now=2.0, content_width=WIDE, canvas_width=CANVAS, delta=0.4)
    assert ticker.x == -1  # -1.2 truncates to -1


def test_content_width_equal_to_canvas_stays_pinned():
    # Contract: "narrower than or equal to" the canvas.
    ticker = Ticker()
    EQUAL = 64  # exactly equal to canvas width
    for step in range(10):
        ticker.advance(now=float(step), content_width=EQUAL, canvas_width=CANVAS, delta=5.0)
        assert ticker.x == 0


def test_hold_restarts_and_scrolling_resumes_after_hold_elapses():
    # After a wrap, the hold restarts, and scrolling should resume once it
    # elapses. This distinguishes a properly restarted hold from no hold at all.
    ticker = Ticker(hold=2.0)
    for step in range(100):
        if ticker.advance(now=float(step), content_width=WIDE, canvas_width=CANVAS, delta=10.0):
            wrap_time = float(step)
            break
    ticker.advance(now=wrap_time + 0.5, content_width=WIDE, canvas_width=CANVAS, delta=10.0)
    assert ticker.x == 0  # still holding
    ticker.advance(now=wrap_time + 2.5, content_width=WIDE, canvas_width=CANVAS, delta=10.0)
    assert ticker.x < 0  # now scrolling after hold elapsed

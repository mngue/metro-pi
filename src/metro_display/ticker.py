"""Horizontal scroll state for one ticker strip.

Every scrolling strip on the panel follows the same cycle: sit at the
origin for a beat so the start is readable, scroll left at the frame's
pixel delta, then snap back once the content has fully cleared the left
edge. Content narrower than the canvas never scrolls at all.
"""

DEFAULT_HOLD = 2.0


class Ticker:
    """Owns one strip's scroll position.

    Call `advance` once per frame after drawing at `x`. It returns True on
    the frame it wraps, so the caller can redraw at the origin immediately
    and avoid showing a blank frame.
    """

    def __init__(self, hold=DEFAULT_HOLD):
        self._hold = hold
        self._x = 0.0
        self._loop_start = None

    @property
    def x(self):
        """Integer draw position for this frame."""
        return int(self._x)

    def reset(self):
        self._x = 0.0
        self._loop_start = None

    def advance(self, now, content_width, canvas_width, delta):
        """Advance one frame. Returns True if the strip just wrapped."""
        if content_width <= canvas_width:
            self._x = 0.0
            return False

        if self._loop_start is None:
            self._loop_start = now

        # Hold at the origin so the first characters stay readable, then
        # scroll continuously once moving.
        if self._x >= 0:
            if now - self._loop_start >= self._hold:
                self._x -= delta
        else:
            self._x -= delta

        if int(self._x) + content_width < 0:
            self._x = 0.0
            self._loop_start = now
            return True
        return False

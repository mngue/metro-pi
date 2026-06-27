# Cat Weather Alert Ticker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Display weather alerts as a right-to-left ticker with a mirrored walking cat before and after the alert text.

**Architecture:** Keep sprite and layout math in `metro_display/no_alert_animation.py` so it remains pure Python and testable on Mac. Keep `metro_display/app.py` responsible for RGBMatrix drawing, font measurement, and ticker state updates.

**Tech Stack:** Python, pytest, rgbmatrix display APIs isolated to `metro_display/app.py`.

---

### Task 1: Pure Cat Alert Layout Helpers

**Files:**
- Modify: `src/metro_display/no_alert_animation.py`
- Test: `tests/test_no_alert_animation.py`

- [ ] **Step 1: Write failing tests for mirrored cat pixels and alert layout**

Add these imports:

```python
from metro_display.no_alert_animation import (
    ALERT_ANIMATION_Y,
    DEFAULT_ANIMATION,
    alert_cat_strip_layout,
    animation_from_env,
    cat_animation_pixels,
    no_alert_animation_pixels,
)
```

Add these tests:

```python
def test_alert_cat_is_mirrored_to_face_scroll_direction():
    normal = cat_animation_pixels(now=0.0, x_offset=0, row_y=ALERT_ANIMATION_Y, canvas_width=64)
    mirrored = cat_animation_pixels(
        now=0.0,
        x_offset=0,
        row_y=ALERT_ANIMATION_Y,
        canvas_width=64,
        mirror=True,
    )

    normal_orange = [(x, y) for x, y, r, g, b in normal if (r, g, b) == (255, 128, 0)]
    mirrored_orange = [(x, y) for x, y, r, g, b in mirrored if (r, g, b) == (255, 128, 0)]

    assert normal_orange
    assert mirrored_orange
    assert min(x for x, _y in normal_orange) < min(x for x, _y in [(x, y) for x, y, r, g, b in normal if (r, g, b) == (255, 255, 255)])
    assert max(x for x, _y in mirrored_orange) > max(x for x, y, r, g, b in mirrored if (r, g, b) == (255, 255, 255))
```

```python
def test_alert_cat_strip_layout_places_text_between_two_cats():
    layout = alert_cat_strip_layout(strip_x=-3, alert_text_width=42)

    assert layout["leading_cat_x"] == -3
    assert layout["text_x"] == layout["leading_cat_x"] + layout["cat_width"] + layout["gap"]
    assert layout["trailing_cat_x"] == layout["text_x"] + 42 + layout["gap"]
    assert layout["total_width"] == (layout["cat_width"] * 2) + 42 + (layout["gap"] * 2)
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
venv/bin/pytest tests/test_no_alert_animation.py::test_alert_cat_is_mirrored_to_face_scroll_direction tests/test_no_alert_animation.py::test_alert_cat_strip_layout_places_text_between_two_cats -v
```

Expected: FAIL because `cat_animation_pixels` and `alert_cat_strip_layout` are not defined yet.

- [ ] **Step 3: Implement the pure helpers**

In `src/metro_display/no_alert_animation.py`, add:

```python
ALERT_CAT_GAP = 3
```

Add these helpers after `animation_from_env`:

```python
def cat_animation_pixels(now, x_offset, row_y=ALERT_ANIMATION_Y, canvas_width=64, mirror=False):
    frame = _CAT_FRAMES[int(now * 4) % len(_CAT_FRAMES)]
    if mirror:
        frame = _mirror_frame(frame)
    return _frame_pixels(frame, x_offset, row_y, canvas_width)


def alert_cat_strip_layout(strip_x, alert_text_width, gap=ALERT_CAT_GAP):
    cat_width = max(len(row) for row in _CAT_FRAMES[0])
    text_x = strip_x + cat_width + gap
    trailing_cat_x = text_x + alert_text_width + gap
    total_width = (cat_width * 2) + alert_text_width + (gap * 2)
    return {
        "leading_cat_x": strip_x,
        "text_x": text_x,
        "trailing_cat_x": trailing_cat_x,
        "total_width": total_width,
        "cat_width": cat_width,
        "gap": gap,
    }
```

Add this private helper before `_frame_pixels`:

```python
def _mirror_frame(frame):
    return tuple(row[::-1] for row in frame)
```

Then update the cat branch in `no_alert_animation_pixels`:

```python
    sprite_width = max(len(row) for row in frame)
    travel = int(now * speed) % (canvas_width + sprite_width)
    x_offset = travel if travel < canvas_width else travel - canvas_width - sprite_width
    if animation == "cat":
        return cat_animation_pixels(now, x_offset, row_y, canvas_width)
    return _frame_pixels(frame, x_offset, row_y, canvas_width)
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
venv/bin/pytest tests/test_no_alert_animation.py -v
```

Expected: PASS.

### Task 2: Draw Composed Alert Ticker

**Files:**
- Modify: `src/metro_display/app.py`
- Test: existing `tests/test_no_alert_animation.py`

- [ ] **Step 1: Update imports**

In `src/metro_display/app.py`, replace:

```python
from metro_display.no_alert_animation import animation_from_env, no_alert_animation_pixels
```

With:

```python
from metro_display.no_alert_animation import (
    ALERT_ANIMATION_Y,
    alert_cat_strip_layout,
    animation_from_env,
    cat_animation_pixels,
    no_alert_animation_pixels,
)
```

- [ ] **Step 2: Replace the alert/no-alert branch**

Replace:

```python
                    alert_x_pos = 0.0
                    self._draw_no_alert_animation(no_alert_animation, now)
```

With:

```python
                    alert = weather.get("alert", "")
                    if alert:
                        layout = self._draw_alert_ticker(alert, int(alert_x_pos), now)
                        if layout["total_width"] > self.canvas.width:
                            if alert_x_pos >= 0:
                                if now - alert_loop_0 >= 2.0:
                                    alert_x_pos -= scroll_delta
                            else:
                                alert_x_pos -= scroll_delta
                        else:
                            alert_x_pos = 0.0
                        if int(alert_x_pos) + layout["total_width"] < 0 and layout["total_width"] > self.canvas.width:
                            alert_x_pos = 0.0
                            alert_loop_0 = now
                            self._draw_alert_ticker(alert, 0, now)
                    else:
                        alert_x_pos = 0.0
                        self._draw_no_alert_animation(no_alert_animation, now)
```

- [ ] **Step 3: Add alert ticker drawing helpers**

Add these methods after `_draw_no_alert_animation`:

```python
    def _draw_alert_ticker(self, alert, x_pos, now):
        layout = alert_cat_strip_layout(x_pos, 0)
        self._draw_alert_cat(layout["leading_cat_x"], now)
        alert_len = graphics.DrawText(self.canvas, body_font, layout["text_x"], 30, orange, alert)
        layout = alert_cat_strip_layout(x_pos, alert_len)
        self._draw_alert_cat(layout["trailing_cat_x"], now)
        return layout

    def _draw_alert_cat(self, x_pos, now):
        for x, y, r, g, b in cat_animation_pixels(
            now,
            x_pos,
            ALERT_ANIMATION_Y,
            self.canvas.width,
            mirror=True,
        ):
            self.canvas.SetPixel(x, y, r, g, b)
```

- [ ] **Step 4: Run targeted tests**

Run:

```bash
venv/bin/pytest tests/test_no_alert_animation.py -v
```

Expected: PASS.

- [ ] **Step 5: Run full test suite**

Run:

```bash
make test
```

Expected: PASS.

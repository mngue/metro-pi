from metro_display.no_alert_animation import (
    ALERT_ANIMATION_Y,
    DEFAULT_ANIMATION,
    alert_cat_strip_layout,
    animation_from_env,
    cat_animation_pixels,
    no_alert_animation_pixels,
)


def test_animation_from_env_defaults_to_cat():
    assert DEFAULT_ANIMATION == "cat"
    assert animation_from_env({}) == "cat"
    assert animation_from_env({"NO_ALERT_ANIMATION": "weather"}) == "weather"
    assert animation_from_env({"NO_ALERT_ANIMATION": "sleeping-cat"}) == "sleeping-cat"
    assert animation_from_env({"NO_ALERT_ANIMATION": "sleepy"}) == "sleeping-cat"
    assert animation_from_env({"NO_ALERT_ANIMATION": "none"}) == "off"
    assert animation_from_env({"NO_ALERT_ANIMATION": "mystery"}) == "cat"


def test_cat_animation_walks_right_to_left_across_alert_row():
    first = no_alert_animation_pixels("cat", now=0.0, canvas_width=64)
    later = no_alert_animation_pixels("cat", now=1.0, canvas_width=64)
    first_bounds = _bounds(first)
    later_bounds = _bounds(later)

    assert first
    assert later
    assert first != later
    assert all(0 <= x < 64 for x, _y, _r, _g, _b in first)
    assert all(24 <= y <= 31 for _x, y, _r, _g, _b in first)
    assert later_bounds[1] < first_bounds[1]


def test_cat_head_has_pointed_ears_with_clear_gap_from_weather():
    pixels = no_alert_animation_pixels("cat", now=0.0, canvas_width=64)
    orange_pixels = [(x, y) for x, y, r, g, b in pixels if (r, g, b) == (255, 128, 0)]
    head_max_x = min(x for x, _y in orange_pixels) + 5
    head_y = min(y for x, y in orange_pixels if x <= head_max_x)
    top_head_pixels = [x for x, y in orange_pixels if y == head_y and x <= head_max_x]

    assert head_y == 25
    assert len(top_head_pixels) >= 2
    assert _longest_run(top_head_pixels) <= 2


def test_cat_animation_reads_as_cat_not_fish():
    pixels = no_alert_animation_pixels("cat", now=0.0, canvas_width=64)
    orange_pixels = [(x, y) for x, y, r, g, b in pixels if (r, g, b) == (255, 128, 0)]
    eye_pixels = [(x, y) for x, y, r, g, b in pixels if (r, g, b) == (255, 255, 255)]
    magenta_pixels = [(x, y) for x, y, r, g, b in pixels if (r, g, b) == (255, 0, 255)]

    assert len(eye_pixels) == 2
    assert min(y for _x, y in orange_pixels) == 24
    assert magenta_pixels == []
    assert max(x for x, _y in orange_pixels) > max(x for x, _y in eye_pixels)
    assert max(x for x, _y in orange_pixels) - min(x for x, _y in orange_pixels) >= 11
    assert max(y for _x, y in orange_pixels) - min(y for _x, y in orange_pixels) >= 5


def test_cat_tail_points_up_and_flicks_slightly():
    first = no_alert_animation_pixels("cat", now=0.0, canvas_width=64)
    second = no_alert_animation_pixels("cat", now=0.3, canvas_width=64)
    first_orange = [(x, y) for x, y, r, g, b in first if (r, g, b) == (255, 128, 0)]
    second_orange = [(x, y) for x, y, r, g, b in second if (r, g, b) == (255, 128, 0)]
    first_tail_x = max(x for x, _y in first_orange)
    second_tail_x = max(x for x, _y in second_orange)

    first_tail = {(x, y) for x, y in first_orange if first_tail_x - 2 <= x <= first_tail_x}
    second_tail = {(x, y) for x, y in second_orange if second_tail_x - 2 <= x <= second_tail_x}

    assert first_tail
    assert second_tail
    assert max(x for x, _y in first_tail) == first_tail_x
    assert min(y for _x, y in first_tail) == 24
    assert max(y for _x, y in first_tail) > min(y for _x, y in first_tail)
    assert first_tail != second_tail


def test_cat_walk_uses_four_leg_positions():
    leg_positions = {
        _normalized_leg_pixels(no_alert_animation_pixels("cat", now=now, canvas_width=64))
        for now in (0.0, 0.25, 0.5, 0.75)
    }

    assert len(leg_positions) == 4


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
    normal_eyes = [(x, y) for x, y, r, g, b in normal if (r, g, b) == (255, 255, 255)]
    mirrored_orange = [(x, y) for x, y, r, g, b in mirrored if (r, g, b) == (255, 128, 0)]
    mirrored_eyes = [(x, y) for x, y, r, g, b in mirrored if (r, g, b) == (255, 255, 255)]

    assert normal_orange
    assert mirrored_orange
    assert min(x for x, _y in normal_orange) < min(x for x, _y in normal_eyes)
    assert max(x for x, _y in mirrored_orange) > max(x for x, _y in mirrored_eyes)


def test_alert_cat_strip_layout_places_text_between_two_cats():
    layout = alert_cat_strip_layout(strip_x=-3, alert_text_width=42)

    assert layout["leading_cat_x"] == -3
    assert layout["text_x"] == layout["leading_cat_x"] + layout["cat_width"] + layout["gap"]
    assert layout["trailing_cat_x"] == layout["text_x"] + 42 + layout["gap"]
    assert layout["total_width"] == (layout["cat_width"] * 2) + 42 + (layout["gap"] * 2)


def test_weather_animation_cycles_tiny_weather_icons():
    sun = no_alert_animation_pixels("weather", now=0.0, canvas_width=64)
    cloud = no_alert_animation_pixels("weather", now=3.0, canvas_width=64)
    rain = no_alert_animation_pixels("weather", now=6.0, canvas_width=64)

    assert sun
    assert cloud
    assert rain
    assert sun != cloud
    assert cloud != rain


def test_sleeping_cat_stays_centered_and_cycles_zzz():
    first = no_alert_animation_pixels("sleeping-cat", now=0.0, canvas_width=64)
    later = no_alert_animation_pixels("sleeping-cat", now=1.0, canvas_width=64)

    assert first
    assert later
    assert first != later
    assert _color_bounds(first, (255, 128, 0)) == _color_bounds(later, (255, 128, 0))
    assert all(24 <= y <= 31 for _x, y, _r, _g, _b in first)


def test_sleeping_cat_uses_four_breathing_frames():
    frames = [no_alert_animation_pixels("sleeping-cat", now=now, canvas_width=64) for now in (0.0, 0.7, 1.4, 2.1)]
    body_shapes = {_normalized_sleeping_body_pixels(frame) for frame in frames}
    sleep_bubbles = {_sleep_bubble_pixels(frame) for frame in frames}

    assert len({frozenset(frame) for frame in frames}) == 4
    assert len(body_shapes) >= 2
    assert len(sleep_bubbles) == 4


def test_sleeping_cat_is_large_face_with_closed_eyes():
    frame = no_alert_animation_pixels("sleeping-cat", now=0.0, canvas_width=64)
    orange_pixels = [(x, y) for x, y, r, g, b in frame if (r, g, b) == (255, 128, 0)]
    closed_eye_pixels = [(x, y) for x, y, r, g, b in frame if (r, g, b) == (255, 255, 255)]
    sleep_bubbles = _sleep_bubble_pixels(frame)

    assert max(x for x, _y in orange_pixels) - min(x for x, _y in orange_pixels) >= 16
    assert max(y for _x, y in orange_pixels) - min(y for _x, y in orange_pixels) >= 6
    assert len(closed_eye_pixels) == 4
    assert len(set(y for _x, y in closed_eye_pixels)) == 1
    assert _longest_run([x for x, _y in closed_eye_pixels]) == 2
    assert len(sleep_bubbles) >= 2


def test_off_animation_draws_nothing():
    assert no_alert_animation_pixels("off", now=1.0, canvas_width=64) == []


def _longest_run(values):
    longest = 0
    current = 0
    previous = None
    for value in sorted(values):
        current = current + 1 if previous is not None and value == previous + 1 else 1
        longest = max(longest, current)
        previous = value
    return longest


def _normalized_leg_pixels(pixels):
    leg_pixels = [(x, y) for x, y, r, g, b in pixels if y >= 30 and (r, g, b) == (255, 128, 0)]
    min_x = min(x for x, _y in leg_pixels)
    return frozenset((x - min_x, y) for x, y in leg_pixels)


def _bounds(pixels):
    xs = [x for x, _y, _r, _g, _b in pixels]
    ys = [y for _x, y, _r, _g, _b in pixels]
    return min(xs), max(xs), min(ys), max(ys)


def _color_bounds(pixels, color):
    xs = [x for x, _y, r, g, b in pixels if (r, g, b) == color]
    ys = [y for _x, y, r, g, b in pixels if (r, g, b) == color]
    return min(xs), max(xs), min(ys), max(ys)


def _normalized_sleeping_body_pixels(pixels):
    body_pixels = [
        (x, y)
        for x, y, r, g, b in pixels
        if (r, g, b) == (255, 128, 0) and 28 <= y <= 30
    ]
    min_x = min(x for x, _y in body_pixels)
    return frozenset((x - min_x, y) for x, y in body_pixels)


def _sleep_bubble_pixels(pixels):
    return frozenset(
        (x, y)
        for x, y, r, g, b in pixels
        if (r, g, b) == (180, 220, 255)
    )

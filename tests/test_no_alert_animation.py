from metro_display.no_alert_animation import (
    DEFAULT_ANIMATION,
    animation_from_env,
    no_alert_animation_pixels,
)


def test_animation_from_env_defaults_to_cat():
    assert DEFAULT_ANIMATION == "cat"
    assert animation_from_env({}) == "cat"
    assert animation_from_env({"NO_ALERT_ANIMATION": "weather"}) == "weather"
    assert animation_from_env({"NO_ALERT_ANIMATION": "none"}) == "off"
    assert animation_from_env({"NO_ALERT_ANIMATION": "mystery"}) == "cat"


def test_cat_animation_walks_across_alert_row():
    first = no_alert_animation_pixels("cat", now=0.0, canvas_width=64)
    later = no_alert_animation_pixels("cat", now=1.0, canvas_width=64)

    assert first
    assert later
    assert first != later
    assert all(0 <= x < 64 for x, _y, _r, _g, _b in first)
    assert all(26 <= y <= 33 for _x, y, _r, _g, _b in first)


def test_cat_head_has_pointed_ears_with_clear_gap_from_weather():
    pixels = no_alert_animation_pixels("cat", now=0.0, canvas_width=64)
    orange_pixels = [(x, y) for x, y, r, g, b in pixels if (r, g, b) == (255, 128, 0)]
    top_y = min(y for _x, y in orange_pixels)
    top_head_pixels = [x for x, y in orange_pixels if y == top_y and x >= 6]

    assert top_y == 26
    assert len(top_head_pixels) >= 4
    assert _longest_run(top_head_pixels) <= 2


def test_cat_animation_reads_as_cat_not_fish():
    pixels = no_alert_animation_pixels("cat", now=0.0, canvas_width=64)
    orange_pixels = [(x, y) for x, y, r, g, b in pixels if (r, g, b) == (255, 128, 0)]
    eye_pixels = [(x, y) for x, y, r, g, b in pixels if (r, g, b) == (255, 255, 255)]
    magenta_pixels = [(x, y) for x, y, r, g, b in pixels if (r, g, b) == (255, 0, 255)]

    assert len(eye_pixels) == 2
    assert min(y for _x, y in orange_pixels) == 26
    assert magenta_pixels == []
    assert min(x for x, _y in orange_pixels) < min(x for x, _y in eye_pixels)
    assert max(x for x, _y in orange_pixels) - min(x for x, _y in orange_pixels) >= 12
    assert max(y for _x, y in orange_pixels) - min(y for _x, y in orange_pixels) >= 5


def test_cat_tail_points_up_and_flicks_slightly():
    first = no_alert_animation_pixels("cat", now=0.0, canvas_width=64)
    second = no_alert_animation_pixels("cat", now=0.3, canvas_width=64)

    first_tail = {(x, y) for x, y, r, g, b in first if 3 <= x <= 5 and (r, g, b) == (255, 128, 0)}
    second_tail = {(x, y) for x, y, r, g, b in second if 3 <= x <= 6 and (r, g, b) == (255, 128, 0)}

    assert first_tail
    assert second_tail
    assert min(x for x, _y in first_tail) >= 3
    assert min(y for _x, y in first_tail) == 26
    assert max(y for _x, y in first_tail) > min(y for _x, y in first_tail)
    assert first_tail != second_tail


def test_weather_animation_cycles_tiny_weather_icons():
    sun = no_alert_animation_pixels("weather", now=0.0, canvas_width=64)
    cloud = no_alert_animation_pixels("weather", now=3.0, canvas_width=64)
    rain = no_alert_animation_pixels("weather", now=6.0, canvas_width=64)

    assert sun
    assert cloud
    assert rain
    assert sun != cloud
    assert cloud != rain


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

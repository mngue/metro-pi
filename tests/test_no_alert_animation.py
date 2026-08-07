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


def test_off_animation_draws_nothing():
    assert no_alert_animation_pixels("off", now=1.0, canvas_width=64) == []

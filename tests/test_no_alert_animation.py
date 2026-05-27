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
    assert all(25 <= y <= 31 for _x, y, _r, _g, _b in first)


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

# tests/test_info_rotation.py
from datetime import datetime

from metro_display.info_rotation import (
    InfoRotation,
    available_types,
    format_stocks_text,
    format_sports_text,
    format_golf_text,
)


# --- Text formatters ---

def test_format_stocks_text_joins_indices_with_signed_pct():
    indices = [
        {"label": "DOW", "pct_change": 0.42},
        {"label": "S&P", "pct_change": -0.11},
    ]
    assert format_stocks_text(indices) == "DOW +0.4%   S&P -0.1%"


def test_format_stocks_text_empty_list_is_empty_string():
    assert format_stocks_text([]) == ""


def test_format_sports_text_formats_live_entries():
    teams = [
        {"code": "COM", "status": "live", "opponent": "DAL", "score": "24-17", "period": "Q4", "clock": "2:15"},
        {"code": "WIZ", "status": "live", "opponent": "BOS", "score": "88-90", "period": "Q3", "clock": "5:40"},
    ]
    assert format_sports_text(teams) == "COM 24-17 Q4 2:15   WIZ 88-90 Q3 5:40"


def test_format_sports_text_empty_list_is_empty_string():
    assert format_sports_text([]) == ""


def test_format_golf_text_prefixes_shortened_tournament_name():
    golf = {
        "tournament": "WC",
        "leaders": [
            {"position": 1, "name": "Scheffler", "score": "-18"},
            {"position": 2, "name": "McIlroy", "score": "-15"},
        ],
    }
    assert format_golf_text(golf) == "WC: 1.Scheffler -18  2.McIlroy -15"


def test_format_golf_text_empty_dict_is_empty_string():
    assert format_golf_text({}) == ""


# --- InfoRotation ---

class _FakeRng:
    """Deterministic stand-in for random.Random. The hold duration is now a
    fixed constructor argument rather than randomized, so this only needs
    to fake .random() (used solely for the cat appearance check)."""

    def __init__(self, randoms=None):
        self._randoms = list(randoms) if randoms is not None else []

    def random(self):
        return self._randoms.pop(0)


def test_round_robins_through_available_content_types_in_order():
    # random() always >= cat_probability, so cat is never picked
    rng = _FakeRng(randoms=[0.5] * 4)
    rotation = InfoRotation(rng=rng, duration=10.0, cat_probability=0.1)
    available = ["cat", "stocks", "sports", "golf"]

    picks = []
    now = 0.0
    for _ in range(4):
        picks.append(rotation.current(now, available))
        now += 10.0

    assert picks == ["stocks", "sports", "golf", "stocks"]


def test_holds_selection_until_duration_elapses():
    rng = _FakeRng(randoms=[0.5, 0.5])
    rotation = InfoRotation(rng=rng, duration=10.0, cat_probability=0.1)
    available = ["cat", "stocks", "sports"]

    assert rotation.current(now=0.0, available_types=available) == "stocks"
    assert rotation.current(now=5.0, available_types=available) == "stocks"
    assert rotation.current(now=10.0, available_types=available) == "sports"


def test_cat_is_picked_when_random_draw_is_below_cat_probability():
    rng = _FakeRng(randoms=[0.05])
    rotation = InfoRotation(rng=rng, cat_probability=0.1)

    assert rotation.current(now=0.0, available_types=["cat", "stocks", "sports"]) == "cat"


def test_cat_probability_is_not_consulted_when_cat_unavailable():
    # if random() were consulted it would return a value below cat_probability;
    # since cat isn't in available_types, it must not be picked regardless.
    rng = _FakeRng(randoms=[0.05])
    rotation = InfoRotation(rng=rng, cat_probability=0.1)

    assert rotation.current(now=0.0, available_types=["stocks", "sports"]) == "stocks"


def test_falls_back_to_cat_when_no_content_available():
    rng = _FakeRng()
    rotation = InfoRotation(rng=rng)

    assert rotation.current(now=0.0, available_types=["cat"]) == "cat"


def test_round_robin_skips_unavailable_type_and_resumes_from_last_position():
    rng = _FakeRng(randoms=[0.5, 0.5, 0.5])
    rotation = InfoRotation(rng=rng, duration=10.0, cat_probability=0.1)

    assert rotation.current(now=0.0, available_types=["cat", "stocks", "sports", "golf"]) == "stocks"
    # sports drops out; round robin should skip straight to golf, not repeat stocks
    assert rotation.current(now=10.0, available_types=["cat", "stocks", "golf"]) == "golf"
    # sports comes back; round robin resumes after golf, wrapping to stocks
    assert rotation.current(now=20.0, available_types=["cat", "stocks", "sports", "golf"]) == "stocks"


def test_duration_is_fixed_at_the_configured_value():
    rng = _FakeRng(randoms=[0.5, 0.5])
    rotation = InfoRotation(rng=rng, duration=12.0, cat_probability=0.1)

    assert rotation.current(now=0.0, available_types=["cat", "stocks", "sports"]) == "stocks"
    # still holding just before the fixed 12s duration elapses
    assert rotation.current(now=11.9, available_types=["cat", "stocks", "sports"]) == "stocks"
    # duration elapsed exactly at 12.0 -> advances
    assert rotation.current(now=12.0, available_types=["cat", "stocks", "sports"]) == "sports"


# --- available_types ---

# 2026-08-10 is a Monday, so the 15th is a Saturday and the 16th a Sunday.
MONDAY = datetime(2026, 8, 10, 12, 0)
FRIDAY = datetime(2026, 8, 14, 12, 0)
SATURDAY = datetime(2026, 8, 15, 12, 0)
SUNDAY = datetime(2026, 8, 16, 12, 0)

ALL_PRESENT = {
    "stocks": [{"label": "DOW", "pct_change": 0.4}],
    "sports": [{"code": "COM", "score": "24-17", "period": "Q4", "clock": "2:15"}],
    "golf": {"tournament": "WYNDHAM", "leaders": [{"position": 1, "name": "S Scheffler", "score": "-18"}]},
}


def test_available_types_includes_stocks_on_a_weekday():
    assert available_types(ALL_PRESENT, MONDAY) == ["cat", "stocks", "sports", "golf"]


def test_available_types_includes_stocks_on_friday():
    assert "stocks" in available_types(ALL_PRESENT, FRIDAY)


def test_available_types_excludes_stocks_on_saturday():
    assert available_types(ALL_PRESENT, SATURDAY) == ["cat", "sports", "golf"]


def test_available_types_excludes_stocks_on_sunday():
    assert available_types(ALL_PRESENT, SUNDAY) == ["cat", "sports", "golf"]


def test_available_types_keeps_sports_and_golf_on_the_weekend():
    result = available_types(ALL_PRESENT, SATURDAY)
    assert "sports" in result and "golf" in result


def test_available_types_excludes_empty_values_on_a_weekday():
    values = {"stocks": [], "sports": [], "golf": {}}
    assert available_types(values, MONDAY) == ["cat"]


def test_available_types_always_offers_the_cat():
    assert available_types({}, SATURDAY) == ["cat"]


def test_available_types_orders_content_by_rotation_order():
    """InfoRotation._next_content_type walks CONTENT_ORDER, so the returned
    list must not reorder the types."""
    assert available_types(ALL_PRESENT, MONDAY)[1:] == list(InfoRotation.CONTENT_ORDER)

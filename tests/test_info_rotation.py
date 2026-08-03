# tests/test_info_rotation.py
from metro_display.info_rotation import (
    InfoRotation,
    format_stocks_text,
    format_sports_text,
    format_golf_text,
)


# --- Text formatters ---

def test_format_stocks_text_joins_indices_with_signed_pct():
    indices = [
        {"label": "DOW", "price": 34567.0, "pct_change": 0.42},
        {"label": "S&P", "price": 4321.5, "pct_change": -0.11},
    ]
    assert format_stocks_text(indices) == "DOW 34,567 +0.4%   S&P 4,322 -0.1%"


def test_format_stocks_text_empty_list_is_empty_string():
    assert format_stocks_text([]) == ""


def test_format_sports_text_formats_live_and_upcoming_entries():
    teams = [
        {"code": "COM", "status": "live", "opponent": "DAL", "score": "24-17", "period": "Q4", "clock": "2:15"},
        {"code": "MD-MBB", "status": "upcoming", "opponent": "DUKE", "when": "SUN 01:00PM"},
    ]
    assert format_sports_text(teams) == "COM 24-17 Q4 2:15   MD-MBB vs DUKE SUN 01:00PM"


def test_format_golf_text_joins_position_name_score():
    leaders = [
        {"position": 1, "name": "Scheffler", "score": "-18"},
        {"position": 2, "name": "McIlroy", "score": "-15"},
    ]
    assert format_golf_text(leaders) == "1.Scheffler -18  2.McIlroy -15"


# --- InfoRotation ---

class _FakeRng:
    """Deterministic stand-in for random.Random, queue-driven."""

    def __init__(self, choices, durations):
        self._choices = list(choices)
        self._durations = list(durations)
        self.seqs_seen = []
        self.uniform_args = []

    def choice(self, seq):
        self.seqs_seen.append(list(seq))
        return self._choices.pop(0)

    def uniform(self, a, b):
        self.uniform_args.append((a, b))
        return self._durations.pop(0)


def test_holds_selection_until_duration_elapses():
    rng = _FakeRng(choices=["stocks", "cat"], durations=[10.0, 20.0])
    rotation = InfoRotation(rng=rng, min_duration=5.0, max_duration=15.0)

    assert rotation.current(now=0.0, available_types=["cat", "stocks"]) == "stocks"
    assert rotation.current(now=5.0, available_types=["cat", "stocks"]) == "stocks"
    assert rotation.current(now=10.0, available_types=["cat", "stocks"]) == "cat"


def test_next_pick_excludes_the_current_type():
    rng = _FakeRng(choices=["stocks", "cat"], durations=[10.0, 20.0])
    rotation = InfoRotation(rng=rng)

    rotation.current(now=0.0, available_types=["cat", "stocks", "sports"])
    rotation.current(now=10.0, available_types=["cat", "stocks", "sports"])

    assert "stocks" not in rng.seqs_seen[1]


def test_falls_back_to_repeating_when_only_one_type_available():
    rng = _FakeRng(choices=["cat", "cat"], durations=[1.0, 1.0])
    rotation = InfoRotation(rng=rng)

    assert rotation.current(now=0.0, available_types=["cat"]) == "cat"
    assert rotation.current(now=1.0, available_types=["cat"]) == "cat"
    assert rng.seqs_seen[1] == ["cat"]


def test_unavailable_current_type_forces_immediate_repick():
    rng = _FakeRng(choices=["golf", "cat"], durations=[30.0, 30.0])
    rotation = InfoRotation(rng=rng)

    assert rotation.current(now=0.0, available_types=["cat", "golf"]) == "golf"
    # golf drops out well before its 30s hold would have expired
    assert rotation.current(now=1.0, available_types=["cat", "stocks"]) == "cat"


def test_duration_is_drawn_from_the_configured_range():
    rng = _FakeRng(choices=["stocks"], durations=[7.5])
    rotation = InfoRotation(rng=rng, min_duration=5.0, max_duration=15.0)

    rotation.current(now=0.0, available_types=["cat", "stocks"])

    assert rng.uniform_args == [(5.0, 15.0)]

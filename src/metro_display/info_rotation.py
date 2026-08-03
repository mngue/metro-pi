"""Pure logic for the rotating info slot (cat / stocks / sports / golf) that
fills the no-alert row. No display/rgbmatrix imports."""
import random

DEFAULT_MIN_DURATION = 20.0
DEFAULT_MAX_DURATION = 45.0


class InfoRotation:
    """Picks which content type occupies the no-alert row, holding each
    selection for a random duration before picking again."""

    def __init__(self, rng=None, min_duration=DEFAULT_MIN_DURATION, max_duration=DEFAULT_MAX_DURATION):
        self._rng = rng if rng is not None else random.Random()
        self._min_duration = min_duration
        self._max_duration = max_duration
        self._current = "cat"
        self._expires_at = None

    def current(self, now, available_types):
        """Return the currently selected type, picking a new one if the
        hold duration has elapsed or the current type is no longer
        available."""
        available_types = list(available_types) or ["cat"]
        if (
            self._expires_at is None
            or now >= self._expires_at
            or self._current not in available_types
        ):
            self._pick_next(now, available_types)
        return self._current

    def _pick_next(self, now, available_types):
        choices = [t for t in available_types if t != self._current] or available_types
        self._current = self._rng.choice(choices)
        self._expires_at = now + self._rng.uniform(self._min_duration, self._max_duration)


def format_stocks_entry(index):
    sign = "+" if index["pct_change"] >= 0 else ""
    return f"{index['label']} {index['price']:,.0f} {sign}{index['pct_change']:.1f}%"


def format_stocks_text(indices):
    return "   ".join(format_stocks_entry(index) for index in indices)


def format_sports_entry(team):
    if team["status"] == "live":
        return f"{team['code']} {team['score']} {team['period']} {team['clock']}"
    return f"{team['code']} vs {team['opponent']} {team['when']}"


def format_sports_text(teams):
    return "   ".join(format_sports_entry(team) for team in teams)


def format_golf_entry(player):
    return f"{player['position']}.{player['name']} {player['score']}"


def format_golf_text(leaders):
    return "  ".join(format_golf_entry(player) for player in leaders)

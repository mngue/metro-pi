"""Pure logic for the rotating info slot (cat / stocks / sports / golf) that
fills the no-alert row. No display/rgbmatrix imports."""
import random

DEFAULT_MIN_DURATION = 20.0
DEFAULT_MAX_DURATION = 45.0
DEFAULT_CAT_PROBABILITY = 0.1


class InfoRotation:
    """Round-robins through the available content types (stocks/sports/golf,
    in that fixed order), holding each selection for a random duration
    before advancing. The cat is a rare treat: each pick has a small chance
    of showing the cat instead of advancing the round robin, and the cat is
    the guaranteed fallback when no content type is available."""

    CONTENT_ORDER = ("stocks", "sports", "golf")

    def __init__(
        self,
        rng=None,
        min_duration=DEFAULT_MIN_DURATION,
        max_duration=DEFAULT_MAX_DURATION,
        cat_probability=DEFAULT_CAT_PROBABILITY,
    ):
        self._rng = rng if rng is not None else random.Random()
        self._min_duration = min_duration
        self._max_duration = max_duration
        self._cat_probability = cat_probability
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
            self._pick_next(available_types)
            self._expires_at = now + self._rng.uniform(self._min_duration, self._max_duration)
        return self._current

    def _pick_next(self, available_types):
        content_types = [t for t in self.CONTENT_ORDER if t in available_types]
        if not content_types:
            self._current = "cat"
            return
        if "cat" in available_types and self._rng.random() < self._cat_probability:
            self._current = "cat"
            return
        self._current = self._next_content_type(content_types)

    def _next_content_type(self, content_types):
        start = self.CONTENT_ORDER.index(self._current) if self._current in self.CONTENT_ORDER else -1
        for offset in range(1, len(self.CONTENT_ORDER) + 1):
            candidate = self.CONTENT_ORDER[(start + offset) % len(self.CONTENT_ORDER)]
            if candidate in content_types:
                return candidate
        return content_types[0]


def format_stocks_entry(index):
    sign = "+" if index["pct_change"] >= 0 else ""
    return f"{index['label']} {index['price']:,.0f} {sign}{index['pct_change']:.1f}%"


def format_stocks_text(indices):
    return "   ".join(format_stocks_entry(index) for index in indices)


def format_sports_entry(team):
    return f"{team['code']} {team['score']} {team['period']} {team['clock']}"


def format_sports_text(teams):
    return "   ".join(format_sports_entry(team) for team in teams)


def format_golf_entry(player):
    return f"{player['position']}.{player['name']} {player['score']}"


def format_golf_text(golf):
    if not golf:
        return ""
    entries = "  ".join(format_golf_entry(player) for player in golf.get("leaders", []))
    tournament = golf.get("tournament", "")
    return f"{tournament}: {entries}" if tournament else entries

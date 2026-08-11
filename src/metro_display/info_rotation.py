"""Pure logic for the rotating info slot (cat / stocks / sports / golf) that
fills the no-alert row. No display/rgbmatrix imports."""
import random

DEFAULT_DURATION = 30.0
DEFAULT_CAT_PROBABILITY = 0.1
SATURDAY = 5  # datetime.weekday(): Monday is 0, Saturday 5, Sunday 6


class InfoRotation:
    """Round-robins through the available content types (stocks/sports/golf,
    in that fixed order), holding each selection for a fixed duration
    before advancing. The cat is the sole source of randomness: each pick
    has a small chance of showing the cat instead of advancing the round
    robin, and the cat is the guaranteed fallback when no content type is
    available. Everything else about the sequence is deterministic."""

    CONTENT_ORDER = ("stocks", "sports", "golf")

    def __init__(
        self,
        rng=None,
        duration=DEFAULT_DURATION,
        cat_probability=DEFAULT_CAT_PROBABILITY,
    ):
        self._rng = rng if rng is not None else random.Random()
        self._duration = duration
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
            self._expires_at = now + self._duration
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


def available_types(values, now):
    """Which rotation types may be selected at wall-clock time `now`.
    `values` maps each name in InfoRotation.CONTENT_ORDER to its raw stored
    value; a falsy value means that source has nothing to show. Stocks
    additionally drop out on weekends — the market is closed, so the numbers
    are just Friday's close sitting there for two days. The cat is always
    available, so the list is never empty."""
    types = ["cat"]
    for name in InfoRotation.CONTENT_ORDER:
        if not values.get(name):
            continue
        if name == "stocks" and now.weekday() >= SATURDAY:
            continue
        types.append(name)
    return types


def format_stocks_entry(index):
    sign = "+" if index["pct_change"] >= 0 else ""
    return f"{index['label']} {sign}{index['pct_change']:.1f}%"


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

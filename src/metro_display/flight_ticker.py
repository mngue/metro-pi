"""Pure geometry for the bottom flight ticker. No display/rgbmatrix imports."""

CHAR_W = 5          # body font is 5px wide fixed
DOT_WIDTH = 4       # 3px airline dot + 1px gap before text
ENTRY_GAP = 5       # blank space between flight entries
EMPTY_TEXT = "No flights overhead"


def format_flight_entry(flight):
    """Compact 'CALLSIGN TYPE ALTITUDEft DIR', dropping TYPE/DIR when unknown."""
    text = flight["callsign"]
    if flight.get("aircraft_type"):
        text += f" {flight['aircraft_type']}"
    text += f" {flight['altitude']}ft"
    if flight.get("direction"):
        text += f" {flight['direction']}"
    return text


def _entries(flights):
    """List of (airline, text, has_dot). Empty flights -> the idle message."""
    if not flights:
        return [(None, EMPTY_TEXT, False)]
    return [(f["airline"], format_flight_entry(f), True) for f in flights]


def flight_strip_layout(flights, x_pos):
    """Return {'segments': [...], 'total_width': int}.

    Each segment: {airline, has_dot, dot_x, text_x, text}. x positions are
    offset by x_pos so the caller can scroll the whole strip.
    """
    segments = []
    cursor = x_pos
    for airline, text, has_dot in _entries(flights):
        text_x = cursor + (DOT_WIDTH if has_dot else 0)
        segments.append({
            "airline": airline,
            "has_dot": has_dot,
            "dot_x": cursor if has_dot else None,
            "text_x": text_x,
            "text": text,
        })
        cursor = text_x + len(text) * CHAR_W + ENTRY_GAP
    total_width = (cursor - x_pos - ENTRY_GAP) if segments else 0
    return {"segments": segments, "total_width": total_width}

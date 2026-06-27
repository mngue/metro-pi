import os


ANIMATION_ENV = "NO_ALERT_ANIMATION"
DEFAULT_ANIMATION = "cat"
ALERT_ANIMATION_Y = 23
ALERT_CAT_GAP = 3

_ALIASES = {
    "": DEFAULT_ANIMATION,
    "cat": "cat",
    "kitty": "cat",
    "sleeping": "sleeping-cat",
    "sleeping-cat": "sleeping-cat",
    "sleepy": "sleeping-cat",
    "sleepy-cat": "sleeping-cat",
    "weather": "weather",
    "cycle": "weather",
    "mini-weather": "weather",
    "off": "off",
    "none": "off",
    "false": "off",
    "0": "off",
}

_CAT_FRAMES = [
    (
        " |          ",
        " |      |  |",
        "|      |||||",
        "|      |o|o|",
        "|      |g|g)",
        "|______||||",
        "|________ ",
        " /|     /| ",
        "/ |    / | ",
        "             ",
    ),
    (
        "|           ",
        "|       |  |",
        "|      |||||",
        "|      |o|o|",
        "|      |g|g)",
        "|______||||",
        "|________ ",
        " ||     || ",
        " ||     || ",
        "             ",
    ),
    (
        " |          ",
        " |     |  | ",
        "|      |||||",
        "|      |o|o|",
        "|      |g|g)",
        "|______||||",
        "|________ ",
        " |\\     |\\ ",
        " | \\    | \\",
        "             ",
    ),
    (
        "|           ",
        "|      |  | ",
        "|      |||||",
        "|      |o|o|",
        "|      |g|g)",
        "|______||||",
        "|________ ",
        " ||     || ",
        " ||     || ",
        "             ",
    ),
]

_SLEEPING_CAT_FRAMES = [
    (
        "  w/\\       w  /\\ ",
        "   /\\           /\\ ",
        "  /  \\_________/  \\",
        "  |               |",
        "  |   --     --   |",
        "  |       __      |",
        "   \\_____________/ ",
        "                  ",
    ),
    (
        " w /\\     w    /\\ ",
        "   /\\           /\\ ",
        "  /  \\_________/  \\",
        "  |               |",
        "  |   --     --   |",
        "  |       ___     |",
        "   \\_____________/ ",
        "                  ",
    ),
    (
        "  /\\  w      w /\\ ",
        "   /\\           /\\ ",
        "  /  \\_________/  \\",
        "  |               |",
        "  |   --     --   |",
        "  |       ___     |",
        "   \\_____________/ ",
        "                  ",
    ),
    (
        "   /\\    w    w/\\ ",
        "   /\\           /\\ ",
        "  /  \\_________/  \\",
        "  |               |",
        "  |   --     --   |",
        "  |       __      |",
        "   \\_____________/ ",
        "                  ",
    ),
]

_SUN_FRAME = (
    "  y  ",
    " yyy ",
    "yyyyy",
    " yyy ",
    "  y  ",
)

_CLOUD_FRAME = (
    "     ",
    " www ",
    "wwwww",
    " www ",
    "     ",
)

_RAIN_FRAME = (
    " www ",
    "wwwww",
    " www ",
    " b b ",
    "b b b",
)

_WEATHER_FRAMES = (_SUN_FRAME, _CLOUD_FRAME, _RAIN_FRAME)

_PALETTE = {
    "^": (255, 128, 0),
    "_": (255, 128, 0),
    "(": (255, 128, 0),
    ")": (255, 128, 0),
    "/": (255, 128, 0),
    "\\": (255, 128, 0),
    "<": (255, 128, 0),
    ">": (255, 128, 0),
    "|": (255, 128, 0),
    "~": (255, 128, 0),
    "-": (255, 255, 255),
    "o": (255, 255, 255),
    "y": (255, 255, 0),
    "w": (180, 220, 255),
    "b": (77, 166, 255),
    "g": (0, 128, 0),
}


def animation_from_env(env=None):
    env = os.environ if env is None else env
    value = env.get(ANIMATION_ENV, DEFAULT_ANIMATION).strip().lower()
    return _ALIASES.get(value, DEFAULT_ANIMATION)


def cat_animation_pixels(now, x_offset, row_y=ALERT_ANIMATION_Y, canvas_width=64, mirror=False):
    frame = _CAT_FRAMES[int(now * 4) % len(_CAT_FRAMES)]
    if mirror:
        frame = _mirror_frame(frame)
    return _frame_pixels(frame, x_offset, row_y, canvas_width)


def alert_cat_strip_layout(strip_x, alert_text_width, gap=ALERT_CAT_GAP):
    cat_width = max(len(row) for row in _CAT_FRAMES[0])
    text_x = strip_x + cat_width + gap
    trailing_cat_x = text_x + alert_text_width + gap
    total_width = (cat_width * 2) + alert_text_width + (gap * 2)
    return {
        "leading_cat_x": strip_x,
        "text_x": text_x,
        "trailing_cat_x": trailing_cat_x,
        "total_width": total_width,
        "cat_width": cat_width,
        "gap": gap,
    }


def no_alert_animation_pixels(animation, now, canvas_width, row_y=ALERT_ANIMATION_Y):
    animation = _ALIASES.get(str(animation).strip().lower(), DEFAULT_ANIMATION)
    if animation == "off":
        return []

    if animation == "weather":
        frame = _WEATHER_FRAMES[int(now // 2.5) % len(_WEATHER_FRAMES)]
        speed = 7
    elif animation == "sleeping-cat":
        frame = _SLEEPING_CAT_FRAMES[int(now * 1.5) % len(_SLEEPING_CAT_FRAMES)]
        sprite_width = max(len(row) for row in frame)
        x_offset = max(0, (canvas_width - sprite_width) // 2)
        return _frame_pixels(frame, x_offset, row_y, canvas_width)
    else:
        frame = _CAT_FRAMES[int(now * 4) % len(_CAT_FRAMES)]
        speed = 10

    sprite_width = max(len(row) for row in frame)
    if animation == "cat":
        travel = int(now * speed) % (canvas_width + sprite_width)
        x_offset = canvas_width - sprite_width - travel
        if x_offset < -sprite_width:
            x_offset = canvas_width
        return cat_animation_pixels(now, x_offset, row_y, canvas_width, mirror=True)

    travel = int(now * speed) % (canvas_width + sprite_width)
    x_offset = travel if travel < canvas_width else travel - canvas_width - sprite_width
    return _frame_pixels(frame, x_offset, row_y, canvas_width)


def _mirror_frame(frame):
    return tuple(row[::-1] for row in frame)


def _frame_pixels(frame, x_offset, y_offset, canvas_width):
    pixels = []
    for y, row in enumerate(frame):
        for x, char in enumerate(row):
            color = _PALETTE.get(char)
            pixel_x = x_offset + x
            if color is not None and 0 <= pixel_x < canvas_width:
                pixels.append((pixel_x, y_offset + y, *color))
    return pixels

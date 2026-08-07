"""Panel geometry. The physical display is three 64x32 panels stacked
vertically via V-mapper, addressed as one 64x96 canvas.

Row map, top to bottom:
    0-15    clock/date (left) and temp/humidity (right)
    22      weather conditions ticker
    23-32   alert ticker / rotating info slot / cat animation
    39      news ticker
    48      train column headers
    49-88   up to five train rows
    88-94   flight ticker
"""

# Header block
DATE_Y = 6
TIME_Y = 14
TEMP_X, TEMP_Y = 44, 6
HUMIDITY_X, HUMIDITY_Y = 47, 14

# Tickers
WEATHER_Y = 22
INFO_Y = 30
NEWS_Y = 39

# Trains
HEADER_Y = 48
TRAIN_BASE_Y = 55
TRAIN_ROW_H = 8
MAX_TRAIN_ROWS = 5
LINE_BAR_X = (1, 2)          # two 1px columns forming the line-color bar
HEADER_LN_X = 1
HEADER_DEST_X = 15
HEADER_MIN_OFFSET = 15       # from the right edge

# Flight ticker
FLIGHT_TICKER_Y = 94         # text baseline
FLIGHT_CHIP_Y = 88           # top of the airline livery chip
FLIGHT_CHIP_H = 6            # chip height, matching glyph ink rows 88-93
FLIGHT_CHIP_W = 4

# Text metrics
CHAR_W = 5                   # both fonts are 5px wide, fixed

# Frame timing
SCROLL_PX_SEC = 30           # 1px per frame at TARGET_FPS
TARGET_FPS = SCROLL_PX_SEC
TICKER_HOLD = 2.0            # seconds a strip sits at the origin
DIM_CHECK_INTERVAL = 120.0

# Trains poll every 10s (see SOURCES in fetchers.py). A stale arrival time
# is actively misleading -- someone reads "3 min", walks to the platform,
# and the train left long ago -- so once the error flag has been set for
# longer than this, the render loop hides the train rows instead of
# drawing a number that may be many minutes old. Threshold is a few poll
# intervals so a single transient WMATA hiccup doesn't blank the panel.
TRAINS_STALE_THRESHOLD = 60.0

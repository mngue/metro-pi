#!/bin/bash
# Run the metro display
# Usage: sudo ./run.sh [additional rgbmatrix options]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "$SCRIPT_DIR"

# Load .env if it exists
if [ -f "$SCRIPT_DIR/.env" ]; then
    export $(grep -v '^#' "$SCRIPT_DIR/.env" | xargs)
fi

exec sudo -E python3 "$SCRIPT_DIR/metro-display.py" \
    --led-gpio-mapping adafruit-hat \
    --led-rows=32 --led-cols=64 --led-slowdown-gpio=2 --led-chain=3 --led-pixel-mapper="V-mapper:Z" -b 90 \
    "$@"

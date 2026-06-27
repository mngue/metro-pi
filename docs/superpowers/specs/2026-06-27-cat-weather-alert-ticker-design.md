# Cat Weather Alert Ticker Design

## Goal

When a weather alert is present, the alert row should scroll a single right-to-left ticker that combines the walking cat with the alert text:

```text
<- cat WEATHER_ALERT cat <----
```

The cat should face the same direction as the scrolling alert, so the existing walking cat sprite will be mirrored horizontally for this alert-specific use.

## Current Behavior

- `metro_display/app.py` tracks `alert_x_pos`, but currently resets it and always draws the no-alert animation whenever weather data exists.
- `metro_display/no_alert_animation.py` owns the pure-Python sprite definitions and pixel conversion.
- The data layer already provides `weather["alert"]`; no API or threading changes are needed.
- Tests for the cat sprite are pure Python and run on Mac without `rgbmatrix`.

## Proposed Behavior

- If `weather["alert"]` is non-empty, draw a composed alert strip on the alert row.
- The strip contains:
  - a mirrored walking cat,
  - a small horizontal gap,
  - the alert text,
  - another small gap,
  - a second mirrored walking cat.
- The full strip starts at `x = 0`, waits for the same 2-second pause as the weather and news tickers, then scrolls right-to-left at `SCROLL_PX_SEC`.
- The strip resets to `x = 0` after the trailing cat is fully off-screen.
- If there is no alert, preserve the existing no-alert animation behavior.

## Architecture

- Keep sprite math in `metro_display/no_alert_animation.py`, where existing cat pixels already live.
- Add a pure helper that can return cat pixels at an arbitrary x/y offset, with optional horizontal mirroring.
- Keep `metro_display/app.py` responsible for display drawing and text measurement only:
  - draw the leading cat pixels,
  - draw alert text after the leading cat,
  - draw the trailing cat pixels after the measured text width,
  - update `alert_x_pos` using the existing ticker timing pattern.

This keeps the Pi-only `rgbmatrix` dependency isolated to the display layer.

## Testing

- Add pure unit tests for mirrored cat pixels so the alert cat is confirmed to face left.
- Add pure unit tests for composed alert strip layout calculations, including leading cat x, text x, trailing cat x, and total reset width.
- Preserve the existing no-alert animation tests.
- Run the full test suite with `make test`.

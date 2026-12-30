# KLineCharts frontend prototype

This folder is the first isolated frontend stage for the Market Radar Candles migration.

## Current state

- KLineCharts is pinned to **10.1.2** in `index.html`.
- The chart is designed to occupy the full remaining Candles workspace height.
- Drawing tools use KLineCharts overlays: trend segment, ray, horizontal/vertical levels, Fibonacci, parallel channel, and brush.
- EMA 9 and VWAP are rendered from values supplied by Market Radar. This frontend does not recalculate either indicator.
- The chart accepts closed-candle snapshots through `window.marketRadarUpdate(payload)`.
- INDODAX fetching, closed-candle filtering, VWAP daily reset (00:00 WIB), EMA 9, and BUY/HOLD/EXIT rules remain owned by Python.

## Bridge payload

The Python host will eventually call `marketRadarUpdate` with this shape:

```json
{
  "symbol": "btc",
  "timeframe": "1H",
  "period": { "span": 1, "type": "hour" },
  "signal": "WAIT",
  "candles": [
    {
      "time": 1798621200,
      "open": 1000000000,
      "high": 1010000000,
      "low": 990000000,
      "close": 1005000000,
      "volume": 1.25,
      "ema9": 1002000000,
      "vwap": 1001000000
    }
  ]
}
```

`time` is Unix seconds from the existing Python analyzer. The frontend converts it to milliseconds because KLineCharts requires millisecond timestamps.

## Remaining integration work

This is not yet wired into the desktop application. The next stage must provide a genuine child WebView2 control inside the existing Tkinter Candles panel, resize/focus handling, and a safe Python-to-JavaScript bridge. It must not open a second browser window.

The previously investigated `tkwebview2` wrapper is archived and relies on pywebview internals, so it is not being added as a runtime dependency without further validation. The current frontend references the pinned UMD build through jsDelivr; before release it should be bundled locally so the chart works without a CDN request.

Do not remove the existing native chart fallback until the embedded host and data bridge pass Windows interaction tests.

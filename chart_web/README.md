# KLineCharts frontend prototype

This folder contains the embedded chart UI used by the Market Radar desktop Candles panel.

## Architecture

- The desktop app remains Python + Tkinter / CustomTkinter.
- On Windows, the Candles panel can host a true child WebView through `tkwry`; it does not launch a browser window or navigate to a public website.
- `tkwry` serves these local files from the app directory. The WebView2 Runtime is the system rendering engine.
- KLineCharts 10.1.2 renders the chart, drawing overlays, crosshair, zoom and pan.
- Python remains the source of truth for INDODAX requests, closed-candle filtering, EMA 9, VWAP (daily WIB reset), and BUY/HOLD/EXIT analysis.
- Python sends normalized OHLCV + precomputed indicator values to JavaScript. No trading logic is recalculated in the browser view.

## Bridge payload

Python calls `window.marketRadarUpdate(payload)` after the page is loaded:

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

`time` is Unix seconds from the existing Python analyzer. The frontend converts it to milliseconds as required by KLineCharts. The data loader is intentionally snapshot-based: INDODAX fetch and closed-candle decisions remain in Python.

## Runtime and fallback

- `requirements.txt` pins `tkwry==0.1.9` for true Tk child embedding on Windows.
- Microsoft Edge WebView2 Runtime is required by that host. If the package/runtime is missing or WebView creation fails, Market Radar restores its existing native Tkinter chart instead of opening another window.
- `tkwry` is currently classified as Alpha by its maintainer. Keep the native chart fallback until the real Windows app has passed resize, focus, tab visibility, shutdown, and long-session tests.
- KLineCharts is loaded from its pinned 10.1.2 jsDelivr UMD distribution in this prototype. The local app CSP allows only that script CDN plus local assets. For a fully offline chart package, vendor the exact pinned UMD file and its license/notice into this folder before release.

## Current chart tools

Trend segment, ray, horizontal / vertical levels, Fibonacci retracement, parallel channel, brush, undo/redo support from KLineCharts, clear drawings, fit-to-latest, EMA 9 and VWAP visibility.

The native chart fallback remains available and is not removed.

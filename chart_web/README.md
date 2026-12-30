# TradingView Lightweight Charts frontend

This folder contains the embedded chart UI used by the Market Radar desktop Candles panel.

## Architecture

- The desktop app remains Python + Tkinter / CustomTkinter.
- On Windows, the Candles panel can host a true child WebView through `tkwry`; it does not launch a browser window or navigate to a public website.
- `tkwry` serves these local files from the app directory. The WebView2 Runtime is the system rendering engine.
- TradingView Lightweight Charts 5.4.0 renders INDODAX candlesticks, volume, crosshair, time scale, and price scale.
- A dedicated transparent canvas layer implements the drawing tools: trendline, ray, horizontal/vertical levels, Fibonacci retracement, parallel channel, and brush.
- Python remains the source of truth for INDODAX requests, closed-candle filtering, EMA 9, VWAP (daily WIB reset), and BUY/HOLD/EXIT analysis.
- Python sends normalized OHLCV + precomputed indicator values to JavaScript. No trading logic is recalculated in the browser view.

## Data bridge

Python calls `window.marketRadarUpdate(payload)` after the page is loaded. The payload contains the selected symbol, timeframe, signal, and INDODAX candles. Candle timestamps are Unix seconds, as required by Lightweight Charts.

The embedded chart calls two registered Python RPC handlers:
- `refresh_chart`: request a fresh INDODAX snapshot.
- `set_timeframe`: change the existing Python timeframe and fetch new candles.

## Runtime and fallback

- `requirements.txt` pins `tkwry==0.1.9` for true Tk child embedding on Windows.
- Microsoft Edge WebView2 Runtime is required by that host. If the package/runtime is missing or WebView creation fails, Market Radar restores its existing native Tkinter chart.
- `tkwry` is currently classified as Alpha by its maintainer. Keep the native chart fallback until the real Windows app has passed resize, focus, tab visibility, shutdown, and long-session tests.
- Lightweight Charts is loaded from its pinned 5.4.0 jsDelivr standalone distribution. Internet access is required. For offline use, vendor the exact pinned distribution and its license/notice into this folder before release.

## Current chart tools

Candlesticks, volume, EMA 9, VWAP, crosshair-linked OHLCV, all existing timeframes, auto-refresh, trendline, ray, horizontal / vertical levels, Fibonacci retracement, parallel channel, brush, undo, redo, delete selected drawing, clear drawings, fit-to-history, pan and zoom.

The native chart fallback remains available and is not removed.

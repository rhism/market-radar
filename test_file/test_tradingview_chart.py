import json
import threading
import unittest
from urllib.request import urlopen
from unittest.mock import patch

from tradingview_chart import CHART_HTML, TradingViewChartServer


class TradingViewChartTests(unittest.TestCase):
    def test_chart_keeps_ema9_and_vwap_overlays_and_controls(self):
        self.assertIn("EMA 9", CHART_HTML)
        self.assertIn("VWAP", CHART_HTML)
        self.assertIn("CandlestickSeries", CHART_HTML)
        self.assertIn("zoomIn()", CHART_HTML)
        self.assertIn("zoomOut()", CHART_HTML)
        self.assertIn("subscribeCrosshairMove", CHART_HTML)
        self.assertIn("Trendline", CHART_HTML)
        self.assertIn("Horizontal line", CHART_HTML)
        self.assertIn("clearDrawings()", CHART_HTML)
        self.assertIn("coordinateToPrice", CHART_HTML)

    def test_server_serves_html_and_live_snapshot_on_loopback(self):
        snapshot = {
            "symbol": "BTC", "timeframe": "1H", "signal": "WAIT",
            "signal_reason": "Test snapshot",
            "candles": [{"time": 1798621200, "open": 100, "high": 110,
                         "low": 90, "close": 105, "volume": 1000,
                         "ema9": 102, "vwap": 101}],
        }
        server = TradingViewChartServer(lambda: snapshot)
        with patch("tradingview_chart.webbrowser.open") as browser_open:
            try:
                url = server.open()
                self.assertTrue(url.startswith("http://127.0.0.1:"))
                browser_open.assert_called_once_with(url)
                with urlopen(url, timeout=2) as response:
                    html = response.read().decode("utf-8")
                self.assertIn("TradingView Lightweight Charts", html)
                with urlopen(url + "data", timeout=2) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                self.assertEqual(payload["symbol"], "BTC")
                self.assertEqual(payload["candles"][0]["ema9"], 102)
                self.assertEqual(payload["candles"][0]["vwap"], 101)
            finally:
                server.close()


if __name__ == "__main__":
    unittest.main()

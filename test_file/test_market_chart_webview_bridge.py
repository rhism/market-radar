import json
import re
import unittest
from types import SimpleNamespace

from market_chart_window import CandleChartWindow


class FakeWebView:
    def __init__(self):
        self.scripts = []

    def eval_js(self, script):
        self.scripts.append(script)


class FakeStatus:
    def __init__(self):
        self.value = ""

    def set(self, value):
        self.value = value


class EmbeddedChartBridgeTests(unittest.TestCase):
    def make_chart(self, timeframe="1H"):
        chart = object.__new__(CandleChartWindow)
        chart.webview = FakeWebView()
        chart._webview_ready = True
        chart._webview_page_loaded = True
        chart.symbol = "btc"
        chart.tf = SimpleNamespace(get=lambda: timeframe)
        chart.status = FakeStatus()
        chart.analysis = {
            "signal": "WAIT",
            "candles": [{
                "time": 1798621200,
                "open": 1000000000,
                "high": 1010000000,
                "low": 990000000,
                "close": 1005000000,
                "volume": 1.25,
                "ema9": 1002000000,
                "vwap": 1001000000,
            }],
        }
        return chart

    def get_payload(self, chart):
        self.assertEqual(len(chart.webview.scripts), 1)
        match = re.search(r"const payload = (\{.*\}); let attempts", chart.webview.scripts[0])
        self.assertIsNotNone(match)
        return json.loads(match.group(1))

    def test_hourly_snapshot_keeps_indodax_indicators(self):
        chart = self.make_chart("1H")
        chart._send_chart_snapshot()
        payload = self.get_payload(chart)
        self.assertEqual(payload["period"], {"span": 1, "type": "hour"})
        self.assertEqual(payload["candles"][0]["ema9"], 1002000000)
        self.assertEqual(payload["candles"][0]["vwap"], 1001000000)
        self.assertEqual(payload["signal"], "WAIT")

    def test_weekly_snapshot_uses_week_period(self):
        chart = self.make_chart("1W")
        chart._send_chart_snapshot()
        payload = self.get_payload(chart)
        self.assertEqual(payload["period"], {"span": 1, "type": "week"})

    def test_python_to_javascript_delivery_does_not_require_rpc_handshake(self):
        chart = self.make_chart()
        chart._webview_page_loaded = False
        chart._send_chart_snapshot()
        self.assertEqual(len(chart.webview.scripts), 1)
        self.assertIn("window.marketRadarUpdate", chart.webview.scripts[0])


if __name__ == "__main__":
    unittest.main()

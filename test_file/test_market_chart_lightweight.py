import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class NativeCandleChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.python = (ROOT / "market_chart_window.py").read_text(encoding="utf-8")
        cls.requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")

    def test_candles_uses_the_native_tkinter_chart(self):
        self.assertIn("tk.Canvas", self.python)
        self.assertIn('self.canvas.bind("<ButtonPress-1>"', self.python)
        self.assertIn('self.canvas.bind("<B1-Motion>"', self.python)
        self.assertIn('self.canvas.bind("<MouseWheel>"', self.python)
        self.assertNotIn("from tkwry import WebView", self.python)
        self.assertNotIn("lightweight-charts", self.python.lower())

    def test_native_chart_keeps_indodax_timeframes_and_refresh(self):
        for timeframe in ('"1m"', '"15m"', '"30m"', '"1H"', '"4H"', '"1D"', '"3D"', '"1W"'):
            self.assertIn(timeframe, self.python)
        self.assertIn("self._auto_refresh_ms = 30_000", self.python)
        self.assertIn("self.fetcher(row, timeframe_minutes=minutes, lookback_days=days)", self.python)

    def test_native_chart_keeps_ema_vwap_and_volume(self):
        self.assertIn('("high", "low", "ema9", "vwap")', self.python)
        self.assertIn("row.get('ema9')", self.python)
        self.assertIn("row.get('vwap')", self.python)
        self.assertIn("row.get('volume', 0)", self.python)
        self.assertIn('self.show_ema9', self.python)
        self.assertIn('self.show_vwap', self.python)

    def test_native_drawing_tools_and_history_are_present(self):
        for tool in ('"trend"', '"ray"', '"horizontal"', '"vertical"', '"fib"'):
            self.assertIn(tool, self.python)
        for method in ("_undo_drawing", "_redo_drawing", "_delete_selected", "_clear_drawings"):
            self.assertIn("def " + method, self.python)

    def test_webview2_dependency_is_not_required(self):
        self.assertNotIn("tkwry", self.requirements.lower())


if __name__ == "__main__":
    unittest.main()

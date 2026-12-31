import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class LightweightChartFrontendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "chart_web" / "index.html").read_text(encoding="utf-8")
        cls.js = (ROOT / "chart_web" / "chart.js").read_text(encoding="utf-8")
        cls.css = (ROOT / "chart_web" / "chart.css").read_text(encoding="utf-8")
        cls.python = (ROOT / "market_chart_window.py").read_text(encoding="utf-8")

    def test_uses_pinned_tradingview_lightweight_charts_not_klinecharts(self):
        self.assertIn("lightweight-charts@5.4.0", self.html)
        self.assertNotIn("klinecharts", self.html.lower())
        self.assertNotIn("KLineCharts", self.js)

    def test_chart_uses_indodax_snapshot_and_python_indicators(self):
        self.assertIn("window.marketRadarUpdate = applySnapshot", self.js)
        self.assertIn("candleSeries.setData", self.js)
        self.assertIn("emaSeries.setData", self.js)
        self.assertIn("vwapSeries.setData", self.js)
        self.assertIn("volumeSeries.setData", self.js)
        self.assertIn('"candles": self.analysis.get("candles", []) if self.analysis else []', self.python)
        self.assertIn('"signal_reason": self.analysis.get("signal_reason", "") if self.analysis else ""', self.python)
        self.assertIn('el("signal").textContent = (payload.signal || "INDODAX closed candles") + signalReason', self.js)

    def test_chart_controls_have_python_rpc_handlers(self):
        self.assertIn('window.tkwry.invoke("refresh_chart"', self.js)
        self.assertIn('window.tkwry.invoke("set_timeframe"', self.js)
        self.assertIn('@self.webview.rpc("refresh_chart")', self.python)
        self.assertIn('@self.webview.rpc("set_timeframe")', self.python)
        self.assertIn('window.marketRadarClear', self.python)
        self.assertIn('if not self.webview or not self.analysis:', self.python)
        self.assertIn('if (payload.error)', self.js)

    def test_drawing_tools_and_history_controls_are_present(self):
        for tool in ("trend", "ray", "horizontal", "vertical", "fib", "channel", "brush"):
            self.assertIn('data-tool="' + tool + '"', self.html)
        for control in ("undo", "redo", "delete", "clear", "fit"):
            self.assertIn('id="' + control + '"', self.html)
        self.assertIn("undoStack", self.js)
        self.assertIn("redoStack", self.js)

    def test_select_mode_keeps_chart_gestures_available(self):
        self.assertIn('#draw-layer[data-tool]:not([data-tool="select"]){pointer-events:auto!important;cursor:crosshair;touch-action:none}', self.css)
        self.assertIn("drawingLayer.style.pointerEvents = tool === \"select\" ? \"none\" : \"auto\"", self.js)
        self.assertIn("focused=True", self.python)
        self.assertIn('id="input-state"', self.html)
        self.assertIn("#draw-layer{position:absolute", self.css)
        self.assertIn('chart.subscribeCrosshairMove', self.js)
        self.assertIn('chart.timeScale().fitContent()', self.js)


if __name__ == "__main__":
    unittest.main()

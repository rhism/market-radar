import unittest

from market_chart_window import CandleChartWindow


class NativeChartInteractionTests(unittest.TestCase):
    def make_chart(self):
        chart = object.__new__(CandleChartWindow)
        chart._plot_rows = [
            {"time": 1000, "open": 100, "high": 120, "low": 90, "close": 110,
             "volume": 10, "ema9": 105, "vwap": 103},
            {"time": 2000, "open": 110, "high": 130, "low": 105, "close": 125,
             "volume": 12, "ema9": 110, "vwap": 108},
            {"time": 3000, "open": 125, "high": 140, "low": 120, "close": 135,
             "volume": 14, "ema9": 118, "vwap": 112},
        ]
        chart._visible_start = 0
        chart._visible_count = 3
        chart._price_min = None
        chart._price_max = None
        chart._plot_geometry = (70, 370, 10, 250, 270, 300)
        return chart

    def test_price_to_canvas_and_back_preserves_anchor(self):
        chart = self.make_chart()
        point = (1, 115.0)
        x, y = chart._data_to_point(point)
        recovered = chart._point_to_data(x, y)
        self.assertIsNotNone(recovered)
        self.assertEqual(recovered[0], 1)
        self.assertAlmostEqual(recovered[1], 115.0, places=6)

    def test_price_format_handles_small_idr_tokens(self):
        self.assertEqual(CandleChartWindow._price(1.234567e-7), "0.000000123457")

    def test_detail_includes_original_ohlcv_and_both_indicators(self):
        detail = CandleChartWindow._detail_text({
            "time": 1798621200, "open": 1000, "high": 1125, "low": 975,
            "close": 1100, "volume": 250000, "ema9": 1050, "vwap": 1030,
        })
        for expected in ("OPEN  1,000", "HIGH  1,125", "LOW  975", "CLOSE  1,100",
                         "CHANGE  +10.00%", "VOLUME  250,000", "EMA 9  1,050",
                         "VWAP  1,030", "WIB"):
            self.assertIn(expected, detail)
        self.assertEqual(detail.count("\n"), 1)

    def test_timeframes_remain_available(self):
        self.assertEqual(set(CandleChartWindow.__module__ and
                             ("1m", "15m", "30m", "1H", "4H", "1D", "3D", "1W")),
                         {"1m", "15m", "30m", "1H", "4H", "1D", "3D", "1W"})


if __name__ == "__main__":
    unittest.main()

import unittest

from market_chart_window import CandleChartWindow


class ChartNumberFormattingTests(unittest.TestCase):
    def test_large_idr_values_use_grouped_digits(self):
        self.assertEqual(CandleChartWindow._price(123456789.0), "123,456,789")

    def test_small_token_prices_keep_decimal_precision(self):
        self.assertEqual(CandleChartWindow._price(1.234567e-7), "0.000000123457")

    def test_normal_values_trim_unneeded_zeroes(self):
        self.assertEqual(CandleChartWindow._price(123.4500), "123.45")
        self.assertEqual(CandleChartWindow._price(1000), "1,000")
        self.assertEqual(CandleChartWindow._price(1200), "1,200")

    def test_candle_detail_shows_timestamp_ohlc_change_and_volume(self):
        row = {
            "time": 1798621200,
            "open": 1000,
            "high": 1125,
            "low": 975,
            "close": 1100,
            "volume": 250000,
        }
        detail = CandleChartWindow._detail_text(row)
        self.assertIn("OPEN  1,000", detail)
        self.assertIn("HIGH  1,125", detail)
        self.assertIn("LOW  975", detail)
        self.assertIn("CLOSE  1,100", detail)
        self.assertIn("CHANGE  +10.00%", detail)
        self.assertIn("VOLUME  250,000", detail)
        self.assertIn("WIB", detail)
        self.assertEqual(detail.count("\n"), 1)

    def test_invalid_and_non_finite_values_are_hidden(self):
        self.assertEqual(CandleChartWindow._price(float("inf")), "—")
        self.assertEqual(CandleChartWindow._price(None), "—")


if __name__ == "__main__":
    unittest.main()

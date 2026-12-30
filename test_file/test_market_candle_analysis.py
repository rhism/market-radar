import unittest
from datetime import datetime, timezone, timedelta

from market_candle_analysis import analyze_vwap_ema9

WIB = timezone(timedelta(hours=7))


def candle(day, hour, close, volume=10, spread=1):
    stamp = int(datetime(2026, 12, day, hour, tzinfo=WIB).timestamp())
    return {"time": stamp, "open": close, "high": close + spread,
            "low": close - spread, "close": close, "volume": volume}


class VwapEma9Tests(unittest.TestCase):
    def test_requires_nine_closed_candles_for_ema(self):
        result = analyze_vwap_ema9([candle(1, h, 100 + h) for h in range(8)],
                                   timeframe_minutes=60,
                                   now_timestamp=int(datetime(2026, 12, 2, tzinfo=WIB).timestamp()))
        self.assertTrue(result["available"])
        self.assertEqual(result["signal"], "WAIT")
        self.assertIsNone(result["latest"]["ema9"])

    def test_unfinished_candle_is_excluded(self):
        now = int(datetime(2026, 12, 2, 10, 30, tzinfo=WIB).timestamp())
        candles = [candle(1, h, 100 + h) for h in range(9)]
        candles.append(candle(2, 10, 200))
        result = analyze_vwap_ema9(candles, timeframe_minutes=60, now_timestamp=now)
        self.assertEqual(result["candles_count"], 9)

    def test_vwap_resets_at_midnight_wib(self):
        rows = [candle(1, 23, 100, volume=10), candle(2, 0, 200, volume=10)]
        now = int(datetime(2026, 12, 2, 2, tzinfo=WIB).timestamp())
        result = analyze_vwap_ema9(rows, timeframe_minutes=60, now_timestamp=now)
        self.assertEqual(result["candles"][0]["session_wib"], "2026-12-01")
        self.assertEqual(result["candles"][1]["session_wib"], "2026-12-02")
        self.assertAlmostEqual(result["candles"][1]["vwap"], 200)

    def test_invalid_ohlc_is_ignored(self):
        rows = [candle(1, h, 100 + h) for h in range(9)]
        rows.append({"time": rows[-1]["time"] + 3600, "open": 100, "high": 90,
                     "low": 95, "close": 100, "volume": 10})
        now = int(datetime(2026, 12, 2, 12, tzinfo=WIB).timestamp())
        result = analyze_vwap_ema9(rows, timeframe_minutes=60, now_timestamp=now)
        self.assertEqual(result["candles_count"], 9)

    def test_zero_volume_does_not_fabricate_vwap(self):
        rows = [candle(1, h, 100 + h, volume=0) for h in range(9)]
        now = int(datetime(2026, 12, 2, 12, tzinfo=WIB).timestamp())
        result = analyze_vwap_ema9(rows, timeframe_minutes=60, now_timestamp=now)
        self.assertIsNone(result["latest"]["vwap"])
        self.assertEqual(result["signal"], "WAIT")


if __name__ == "__main__":
    unittest.main()

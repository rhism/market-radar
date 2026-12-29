import json
import unittest
from datetime import datetime, timezone

from market_data_bridge import build_market_data_snapshot, snapshot_to_json


class MarketDataBridgeTests(unittest.TestCase):
    def test_builds_versioned_read_only_snapshot(self):
        snapshot = build_market_data_snapshot(
            {"BTC": {"symbol": "BTC", "price": 100, "change_pct": 2.5,
                     "volume_idr": 5000, "market_time": 1798500000}},
            generated_at=datetime(2026, 12, 29, tzinfo=timezone.utc),
        )
        self.assertEqual(snapshot["schema_version"], "1.0.0")
        self.assertEqual(snapshot["access"], "read_only")
        self.assertEqual(snapshot["assets"][0]["quote"]["last_idr"], 100)
        self.assertEqual(snapshot["assets"][0]["technical"]["signal"], "NO_DATA")

    def test_attaches_indicator_candles_when_supplied(self):
        candles = []
        start = 1798500000
        for index in range(10):
            close = 100 + index
            candles.append({"time": start + index * 3600, "open": close,
                            "high": close + 1, "low": close - 1,
                            "close": close, "volume": 10})
        snapshot = build_market_data_snapshot(
            {"BTC": {"price": 110}},
            {"BTC": candles},
            generated_at=datetime(2026, 12, 29, tzinfo=timezone.utc),
            now_timestamp=start + 20 * 3600,
        )
        technical = snapshot["assets"][0]["technical"]
        self.assertTrue(technical["available"])
        self.assertEqual(technical["timeframe_minutes"], 60)
        self.assertEqual(len(technical["candles"]), 10)
        self.assertIn("ema9", technical["latest"])
        self.assertIn("vwap", technical["latest"])

    def test_json_is_valid_and_does_not_emit_non_finite_numbers(self):
        snapshot = build_market_data_snapshot(
            {"BTC": {"price": float("nan"), "change_pct": float("inf")}}
        )
        payload = snapshot_to_json(snapshot)
        parsed = json.loads(payload)
        self.assertIsNone(parsed["assets"][0]["quote"]["last_idr"])
        self.assertIsNone(parsed["assets"][0]["quote"]["change_24h_pct"])

    def test_rejects_unsupported_timeframe(self):
        with self.assertRaises(ValueError):
            build_market_data_snapshot({}, timeframe_minutes=5)


if __name__ == "__main__":
    unittest.main()

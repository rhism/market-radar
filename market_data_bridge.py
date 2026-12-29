"""Stable, read-only JSON contract for Market Radar market data consumers.

This module contains no HTTP server and no exchange credentials. It normalizes
already-fetched quote/candle data into a versioned payload that can later be
served by a local or authenticated remote API without changing its schema.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import json
import math

from market_candle_analysis import analyze_vwap_ema9

SCHEMA_VERSION = "1.0.0"
SUPPORTED_TIMEFRAMES = (1, 15, 30, 60, 240, 1440, 4320, 10080)


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _iso_time(value: Any) -> str | None:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, (int, float)):
        stamp = float(value)
        if not math.isfinite(stamp):
            return None
        if stamp > 10_000_000_000:
            stamp /= 1000
        try:
            dt = datetime.fromtimestamp(stamp, timezone.utc)
        except (ValueError, OSError, OverflowError):
            return None
    elif isinstance(value, str):
        return value
    else:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def build_market_data_snapshot(
    quotes: dict[str, dict[str, Any]],
    candles_by_symbol: dict[str, list[dict[str, Any]]] | None = None,
    *,
    timeframe_minutes: int = 60,
    generated_at: datetime | None = None,
    now_timestamp: int | None = None,
) -> dict[str, Any]:
    """Build a JSON-safe snapshot from existing INDODAX quote and OHLC rows."""
    if timeframe_minutes not in SUPPORTED_TIMEFRAMES:
        raise ValueError("Timeframe tidak didukung oleh kontrak Market Radar.")
    generated = generated_at or datetime.now(timezone.utc)
    if generated.tzinfo is None:
        generated = generated.replace(tzinfo=timezone.utc)
    generated_iso = generated.astimezone(timezone.utc).isoformat()
    candles_by_symbol = candles_by_symbol or {}

    assets: list[dict[str, Any]] = []
    for symbol in sorted(quotes):
        row = quotes[symbol] or {}
        candles = candles_by_symbol.get(symbol, [])
        indicator = analyze_vwap_ema9(
            candles, timeframe_minutes=timeframe_minutes, now_timestamp=now_timestamp
        ) if candles else {
            "available": False,
            "reason": "Data candle belum diminta atau belum tersedia.",
            "timeframe_minutes": timeframe_minutes,
            "candles": [],
        }
        clean_candles = []
        for candle in indicator.get("candles", []):
            clean_candles.append({
                "time": int(candle["time"]),
                "open": _number(candle.get("open")),
                "high": _number(candle.get("high")),
                "low": _number(candle.get("low")),
                "close": _number(candle.get("close")),
                "volume": _number(candle.get("volume")),
                "ema9": _number(candle.get("ema9")),
                "vwap": _number(candle.get("vwap")),
                "session_wib": candle.get("session_wib"),
            })
        assets.append({
            "symbol": str(row.get("symbol") or symbol).upper(),
            "name": str(row.get("name") or symbol),
            "pair": str(row.get("pair_id") or f"{symbol.lower()}_idr"),
            "quote": {
                "last_idr": _number(row.get("price")),
                "change_24h_pct": _number(row.get("change_pct")),
                "high_24h_idr": _number(row.get("high")),
                "low_24h_idr": _number(row.get("low")),
                "bid_idr": _number(row.get("bid")),
                "ask_idr": _number(row.get("ask")),
                "volume_24h_idr": _number(row.get("volume_idr")),
                "market_time": _iso_time(row.get("market_time")),
                "retrieved_at": _iso_time(row.get("retrieved_at")),
                "source": row.get("source") or "INDODAX public summaries API",
            },
            "technical": {
                "timeframe_minutes": timeframe_minutes,
                "available": bool(indicator.get("available")),
                "signal": indicator.get("signal", "NO_DATA"),
                "signal_reason": indicator.get("signal_reason") or indicator.get("reason"),
                "latest": clean_candles[-1] if clean_candles else None,
                "candles": clean_candles,
                "method": indicator.get("method"),
            },
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_iso,
        "exchange": "INDODAX",
        "quote_currency": "IDR",
        "access": "read_only",
        "timeframe_minutes": timeframe_minutes,
        "strategy": "VWAP + EMA 9",
        "assets_count": len(assets),
        "assets": assets,
    }


def snapshot_to_json(snapshot: dict[str, Any], *, indent: int | None = 2) -> str:
    """Serialize a snapshot deterministically; reject NaN/Infinity."""
    return json.dumps(snapshot, ensure_ascii=False, indent=indent, allow_nan=False)

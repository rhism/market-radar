"""VWAP + EMA 9 analysis helpers for closed INDODAX OHLC candles.

Candles use Unix-second timestamps and normalized OHLCV keys. VWAP resets at
00:00 WIB (UTC+7). This module is deliberately independent from the UI so the
same deterministic values can be rendered in charts and supplied to AI.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any
import math

WIB = timezone(timedelta(hours=7), name="WIB")
EMA_PERIOD = 9


def _finite(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def analyze_vwap_ema9(
    candles: list[dict[str, Any]],
    *,
    timeframe_minutes: int,
    now_timestamp: int | None = None,
) -> dict[str, Any]:
    """Return closed-candle EMA9, WIB-session VWAP and the user's signal state.

    BUY requires EMA9 to cross above VWAP and the candle to close above EMA9.
    HOLD applies while the latest close remains above EMA9 after an entry.
    EXIT applies when the latest close is below EMA9. Otherwise WAIT.
    """
    if timeframe_minutes not in {1, 5, 15, 30, 60, 240, 1440, 4320, 10080}:
        raise ValueError("Timeframe tidak didukung.")
    duration = timeframe_minutes * 60
    now_ts = int(now_timestamp if now_timestamp is not None else datetime.now(timezone.utc).timestamp())

    normalized: list[dict[str, float | int]] = []
    seen: set[int] = set()
    for raw in candles:
        if not isinstance(raw, dict):
            continue
        stamp = _finite(raw.get("time", raw.get("timestamp")))
        o, h, l, c = (_finite(raw.get(k)) for k in ("open", "high", "low", "close"))
        v = _finite(raw.get("volume", 0))
        if stamp is None or stamp <= 0 or any(x is None for x in (o, h, l, c)):
            continue
        ts = int(stamp / 1000) if stamp > 10_000_000_000 else int(stamp)
        if ts + duration > now_ts or ts in seen:
            continue
        if min(o, h, l, c) <= 0 or h < max(o, c, l) or l > min(o, c, h) or (v is not None and v < 0):
            continue
        seen.add(ts)
        normalized.append({"time": ts, "open": o, "high": h, "low": l,
                           "close": c, "volume": max(0.0, v or 0.0)})

    normalized.sort(key=lambda item: int(item["time"]))
    if not normalized:
        return {"available": False, "reason": "Belum ada candle tertutup yang valid.",
                "timeframe_minutes": timeframe_minutes, "candles": []}

    closes = [float(item["close"]) for item in normalized]
    ema_values: list[float | None] = [None] * len(closes)
    if len(closes) >= EMA_PERIOD:
        ema = sum(closes[:EMA_PERIOD]) / EMA_PERIOD
        ema_values[EMA_PERIOD - 1] = ema
        alpha = 2 / (EMA_PERIOD + 1)
        for idx in range(EMA_PERIOD, len(closes)):
            ema = alpha * closes[idx] + (1 - alpha) * ema
            ema_values[idx] = ema

    cumulative_pv = 0.0
    cumulative_volume = 0.0
    current_session = None
    rows: list[dict[str, Any]] = []
    for idx, candle in enumerate(normalized):
        session = datetime.fromtimestamp(int(candle["time"]), WIB).date().isoformat()
        if session != current_session:
            current_session = session
            cumulative_pv = 0.0
            cumulative_volume = 0.0
        typical = (float(candle["high"]) + float(candle["low"]) + float(candle["close"])) / 3
        volume = float(candle["volume"])
        cumulative_pv += typical * volume
        cumulative_volume += volume
        vwap = cumulative_pv / cumulative_volume if cumulative_volume > 0 else None
        rows.append({**candle, "ema9": ema_values[idx], "vwap": vwap,
                     "session_wib": session})

    latest = rows[-1]
    previous = rows[-2] if len(rows) >= 2 else None
    ema9, vwap, close = latest["ema9"], latest["vwap"], float(latest["close"])
    crossed_up = bool(
        previous and previous["ema9"] is not None and previous["vwap"] is not None
        and ema9 is not None and vwap is not None
        and float(previous["ema9"]) <= float(previous["vwap"])
        and float(ema9) > float(vwap)
    )
    if ema9 is None or vwap is None:
        signal = "WAIT"
        reason = f"Perlu minimal {EMA_PERIOD} candle tertutup dan volume untuk menghitung EMA9/VWAP."
    elif crossed_up and close > float(ema9):
        signal, reason = "BUY", "EMA9 menembus ke atas VWAP dan candle ditutup di atas EMA9."
    elif close < float(ema9):
        signal, reason = "EXIT", "Candle terakhir ditutup di bawah EMA9."
    elif close > float(ema9):
        signal, reason = "HOLD", "Candle terakhir masih ditutup di atas EMA9."
    else:
        signal, reason = "WAIT", "Belum ada konfirmasi entry atau exit."

    return {
        "available": True,
        "timeframe_minutes": timeframe_minutes,
        "candles_count": len(rows),
        "signal": signal,
        "signal_reason": reason,
        "latest": latest,
        "previous": previous,
        "candles": rows,
        "method": {
            "ema": "EMA 9 on close",
            "vwap": "Typical price x volume; resets at 00:00 WIB each day",
            "buy": "EMA9 crosses above VWAP and candle closes above EMA9",
            "hold": "Candle closes above EMA9",
            "exit": "Candle closes below EMA9",
            "unfinished_candles": "excluded",
        },
    }

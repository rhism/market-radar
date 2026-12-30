"""Lightweight INDODAX candle chart window; uses Tk Canvas, no plotting dependency."""
from __future__ import annotations
import threading
import tkinter as tk
from typing import Any, Callable
import customtkinter as ctk

TIMEFRAMES = {"1m": (1, 2), "15m": (15, 14), "30m": (30, 28), "1H": (60, 5),
              "4H": (240, 20), "1D": (1440, 90), "3D": (4320, 180), "1W": (10080, 365)}
BG, PANEL, BORDER = "#0c111b", "#141d2b", "#29364a"
TEXT, MUTED, GREEN, RED, BLUE, YELLOW = "#e6edf7", "#93a4bb", "#47d7a0", "#ff737e", "#77b6ff", "#f1c66d"


class CandleChartWindow:
    def __init__(self, parent: tk.Misc, symbol: str, row: dict[str, Any],
                 fetcher: Callable[..., list[dict[str, Any]]],
                 analyzer: Callable[..., dict[str, Any]]) -> None:
        self.symbol, self.row = symbol, dict(row)
        self.fetcher, self.analyzer = fetcher, analyzer
        self.window = ctk.CTkToplevel(parent)
        self.window.title(f"Market Radar · {symbol}/IDR Candles")
        self.window.geometry("1040x650")
        self.window.minsize(760, 500)
        self.window.configure(fg_color=BG)
        self.window.transient(parent)
        self.busy, self.analysis = False, None
        self._build()
        self.load()

    def _build(self) -> None:
        header = ctk.CTkFrame(self.window, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 8))
        ctk.CTkLabel(header, text=f"{self.symbol} / IDR", font=("Segoe UI", 20, "bold"),
                     text_color=TEXT).pack(side="left")
        self.signal = tk.StringVar(value="Menunggu candle…")
        ctk.CTkLabel(header, textvariable=self.signal, text_color=YELLOW,
                     font=("Segoe UI", 10, "bold")).pack(side="left", padx=16)
        bar = ctk.CTkFrame(self.window, fg_color=PANEL, corner_radius=9)
        bar.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(bar, text="Timeframe", text_color=MUTED).pack(side="left", padx=(12, 5), pady=8)
        self.tf = tk.StringVar(value="1H")
        ctk.CTkOptionMenu(bar, variable=self.tf, values=list(TIMEFRAMES),
                          command=lambda _v: self.load(), width=85).pack(side="left", padx=5, pady=7)
        self.refresh = ctk.CTkButton(bar, text="↻ Refresh", command=self.load, width=100)
        self.refresh.pack(side="left", padx=8, pady=7)
        self.status = tk.StringVar(value="Candle tertutup · sumber INDODAX")
        ctk.CTkLabel(bar, textvariable=self.status, text_color=MUTED,
                     font=("Segoe UI", 9)).pack(side="right", padx=12)
        panel = ctk.CTkFrame(self.window, fg_color=PANEL, corner_radius=12,
                             border_width=1, border_color=BORDER)
        panel.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        self.canvas = tk.Canvas(panel, background=PANEL, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=8, pady=8)
        self.canvas.bind("<Configure>", lambda _e: self._draw())
        ctk.CTkLabel(self.window,
            text="EMA 9 (biru)     VWAP reset 00:00 WIB (kuning)     ·     Candle yang sudah ditutup saja",
            text_color=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=20, pady=(0, 12))

    def load(self) -> None:
        if self.busy or not self.window.winfo_exists():
            return
        self.busy = True
        self.refresh.configure(state="disabled", text="Loading…")
        self.status.set("Mengambil OHLC INDODAX…")
        minutes, days = TIMEFRAMES[self.tf.get()]
        def worker() -> None:
            try:
                candles = self.fetcher(self.row, timeframe_minutes=minutes, lookback_days=days)
                result, error = self.analyzer(candles, timeframe_minutes=minutes), None
            except Exception as exc:
                result, error = None, f"{type(exc).__name__}: {str(exc)[:160]}"
            try:
                self.window.after(0, lambda: self._apply(result, error))
            except tk.TclError:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _apply(self, result: dict[str, Any] | None, error: str | None) -> None:
        if not self.window.winfo_exists():
            return
        self.busy = False
        self.refresh.configure(state="normal", text="↻ Refresh")
        self.analysis = result if not error and result and result.get("available") else None
        if error:
            self.status.set(f"Gagal mengambil candle: {error}")
        elif self.analysis:
            self.status.set(f"{self.analysis.get('candles_count', 0)} candle tertutup · {self.tf.get()}")
            self.signal.set(f"{self.analysis.get('signal', 'WAIT')} · {self.analysis.get('signal_reason', '')}")
        else:
            self.status.set("Belum ada candle tertutup yang valid.")
            self.signal.set("NO DATA")
        self._draw()

    def _draw(self) -> None:
        c = self.canvas
        c.delete("all")
        if not self.analysis:
            c.create_text(22, 22, anchor="nw", fill=MUTED, text="Chart akan tampil setelah data candle tersedia.")
            return
        rows = self.analysis.get("candles", [])[-100:]
        if not rows:
            return
        w, h = max(320, c.winfo_width()), max(240, c.winfo_height())
        left, right, top, bottom = 64, w - 20, 24, h - 42
        values = [float(r[k]) for r in rows for k in ("high", "low", "ema9", "vwap") if r.get(k) is not None]
        if not values:
            return
        lo, hi = min(values), max(values)
        pad = max(hi - lo, abs(hi) * .002, 1e-9) * .08
        lo, hi = lo - pad, hi + pad
        def y(v: float) -> float:
            return bottom - (v - lo) / (hi - lo) * (bottom - top)
        for i in range(5):
            value = lo + (hi - lo) * i / 4
            yy = y(value)
            c.create_line(left, yy, right, yy, fill=BORDER)
            c.create_text(left - 7, yy, text=f"{value:,.5g}", fill=MUTED, anchor="e", font=("Segoe UI", 8))
        slot = (right - left) / len(rows)
        body = max(2, min(10, slot * .62))
        for i, r in enumerate(rows):
            x = left + (i + .5) * slot
            op, cl = float(r["open"]), float(r["close"])
            color = GREEN if cl >= op else RED
            c.create_line(x, y(float(r["high"])), x, y(float(r["low"])), fill=color)
            c.create_rectangle(x-body/2, min(y(op), y(cl)), x+body/2,
                               max(y(op), y(cl)) + (1 if op == cl else 0), fill=color, outline=color)
        for key, color in (("ema9", BLUE), ("vwap", YELLOW)):
            previous = None
            for i, r in enumerate(rows):
                value = r.get(key)
                if value is None:
                    previous = None
                    continue
                point = (left + (i + .5) * slot, y(float(value)))
                if previous:
                    c.create_line(*previous, *point, fill=color, width=2)
                previous = point
        last = rows[-1]
        c.create_text(right, top, anchor="ne", fill=TEXT, font=("Segoe UI", 9, "bold"),
                      text=f"Close {last['close']:,.8g}   EMA9 {last.get('ema9', '—')}   VWAP {last.get('vwap', '—')}")

"""Lightweight INDODAX candle chart window with hover details and volume."""
from __future__ import annotations
import math
import threading
import tkinter as tk
from datetime import datetime, timezone, timedelta
from typing import Any, Callable
import customtkinter as ctk
from tradingview_chart import TradingViewChartServer

TIMEFRAMES = {"1m": (1, 2), "15m": (15, 14), "30m": (30, 28), "1H": (60, 5),
              "4H": (240, 20), "1D": (1440, 90), "3D": (4320, 180), "1W": (10080, 365)}
BG, PANEL, BORDER = "#0c111b", "#141d2b", "#29364a"
TEXT, MUTED, GREEN, RED, BLUE, YELLOW = "#e6edf7", "#93a4bb", "#47d7a0", "#ff737e", "#77b6ff", "#f1c66d"
WIB = timezone(timedelta(hours=7), name="WIB")


class CandleChartWindow:
    def __init__(self, parent: tk.Misc, symbol: str, row: dict[str, Any],
                 fetcher: Callable[..., list[dict[str, Any]]],
                 analyzer: Callable[..., dict[str, Any]], *, embedded: bool = False) -> None:
        self.symbol, self.row = symbol, dict(row)
        self.fetcher, self.analyzer = fetcher, analyzer
        self.embedded = embedded
        if embedded:
            self.window = ctk.CTkFrame(parent, fg_color=BG, corner_radius=0)
            self.window.pack(fill="both", expand=True)
        else:
            self.window = ctk.CTkToplevel(parent)
            self.window.title(f"Market Radar · {symbol}/IDR Candles")
            self.window.geometry("1080x720")
            self.window.minsize(820, 560)
            self.window.configure(fg_color=BG)
            self.window.transient(parent)
        self.busy, self.analysis = False, None
        self._request_generation = 0
        self._plot_rows: list[dict[str, Any]] = []
        self._plot_geometry: tuple[float, float, float, float, float, float] | None = None
        self._hover_index: int | None = None
        self._auto_refresh_ms = 30_000
        self._auto_refresh_id: str | None = None
        self._tradingview_server: TradingViewChartServer | None = None
        self._build()
        if not self.embedded:
            self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.load()
        self._schedule_auto_refresh()

    def _build(self) -> None:
        header = ctk.CTkFrame(self.window, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 8))
        self.title_label = ctk.CTkLabel(header, text=f"{self.symbol} / IDR", font=("Segoe UI", 20, "bold"),
                                        text_color=TEXT)
        self.title_label.pack(side="left")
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
        ctk.CTkLabel(bar, text="● Auto refresh · 30s", text_color=GREEN,
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=(4, 8), pady=7)
        self.status = tk.StringVar(value="Candle tertutup · sumber INDODAX")
        self.tradingview_button = ctk.CTkButton(bar, text="TradingView Chart", command=self._open_tradingview, width=132)
        self.tradingview_button.pack(side="left", padx=(4, 8), pady=7)
        ctk.CTkLabel(bar, textvariable=self.status, text_color=MUTED,
                     font=("Segoe UI", 9)).pack(side="right", padx=12)
        legend = ctk.CTkFrame(self.window, fg_color="transparent")
        legend.pack(fill="x", padx=20, pady=(0, 6))
        for label, color in (("EMA 9", BLUE), ("VWAP · reset 00:00 WIB", YELLOW),
                             ("Volume", MUTED), ("Bullish", GREEN), ("Bearish", RED)):
            item = ctk.CTkFrame(legend, fg_color="transparent")
            item.pack(side="left", padx=(0, 18))
            tk.Canvas(item, width=16, height=8, bg=color, highlightthickness=0).pack(side="left", padx=(0, 5))
            ctk.CTkLabel(item, text=label, text_color=TEXT, font=("Segoe UI", 9)).pack(side="left")
        # Keep OHLCV details above the expanding chart so they remain visible
        # even when the Candles page is displayed in a short application window.
        self.detail = tk.StringVar(value="Menunggu data OHLCV INDODAX…")
        detail_panel = ctk.CTkFrame(
            self.window, fg_color="#243b55", corner_radius=8,
            border_width=1, border_color="#4b79a8",
        )
        detail_panel.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(
            detail_panel, textvariable=self.detail, text_color="#ffffff",
            font=("Consolas", 12, "bold"), anchor="w", justify="left",
        ).pack(fill="x", padx=14, pady=9)
        panel = ctk.CTkFrame(self.window, fg_color=PANEL, corner_radius=12,
                             border_width=1, border_color=BORDER)
        panel.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        self.canvas = tk.Canvas(panel, background=PANEL, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True, padx=8, pady=8)
        self.canvas.bind("<Configure>", lambda _e: self._draw())
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        ctk.CTkLabel(self.window,
            text="Candle tertutup  ·  Harga IDR  ·  Volume dari data OHLC INDODAX",
            text_color="#b8c7da", font=("Segoe UI", 10)).pack(anchor="w", padx=20, pady=(0, 12))

    def _schedule_auto_refresh(self) -> None:
        """Poll INDODAX every 30 seconds while this chart window remains open."""
        try:
            if self.window.winfo_exists():
                self._auto_refresh_id = self.window.after(self._auto_refresh_ms, self._auto_refresh)
        except tk.TclError:
            self._auto_refresh_id = None

    def _auto_refresh(self) -> None:
        self._auto_refresh_id = None
        try:
            if not self.window.winfo_exists():
                return
            # load() skips this tick if a previous request is still running.
            self.load()
            self._schedule_auto_refresh()
        except tk.TclError:
            self._auto_refresh_id = None

    def close(self) -> None:
        """Cancel polling and close the chart window cleanly."""
        if self._auto_refresh_id is not None:
            try:
                self.window.after_cancel(self._auto_refresh_id)
            except tk.TclError:
                pass
            self._auto_refresh_id = None
        if self._tradingview_server is not None:
            self._tradingview_server.close()
            self._tradingview_server = None
        if not self.embedded:
            try:
                self.window.destroy()
            except tk.TclError:
                pass

    def _tradingview_payload(self) -> dict[str, Any]:
        analysis = self.analysis or {}
        return {
            "symbol": self.symbol,
            "timeframe": self.tf.get(),
            "signal": analysis.get("signal", "NO DATA"),
            "signal_reason": analysis.get("signal_reason", ""),
            "candles": analysis.get("candles", []),
        }

    def _open_tradingview(self) -> None:
        try:
            if self._tradingview_server is None:
                self._tradingview_server = TradingViewChartServer(self._tradingview_payload)
            self._tradingview_server.open()
            self.status.set("TradingView chart dibuka · data lokal INDODAX")
        except Exception as exc:
            self.status.set(f"TradingView gagal dibuka: {type(exc).__name__}: {str(exc)[:100]}")

    def set_asset(self, symbol: str, row: dict[str, Any]) -> None:
        """Switch this persistent chart view to another selected INDODAX asset."""
        if symbol == self.symbol and row == self.row:
            return
        self.symbol, self.row = symbol, dict(row)
        self.title_label.configure(text=f"{symbol} / IDR")
        self.signal.set("Memuat aset…")
        self.detail.set("Arahkan kursor ke candle untuk melihat detail OHLCV.")
        # Invalidate any in-flight request for the previously selected asset.
        self._request_generation += 1
        self.busy = False
        self.load()

    def load(self) -> None:
        if self.busy or not self.window.winfo_exists():
            return
        self.busy = True
        self._request_generation += 1
        generation = self._request_generation
        symbol, row = self.symbol, dict(self.row)
        self.refresh.configure(state="disabled", text="Loading…")
        self.status.set("Mengambil OHLC INDODAX…")
        minutes, days = TIMEFRAMES[self.tf.get()]
        def worker() -> None:
            try:
                candles = self.fetcher(row, timeframe_minutes=minutes, lookback_days=days)
                result, error = self.analyzer(candles, timeframe_minutes=minutes), None
            except Exception as exc:
                result, error = None, f"{type(exc).__name__}: {str(exc)[:160]}"
            try:
                self.window.after(0, lambda: self._apply(result, error, generation))
            except tk.TclError:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _apply(self, result: dict[str, Any] | None, error: str | None, generation: int) -> None:
        if not self.window.winfo_exists() or generation != self._request_generation:
            return
        self.busy = False
        self.refresh.configure(state="normal", text="↻ Refresh")
        self.analysis = result if not error and result and result.get("available") else None
        self._hover_index = None
        if error:
            self.status.set(f"Gagal mengambil candle: {error}")
            self.detail.set("Data candle tidak tersedia.")
        elif self.analysis:
            self.status.set(f"{self.analysis.get('candles_count', 0)} candle tertutup · {self.tf.get()}")
            self.signal.set(f"{self.analysis.get('signal', 'WAIT')} · {self.analysis.get('signal_reason', '')}")
            self.detail.set(self._detail_text(self.analysis.get("candles", [])[-1])
                            if self.analysis.get("candles") else "Data OHLCV belum tersedia.")
        else:
            self.status.set("Belum ada candle tertutup yang valid.")
            self.signal.set("NO DATA")
            self.detail.set("Data OHLCV belum tersedia.")
        self._draw()

    @staticmethod
    def _price(value: Any) -> str:
        """Format chart prices/volume as grouped decimals, never scientific notation."""
        try:
            numeric = float(value)
            if not math.isfinite(numeric):
                return "—"
            if numeric == 0:
                return "0"
            magnitude = abs(numeric)
            if magnitude >= 1_000:
                decimals = 0
            elif magnitude >= 1:
                decimals = 2
            else:
                # Preserve useful precision for low-priced IDR pairs without
                # allowing float repr to switch to scientific notation.
                decimals = min(12, max(2, 8 - math.floor(math.log10(magnitude))))
            rendered = f"{numeric:,.{decimals}f}"
            if "." in rendered:
                whole, fraction = rendered.split(".", 1)
                fraction = fraction.rstrip("0")
                rendered = whole if not fraction else whole + "." + fraction
            return rendered
        except (TypeError, ValueError, OverflowError):
            return "—"

    @staticmethod
    def _detail_text(row: dict[str, Any]) -> str:
        """Format the selected candle's timestamp and OHLCV values for the detail strip."""
        stamp = datetime.fromtimestamp(int(row["time"]), WIB).strftime("%d-%m-%Y %H:%M WIB")
        open_price = float(row["open"])
        close_price = float(row["close"])
        change = (close_price / open_price - 1) * 100 if open_price else 0.0
        return (
            f"{stamp}\n"
            f"OPEN  {CandleChartWindow._price(open_price)}    "
            f"HIGH  {CandleChartWindow._price(row['high'])}    "
            f"LOW  {CandleChartWindow._price(row['low'])}    "
            f"CLOSE  {CandleChartWindow._price(close_price)}    "
            f"CHANGE  {change:+.2f}%    "
            f"VOLUME  {CandleChartWindow._price(row.get('volume', 0))}"
        )

    def _on_motion(self, event: tk.Event) -> None:
        if not self._plot_rows or not self._plot_geometry:
            return
        left, right, _top, _price_bottom, _volume_top, _bottom = self._plot_geometry
        if event.x < left or event.x > right:
            return
        slot = (right - left) / len(self._plot_rows)
        index = max(0, min(len(self._plot_rows) - 1, int((event.x - left) / slot)))
        self._hover_index = index
        row = self._plot_rows[index]
        self.detail.set(self._detail_text(row))
        self._draw()

    def _on_leave(self, _event: tk.Event) -> None:
        self._hover_index = None
        if self._plot_rows:
            self.detail.set(self._detail_text(self._plot_rows[-1]))
        else:
            self.detail.set("Menunggu data OHLCV INDODAX…")
        self._draw()

    def _draw(self) -> None:
        c = self.canvas
        c.delete("all")
        if not self.analysis:
            c.create_text(22, 22, anchor="nw", fill=MUTED, text="Chart akan tampil setelah data candle tersedia.")
            return
        rows = self.analysis.get("candles", [])[-120:]
        self._plot_rows = rows
        if not rows:
            return
        w, h = max(320, c.winfo_width()), max(240, c.winfo_height())
        left, right, top = 72, w - 22, 30
        price_bottom, volume_top, bottom = h * .70, h * .77, h - 32
        self._plot_geometry = (left, right, top, price_bottom, volume_top, bottom)
        values = [float(r[k]) for r in rows for k in ("high", "low", "ema9", "vwap") if r.get(k) is not None]
        if not values:
            return
        lo, hi = min(values), max(values)
        pad = max(hi - lo, abs(hi) * .002, 1e-9) * .08
        lo, hi = lo - pad, hi + pad
        def y(v: float) -> float:
            return price_bottom - (v - lo) / (hi - lo) * (price_bottom - top)
        for i in range(5):
            value = lo + (hi - lo) * i / 4
            yy = y(value)
            c.create_line(left, yy, right, yy, fill=BORDER)
            c.create_text(left - 7, yy, text=self._price(value), fill=MUTED, anchor="e", font=("Segoe UI", 8))
        c.create_line(left, volume_top - 5, right, volume_top - 5, fill=BORDER)
        c.create_text(left - 7, volume_top + 3, text="VOL", fill=MUTED, anchor="e", font=("Segoe UI", 8))
        slot = (right - left) / len(rows)
        body = max(2, min(10, slot * .62))
        max_volume = max((float(r.get("volume") or 0) for r in rows), default=0) or 1
        for i, r in enumerate(rows):
            x = left + (i + .5) * slot
            op, cl = float(r["open"]), float(r["close"])
            color = GREEN if cl >= op else RED
            c.create_line(x, y(float(r["high"])), x, y(float(r["low"])), fill=color)
            c.create_rectangle(x-body/2, min(y(op), y(cl)), x+body/2,
                               max(y(op), y(cl)) + (1 if op == cl else 0), fill=color, outline=color)
            volume = max(0.0, float(r.get("volume") or 0))
            volume_y = bottom - (volume / max_volume) * (bottom - volume_top)
            c.create_rectangle(x-body/2, volume_y, x+body/2, bottom,
                               fill=color, outline=color)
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
        if self._hover_index is not None and self._hover_index < len(rows):
            x = left + (self._hover_index + .5) * slot
            c.create_line(x, top, x, bottom, fill=TEXT, dash=(3, 3), width=1)
            c.create_rectangle(x-body/2-2, top, x+body/2+2, price_bottom,
                               outline=TEXT, width=1)
        last = rows[-1]
        c.create_text(right, top - 10, anchor="ne", fill=TEXT, font=("Segoe UI", 9, "bold"),
                      text=f"Close {self._price(last['close'])}   EMA9 {self._price(last.get('ema9'))}   VWAP {self._price(last.get('vwap'))}")

"""Native, interactive INDODAX candle chart for the Market Radar desktop UI."""
from __future__ import annotations

import json
import math
import os
import sys
import threading
import tkinter as tk
from datetime import datetime, timezone, timedelta
from typing import Any, Callable

import customtkinter as ctk

TIMEFRAMES = {"1m": (1, 2), "15m": (15, 14), "30m": (30, 28), "1H": (60, 5),
              "4H": (240, 20), "1D": (1440, 90), "3D": (4320, 180), "1W": (10080, 365)}
BG, PANEL, BORDER = "#0c111b", "#141d2b", "#29364a"
TEXT, MUTED, GREEN, RED, BLUE, YELLOW = "#e6edf7", "#93a4bb", "#47d7a0", "#ff737e", "#77b6ff", "#f1c66d"
PURPLE, GRID = "#b48cff", "#202c3d"
WIB = timezone(timedelta(hours=7), name="WIB")


class CandleChartWindow:
    """Interactive native Tk canvas chart: pan/zoom, editable drawings and EMA9/VWAP."""

    def __init__(self, parent: tk.Misc, symbol: str, row: dict[str, Any],
                 fetcher: Callable[..., list[dict[str, Any]]],
                 analyzer: Callable[..., dict[str, Any]], *, embedded: bool = False) -> None:
        self.symbol, self.row = symbol, dict(row)
        self.fetcher, self.analyzer, self.embedded = fetcher, analyzer, embedded
        if embedded:
            self.window = ctk.CTkFrame(parent, fg_color=BG, corner_radius=0)
            self.window.pack(fill="both", expand=True)
        else:
            self.window = ctk.CTkToplevel(parent)
            self.window.title(f"Market Radar · {symbol}/IDR Candles")
            self.window.geometry("1180x820")
            self.window.minsize(900, 650)
            self.window.configure(fg_color=BG)
            self.window.transient(parent)

        self.busy = False
        self.analysis: dict[str, Any] | None = None
        self._request_generation = 0
        self._plot_rows: list[dict[str, Any]] = []
        self._visible_start = 0
        self._visible_count = 100
        self._price_min: float | None = None
        self._price_max: float | None = None
        self._plot_geometry: tuple[float, float, float, float, float, float] | None = None
        self._hover_index: int | None = None
        self._hover_y: float | None = None
        self._tool = "select"
        self._pending_point: tuple[int, float] | None = None
        self._drawings: list[dict[str, Any]] = []
        self._undo: list[list[dict[str, Any]]] = []
        self._redo: list[list[dict[str, Any]]] = []
        self._drag: dict[str, Any] | None = None
        self._auto_refresh_ms = 30_000
        self._auto_refresh_id: str | None = None
        self._build()
        if not self.embedded:
            self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.load()
        self._schedule_auto_refresh()

    def _build(self) -> None:
        # Compact native shell; WebView2 is an optional child widget, never a browser window.
        header = ctk.CTkFrame(self.window, fg_color="transparent")
        self.native_header = header
        header.pack(fill="x", padx=8, pady=(5, 3))
        self.title_label = ctk.CTkLabel(header, text=f"{self.symbol} / IDR",
                                        font=("Segoe UI", 18, "bold"), text_color=TEXT)
        self.title_label.pack(side="left")
        self.signal = tk.StringVar(value="Menunggu candle…")
        ctk.CTkLabel(header, textvariable=self.signal, text_color=YELLOW,
                     font=("Segoe UI", 10, "bold")).pack(side="left", padx=12)

        bar = ctk.CTkFrame(self.window, fg_color=PANEL, corner_radius=6)
        self.native_bar = bar
        bar.pack(fill="x", padx=8, pady=(0, 3))
        self.tf = tk.StringVar(value="1H")
        ctk.CTkLabel(bar, text="TF", text_color=MUTED).pack(side="left", padx=(8, 3), pady=4)
        ctk.CTkOptionMenu(bar, variable=self.tf, values=list(TIMEFRAMES),
                          command=self._on_timeframe_change, width=74, height=27).pack(side="left", padx=3, pady=3)
        self.refresh = ctk.CTkButton(bar, text="↻", command=self.load, width=34, height=27)
        self.refresh.pack(side="left", padx=3, pady=3)
        ctk.CTkLabel(bar, text="● LIVE · 30s", text_color=GREEN,
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=6)
        self.status = tk.StringVar(value="Closed candles · INDODAX")
        ctk.CTkLabel(bar, textvariable=self.status, text_color=MUTED,
                     font=("Segoe UI", 9)).pack(side="right", padx=8)

        self.tools = ctk.CTkFrame(self.window, fg_color=PANEL, corner_radius=6)
        self.tools.pack(fill="x", padx=8, pady=(0, 4))
        self._tool_buttons: dict[str, ctk.CTkButton] = {}
        for key, label in (("select", "↖ Select"), ("trend", "╱ Trendline"),
                           ("ray", "↗ Ray"), ("horizontal", "― H-Line"),
                           ("vertical", "│ V-Line"), ("fib", "Fib")):
            button = ctk.CTkButton(self.tools, text=label, width=83 if key != "horizontal" else 78,
                                   height=27, fg_color="#244d76" if key == "select" else "#202d40",
                                   hover_color="#31577c", command=lambda name=key: self._set_tool(name))
            button.pack(side="left", padx=(4, 0), pady=3)
            self._tool_buttons[key] = button
        ctk.CTkFrame(self.tools, width=1, height=20, fg_color=BORDER).pack(side="left", padx=6)
        ctk.CTkButton(self.tools, text="＋", width=30, height=27, command=lambda: self._zoom(0.8)).pack(side="left", padx=2)
        ctk.CTkButton(self.tools, text="－", width=30, height=27, command=lambda: self._zoom(1.25)).pack(side="left", padx=2)
        ctk.CTkButton(self.tools, text="Fit", width=40, height=27, command=self._fit).pack(side="left", padx=2)
        ctk.CTkButton(self.tools, text="Undo", width=48, height=27, command=self._undo_drawing).pack(side="left", padx=(7, 2))
        ctk.CTkButton(self.tools, text="Redo", width=48, height=27, command=self._redo_drawing).pack(side="left", padx=2)
        ctk.CTkButton(self.tools, text="Delete", width=52, height=27, command=self._delete_selected).pack(side="left", padx=2)
        ctk.CTkButton(self.tools, text="Clear", width=48, height=27, command=self._clear_drawings).pack(side="left", padx=2)
        self.show_ema9 = tk.BooleanVar(value=True)
        self.show_vwap = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(self.tools, text="EMA 9", variable=self.show_ema9, width=64,
                        command=self._draw, checkbox_width=14, checkbox_height=14).pack(side="left", padx=(8, 2))
        ctk.CTkCheckBox(self.tools, text="VWAP", variable=self.show_vwap, width=64,
                        command=self._draw, checkbox_width=14, checkbox_height=14).pack(side="left", padx=2)
        self._tool_status = tk.StringVar(value="Select · drag to pan · scroll to zoom")
        ctk.CTkLabel(self.tools, textvariable=self._tool_status, text_color=MUTED,
                     font=("Segoe UI", 9)).pack(side="right", padx=8)

        self.detail = tk.StringVar(value="Menunggu data OHLCV INDODAX…")
        self.detail_panel = ctk.CTkFrame(self.window, fg_color="#1b2d42", corner_radius=5)
        self.detail_panel.pack(fill="x", padx=8, pady=(0, 4))
        ctk.CTkLabel(self.detail_panel, textvariable=self.detail, text_color="#ffffff",
                     font=("Consolas", 10, "bold"), anchor="w").pack(fill="x", padx=9, pady=5)

        self.chart_panel = ctk.CTkFrame(self.window, fg_color=PANEL, corner_radius=5)
        self.chart_panel.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.canvas = tk.Canvas(self.chart_panel, background=PANEL, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True, padx=2, pady=2)
        self.canvas.bind("<Configure>", lambda _e: self._draw())
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self._zoom_at(e.x, 0.8))
        self.canvas.bind("<Button-5>", lambda e: self._zoom_at(e.x, 1.25))

        self.webview = None
        self._webview_ready = False
        self._webview_page_loaded = False
        self._webview_error: str | None = None
        if sys.platform == "win32":
            try:
                from pathlib import Path
                from tkwry import WebView

                web_root = Path(__file__).resolve().parent / "chart_web"
                local_app_data = Path(
                    os.environ.get(
                        "LOCALAPPDATA",
                        str(Path.home() / "AppData" / "Local"),
                    )
                )
                webview_data = local_app_data / "MarketRadar" / "WebView2"
                webview_data.mkdir(parents=True, exist_ok=True)
                if (web_root / "index.html").is_file():
                    self.webview = WebView(
                        self.chart_panel,
                        app=str(web_root),
                        user_data_dir=str(webview_data),
                        focused=True,
                        csp=("default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
                             "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                             "font-src 'self' data:; connect-src 'self'; object-src 'none'; "
                             "base-uri 'self'; frame-ancestors 'none'"),
                        on_page_load=self._on_webview_page_load,
                        default_context_menus=False,
                        hotkeys_zoom=False,
                        open_external=False,
                        background_color=(15, 23, 36, 255),
                    )
                    self.webview.pack(fill="both", expand=True)
                    self.chart_panel.bind("<Configure>", self._on_chart_panel_configure, add="+")
                    self.webview.bind("<<WebViewReady>>", self._on_webview_ready)
                    self.webview.when_failed(self._on_webview_failed)

                    @self.webview.rpc("chart_engine_failed")
                    def _chart_engine_failed(message: str) -> None:
                        self._on_webview_failed(RuntimeError(message))

                    @self.webview.rpc("chart_ready")
                    def _chart_ready() -> dict[str, bool]:
                        # This explicit handshake is authoritative; tkwry does not
                        # expose the WebView2 chrome.webview.postMessage bridge.
                        self._webview_ready = True
                        self._webview_page_loaded = True
                        try:
                            self.window.after_idle(self._send_chart_snapshot)
                        except tk.TclError:
                            self._send_chart_snapshot()
                        return {"ok": True}
                    
                    @self.webview.rpc("refresh_chart")
                    def _refresh_chart() -> dict[str, bool]:
                        try:
                            self.window.after(0, self.load)
                        except tk.TclError:
                            pass
                        return {"ok": True}

                    @self.webview.rpc("set_timeframe")
                    def _set_chart_timeframe(timeframe: str) -> dict[str, bool]:
                        def apply_timeframe() -> None:
                            if timeframe not in TIMEFRAMES or timeframe == self.tf.get():
                                return
                            self.tf.set(timeframe)
                            self._on_timeframe_change(timeframe)
                        try:
                            self.window.after(0, apply_timeframe)
                        except tk.TclError:
                            pass
                        return {"ok": True}
                    # Embedded chart owns its own header and drawing toolbar; hide the
                    # duplicate native Tk controls while the embedded chart is active.
                    self._hide_native_controls()
                    self.status.set("Menyiapkan chart tertanam…")
            except ImportError:
                self.status.set("Native chart · WebView2 belum dipasang")
            except Exception as exc:
                self._webview_error = f"{type(exc).__name__}: {str(exc)[:120]}"
                self.status.set("WebView2 tidak tersedia · memakai chart native")

    def _on_chart_panel_configure(self, _event=None) -> None:
        # tkwry normally tracks Configure automatically. Because the native
        # controls are packed away after WebView creation, explicitly resync
        # the child HWND after Tk has completed the new layout.
        try:
            self.window.after_idle(self._sync_webview_bounds)
        except tk.TclError:
            pass

    def _sync_webview_bounds(self) -> None:
        webview = self.webview
        if webview is None:
            return
        try:
            sync = getattr(webview, "sync_bounds", None)
            if callable(sync):
                sync()
        except Exception:
            pass

    def _hide_native_controls(self) -> None:
        """Keep only the embedded TradingView chart controls visible while WebView2 is active."""
        for widget in (
            self.native_header, self.native_bar, self.tools,
            self.detail_panel, self.canvas,
        ):
            try:
                widget.pack_forget()
            except (tk.TclError, AttributeError):
                pass

    def _on_webview_ready(self, _event=None) -> None:
        self._webview_ready = True
        self._hide_native_controls()
        self._sync_webview_bounds()
        self.status.set("TradingView Lightweight Charts · INDODAX")
        self._send_chart_snapshot()
        # tkwry defers focused=True until WebView2 is ready. Re-assert focus
        # after Tk has completed the layout changes that hide the native chart.
        try:
            self.window.after(120, self._focus_webview)
        except tk.TclError:
            pass

    def _focus_webview(self) -> None:
        if self.webview is None:
            return
        try:
            self._sync_webview_bounds()
            self.webview.focus()
        except Exception:
            pass

    def _on_webview_page_load(self, event, _url: str) -> None:
        try:
            from tkwry import PageLoadEvent
            if event == PageLoadEvent.Finished:
                self._webview_page_loaded = True
                self._hide_native_controls()
                self._sync_webview_bounds()
                self._send_chart_snapshot()
        except Exception:
            pass

    def _on_webview_failed(self, error: Exception) -> None:
        self._webview_error = f"{type(error).__name__}: {str(error)[:140]}"
        self._webview_ready = False
        self._webview_page_loaded = False
        if self.webview is not None:
            try:
                self.webview.destroy()
            except Exception:
                pass
            self.webview = None
        try:
            self.native_header.pack(fill="x", padx=8, pady=(5, 3))
            self.native_bar.pack(fill="x", padx=8, pady=(0, 3))
            self.tools.pack(fill="x", padx=8, pady=(0, 4), before=self.chart_panel)
            self.detail_panel.pack(fill="x", padx=8, pady=(0, 4), before=self.chart_panel)
            self.canvas.pack(fill="both", expand=True, padx=2, pady=2)
            self.status.set("WebView2 gagal · chart native aktif")
            self._draw()
        except tk.TclError:
            pass

    def _send_chart_snapshot(self) -> None:
        # eval_js is the Python → JavaScript data path; it does not depend on
        # the optional JavaScript → Python RPC bridge being injected. The JS
        # receiver is retried briefly in case the page is still initializing.
        if not self.webview or not self.analysis:
            return
        minutes, _days = TIMEFRAMES[self.tf.get()]
        if minutes < 60:
            period = {"span": minutes, "type": "minute"}
        elif minutes < 1440:
            period = {"span": minutes // 60, "type": "hour"}
        elif minutes < 10080:
            period = {"span": minutes // 1440, "type": "day"}
        else:
            period = {"span": minutes // 10080, "type": "week"}
        payload = {
            "symbol": self.symbol,
            "timeframe": self.tf.get(),
            "period": period,
            "signal": self.analysis.get("signal", "WAIT") if self.analysis else "WAIT",
            "signal_reason": self.analysis.get("signal_reason", "") if self.analysis else "",
            "status": (
                f"{self.analysis.get('candles_count', 0)} candle tertutup · {self.tf.get()}"
                if self.analysis else self.status.get()
            ),
            "error": self.status.get() if not self.analysis and self.status.get().startswith("Gagal mengambil candle:") else "",
            "candles": self.analysis.get("candles", []) if self.analysis else [],
        }
        try:
            encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            self.webview.eval_js(
                "(() => { const payload = " + encoded + "; "
                "let attempts = 0; const deliver = () => { "
                "if (typeof window.marketRadarUpdate === 'function') { "
                "window.marketRadarUpdate(payload); return; } "
                "if (++attempts < 20) window.setTimeout(deliver, 250); "
                "}; deliver(); })();"
            )
        except Exception as exc:
            self.status.set(f"Gagal mengirim data ke chart: {type(exc).__name__}")

    def _schedule_auto_refresh(self) -> None:
        try:
            if self.window.winfo_exists():
                self._auto_refresh_id = self.window.after(self._auto_refresh_ms, self._auto_refresh)
        except tk.TclError:
            self._auto_refresh_id = None

    def _auto_refresh(self) -> None:
        self._auto_refresh_id = None
        try:
            if self.window.winfo_exists():
                self.load()
                self._schedule_auto_refresh()
        except tk.TclError:
            self._auto_refresh_id = None

    def close(self) -> None:
        if self.webview is not None:
            try:
                self.webview.destroy()
            except Exception:
                pass
            self.webview = None
        if self._auto_refresh_id is not None:
            try:
                self.window.after_cancel(self._auto_refresh_id)
            except tk.TclError:
                pass
            self._auto_refresh_id = None
        if not self.embedded:
            try:
                self.window.destroy()
            except tk.TclError:
                pass

    def set_asset(self, symbol: str, row: dict[str, Any]) -> None:
        if symbol == self.symbol and row == self.row:
            return
        self.symbol, self.row = symbol, dict(row)
        self.title_label.configure(text=f"{symbol} / IDR")
        self.signal.set("Memuat aset…")
        self._drawings.clear()
        self._undo.clear()
        self._redo.clear()
        self._pending_point = None
        self._plot_rows = []
        self._plot_geometry = None
        self.analysis = None
        self._visible_start = 0
        self._visible_count = 100
        self._price_min = self._price_max = None
        self.detail.set("Memuat data candle aset baru…")
        self._draw()
        self._request_generation += 1
        self.busy = False
        self.load()

    def _on_timeframe_change(self, _value: str) -> None:
        # Drawing anchors are tied to candle indices; clear them when candle spacing changes.
        self._drawings.clear()
        self._undo.clear()
        self._redo.clear()
        self._pending_point = None
        self._visible_start = 0
        self._visible_count = 100
        self._price_min = self._price_max = None
        self._plot_rows = []
        self._plot_geometry = None
        self.analysis = None
        self.detail.set("Memuat timeframe…")
        self.status.set(f"Mengambil candle {self.tf.get()} dari INDODAX…")
        self._draw()
        # Clear the previous timeframe directly. Do not send an empty data
        # snapshot through marketRadarUpdate while the WebView is handling RPC;
        # keep the normal snapshot path reserved for completed analysis data.
        if self.webview is not None:
            try:
                context = json.dumps({"symbol": self.symbol, "timeframe": self.tf.get()}, ensure_ascii=False)
                self.webview.eval_js("if (typeof window.marketRadarClear === 'function') window.marketRadarClear(" + context + ");")
            except Exception as exc:
                self.status.set(f"Gagal membersihkan chart: {type(exc).__name__}")
        # Invalidate an older in-flight timeframe request before starting the new one.
        self._request_generation += 1
        self.busy = False
        self.load()

    def load(self) -> None:
        if self.busy or not self.window.winfo_exists():
            return
        self.busy = True
        self._request_generation += 1
        generation = self._request_generation
        row = dict(self.row)
        self.refresh.configure(state="disabled", text="…")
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
        self.refresh.configure(state="normal", text="↻")
        self.analysis = result if not error and result and result.get("available") else None
        if error:
            self._plot_rows = []
            self.status.set(f"Gagal mengambil candle: {error}")
            self.detail.set("Data candle tidak tersedia.")
        elif self.analysis:
            self.status.set(f"{self.analysis.get('candles_count', 0)} candle tertutup · {self.tf.get()}")
            self.signal.set(f"{self.analysis.get('signal', 'WAIT')} · {self.analysis.get('signal_reason', '')}")
            candles = self.analysis.get("candles", [])
            self.detail.set(self._detail_text(candles[-1]) if candles else "Data OHLCV belum tersedia.")
            if candles:
                self._plot_rows = list(candles)
                if not self._visible_start or not self._plot_geometry:
                    self._fit()
                else:
                    self._visible_start = min(self._visible_start, max(0, len(candles) - 10))
        else:
            self._plot_rows = []
            self.status.set("Belum ada candle tertutup yang valid.")
            self.signal.set("NO DATA")
            self.detail.set("Data OHLCV belum tersedia.")
        self._draw()
        # Send data only when a fetch has completed. _draw() can be triggered
        # repeatedly by Tk resize/configure events; it must never reload WebView2.
        if self.webview is not None and self.analysis:
            self._send_chart_snapshot()

    @staticmethod
    def _price(value: Any) -> str:
        try:
            numeric = float(value)
            if not math.isfinite(numeric):
                return "—"
            if numeric == 0:
                return "0"
            magnitude = abs(numeric)
            decimals = 0 if magnitude >= 1_000 else 2 if magnitude >= 1 else min(12, max(2, 8 - math.floor(math.log10(magnitude))))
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
        stamp = datetime.fromtimestamp(int(row["time"]), WIB).strftime("%d-%m-%Y %H:%M WIB")
        open_price, close_price = float(row["open"]), float(row["close"])
        change = (close_price / open_price - 1) * 100 if open_price else 0.0
        return (
            f"{stamp}\n"
            f"OPEN  {CandleChartWindow._price(open_price)}    "
            f"HIGH  {CandleChartWindow._price(row['high'])}    "
            f"LOW  {CandleChartWindow._price(row['low'])}    "
            f"CLOSE  {CandleChartWindow._price(close_price)}    "
            f"CHANGE  {change:+.2f}%    "
            f"VOLUME  {CandleChartWindow._price(row.get('volume', 0))}    "
            f"EMA 9  {CandleChartWindow._price(row.get('ema9'))}    "
            f"VWAP  {CandleChartWindow._price(row.get('vwap'))}"
        )

    def _set_tool(self, tool: str) -> None:
        self._tool = tool
        self._pending_point = None
        for key, button in self._tool_buttons.items():
            button.configure(fg_color="#244d76" if key == tool else "#202d40")
        instructions = {
            "select": "Select · drag chart to pan · drag a drawing handle to edit",
            "trend": "Trendline · click two anchor points",
            "ray": "Ray · click two anchor points",
            "horizontal": "Horizontal line · click a price level",
            "vertical": "Vertical line · click a time",
            "fib": "Fibonacci · click swing low and swing high"
        }
        self._tool_status.set(instructions[tool])
        self.canvas.configure(cursor="crosshair" if tool == "select" else "tcross")

    def _snapshot_drawings(self) -> None:
        self._undo.append([dict(item) for item in self._drawings])
        self._undo = self._undo[-50:]
        self._redo.clear()

    def _undo_drawing(self) -> None:
        if self._undo:
            self._redo.append([dict(item) for item in self._drawings])
            self._drawings = self._undo.pop()
            self._draw()

    def _redo_drawing(self) -> None:
        if self._redo:
            self._undo.append([dict(item) for item in self._drawings])
            self._drawings = self._redo.pop()
            self._draw()

    def _clear_drawings(self) -> None:
        if self._drawings:
            self._snapshot_drawings()
            self._drawings.clear()
            self._draw()

    def _delete_selected(self) -> None:
        selected = next((i for i, item in enumerate(self._drawings) if item.get("selected")), None)
        if selected is not None:
            self._snapshot_drawings()
            self._drawings.pop(selected)
            self._draw()

    def _fit(self) -> None:
        if not self._plot_rows:
            return
        self._visible_count = min(len(self._plot_rows), 100)
        self._visible_start = max(0, len(self._plot_rows) - self._visible_count)
        self._price_min = self._price_max = None
        self._draw()

    def _zoom(self, factor: float) -> None:
        self._zoom_at(self.canvas.winfo_width() / 2, factor)

    def _zoom_at(self, x: int, factor: float) -> None:
        if not self._plot_rows:
            return
        left, right, *_ = self._plot_geometry or (70, self.canvas.winfo_width() - 70, 0, 0, 0, 0)
        old_count = self._visible_count
        minimum_count = min(12, len(self._plot_rows))
        new_count = min(len(self._plot_rows), max(minimum_count, int(old_count * factor)))
        anchor_fraction = max(0.0, min(1.0, (x - left) / max(1, right - left)))
        anchor_index = self._visible_start + anchor_fraction * old_count
        self._visible_count = new_count
        self._visible_start = max(0, min(len(self._plot_rows) - new_count,
                                         int(anchor_index - anchor_fraction * new_count)))
        self._price_min = self._price_max = None
        self._draw()

    def _on_wheel(self, event: tk.Event) -> None:
        self._zoom_at(event.x, 0.8 if event.delta > 0 else 1.25)

    def _point_to_data(self, x: float, y: float) -> tuple[int, float] | None:
        if not self._plot_geometry or not self._plot_rows:
            return None
        left, right, top, price_bottom, _, _ = self._plot_geometry
        if x < left or x > right or y < top or y > price_bottom:
            return None
        index = int(self._visible_start + (x - left) / max(1, right - left) * self._visible_count)
        index = max(0, min(len(self._plot_rows) - 1, index))
        lo, hi = self._price_bounds()
        price = hi - (y - top) / max(1, price_bottom - top) * (hi - lo)
        return index, price

    def _on_press(self, event: tk.Event) -> None:
        if self._plot_geometry:
            left, right, top, price_bottom, _, _ = self._plot_geometry
            if event.x >= right and top <= event.y <= price_bottom:
                lo, hi = self._price_bounds()
                self._drag = {"mode": "price_scale", "y": event.y, "lo": lo, "hi": hi}
                return
        point = self._point_to_data(event.x, event.y)
        if point is None:
            return
        index, price = point
        if self._tool != "select":
            if self._tool in {"horizontal", "vertical"}:
                self._snapshot_drawings()
                self._drawings.append({"type": self._tool, "a": (index, price), "selected": True})
                self._draw()
            elif self._pending_point is None:
                self._pending_point = point
                self._tool_status.set("Pilih titik kedua…")
            else:
                self._snapshot_drawings()
                kind = "fib" if self._tool == "fib" else self._tool
                self._drawings.append({"type": kind, "a": self._pending_point, "b": point, "selected": True})
                self._pending_point = None
                self._draw()
            return
        handle = self._nearest_handle(event.x, event.y)
        if handle:
            drawing_index, endpoint = handle
            self._snapshot_drawings()
            self._drag = {"mode": "handle", "drawing": drawing_index, "endpoint": endpoint}
        else:
            hit = self._hit_test_drawing(event.x, event.y)
            for item in self._drawings:
                item["selected"] = False
            if hit is not None:
                self._snapshot_drawings()
                self._drawings[hit]["selected"] = True
                self._drag = {"mode": "move", "drawing": hit, "last": point}
            else:
                self._drag = {"mode": "pan", "x": event.x, "start": self._visible_start}
            self._draw()

    def _on_drag(self, event: tk.Event) -> None:
        if not self._drag or not self._plot_geometry:
            return
        if self._drag["mode"] == "price_scale":
            _left, _right, top, price_bottom, *_ = self._plot_geometry
            height = max(1, price_bottom - top)
            factor = math.exp(max(-3.0, min(3.0, (event.y - self._drag["y"]) / height * 3.0)))
            center = (self._drag["lo"] + self._drag["hi"]) / 2
            half = (self._drag["hi"] - self._drag["lo"]) * factor / 2
            self._price_min, self._price_max = center - half, center + half
            self._draw()
        elif self._drag["mode"] == "pan":
            left, right, *_ = self._plot_geometry
            delta = int((self._drag["x"] - event.x) / max(1, right - left) * self._visible_count)
            self._visible_start = max(0, min(max(0, len(self._plot_rows) - self._visible_count),
                                             self._drag["start"] + delta))
            self._draw()
        elif self._drag["mode"] == "handle":
            point = self._point_to_data(event.x, event.y)
            if point:
                drawing = self._drawings[self._drag["drawing"]]
                drawing[self._drag["endpoint"]] = point
                self._draw()
        elif self._drag["mode"] == "move":
            point = self._point_to_data(event.x, event.y)
            if point:
                drawing = self._drawings[self._drag["drawing"]]
                previous = self._drag["last"]
                di, dp = point[0] - previous[0], point[1] - previous[1]
                for endpoint in ("a", "b"):
                    value = drawing.get(endpoint)
                    if value:
                        drawing[endpoint] = (max(0, min(len(self._plot_rows)-1, value[0] + di)), value[1] + dp)
                self._drag["last"] = point
                self._draw()

    def _on_release(self, _event: tk.Event) -> None:
        self._drag = None

    def _on_double_click(self, event: tk.Event) -> None:
        if self._plot_geometry and event.x >= self._plot_geometry[1]:
            self._price_min = self._price_max = None
            self._draw()

    def _on_right_click(self, event: tk.Event) -> None:
        hit = self._hit_test_drawing(event.x, event.y)
        if hit is not None:
            self._snapshot_drawings()
            self._drawings.pop(hit)
            self._draw()

    def _hit_test_drawing(self, x: float, y: float, tolerance: float = 9) -> int | None:
        for i in range(len(self._drawings) - 1, -1, -1):
            item = self._drawings[i]
            a, b = item.get("a"), item.get("b")
            if not a:
                continue
            ax, ay = self._data_to_point(a)
            if item["type"] == "horizontal":
                distance = abs(y - ay)
            elif item["type"] == "vertical":
                distance = abs(x - ax)
            elif b:
                bx, by = self._data_to_point(b)
                if item["type"] == "fib":
                    distances = [abs(y - (ay + (by-ay)*ratio))
                                 for ratio in (0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0)]
                    distance = min(distances)
                else:
                    dx, dy = bx-ax, by-ay
                    length2 = dx*dx + dy*dy
                    t = 0 if length2 == 0 else max(0, min(1, ((x-ax)*dx+(y-ay)*dy)/length2))
                    distance = math.hypot(x-(ax+t*dx), y-(ay+t*dy))
            else:
                continue
            if distance <= tolerance:
                return i
        return None

    def _nearest_handle(self, x: float, y: float, tolerance: float = 10) -> tuple[int, str] | None:
        best = None
        for i, item in enumerate(self._drawings):
            for endpoint in ("a", "b"):
                point = item.get(endpoint)
                if point is None:
                    continue
                px, py = self._data_to_point(point)
                distance = math.hypot(px - x, py - y)
                if distance <= tolerance and (best is None or distance < best[0]):
                    best = (distance, i, endpoint)
        return (best[1], best[2]) if best else None

    def _data_to_point(self, point: tuple[int, float]) -> tuple[float, float]:
        left, right, top, price_bottom, _, _ = self._plot_geometry
        index, price = point
        x = left + ((index - self._visible_start) + 0.5) / max(1, self._visible_count) * (right - left)
        lo, hi = self._price_bounds()
        y = price_bottom - (price - lo) / max(1e-12, hi - lo) * (price_bottom - top)
        return x, y

    def _price_bounds(self) -> tuple[float, float]:
        if self._price_min is not None and self._price_max is not None:
            return self._price_min, self._price_max
        start = self._visible_start
        rows = self._plot_rows[start:start + self._visible_count]
        values = [float(row[key]) for row in rows for key in ("high", "low", "ema9", "vwap")
                  if row.get(key) is not None]
        if not values:
            return 0.0, 1.0
        lo, hi = min(values), max(values)
        pad = max(hi - lo, abs(hi) * 0.002, 1e-9) * 0.08
        return lo - pad, hi + pad

    def _on_motion(self, event: tk.Event) -> None:
        point = self._point_to_data(event.x, event.y)
        if point and self._tool == "select" and not self._drag:
            self._hover_index = point[0]
            self._hover_y = event.y
            self.detail.set(self._detail_text(self._plot_rows[point[0]]))
            self._draw()

    def _on_leave(self, _event: tk.Event) -> None:
        self._hover_index = None
        self._hover_y = None
        if self._plot_rows:
            self.detail.set(self._detail_text(self._plot_rows[-1]))
        self._draw()

    def _draw(self) -> None:
        if self.webview is not None:
            # The embedded chart has its own renderer. Tk redraws are layout
            # events only and must not clear/reload its data or interrupt input.
            return
        c = self.canvas
        c.delete("all")
        if not self.analysis or not self._plot_rows:
            c.create_text(14, 14, anchor="nw", fill=MUTED,
                          text="Chart akan tampil setelah data candle INDODAX tersedia.")
            return
        rows = self._plot_rows
        w, h = max(320, c.winfo_width()), max(300, c.winfo_height())
        left, right, top = 76, w - 72, 14
        price_bottom, volume_top, bottom = h * .77, h * .81, h - 25
        self._plot_geometry = (left, right, top, price_bottom, volume_top, bottom)
        visible = rows[self._visible_start:self._visible_start + self._visible_count]
        if not visible:
            return
        lo, hi = self._price_bounds()
        def y(value: float) -> float:
            return price_bottom - (value - lo) / max(1e-12, hi - lo) * (price_bottom - top)
        for i in range(6):
            value = lo + (hi - lo) * i / 5
            yy = y(value)
            c.create_line(left, yy, right, yy, fill=GRID)
            c.create_text(right + 8, yy, text=self._price(value), fill=MUTED,
                          anchor="w", font=("Segoe UI", 8))
        c.create_line(left, volume_top - 5, right, volume_top - 5, fill=BORDER)
        c.create_text(left - 8, volume_top + 2, text="VOL", fill=MUTED, anchor="e", font=("Segoe UI", 8))
        slot = (right - left) / max(1, self._visible_count)
        body = max(2, min(14, slot * 0.62))
        max_volume = max((float(r.get("volume") or 0) for r in visible), default=0) or 1
        for local_i, row in enumerate(visible):
            absolute_i = self._visible_start + local_i
            x = left + (local_i + 0.5) * slot
            op, close = float(row["open"]), float(row["close"])
            color = GREEN if close >= op else RED
            c.create_line(x, y(float(row["high"])), x, y(float(row["low"])), fill=color, width=1)
            c.create_rectangle(x - body/2, min(y(op), y(close)), x + body/2,
                               max(y(op), y(close)) + (1 if op == close else 0),
                               fill=color, outline=color)
            volume = max(0.0, float(row.get("volume") or 0))
            volume_y = bottom - volume / max_volume * (bottom - volume_top)
            c.create_rectangle(x - body/2, volume_y, x + body/2, bottom, fill=color, outline=color)
            if local_i % max(1, int(self._visible_count / 8)) == 0:
                stamp = datetime.fromtimestamp(int(row["time"]), WIB).strftime("%d/%m %H:%M")
                c.create_text(x, bottom + 4, text=stamp, fill=MUTED, anchor="n", font=("Segoe UI", 7))
        for key, color, enabled in (("ema9", BLUE, self.show_ema9.get()),
                                    ("vwap", YELLOW, self.show_vwap.get())):
            if not enabled:
                continue
            previous = None
            for local_i, row in enumerate(visible):
                value = row.get(key)
                if value is None:
                    previous = None
                    continue
                point = (left + (local_i + 0.5) * slot, y(float(value)))
                if previous:
                    c.create_line(*previous, *point, fill=color, width=2)
                previous = point
        # Drawings are data-anchored, so they stay attached to candles when panning/zooming.
        for drawing_i, item in enumerate(self._drawings):
            a = item.get("a")
            b = item.get("b")
            if not a:
                continue
            ax, ay = self._data_to_point(a)
            selected = item.get("selected", False)
            color = "#ffffff" if selected else PURPLE
            if item["type"] == "horizontal":
                c.create_line(left, ay, right, ay, fill=color, width=2, dash=(5, 3))
            elif item["type"] == "vertical":
                c.create_line(ax, top, ax, bottom, fill=color, width=2, dash=(5, 3))
            elif b:
                bx, by = self._data_to_point(b)
                if item["type"] == "ray" and bx != ax:
                    slope = (by - ay) / (bx - ax)
                    bx, by = right, ay + slope * (right - ax)
                c.create_line(ax, ay, bx, by, fill=color, width=2)
                if item["type"] == "fib":
                    for ratio in (0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0):
                        fy = ay + (by - ay) * ratio
                        c.create_line(left, fy, right, fy, fill=PURPLE, dash=(3, 4), width=1)
                        c.create_text(right - 4, fy - 8, text=f"{ratio:.1%}", fill=PURPLE, anchor="e")
            if selected:
                for point in (a, b):
                    if point:
                        px, py = self._data_to_point(point)
                        c.create_oval(px-5, py-5, px+5, py+5, fill="#ffffff", outline=PURPLE, width=2)
        if self._hover_index is not None and self._visible_start <= self._hover_index < self._visible_start + len(visible):
            local = self._hover_index - self._visible_start
            x = left + (local + 0.5) * slot
            c.create_line(x, top, x, bottom, fill=TEXT, dash=(2, 3))
            if self._hover_y is not None and top <= self._hover_y <= price_bottom:
                c.create_line(left, self._hover_y, right, self._hover_y, fill=TEXT, dash=(2, 3))
        last = visible[-1]
        overlay_text = []
        if self.show_ema9.get():
            overlay_text.append(f"EMA 9 {self._price(last.get('ema9'))}")
        if self.show_vwap.get():
            overlay_text.append(f"VWAP {self._price(last.get('vwap'))}")
        c.create_text(right, top + 2, anchor="ne", fill=TEXT, font=("Segoe UI", 9, "bold"),
                      text="     ".join(overlay_text))
        c.create_text(left + 2, top + 2, anchor="nw", fill=MUTED, font=("Segoe UI", 8),
                      text=f"{self.symbol}/IDR  ·  {self.tf.get()}  ·  {self._visible_count} bars")

(() => {
  "use strict";
  const K = window.klinecharts;
  const el = (id) => document.getElementById(id);
  const status = el("status");
  if (!K || typeof K.init !== "function") {
    const message = "KLineCharts failed to load. Check the network connection; native chart fallback will be restored.";
    status.textContent = message;
    if (window.tkwry?.invoke) window.tkwry.invoke("chart_engine_failed", { message }).catch(() => {});
    return;
  }

  window.addEventListener("error", event => {
    const message = "Chart runtime error: " + (event.message || "unknown JavaScript error");
    status.textContent = message;
    if (window.tkwry?.invoke) window.tkwry.invoke("chart_engine_failed", { message }).catch(() => {});
  });

  const indicatorValues = { EMA9: new Map(), VWAP: new Map() };
  let chart = null;
  let latestPayload = null;
  let chartContext = null;
  let pendingViewport = null;
  let visibleIndicators = { EMA9: true, VWAP: true };
  let selectedOverlayButton = null;

  K.registerIndicator({
    name: "MR_EMA9", shortName: "EMA 9", series: "price",
    figures: [{ key: "value", title: "EMA 9: ", type: "line" }],
    styles: { lines: [{ color: "#77b6ff", size: 2, style: "solid" }] },
    calc: (bars) => Object.fromEntries(bars.map((bar) => [
      bar.timestamp, { value: indicatorValues.EMA9.get(bar.timestamp) ?? null }
    ]))
  });
  K.registerIndicator({
    name: "MR_VWAP", shortName: "VWAP", series: "price",
    figures: [{ key: "value", title: "VWAP: ", type: "line" }],
    styles: { lines: [{ color: "#f1c66d", size: 2, style: "solid" }] },
    calc: (bars) => Object.fromEntries(bars.map((bar) => [
      bar.timestamp, { value: indicatorValues.VWAP.get(bar.timestamp) ?? null }
    ]))
  });

  chart = K.init("chart", {
    locale: "en-US",
    timezone: "Asia/Jakarta",
    styles: {
      background: { color: "#0f1724" },
      grid: { horizontal: { color: "#202c3d" }, vertical: { color: "#202c3d" } },
      candle: {
        bar: { upColor: "#47d7a0", downColor: "#ff737e", noChangeColor: "#93a4bb",
          upBorderColor: "#47d7a0", downBorderColor: "#ff737e",
          upWickColor: "#47d7a0", downWickColor: "#ff737e" }
      },
      indicator: { bars: [{ upColor: "#47d7a0", downColor: "#ff737e", noChangeColor: "#93a4bb" }] },
      xAxis: { axisLine: { color: "#34445b" }, tickText: { color: "#91a3ba" } },
      yAxis: { axisLine: { color: "#34445b" }, tickText: { color: "#91a3ba" } },
      crosshair: { horizontal: { line: { color: "#8fa3bc", style: "dashed" } },
        vertical: { line: { color: "#8fa3bc", style: "dashed" } } }
    }
  });

  // KLineCharts 10.x accepts historical data only through setDataLoader.
  // Keep one stable loader and let Python replace its in-memory snapshot.
  let latestBars = [];
  let configuredTicker = "INDODAX";
  let configuredPeriod = { span: 1, type: "hour" };
  chart.setSymbol({ ticker: configuredTicker, pricePrecision: 2, volumePrecision: 0 });
  chart.setPeriod(configuredPeriod);
  chart.setDataLoader({
    getBars: ({ callback }) => {
      const snapshot = latestBars.slice();
      window.setTimeout(() => callback(snapshot, { forward: false, backward: false }), 0);
    },
    subscribeBar: () => {},
    unsubscribeBar: () => {}
  });

  function setIndicatorVisibility(name, visible) {
    visibleIndicators[name] = visible;
    const indicator = name === "EMA9" ? "MR_EMA9" : "MR_VWAP";
    try {
      chart.overrideIndicator({ name: indicator, paneId: "candle_pane", visible });
    } catch (error) {
      status.textContent = "Indicator error: " + error.message;
    }
  }

  // Bind controls before creating optional indicators. A failure in an
  // indicator must never leave the entire toolbar inert.
  el("ema-toggle").addEventListener("change", e => setIndicatorVisibility("EMA9", e.target.checked));
  el("vwap-toggle").addEventListener("change", e => setIndicatorVisibility("VWAP", e.target.checked));

  document.querySelectorAll("[data-overlay]").forEach(button => {
    button.addEventListener("click", () => {
      try {
        const id = chart.createOverlay(button.dataset.overlay);
        if (!id) throw new Error("Overlay tidak didukung: " + button.dataset.overlay);
        if (selectedOverlayButton) selectedOverlayButton.classList.remove("active");
        selectedOverlayButton = button;
        button.classList.add("active");
        status.textContent = "Tool aktif: " + button.title;
      } catch (error) {
        status.textContent = "Gagal mengaktifkan tool: " + error.message;
      }
    });
  });
  el("clear").addEventListener("click", () => {
    try { chart.removeOverlay(); selectedOverlayButton?.classList.remove("active"); selectedOverlayButton = null; }
    catch (error) { status.textContent = "Clear error: " + error.message; }
  });
  el("fit").addEventListener("click", () => {
    const bars = chart.getDataList();
    if (!bars.length) { status.textContent = "Belum ada candle untuk di-fit"; return; }
    const availableWidth = Math.max(200, el("chart").clientWidth - 100);
    const barSpace = Math.max(2, Math.min(20, availableWidth / bars.length));
    chart.setBarSpace(barSpace);
    chart.scrollToRealTime();
  });

  // Indicators are optional: create them independently so one bad indicator
  // cannot stop chart interaction or data rendering.
  try {
    const volumeId = chart.createIndicator("VOL");
    const volume = chart.getIndicators({ name: "VOL" })[0];
    if (volume?.paneId) chart.setPaneOptions({ id: volume.paneId, height: 92, minHeight: 64, dragEnabled: true });
  } catch (error) {
    status.textContent = "Volume pane error: " + error.message;
  }
  try { chart.createIndicator({ name: "MR_EMA9", paneId: "candle_pane" }, true); }
  catch (error) { status.textContent = "EMA 9 indicator error: " + error.message; }
  try { chart.createIndicator({ name: "MR_VWAP", paneId: "candle_pane" }, true); }
  catch (error) { status.textContent = "VWAP indicator error: " + error.message; }

  let pricePrecision = 0;
  let volumePrecision = 2;
  function inferPricePrecision(bars) {
    const latest = bars[bars.length - 1];
    const price = Math.abs(Number(latest?.close));
    if (!Number.isFinite(price) || price === 0) return 2;
    if (price >= 1000) return 0;
    if (price >= 1) return 2;
    if (price >= 0.01) return 4;
    if (price >= 0.0001) return 6;
    return 8;
  }

  function inferVolumePrecision(bars) {
    const volume = Math.abs(Number(bars[bars.length - 1]?.volume));
    if (!Number.isFinite(volume) || volume === 0) return 2;
    if (volume >= 100) return 0;
    if (volume >= 1) return 2;
    if (volume >= 0.01) return 4;
    if (volume >= 0.0001) return 6;
    return 8;
  }

  function formatNumber(value, precision) {
    if (value == null || !Number.isFinite(Number(value))) return "—";
    return Number(value).toLocaleString("en-US", {
      minimumFractionDigits: 0,
      maximumFractionDigits: precision
    });
  }

  function formatPrice(value) {
    return formatNumber(value, pricePrecision);
  }

  function formatVolume(value) {
    return formatNumber(value, volumePrecision);
  }

  function renderOhlcv(bar) {
    if (!bar) {
      el("ohlcv").textContent = "Move the crosshair over a candle to inspect OHLCV…";
      return;
    }
    const stamp = new Intl.DateTimeFormat("id-ID", {
      timeZone: "Asia/Jakarta", day: "2-digit", month: "2-digit", year: "numeric",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23"
    }).format(new Date(bar.timestamp));
    const change = bar.open ? ((bar.close / bar.open) - 1) * 100 : 0;
    el("ohlcv").textContent =
      stamp + " WIB   O " + formatPrice(bar.open) +
      "   H " + formatPrice(bar.high) + "   L " + formatPrice(bar.low) +
      "   C " + formatPrice(bar.close) + "   " + change.toFixed(2) + "%" +
      "   V " + formatVolume(bar.volume) +
      "   EMA 9 " + formatPrice(indicatorValues.EMA9.get(bar.timestamp)) +
      "   VWAP " + formatPrice(indicatorValues.VWAP.get(bar.timestamp));
  }

  chart.subscribeAction("onCrosshairChange", crosshair => {
    if (!crosshair || typeof crosshair.x !== "number" || !crosshair.paneId) return;
    const converted = chart.convertFromPixel({ x: crosshair.x }, { paneId: "candle_pane" });
    const bars = chart.getDataList();
    const index = converted?.dataIndex;
    renderOhlcv(Number.isInteger(index) ? bars[index] : null);
  });
  el("chart").addEventListener("mouseleave", () => {
    const bars = chart.getDataList();
    renderOhlcv(bars[bars.length - 1] || null);
  });

  function applySnapshot(payload) {
    if (!payload || !Array.isArray(payload.candles)) return;
    const sameContext = chartContext &&
      chartContext.symbol === payload.symbol &&
      chartContext.timeframe === payload.timeframe;
    if (sameContext) {
      const oldBars = chart.getDataList();
      const range = chart.getVisibleRange() || {};
      const realTo = Number.isFinite(range.realTo) ? range.realTo : oldBars.length;
      const lastVisibleIndex = Math.max(0, Math.min(oldBars.length - 1, Math.ceil(realTo) - 1));
      const anchorBar = oldBars[lastVisibleIndex];
      pendingViewport = oldBars.length ? {
        timestamp: anchorBar?.timestamp ?? null,
        barSpace: chart.getBarSpace(),
        followLatest: realTo >= oldBars.length - 1
      } : null;
    } else {
      pendingViewport = null;
      if (latestPayload) chart.removeOverlay();
    }
    latestPayload = payload;
    chartContext = { symbol: payload.symbol, timeframe: payload.timeframe };
    indicatorValues.EMA9.clear();
    indicatorValues.VWAP.clear();
    const bars = payload.candles.map(row => {
      const timestamp = Number(row.time) * 1000;
      if (row.ema9 != null) indicatorValues.EMA9.set(timestamp, Number(row.ema9));
      if (row.vwap != null) indicatorValues.VWAP.set(timestamp, Number(row.vwap));
      return {
        timestamp, open: Number(row.open), high: Number(row.high),
        low: Number(row.low), close: Number(row.close), volume: Number(row.volume || 0)
      };
    }).filter(row => Object.values(row).every(Number.isFinite)).sort((a,b) => a.timestamp-b.timestamp);
    latestPayload.candles = bars;
    pricePrecision = inferPricePrecision(bars);
    volumePrecision = inferVolumePrecision(bars);
    el("symbol").textContent = (payload.symbol || "—") + " / IDR";
    el("signal").textContent = payload.signal || "INDODAX closed candles";
    status.textContent = bars.length + " closed candles · " + (payload.timeframe || "—") + " · INDODAX";
    const last = bars[bars.length - 1];
    renderOhlcv(last || null);

    // Update the loader's backing snapshot before changing symbol/period.
    // In v10, setSymbol/setPeriod/resetData trigger getBars; applyNewData was
    // removed and must never be called.
    latestBars = bars;
    const nextTicker = payload.symbol || "INDODAX";
    const nextPeriod = payload.period || { span: 1, type: "hour" };
    const tickerChanged = nextTicker !== configuredTicker;
    const periodChanged = nextPeriod.span !== configuredPeriod.span ||
      nextPeriod.type !== configuredPeriod.type;
    if (tickerChanged) {
      configuredTicker = nextTicker;
      chart.setSymbol({ ticker: configuredTicker, pricePrecision, volumePrecision });
    }
    if (periodChanged) {
      configuredPeriod = { span: nextPeriod.span, type: nextPeriod.type };
      chart.setPeriod(configuredPeriod);
    }
    if (!tickerChanged && !periodChanged) chart.resetData();
    requestAnimationFrame(() => {
      if (pendingViewport) {
        const viewport = pendingViewport;
        pendingViewport = null;
        chart.setBarSpace(viewport.barSpace);
        if (viewport.followLatest) chart.scrollToRealTime();
        else if (viewport.timestamp != null) chart.scrollToTimestamp(viewport.timestamp);
      } else {
        chart.scrollToRealTime();
      }
      const rendered = chart.getDataList().length;
      status.textContent = rendered === bars.length
        ? rendered + " candles rendered · " + (payload.timeframe || "—") + " · INDODAX"
        : "Data mismatch · received " + bars.length + " / rendered " + rendered;
    });
    setIndicatorVisibility("EMA9", visibleIndicators.EMA9);
    setIndicatorVisibility("VWAP", visibleIndicators.VWAP);
  }

  window.marketRadarUpdate = applySnapshot;
  window.marketRadarClear = (context) => {
    if (context && chartContext &&
        (chartContext.symbol !== context.symbol || chartContext.timeframe !== context.timeframe)) {
      chart.removeOverlay();
    }
    if (context) chartContext = { symbol: context.symbol, timeframe: context.timeframe };
    latestPayload = null;
    pendingViewport = null;
    indicatorValues.EMA9.clear();
    indicatorValues.VWAP.clear();
    latestBars = [];
    chart.resetData();
    el("ohlcv").textContent = "Waiting for valid closed INDODAX candles…";
    status.textContent = "No valid closed candles";
  };
  window.marketRadarChartReady = true;
  status.textContent = "KLineCharts ready · waiting for INDODAX data";
  window.addEventListener("resize", () => chart.resize());
  // tkwry exposes its JavaScript-to-Python bridge through window.tkwry.invoke.
  // Notify Python only after the chart API and public update functions are ready.
  if (window.tkwry?.invoke) {
    window.tkwry.invoke("chart_ready", {}).catch(() => {
      // Python → JavaScript updates use eval_js and do not require this RPC.
    });
  }
})();

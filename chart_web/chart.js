(() => {
  "use strict";

  const TV = window.LightweightCharts;
  const el = (id) => document.getElementById(id);
  const status = el("status");
  const chartHost = el("chart");
  const drawingLayer = el("draw-layer");

  if (!TV || typeof TV.createChart !== "function") {
    const message = "TradingView Lightweight Charts gagal dimuat. Periksa koneksi internet.";
    status.textContent = message;
    if (window.tkwry?.invoke) window.tkwry.invoke("chart_engine_failed", { message }).catch(() => {});
    return;
  }

  let chart;
  let candleSeries;
  let emaSeries;
  let vwapSeries;
  let volumeSeries;
  let currentContext = null;
  let latestBars = [];
  let activeTool = "select";
  let draft = null;
  let selectedDrawing = -1;
  let drawings = [];
  let undoStack = [];
  let redoStack = [];
  let isPointerDown = false;
  let dragState = null;
  let pricePrecision = 2;
  let volumePrecision = 2;
  let visibleIndicators = { EMA9: true, VWAP: true };

  const clone = (value) => JSON.parse(JSON.stringify(value));
  const finite = (value) => Number.isFinite(Number(value));
  const WIB_FORMAT = new Intl.DateTimeFormat("id-ID", {
    timeZone: "Asia/Jakarta", day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23"
  });

  function formatNumber(value, precision) {
    if (!finite(value)) return "—";
    return Number(value).toLocaleString("id-ID", {
      minimumFractionDigits: 0, maximumFractionDigits: precision
    });
  }

  function inferPrecision(value) {
    const price = Math.abs(Number(value));
    if (!Number.isFinite(price) || price === 0) return 2;
    if (price >= 1000) return 0;
    if (price >= 1) return 2;
    if (price >= 0.01) return 4;
    if (price >= 0.0001) return 6;
    return 8;
  }

  function formatTime(time) {
    if (typeof time === "number") return WIB_FORMAT.format(new Date(time * 1000));
    return String(time);
  }

  chart = TV.createChart(chartHost, {
    width: Math.max(320, chartHost.clientWidth),
    height: Math.max(260, chartHost.clientHeight),
    layout: {
      background: { type: TV.ColorType.Solid, color: "#0f1724" },
      textColor: "#91a3ba",
      attributionLogo: true,
      panes: { separatorColor: "#263449", separatorHoverColor: "#477eae" }
    },
    grid: {
      vertLines: { color: "#202c3d" },
      horzLines: { color: "#202c3d" }
    },
    crosshair: {
      mode: TV.CrosshairMode.Normal,
      vertLine: { color: "#8fa3bc", width: 1, style: TV.LineStyle.Dashed, labelBackgroundColor: "#34445b" },
      horzLine: { color: "#8fa3bc", width: 1, style: TV.LineStyle.Dashed, labelBackgroundColor: "#34445b" }
    },
    rightPriceScale: {
      borderColor: "#34445b",
      scaleMargins: { top: 0.08, bottom: 0.22 },
      minimumWidth: 76
    },
    timeScale: {
      borderColor: "#34445b",
      timeVisible: true,
      secondsVisible: false,
      rightOffset: 6,
      barSpacing: 8,
      minBarSpacing: 2,
      tickMarkFormatter: (time) => formatTime(time)
    },
    localization: { timeFormatter: (time) => formatTime(time) },
    handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
    handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true }
  });

  candleSeries = chart.addSeries(TV.CandlestickSeries, {
    upColor: "#47d7a0", downColor: "#ff737e",
    borderUpColor: "#47d7a0", borderDownColor: "#ff737e",
    wickUpColor: "#47d7a0", wickDownColor: "#ff737e",
    priceLineVisible: true, lastValueVisible: true
  });
  emaSeries = chart.addSeries(TV.LineSeries, {
    color: "#77b6ff", lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
    crosshairMarkerVisible: false, title: "EMA 9"
  });
  vwapSeries = chart.addSeries(TV.LineSeries, {
    color: "#f1c66d", lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
    crosshairMarkerVisible: false, title: "VWAP"
  });
  volumeSeries = chart.addSeries(TV.HistogramSeries, {
    priceScaleId: "volume",
    priceFormat: { type: "volume" },
    priceLineVisible: false,
    lastValueVisible: false,
    base: 0
  });
  chart.priceScale("volume").applyOptions({
    scaleMargins: { top: 0.82, bottom: 0 },
    visible: false,
    borderVisible: false
  });

  function sizeDrawingLayer() {
    const rect = chartHost.getBoundingClientRect();
    const dpr = Math.max(1, window.devicePixelRatio || 1);
    drawingLayer.width = Math.max(1, Math.floor(rect.width * dpr));
    drawingLayer.height = Math.max(1, Math.floor(rect.height * dpr));
    drawingLayer.style.width = rect.width + "px";
    drawingLayer.style.height = rect.height + "px";
    const ctx = drawingLayer.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    redrawDrawings();
  }

  function pointToPixel(point) {
    if (!point) return null;
    const x = chart.timeScale().timeToCoordinate(point.time);
    const y = candleSeries.priceToCoordinate(point.price);
    return x == null || y == null ? null : { x, y };
  }

  function pixelToPoint(event) {
    const rect = drawingLayer.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    const time = chart.timeScale().coordinateToTime(x);
    const price = candleSeries.coordinateToPrice(y);
    if (time == null || price == null || !Number.isFinite(price)) return null;
    if (typeof time !== "number") return null;
    return { time, price };
  }

  function drawLine(ctx, a, b, color, width, dash) {
    const p1 = pointToPixel(a);
    const p2 = pointToPixel(b);
    if (!p1 || !p2) return;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    if (dash) ctx.setLineDash(dash);
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y);
    ctx.lineTo(p2.x, p2.y);
    ctx.stroke();
    ctx.restore();
  }

  function drawDrawing(ctx, item, index, width, height) {
    const selected = index === selectedDrawing;
    const color = selected ? "#ffffff" : "#b48cff";
    const lineWidth = selected ? 2.5 : 1.8;
    const p = [...(item.points || [])];
    if (item.preview) p.push(item.preview);
    if (!p.length) return;

    if (item.type === "horizontal") {
      const q = pointToPixel(p[0]);
      if (q) drawLine(ctx, { time: p[0].time, price: p[0].price }, { time: latestBars[latestBars.length - 1]?.time ?? p[0].time, price: p[0].price }, color, lineWidth, [6, 4]);
      if (q) {
        ctx.save(); ctx.strokeStyle = color; ctx.setLineDash([6, 4]); ctx.beginPath();
        ctx.moveTo(0, q.y); ctx.lineTo(width, q.y); ctx.stroke(); ctx.restore();
      }
    } else if (item.type === "vertical") {
      const q = pointToPixel(p[0]);
      if (q) {
        ctx.save(); ctx.strokeStyle = color; ctx.setLineDash([6, 4]); ctx.beginPath();
        ctx.moveTo(q.x, 0); ctx.lineTo(q.x, height); ctx.stroke(); ctx.restore();
      }
    } else if (item.type === "ray" || item.type === "trend" || item.type === "fib") {
      if (p.length < 2) return;
      const a = pointToPixel(p[0]);
      const b = pointToPixel(p[1]);
      if (!a || !b) return;
      if (item.type === "ray") {
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const endX = dx === 0 ? b.x : (dx > 0 ? width : 0);
        const endY = dx === 0 ? b.y : a.y + (dy / dx) * (endX - a.x);
        ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lineWidth;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(endX, endY); ctx.stroke(); ctx.restore();
      } else if (item.type === "trend") {
        drawLine(ctx, p[0], p[1], color, lineWidth);
      } else {
        const ratios = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
        ratios.forEach((ratio) => {
          const y = a.y + (b.y - a.y) * ratio;
          ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = 1;
          ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke();
          ctx.fillStyle = color; ctx.font = "10px Segoe UI"; ctx.textAlign = "right";
          ctx.fillText((ratio * 100).toFixed(1) + "%", width - 8, y - 4); ctx.restore();
        });
      }
    } else if (item.type === "channel") {
      if (p.length < 3) return;
      const a = pointToPixel(p[0]), b = pointToPixel(p[1]), c = pointToPixel(p[2]);
      if (!a || !b || !c) return;
      const d = { x: b.x + (c.x - a.x), y: b.y + (c.y - a.y) };
      ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lineWidth;
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y);
      ctx.moveTo(c.x, c.y); ctx.lineTo(d.x, d.y);
      ctx.moveTo(a.x, a.y); ctx.lineTo(c.x, c.y); ctx.stroke(); ctx.restore();
    } else if (item.type === "brush") {
      ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lineWidth;
      ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.beginPath();
      p.forEach((point, i) => {
        const q = pointToPixel(point);
        if (!q) return;
        if (i === 0) ctx.moveTo(q.x, q.y); else ctx.lineTo(q.x, q.y);
      });
      ctx.stroke(); ctx.restore();
    }

    if (selected) {
      p.forEach((point) => {
        const q = pointToPixel(point);
        if (!q) return;
        ctx.save(); ctx.fillStyle = "#ffffff"; ctx.strokeStyle = "#b48cff"; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(q.x, q.y, 4, 0, Math.PI * 2); ctx.fill(); ctx.stroke(); ctx.restore();
      });
    }
  }

  function redrawDrawings() {
    if (!drawingLayer || !chart) return;
    const ctx = drawingLayer.getContext("2d");
    const width = drawingLayer.clientWidth;
    const height = drawingLayer.clientHeight;
    ctx.clearRect(0, 0, width, height);
    drawings.forEach((item, index) => drawDrawing(ctx, item, index, width, height));
    if (draft) drawDrawing(ctx, draft, -1, width, height);
  }

  function snapshotDrawings() {
    undoStack.push(clone(drawings));
    if (undoStack.length > 50) undoStack.shift();
    redoStack = [];
  }

  function setTool(tool) {
    activeTool = tool;
    draft = null;
    drawingLayer.dataset.tool = tool;
    // Keep the overlay completely transparent to mouse input in select mode.
    // Drawing tools explicitly opt into pointer capture.
    drawingLayer.style.pointerEvents = tool === "select" ? "none" : "auto";
    document.querySelectorAll("#drawing-tools [data-tool]").forEach((button) => {
      button.classList.toggle("active", button.dataset.tool === tool);
    });
    status.textContent = tool === "select" ? "Select · drag chart to pan, drag a drawing to edit"
      : "Tool aktif: " + tool;
  }

  function toolPointCount(tool) {
    return ({ trend: 2, ray: 2, fib: 2, channel: 3 })[tool] || 1;
  }

  function hitDrawing(point) {
    const target = pointToPixel(point);
    if (!target) return -1;
    let best = -1;
    let bestDistance = 10;
    drawings.forEach((item, index) => {
      const pts = item.points || [];
      const pixels = pts.map(pointToPixel).filter(Boolean);
      if (pixels.length === 1) {
        const distance = Math.hypot(target.x - pixels[0].x, target.y - pixels[0].y);
        if (distance < bestDistance) { bestDistance = distance; best = index; }
      }
      for (let i = 1; i < pixels.length; i++) {
        const a = pixels[i - 1], b = pixels[i];
        const dx = b.x - a.x, dy = b.y - a.y;
        const length2 = dx * dx + dy * dy || 1;
        const t = Math.max(0, Math.min(1, ((target.x - a.x) * dx + (target.y - a.y) * dy) / length2));
        const distance = Math.hypot(target.x - (a.x + t * dx), target.y - (a.y + t * dy));
        if (distance < bestDistance) { bestDistance = distance; best = index; }
      }
      if (item.type === "horizontal" && pixels[0]) {
        const distance = Math.abs(target.y - pixels[0].y);
        if (distance < bestDistance) { bestDistance = distance; best = index; }
      }
      if (item.type === "vertical" && pixels[0]) {
        const distance = Math.abs(target.x - pixels[0].x);
        if (distance < bestDistance) { bestDistance = distance; best = index; }
      }
    });
    return best;
  }

  function onPointerDown(event) {
    const point = pixelToPoint(event);
    if (!point) return;
    isPointerDown = true;

    if (activeTool === "select") {
      const hit = hitDrawing(point);
      if (hit < 0) { selectedDrawing = -1; redrawDrawings(); return; }
      event.preventDefault();
      event.stopPropagation();
      selectedDrawing = hit;
      snapshotDrawings();
      dragState = { start: point, original: clone(drawings[hit]) };
      drawingLayer.setPointerCapture(event.pointerId);
      redrawDrawings();
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    drawingLayer.setPointerCapture(event.pointerId);
    if (activeTool === "brush") {
      snapshotDrawings();
      draft = { type: "brush", points: [point] };
      return;
    }
    if (!draft) {
      draft = { type: activeTool, points: [point] };
      if (toolPointCount(activeTool) === 1) {
        snapshotDrawings(); drawings.push(draft); draft = null; setTool("select");
      }
    } else {
      draft.points.push(point);
      if (draft.points.length >= toolPointCount(activeTool)) {
        snapshotDrawings(); drawings.push(draft); draft = null; setTool("select");
      }
    }
    redrawDrawings();
  }

  function onPointerMove(event) {
    if (!isPointerDown) {
      if (activeTool !== "select" && !draft) {
        const point = pixelToPoint(event);
        if (point) status.textContent = "Tool aktif: " + activeTool + " · klik untuk menempatkan";
      }
      return;
    }
    const point = pixelToPoint(event);
    if (!point) return;

    if (activeTool === "select" && dragState && selectedDrawing >= 0) {
      event.preventDefault(); event.stopPropagation();
      const original = dragState.original;
      const dt = point.time - dragState.start.time;
      const dp = point.price - dragState.start.price;
      drawings[selectedDrawing] = {
        ...original,
        points: original.points.map((p) => ({ time: p.time + dt, price: p.price + dp }))
      };
      redrawDrawings();
      return;
    }
    if (activeTool !== "select") {
      event.preventDefault(); event.stopPropagation();
      if (activeTool === "brush" && draft) {
        const previous = draft.points[draft.points.length - 1];
        if (Math.abs(point.time - previous.time) > 0 || Math.abs(point.price - previous.price) > 0) draft.points.push(point);
      } else if (draft && draft.points.length) {
        draft.preview = point;
      }
      redrawDrawings();
    }
  }

  function onPointerUp(event) {
    if (activeTool === "brush" && draft) {
      if (draft.points.length > 1) drawings.push(draft);
      draft = null;
      setTool("select");
      redrawDrawings();
    }
    isPointerDown = false;
    dragState = null;
  }

  drawingLayer.addEventListener("pointerdown", onPointerDown);
  drawingLayer.addEventListener("pointermove", onPointerMove);
  drawingLayer.addEventListener("pointerup", onPointerUp);
  drawingLayer.addEventListener("pointercancel", onPointerUp);

  document.querySelectorAll("[data-tool]").forEach((button) => {
    button.addEventListener("click", () => setTool(button.dataset.tool));
  });
  el("clear").addEventListener("click", () => {
    if (!drawings.length) return;
    snapshotDrawings(); drawings = []; selectedDrawing = -1; redrawDrawings();
    status.textContent = "Semua drawing dihapus";
  });
  el("delete").addEventListener("click", () => {
    if (selectedDrawing < 0 || !drawings[selectedDrawing]) return;
    snapshotDrawings(); drawings.splice(selectedDrawing, 1); selectedDrawing = -1; redrawDrawings();
  });
  el("undo").addEventListener("click", () => {
    if (!undoStack.length) return;
    redoStack.push(clone(drawings)); drawings = undoStack.pop(); selectedDrawing = -1; redrawDrawings();
  });
  el("redo").addEventListener("click", () => {
    if (!redoStack.length) return;
    undoStack.push(clone(drawings)); drawings = redoStack.pop(); selectedDrawing = -1; redrawDrawings();
  });
  el("fit").addEventListener("click", () => chart.timeScale().fitContent());
  el("refresh").addEventListener("click", () => {
    if (window.tkwry?.invoke) window.tkwry.invoke("refresh_chart", {}).catch(() => {});
  });
  el("timeframe").addEventListener("change", (event) => {
    if (window.tkwry?.invoke) {
      window.tkwry.invoke("set_timeframe", { timeframe: event.target.value }).catch(() => {});
    }
  });
  el("ema-toggle").addEventListener("change", (event) => {
    visibleIndicators.EMA9 = event.target.checked;
    emaSeries.applyOptions({ visible: visibleIndicators.EMA9 });
  });
  el("vwap-toggle").addEventListener("change", (event) => {
    visibleIndicators.VWAP = event.target.checked;
    vwapSeries.applyOptions({ visible: visibleIndicators.VWAP });
  });

  function renderOhlcv(bar) {
    if (!bar) {
      el("ohlcv").textContent = "Arahkan crosshair ke candle untuk melihat OHLCV";
      return;
    }
    const change = bar.open ? (bar.close / bar.open - 1) * 100 : 0;
    el("ohlcv").textContent =
      formatTime(bar.time) + " WIB   O " + formatNumber(bar.open, pricePrecision) +
      "   H " + formatNumber(bar.high, pricePrecision) +
      "   L " + formatNumber(bar.low, pricePrecision) +
      "   C " + formatNumber(bar.close, pricePrecision) +
      "   " + change.toFixed(2) + "%   V " + formatNumber(bar.volume, volumePrecision) +
      "   EMA 9 " + formatNumber(bar.ema9, pricePrecision) +
      "   VWAP " + formatNumber(bar.vwap, pricePrecision);
  }

  chart.subscribeCrosshairMove((param) => {
    if (!param || param.time == null) {
      renderOhlcv(latestBars[latestBars.length - 1] || null);
      return;
    }
    const candle = param.seriesData.get(candleSeries);
    if (!candle) { renderOhlcv(null); return; }
    const source = latestBars.find((bar) => bar.time === param.time);
    renderOhlcv(source ? { ...source, ...candle } : candle);
  });

  // A small input heartbeat makes WebView2 input failures visible instead of
  // silently leaving a seemingly frozen chart.
  let lastInputFeedback = 0;
  document.addEventListener("pointermove", (event) => {
    if (event.target === drawingLayer || chartHost.contains(event.target)) {
      const now = Date.now();
      if (now - lastInputFeedback > 350) {
        lastInputFeedback = now;
        el("input-state").textContent = "Mouse aktif";
      }
    }
  }, true);
  document.addEventListener("click", (event) => {
    if (event.target.closest(".toolbar")) {
      el("input-state").textContent = "Toolbar aktif";
    }
  }, true);

  // In select mode the drawing canvas is transparent to pointer input, so
  // Lightweight Charts retains native pan/zoom. Clicks can still select an
  // existing drawing for deletion; drawing placement uses the overlay canvas.
  chart.subscribeClick((param) => {
    if (activeTool !== "select" || !param?.point || param.time == null) return;
    const price = candleSeries.coordinateToPrice(param.point.y);
    if (!Number.isFinite(price) || typeof param.time !== "number") return;
    selectedDrawing = hitDrawing({ time: param.time, price });
    redrawDrawings();
  });

  function applySnapshot(payload) {
    if (!payload || !Array.isArray(payload.candles)) return;
    const sameContext = currentContext &&
      currentContext.symbol === payload.symbol &&
      currentContext.timeframe === payload.timeframe;
    const oldRange = sameContext ? chart.timeScale().getVisibleLogicalRange() : null;
    const wasAtRight = oldRange && latestBars.length &&
      oldRange.to >= latestBars.length - 2;

    const unique = new Map();
    payload.candles.forEach((row) => {
      const time = Math.floor(Number(row.time));
      const values = [row.open, row.high, row.low, row.close, row.volume];
      if (!Number.isFinite(time) || !values.every(finite)) return;
      unique.set(time, {
        time,
        open: Number(row.open), high: Number(row.high), low: Number(row.low),
        close: Number(row.close), volume: Number(row.volume || 0),
        ema9: finite(row.ema9) ? Number(row.ema9) : null,
        vwap: finite(row.vwap) ? Number(row.vwap) : null
      });
    });
    const bars = Array.from(unique.values()).sort((a, b) => a.time - b.time);
    currentContext = { symbol: payload.symbol, timeframe: payload.timeframe };
    latestBars = bars;

    if (!sameContext) {
      drawings = []; undoStack = []; redoStack = []; selectedDrawing = -1; draft = null;
    }
    pricePrecision = inferPrecision(bars[bars.length - 1]?.close);
    volumePrecision = inferPrecision(bars[bars.length - 1]?.volume);

    candleSeries.setData(bars.map(({ time, open, high, low, close }) => ({ time, open, high, low, close })));
    emaSeries.setData(bars.filter((bar) => bar.ema9 != null).map((bar) => ({ time: bar.time, value: bar.ema9 })));
    vwapSeries.setData(bars.filter((bar) => bar.vwap != null).map((bar) => ({ time: bar.time, value: bar.vwap })));
    volumeSeries.setData(bars.map((bar) => ({
      time: bar.time, value: bar.volume,
      color: bar.close >= bar.open ? "rgba(71,215,160,0.48)" : "rgba(255,115,126,0.48)"
    })));

    el("symbol").textContent = (payload.symbol || "—").toUpperCase() + " / IDR";
    const signalReason = payload.signal_reason ? " · " + payload.signal_reason : "";
    el("signal").textContent = (payload.signal || "INDODAX closed candles") + signalReason;
    el("timeframe").value = payload.timeframe || "1H";
    if (payload.error) {
      latestBars = [];
      candleSeries.setData([]);
      emaSeries.setData([]);
      vwapSeries.setData([]);
      volumeSeries.setData([]);
      renderOhlcv(null);
      status.textContent = payload.error;
      requestAnimationFrame(redrawDrawings);
      return;
    }
    if (bars.length) {
      renderOhlcv(bars[bars.length - 1]);
      status.textContent = payload.status || (bars.length + " candle tertutup · " + payload.timeframe + " · INDODAX");
      if (!sameContext) chart.timeScale().fitContent();
      else if (oldRange && !wasAtRight) chart.timeScale().setVisibleLogicalRange(oldRange);
      else chart.timeScale().scrollToRealTime();
    } else {
      renderOhlcv(null);
      status.textContent = payload.status || "Belum ada candle tertutup dari INDODAX";
    }
    requestAnimationFrame(redrawDrawings);
  }

  window.marketRadarUpdate = applySnapshot;
  window.marketRadarClear = (context) => {
    if (context && currentContext &&
        (currentContext.symbol !== context.symbol || currentContext.timeframe !== context.timeframe)) {
      drawings = []; undoStack = []; redoStack = []; selectedDrawing = -1;
    }
    latestBars = [];
    candleSeries.setData([]);
    emaSeries.setData([]);
    vwapSeries.setData([]);
    volumeSeries.setData([]);
    renderOhlcv(null);
    status.textContent = "Menunggu candle INDODAX…";
    redrawDrawings();
  };

  chart.timeScale().subscribeVisibleLogicalRangeChange(redrawDrawings);
  chart.subscribeCrosshairMove(redrawDrawings);
  if (typeof ResizeObserver !== "undefined") {
    const observer = new ResizeObserver(() => {
      chart.resize(Math.max(320, chartHost.clientWidth), Math.max(260, chartHost.clientHeight));
      sizeDrawingLayer();
    });
    observer.observe(chartHost);
  } else {
    window.addEventListener("resize", () => {
      chart.resize(Math.max(320, chartHost.clientWidth), Math.max(260, chartHost.clientHeight));
      sizeDrawingLayer();
    });
  }
  sizeDrawingLayer();
  setTool("select");
  window.marketRadarChartReady = true;
  status.textContent = "TradingView Lightweight Charts siap · menunggu data INDODAX";
  if (window.tkwry?.invoke) {
    window.tkwry.invoke("chart_ready", {}).catch(() => {});
  }
})();
"""Local browser chart powered by TradingView Lightweight Charts."""
from __future__ import annotations
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

CHART_HTML = r"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Market Radar · TradingView Chart</title>
<script src="https://unpkg.com/lightweight-charts@5.4.0/dist/lightweight-charts.standalone.production.js"></script>
<style>
*{box-sizing:border-box}body{margin:0;background:#0c111b;color:#e6edf7;font:13px Segoe UI,sans-serif}
main{height:100vh;display:flex;flex-direction:column;padding:12px;gap:9px}
header,.bar,.detail{background:#141d2b;border:1px solid #29364a;border-radius:8px;padding:10px 13px}
header{display:flex;justify-content:space-between;align-items:center}#pair{font-size:19px;font-weight:700}#signal{color:#f1c66d;margin-left:14px}
.bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}button{background:#202d40;color:#e6edf7;border:1px solid #34465f;border-radius:6px;padding:7px 12px;cursor:pointer}button.active{background:#24558a;border-color:#77b6ff;color:#fff}
label{color:#93a4bb}#tf{margin-left:auto;color:#93a4bb}.detail{font:600 12px Consolas,monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#chart{flex:1;min-height:260px;border:1px solid #29364a;border-radius:8px;overflow:hidden}footer{font-size:10px;color:#93a4bb;display:flex;justify-content:space-between}a{color:#93a4bb}
</style></head><body><main>
<header><div><span id="pair">Loading…</span><span id="signal">WAIT</span></div><span>INDODAX · Closed OHLCV</span></header>
<div class="bar"><button id="zin">＋ Zoom in</button><button id="zout">－ Zoom out</button><button id="fit">Fit chart</button><button id="refresh">↻ Refresh</button>
<label><input id="emaOn" type="checkbox" checked> EMA 9</label><label><input id="vwapOn" type="checkbox" checked> VWAP</label>
<button id="selectTool" class="active">Select</button><button id="trendTool">╱ Trendline</button><button id="horizontalTool">— Horizontal line</button><button id="clearDrawings">Clear drawings</button><span id="toolStatus">Tool: Select</span><span id="tf">—</span></div>
<div class="detail" id="detail">Menunggu data…</div><div id="chart"></div>
<footer><span>Scroll = zoom · Drag = pan · Crosshair = candle details</span><span>TradingView Lightweight Charts™ · <a href="https://www.tradingview.com/" target="_blank">TradingView</a></span></footer>
</main><script>
(()=>{const host=document.getElementById('chart'),out=document.getElementById('detail');
if(!window.LightweightCharts){out.textContent='Library chart tidak termuat. Periksa koneksi internet.';return;}
const {createChart,CandlestickSeries,LineSeries,HistogramSeries}=LightweightCharts;
const chart=createChart(host,{autoSize:true,layout:{background:{type:'solid',color:'#141d2b'},textColor:'#93a4bb',attributionLogo:true},
grid:{vertLines:{color:'#202c3d'},horzLines:{color:'#202c3d'}},rightPriceScale:{borderColor:'#34445a'},
timeScale:{borderColor:'#34445a',timeVisible:true},handleScroll:{mouseWheel:false,pressedMouseMove:true},handleScale:{mouseWheel:true,pinch:true,axisPressedMouseMove:true}});
const cs=chart.addSeries(CandlestickSeries,{upColor:'#47d7a0',downColor:'#ff737e',borderUpColor:'#47d7a0',borderDownColor:'#ff737e',wickUpColor:'#47d7a0',wickDownColor:'#ff737e'});
const es=chart.addSeries(LineSeries,{color:'#77b6ff',lineWidth:2,title:'EMA 9',priceLineVisible:false});
const vs=chart.addSeries(LineSeries,{color:'#f1c66d',lineWidth:2,title:'VWAP',priceLineVisible:false});
const hs=chart.addSeries(HistogramSeries,{priceScaleId:'volume',priceFormat:{type:'volume'}},1);chart.panes()[1]?.setHeight(90);
let rows=[];
const fmt=x=>x==null?'—':Number(x).toLocaleString('en-US',{maximumFractionDigits:10});
function detail(r){out.textContent=new Date(Number(r.time)*1000).toLocaleString('id-ID',{timeZone:'Asia/Jakarta'})+' WIB | O '+fmt(r.open)+' H '+fmt(r.high)+' L '+fmt(r.low)+' C '+fmt(r.close)+' | EMA9 '+fmt(r.ema9)+' VWAP '+fmt(r.vwap)+' VOL '+fmt(r.volume);}
async function load(){try{let res=await fetch('/data?'+Date.now(),{cache:'no-store'});let d=await res.json();if(!d.candles?.length){out.textContent='Belum ada candle tertutup.';return;}
let range=chart.timeScale().getVisibleLogicalRange();rows=d.candles;
cs.setData(rows.map(r=>({time:+r.time,open:+r.open,high:+r.high,low:+r.low,close:+r.close})));
es.setData(rows.filter(r=>r.ema9!=null).map(r=>({time:+r.time,value:+r.ema9})));
vs.setData(rows.filter(r=>r.vwap!=null).map(r=>({time:+r.time,value:+r.vwap})));
hs.setData(rows.map(r=>({time:+r.time,value:+(r.volume||0),color:+r.close>=+r.open?'rgba(71,215,160,.45)':'rgba(255,115,126,.45)'})));
if(range){try{chart.timeScale().setVisibleLogicalRange(range)}catch(_){}}else chart.timeScale().fitContent();
document.getElementById('pair').textContent=d.symbol+' / IDR';document.getElementById('signal').textContent=d.signal+' · '+(d.signal_reason||'');
document.getElementById('tf').textContent=d.timeframe+' · '+rows.length+' closed candles';detail(rows[rows.length-1]);
}catch(e){out.textContent='Gagal memperbarui data: '+e.message;}}
const drawings=[];let activeTool='select',pendingTrendPoint=null;
const toolStatus=document.getElementById('toolStatus');
function chooseTool(name){activeTool=name;pendingTrendPoint=null;
 for(const id of ['selectTool','trendTool','horizontalTool'])document.getElementById(id).classList.toggle('active',id===({select:'selectTool',trend:'trendTool',horizontal:'horizontalTool'}[name]));
 toolStatus.textContent=name==='select'?'Tool: Select':name==='trend'?'Trendline: klik titik pertama lalu titik kedua':'Horizontal line: klik level harga';host.style.cursor=name==='select'?'crosshair':'crosshair';}
function clearDrawings(){for(const item of drawings){if(item.kind==='series')chart.removeSeries(item.series);else if(item.kind==='price')cs.removePriceLine(item.line);}drawings.length=0;pendingTrendPoint=null;toolStatus.textContent='Semua drawing dihapus';}
chart.subscribeClick(param=>{if(activeTool==='select'||!param.point||param.time==null)return;const price=cs.coordinateToPrice(param.point.y);if(price==null)return;
 if(activeTool==='horizontal'){const line=cs.createPriceLine({price,color:'#b48cff',lineWidth:2,lineStyle:0,axisLabelVisible:true,title:'Level'});drawings.push({kind:'price',line});toolStatus.textContent='Horizontal line ditambahkan';return;}
 const point={time:param.time,value:price};if(!pendingTrendPoint){pendingTrendPoint=point;toolStatus.textContent='Pilih titik kedua untuk menyelesaikan trendline';return;}
 const points=[pendingTrendPoint,point].sort((a,b)=>Number(a.time)-Number(b.time));const series=chart.addSeries(LineSeries,{color:'#b48cff',lineWidth:2,priceLineVisible:false,lastValueVisible:false,title:'Trendline'});series.setData(points);drawings.push({kind:'series',series});pendingTrendPoint=null;toolStatus.textContent='Trendline ditambahkan';});
chart.subscribeCrosshairMove(p=>{if(!p.time)return;let r=rows.find(x=>+x.time===+p.time);if(r)detail(r)});
document.getElementById('zin').onclick=()=>chart.timeScale().zoomIn();document.getElementById('zout').onclick=()=>chart.timeScale().zoomOut();
document.getElementById('fit').onclick=()=>chart.timeScale().fitContent();document.getElementById('refresh').onclick=load;
document.getElementById('emaOn').onchange=e=>es.applyOptions({visible:e.target.checked});document.getElementById('vwapOn').onchange=e=>vs.applyOptions({visible:e.target.checked});
document.getElementById('selectTool').onclick=()=>chooseTool('select');document.getElementById('trendTool').onclick=()=>chooseTool('trend');
document.getElementById('horizontalTool').onclick=()=>chooseTool('horizontal');document.getElementById('clearDrawings').onclick=clearDrawings;
new ResizeObserver(()=>chart.applyOptions({width:host.clientWidth,height:host.clientHeight})).observe(host);load();setInterval(load,3000);
})();
</script></body></html>"""

class TradingViewChartServer:
    """Serve chart HTML and current INDODAX analysis on loopback only."""
    def __init__(self, provider: Callable[[], dict[str, Any]]) -> None:
        self.provider=provider
        self.server: ThreadingHTTPServer | None=None
        self.thread: threading.Thread | None=None
        self.url: str | None=None

    def open(self) -> str:
        if self.server is None:
            provider,page=self.provider,CHART_HTML
            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):
                    if self.path.split("?",1)[0]=="/":
                        body=page.encode(); mime="text/html; charset=utf-8"
                    elif self.path.split("?",1)[0]=="/data":
                        try: body=json.dumps(provider(),allow_nan=False).encode()
                        except Exception as exc: body=json.dumps({"error":str(exc)}).encode()
                        mime="application/json; charset=utf-8"
                    else: self.send_error(404); return
                    self.send_response(200);self.send_header("Content-Type",mime)
                    self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)))
                    self.end_headers();self.wfile.write(body)
                def log_message(self,*_args): pass
            self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
            self.server.daemon_threads=True
            self.url=f"http://127.0.0.1:{self.server.server_address[1]}/"
            self.thread=threading.Thread(target=self.server.serve_forever,daemon=True,name="MarketRadarChart")
            self.thread.start()
        webbrowser.open(self.url)
        return self.url

    def close(self) -> None:
        if self.server is not None:
            self.server.shutdown();self.server.server_close()
            self.server=None;self.thread=None;self.url=None

"""Render an offline, read-only GPU rental scan."""

import base64
import json
import os
import tempfile
from pathlib import Path

from scanner_api import FOOTER


# Filter field geometry follows Figma SDS SelectField, mapped in figma/sds
# at 05525f75192a3aa5d5690c5e41277ebd19d2efe1 (node 2136:2336).
_LOGO_PATH = Path(__file__).resolve().parent / "docs" / "media" / "rys-logo.svg"


def write_report(path, data):
    """Atomically replace the dashboard, even while a browser is reading it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as handle:
            temp_name = handle.name
            logo = base64.b64encode(_LOGO_PATH.read_bytes()).decode("ascii")
            before, after = _PAGE.replace("__RYS_LOGO__", logo).split("__SCAN_PAYLOAD__")
            handle.write(before.encode("utf-8"))
            offset = handle.tell()
            encoded = payload.encode("ascii")
            handle.write(encoded)
            handle.write(after.encode("utf-8"))
            # The dashboard and API read the same JSON bytes from one atomic file.
            handle.write(FOOTER % (offset, len(encoded)))
        os.replace(temp_name, path)
    finally:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)


_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="light">
  <title>Rental Yield Scanner</title>
  <style>
    :root{color-scheme:light;--page:#f7f7f7;--paper:#fff;--ink:#111;--sub:#535353;
      --rule:#d1d1d1;--soft:#ebebeb;--mono:"IBM Plex Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
      --sans:Inter,"Helvetica Neue",Arial,sans-serif;--gutter:clamp(16px,4vw,70px)}
    *{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:15px/1.48 var(--sans)}
    a{color:inherit;text-underline-offset:3px}a:hover{text-decoration-thickness:2px}
    :focus-visible{outline:3px double currentColor;outline-offset:3px}
    .skip{position:absolute;top:-80px;left:12px;padding:9px;color:#fff;background:#000;z-index:5}.skip:focus{top:8px}
    .mast{background:#000;color:#fff}.mast-inner,main{max-width:1600px;margin:auto;padding-inline:var(--gutter)}
    .mast-inner{display:flex;align-items:center;justify-content:space-between;gap:20px;min-height:135px}
    .identity{display:flex;align-items:center;gap:clamp(14px,2vw,30px)}
    .identity img{height:clamp(58px,7vw,92px);width:auto;display:block}
    h1,h2,h3,p{margin:0}h1{font-size:clamp(29px,4.1vw,66px);line-height:1;letter-spacing:-.066em;font-weight:650}
    .mast nav{display:flex;flex-wrap:wrap;gap:22px}.mast nav a{font-size:.85rem;text-decoration:none;color:#eee}
    .mast nav a:hover,.mast nav a:focus-visible{text-decoration:underline}
    main{padding-bottom:58px}.scanline{display:flex;align-items:center;justify-content:space-between;
      flex-wrap:wrap;gap:9px;padding:12px 0;border-bottom:1px solid #101010}
    .meta,.note,small,.page-control{color:var(--sub)}.meta{font:.77rem var(--mono)}
    .status{font:600 .76rem var(--mono);display:inline-flex;align-items:center;gap:7px}
    .status::before{content:"";border:1px solid currentColor;background:currentColor;width:8px;height:8px;border-radius:50%}
    .neutral::before{background:transparent}.warn,.bad{text-decoration:underline;text-decoration-style:dashed}
    .warn::before,.bad::before{border-radius:0;transform:rotate(45deg);background:transparent}
    #errors:empty{display:none}#errors{margin:14px 0 0;border:1px solid #555;border-left:6px solid #151515;padding:12px 16px;
      background:#fff;overflow-wrap:anywhere}#errors ul{margin:4px 0 0;padding-left:21px}
    .metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-bottom:1px solid #151515;background:var(--paper)}
    .metric{padding:21px clamp(16px,2.3vw,44px);min-width:0;border-right:1px solid var(--rule)}
    .metric:first-child{padding-left:0}.metric:last-child{border:0}
    .metric{background:var(--page)}.metric>span,.kicker{font:650 .73rem var(--mono);text-transform:uppercase;letter-spacing:.08em}
    .metric strong{font:600 clamp(32px,4vw,57px)/1.12 var(--sans);letter-spacing:-.07em;display:block;margin-top:8px;
      font-variant-numeric:tabular-nums;overflow-wrap:anywhere}.metric small{display:block;margin-top:4px;font-size:.82rem}
    section{margin-top:36px;scroll-margin-top:18px}.section-head,.page-control,.controls{display:flex;align-items:center;
      justify-content:space-between;gap:12px;flex-wrap:wrap}.section-head{margin-bottom:5px}
    h2{font-size:clamp(1.5rem,2.8vw,2.5rem);font-weight:600;letter-spacing:-.055em;line-height:1.13}
    h3{font-size:clamp(1.1rem,1.7vw,1.45rem);font-weight:600;letter-spacing:-.04em}.note{font-size:.87rem;max-width:98ch}
    .controls{justify-content:flex-start;align-items:end;margin:13px 0 16px;gap:10px}
    label{display:grid;gap:4px;font-size:.8rem;font-weight:600;color:var(--sub)}button,select{font:inherit;
      min-height:38px;background:#fff;color:#171717;border:1px solid #aaa;border-radius:6px;padding:8px 13px}
    select{font-size:.9rem;min-width:125px}button{cursor:pointer}button:disabled{opacity:.45;cursor:default}
    .charts{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(270px,1fr);gap:16px}
    #spread-explanation{margin:-5px 0 14px}
    figure{margin:0;min-width:0}.panel{background:var(--paper);border:1px solid #bdbdbd;padding:20px clamp(15px,2vw,30px)}
    figcaption p{font-size:.8rem;color:var(--sub);margin-top:3px}.dark{background:#141414;color:#fff;border-color:#141414}
    .dark figcaption p,.dark .graph-empty{color:#bebebe}
    .plot{margin-top:17px}.bar-row,.axis-row{display:grid;grid-template-columns:minmax(100px,.38fr) minmax(48px,1fr) 86px;
      align-items:center;gap:12px;min-height:23px;font:.74rem var(--mono)}
    .bar-key{white-space:nowrap}.rail{height:16px;position:relative;
      background:repeating-linear-gradient(90deg,#e4e4e4 0 1px,transparent 1px 25%);border-right:1px solid #e4e4e4}
    .rail:before{position:absolute;content:"";top:0;bottom:0;left:50%;border-left:1px solid #aaa}
    .bar{height:8px;top:4px;position:absolute;background:#151515}.bar.negative{background:repeating-linear-gradient(135deg,#555 0 1px,#ddd 1px 3px)}
    .bar.zero{height:6px;width:2px;top:5px}.axis-row{min-height:18px;color:var(--sub);font-size:.66rem}
    .axis{display:flex;justify-content:space-between;margin-top:4px;gap:4px}.plot-value{text-align:right;font-variant-numeric:tabular-nums}
    .outcomes-layout{display:flex;align-items:center;gap:clamp(16px,2.6vw,40px);margin-top:22px}
    .ring{height:clamp(90px,9.8vw,150px);aspect-ratio:1;border-radius:50%;display:grid;place-items:center;
      flex:none;background:#3c3c3c}.ring-value{width:73%;height:73%;border-radius:50%;background:#141414;
      display:flex;align-items:center;justify-content:center;flex-direction:column}.ring-value strong{font:550 clamp(22px,2.5vw,38px)/1 var(--sans);letter-spacing:-.06em}
    .ring-value span{font:.64rem var(--mono);letter-spacing:.035em;text-transform:uppercase;margin-top:3px}
    .legend{flex:1;margin:0;list-style:none;padding:0;font:.77rem var(--mono)}.legend li{display:grid;
      grid-template-columns:9px 1fr auto;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid #3b3b3b}
    .legend li:last-child{border-bottom:0}.swatch{width:8px;height:8px}.graph-empty{margin:18px 0;color:var(--sub);font-size:.86rem}
    .table-title{margin:22px 0 8px}.container{border-top:2px solid #171717;background:#fff;border-bottom:1px solid #aaa}
    .scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.86rem}th,td{padding:11px 12px;
      text-align:left;vertical-align:top;border-bottom:1px solid var(--rule)}thead{background:#ededed}
    th{font-size:.72rem;font-weight:650;white-space:nowrap}tbody tr:last-child td{border-bottom:0}
    tbody tr:hover,tbody tr:focus-within{background:#f7f7f7}.num{text-align:right;white-space:nowrap;font-family:var(--mono)}
    .gain,.loss{font-weight:700}.primary{display:block;font-weight:650}.detail{display:block;color:var(--sub);
      font-size:.75rem;line-height:1.38;margin-top:3px;font-weight:400}.record{min-width:115px;overflow-wrap:anywhere}
    .empty{padding:24px 16px;color:var(--sub)}.page-control{padding:8px 12px;border-top:1px solid var(--rule);font-size:.8rem}
    .buttons{display:flex;gap:6px}.buttons button{font-size:.8rem;padding:4px 10px;min-height:30px}
    #history-totals{color:var(--sub);font:.75rem var(--mono);margin:8px 0}
    .timeline{margin-bottom:14px}.line-row,.line-axis{display:grid;grid-template-columns:minmax(145px,.34fr) minmax(58px,1fr) 72px;
      gap:14px;align-items:center;min-height:26px;font:.75rem var(--mono)}.line-key,.line-row .plot-value{overflow-wrap:anywhere}
    .line-track{height:14px;background:#efefef;position:relative;border-left:1px solid #bcbcbc;border-right:1px solid #bcbcbc}
    .segment{position:absolute;height:4px;top:5px;background:#272727}.point{position:absolute;transform:translateX(-50%);
      height:8px;width:8px;top:3px;border-radius:50%;background:#111;border:1px solid #111}
    .point.open{background:#fff}.line-axis{font-size:.67rem;color:var(--sub)}.line-axis .axis{margin-top:0}
    .sourcegrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:14px;margin:14px 0}
    .source{padding:15px 18px;background:white;border:1px solid var(--rule)}.source p{margin:5px 0;color:var(--sub);font-size:.84rem}
    .source a{font-size:.84rem;display:inline-block;margin:3px 10px 3px 0}#coverage{margin:6px 0;padding-left:18px;color:var(--sub);font-size:.84rem}
    #run{margin-top:10px}.sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;clip:rect(0,0,0,0);overflow:hidden;white-space:nowrap;border:0}
    @media(max-width:880px){.mast-inner{min-height:108px}.charts{grid-template-columns:1.3fr 1fr}.outcomes-layout{gap:12px}.bar-row,.axis-row{grid-template-columns:97px 1fr 58px;gap:6px}}
    @media(max-width:700px){.mast-inner{flex-wrap:wrap;padding-block:14px;gap:10px}.mast nav{gap:20px}.mast nav a{font-size:.78rem}
      .charts{grid-template-columns:1fr}.metric{padding:12px 9px}.metric>span{font-size:.62rem}.metric strong{font-size:clamp(22px,6vw,39px)}
      .metric small{font-size:.68rem}.scanline{gap:7px}.meta,.status{font-size:.66rem}.outcomes-layout{gap:24px}.ring{height:100px}
      .controls{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.controls label,.controls select{min-width:0;max-width:100%}
      .panel{padding:15px}.note{font-size:.83rem}.bar-row,.axis-row{grid-template-columns:96px 1fr 62px}.line-row,.line-axis{grid-template-columns:103px 1fr 52px;gap:5px}
      section{margin-top:26px}.meta{line-height:1.5}}
  </style>
</head>
<body>
<a class="skip" href="#offers">Skip to rental offers</a>
<header class="mast">
  <div class="mast-inner">
    <div class="identity"><img src="data:image/svg+xml;base64,__RYS_LOGO__" alt="RYS"><h1>Rental Yield Scanner</h1></div>
    <nav aria-label="Dashboard sections"><a href="#offers">Offers</a><a href="#history">History</a><a href="#sources">Sources</a></nav>
  </div>
</header>
<main>
  <div class="scanline"><span id="freshness" class="status neutral">Saved scan</span><span id="asof" class="meta"></span></div>
  <noscript><p>This local report uses JavaScript to display the saved scan and check its age.</p></noscript>
  <div id="errors"></div>
  <div class="metrics" aria-label="Last scan summary">
    <div class="metric"><span>Matches above break-even</span><strong id="positive">—</strong><small id="counts"></small></div>
    <div class="metric"><span>Best estimated net / hour</span><strong id="best">—</strong><small id="best-offer"></small></div>
    <div class="metric"><span>Consecutive observation</span><strong id="span">—</strong><small id="span-note"></small></div>
  </div>
  <section id="offers">
    <div class="section-head"><h2>Rental offers</h2></div>
    <p class="note">Revenue uses the bid depth for one modeled rental session. A spot rental bid floor is the lowest advertised bid.
      A winning bid can cost more, and capacity can be interrupted.</p>
    <div class="controls">
      <label>Coin<select id="coin"><option value="">All coins</option></select></label>
      <label>GPU<select id="gpu"><option value="">All GPUs</option></select></label>
      <label>Rental type<select id="kind"><option value="">All types</option></select></label>
      <label>Result<select id="result"><option value="">All results</option><option value="positive">Estimated positive</option>
        <option value="pearl-spread">Pearl spread ≥ $0.20/PRL</option>
        <option value="negative">Below break-even</option><option value="flat">Break-even</option>
        <option value="unknown">Unknown</option></select></label>
      <label>Sort<select id="sort"><option value="profit">Highest net / hour</option>
        <option value="gap">Closest to break-even</option><option value="duration">Longest observed</option>
        <option value="cost">Lowest rental cost</option></select></label>
    </div>
    <p class="note" id="spread-explanation" hidden>The video's Pearl rule requires a net sale price at least $0.20 above cost per PRL.
      For coins with different unit prices, compare the percentage return on modeled rental cost.</p>
    <div class="charts">
      <figure class="panel"><figcaption><h3>Hourly margin by GPU</h3><p>Best estimated net per GPU, in USD/hour. Each label shows the coin producing that estimate.</p></figcaption><div class="plot" id="margin-chart"></div></figure>
      <figure class="panel dark"><figcaption><h3>Offer outcomes</h3><p>Coin–offer matches in the selected results.</p></figcaption><div id="outcomes-chart"></div></figure>
    </div>
    <h3 class="table-title">Matching offers</h3>
    <div class="container"><div class="scroll" tabindex="0" role="region" aria-label="Rental offers table">
      <table><caption class="sr">Coin and GPU rental estimates at the last scan</caption>
        <thead><tr><th>Coin / GPU</th><th>Rental offer</th><th>Model rate</th>
        <th class="num">Total cost / h</th><th class="num">Revenue / h</th><th class="num">Net / h</th>
        <th class="num">Net / 24 h</th><th>Positive span</th><th>Session cash timing</th></tr></thead>
        <tbody id="offer-body"></tbody></table></div>
      <div class="page-control"><span id="offer-count"></span><div class="buttons">
        <button id="offer-prev" aria-label="Previous offers page">Previous</button>
        <button id="offer-next" aria-label="Next offers page">Next</button></div></div></div>
  </section>
  <section id="history">
    <div class="section-head"><h2>Observed positive windows</h2></div>
    <p id="history-totals"></p>
    <p class="note">A window spans the first through the last consecutive positive scan for an offer and coin.
      A single observation spans zero time. Availability between scans and actual rental earnings are unverified.</p>
    <div class="controls"><label>Window status<select id="history-filter"><option value="">All windows</option>
       <option value="open">Open at last scan</option><option value="closed">Closed</option></select></label></div>
    <figure class="panel timeline"><figcaption><h3>Recent observation spans</h3><p>First to last positive scan for up to six recent windows. A hollow endpoint means open at the last scan.</p></figcaption><div class="plot" id="history-chart"></div></figure>
    <div class="container"><div class="scroll" tabindex="0" role="region" aria-label="Profitable windows table">
      <table><caption class="sr">Observed profitable windows, most recent first</caption>
      <thead><tr><th>Coin / GPU</th><th>Rental offer</th><th>First positive</th><th>Last positive</th>
      <th>Observed span</th><th class="num">Peak net / h</th><th>Outcome</th></tr></thead>
      <tbody id="window-body"></tbody></table></div>
      <div class="page-control"><span id="window-count"></span><div class="buttons">
        <button id="window-prev" aria-label="Previous windows page">Previous</button>
        <button id="window-next" aria-label="Next windows page">Next</button></div></div></div>
  </section>
  <section id="sources"><div class="section-head"><h2>Sources and assumptions</h2></div>
    <p class="note" id="assumptions"></p><div class="sourcegrid" id="market"></div>
    <ul id="coverage"></ul><p class="note" id="run"></p>
  </section>
</main>
<script id="scan-data" type="application/json">__SCAN_PAYLOAD__</script>
<script>
'use strict';
const scan = JSON.parse(document.getElementById('scan-data').textContent);
const el = id => document.getElementById(id);
const number = value => typeof value === 'number' && Number.isFinite(value);
const rows = scan.rows || [], windows = scan.windows || [];
const limit = 25, pages = {offer:0, window:0};
const fmt = (value, digits=2) => number(value) ? value.toLocaleString(undefined,
  {maximumFractionDigits:digits}) : '—';
const money = (value,digits=3) => number(value) ? (value < 0 ? '−' : '') +
  '$' + Math.abs(value).toFixed(digits) : '—';
const signed = (value,digits=3) => (number(value) && value > 0 ? '+' : '') + money(value,digits);
const stamp = value => number(value) ? new Date(value*1000).toLocaleString(undefined,
  {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',timeZoneName:'short'}) : '—';
function duration(value) {
  if (!number(value)) return '—';
  const sec = Math.max(0,Math.floor(value));
  if (sec < 60) return sec+'s';
  if (sec < 3600) return Math.floor(sec/60)+'m '+sec%60+'s';
  if (sec < 86400) return Math.floor(sec/3600)+'h '+Math.floor(sec%3600/60)+'m';
  return Math.floor(sec/86400)+'d '+Math.floor(sec%86400/3600)+'h';
}
function add(parent,tag,text,cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  parent.appendChild(node);
  return node;
}
function link(parent,label,uri) {
  let parsed;
  try {parsed = new URL(uri);} catch (_) {}
  if (!parsed || !['https:','http:'].includes(parsed.protocol)) return add(parent,'span',label);
  const a = add(parent,'a',label); a.href = parsed.href; a.target='_blank';
  a.rel='noopener noreferrer'; return a;
}
const text = (id,value) => {el(id).textContent=value;};
const fieldNames = {positive:'Estimated positive',negative:'Below break-even',flat:'Break-even',unknown:'Unknown'};
if(number(scan.window_count)) {
  const recent=number(scan.window_limit) && scan.window_count>windows.length ?
    ' · latest '+fmt(windows.length,0)+' shown' : '';
  text('history-totals',fmt(scan.window_count,0)+' recorded · '+fmt(scan.open_count,0)+' open · '+
    fmt(scan.closed_count,0)+' closed'+recent);
}
const label = value => String(value ?? '—').replaceAll('_',' ');
function details(parent,main,sub) {
  add(parent,'span',main,'primary');
  if (sub) add(parent,'span',sub,'detail');
}
function freshness() {
  const age = Date.now()/1000 - scan.now;
  const stale = !number(scan.now) || age < -30 || age > Math.max(30,(scan.interval || 60)*1.5+15);
  const tag = el('freshness');
  if (stale) {
    tag.textContent=age < -30 ? 'Scan time is ahead of this clock' : 'Stale scan · refresh overdue';
    tag.className='status bad';
  } else if ((scan.status || []).length) {
    tag.textContent='Partial scan · source errors'; tag.className='status warn';
  } else {
    tag.textContent='Last scan · '+duration(Math.max(0,age))+' ago'; tag.className='status good';
  }
}
text('asof','Snapshot '+stamp(scan.now)+' · poll interval '+duration(scan.interval));
const positive=rows.filter(r=>r.state==='positive');
const estimates=rows.filter(r=>number(r.profit_hour) && r.state!=='unknown');
const best=estimates.reduce((v,r)=>!v || r.profit_hour>v.profit_hour ? r : v,null);
const longest=positive.filter(r=>number(r.seconds)).reduce((v,r)=>!v || r.seconds>v.seconds ? r : v,null);
text('positive',String(positive.length));
text('counts',fmt(rows.length,0)+' coin–offer matches in snapshot');
text('best',best ? signed(best.profit_hour) : '—');
text('best-offer',best ? [best.coin,best.gpu,label(best.kind)].join(' · ') : 'No priced estimate');
text('span',longest ? duration(longest.seconds) : '—');
text('span-note',longest ? 'Longest open · '+longest.coin+' · '+longest.gpu : 'No positive matches at last scan');
if ((scan.status || []).length) {
  add(el('errors'),'strong','Source errors'); const list = add(el('errors'),'ul');
  scan.status.forEach(message=>add(list,'li',message));
}
const universe = rows.concat(windows);
for (const key of ['coin','gpu','kind']) {
  const values = new Set(universe.map(x=>x[key]).filter(x=>typeof x==='string' && x));
  if(key==='coin') Object.keys(scan.market_info || {}).forEach(v=>values.add(v));
  Array.from(values).sort((a,b)=>a.localeCompare(b)).forEach(v=>el(key).add(new Option(label(v),v)));
}
const controls=['coin','gpu','kind','result','sort','history-filter'];
const storageKey='gpu-scan-view:'+location.pathname;
try {
  const saved=JSON.parse(sessionStorage.getItem(storageKey) || '{}');
  controls.forEach(k=>{if(Array.from(el(k).options).some(o=>o.value===saved[k])) el(k).value=saved[k];});
  for(const k of Object.keys(pages)) if(Number.isSafeInteger(saved[k]) && saved[k]>=0) pages[k]=saved[k];
} catch (_) {}
function persist() {
  try {sessionStorage.setItem(storageKey,JSON.stringify({...pages,
    ...Object.fromEntries(controls.map(k=>[k,el(k).value]))}));} catch (_) {}
}
function matches(r) {return ['coin','gpu','kind'].every(k=>!el(k).value || r[k]===el(k).value);}
function score(r) {
  const sort=el('sort').value;
  if(sort==='cost') return number(r.total_hour) ? r.total_hour : Infinity;
  if(sort==='duration') return r.state==='positive' && number(r.seconds) ? -r.seconds : Infinity;
  if(!number(r.profit_hour) || r.state==='unknown') return Infinity;
  return sort==='gap' ? Math.abs(r.profit_hour) : -r.profit_hour;
}
function renderPage(prefix,body,items,cols,empty,draw) {
  const count = items.length, maxPage = Math.max(0,Math.ceil(count/limit)-1);
  pages[prefix]=Math.min(pages[prefix],maxPage);
  const start=pages[prefix]*limit;
  body.replaceChildren();
  if (!count) {
    const td=add(add(body,'tr'),'td',empty,'empty'); td.colSpan=cols;
  } else items.slice(start,start+limit).forEach(item=>draw(add(body,'tr'),item));
  text(prefix+'-count',count ? fmt(start+1,0)+'–'+fmt(Math.min(count,start+limit),0)+' of '+fmt(count,0) : '0 results');
  el(prefix+'-prev').disabled=pages[prefix]===0;
  el(prefix+'-next').disabled=pages[prefix]>=maxPage;
}
function renderMargins(items) {
  const plot=el('margin-chart'); plot.replaceChildren();
  const gpuBest=new Map();
  for(const row of items) {
    if(row.state==='unknown' || !number(row.profit_hour)) continue;
    const current=gpuBest.get(row.gpu);
    if(!current || current.profit_hour<row.profit_hour) gpuBest.set(row.gpu,row);
  }
  if(!gpuBest.size) {
    add(plot,'p',items.length ? 'No priced estimates for these offers.' : 'No offers match these filters.','graph-empty');
    return;
  }
  const winners=[...gpuBest.values()].sort((a,b)=>String(a.gpu).localeCompare(String(b.gpu)));
  const max=Math.max(...winners.map(row=>Math.abs(row.profit_hour)));
  const unit=10**Math.floor(Math.log10(max || .01));
  const scale=max ? Math.ceil(max/unit*2)*unit/2 : .01;
  for(const row of winners) {
    const band=add(plot,'div',null,'bar-row');
    add(band,'span',row.gpu+' · '+row.coin,'bar-key');
    const track=add(band,'div',null,'rail'); track.setAttribute('aria-hidden','true');
    const value=row.profit_hour, width=50*Math.abs(value)/scale;
    const bar=add(track,'span',null,'bar'+(value<0 ? ' negative' : value===0 ? ' zero' : ''));
    bar.style.left=(value<0 ? 50-width : 50)+'%';
    if(value!==0) bar.style.width=width+'%';
    add(band,'span',signed(value),'plot-value');
  }
  const band=add(plot,'div',null,'axis-row'); band.setAttribute('aria-hidden','true');
  add(band,'span',''); const axis=add(band,'div',null,'axis');
  [-scale,0,scale].forEach(n=>add(axis,'span',n===0 ? '0' : signed(n)));
}
const outcomes=[
  {state:'positive',label:'Positive',color:'#fff'}, {state:'negative',label:'Below break-even',color:'#b0b0b0'},
  {state:'flat',label:'Break-even',color:'#747474'}, {state:'unknown',label:'Unknown',color:'#414141'}
];
function renderOutcomes(items) {
  const chart=el('outcomes-chart');chart.replaceChildren();
  if(!items.length){add(chart,'p','No matching results to group.','graph-empty');return;}
  const layout=add(chart,'div',null,'outcomes-layout');
  const ring=add(layout,'div',null,'ring');ring.setAttribute('aria-hidden','true');
  const center=add(ring,'div',null,'ring-value');add(center,'strong',fmt(items.length,0));add(center,'span','matches');
  const counts=new Map();
  for(const r of items) counts.set(r.state,(counts.get(r.state) || 0)+1);
  const legend=add(layout,'ul',null,'legend'), stops=[];let offset=0;
  for(const o of outcomes) {
    const count=counts.get(o.state) || 0;
    if(count){const next=offset+count/items.length*100;stops.push(o.color+' '+offset+'% '+next+'%');offset=next;}
    const line=add(legend,'li');const swatch=add(line,'span',null,'swatch');swatch.style.background=o.color;
    add(line,'span',o.label);add(line,'strong',fmt(count,0));
  }
  if(stops.length===1) ring.style.background=stops[0].split(' ')[0];
  else if(stops.length) ring.style.background='conic-gradient('+stops.join(',')+')';
}
function renderTimeline(items) {
  const chart=el('history-chart');chart.replaceChildren();
  const shown=items.filter(w=>number(w.start) && number(w.last) && w.last>=w.start).slice(0,6);
  if(!shown.length){add(chart,'p','No observed positive spans in this selection.','graph-empty');return;}
  const lo=Math.min(...shown.map(w=>w.start)), hi=Math.max(...shown.map(w=>w.last));
  const where=at=>hi===lo ? 50 : 100*(at-lo)/(hi-lo);
  for(const w of shown) {
    const line=add(chart,'div',null,'line-row');
    const key=add(line,'span',w.coin+' · '+w.gpu,'line-key');add(key,'span','#'+w.id+' · '+label(w.kind),'detail');
    const track=add(line,'div',null,'line-track');track.setAttribute('aria-hidden','true');
    const start=where(w.start),end=where(w.last);
    const segment=add(track,'i',null,'segment');segment.style.left=start+'%';segment.style.width=(end-start)+'%';
    const point=add(track,'i',null,'point'+(w.end==null ? ' open' : ''));point.style.left=end+'%';
    const value=add(line,'span',duration(w.last-w.start),'plot-value');
    add(value,'span',stamp(w.start)+' through '+stamp(w.last)+', '+(w.end==null?'open':'closed'),'sr');
  }
  const band=add(chart,'div',null,'line-axis');band.setAttribute('aria-hidden','true');
  add(band,'span','');const axis=add(band,'div',null,'axis');
  add(axis,'span',stamp(lo));if(hi!==lo) add(axis,'span',stamp(hi));
}
function matchesResult(r, selected) {
  if(selected!=='pearl-spread') return !selected || r.state===selected;
  if(r.coin!=='PRL' || r.state!=='positive' || !number(r.profit_hour) || r.profit_hour<=0 ||
     !number(r.sale_coin) || !number(r.cost_coin)) return false;
  // USD decimal inputs at the inclusive boundary can differ by one binary rounding unit.
  const rounding=Number.EPSILON*Math.max(1,Math.abs(r.sale_coin),Math.abs(r.cost_coin));
  return r.sale_coin-r.cost_coin>=0.20-rounding;
}
function render() {
  const selected=el('result').value;
  el('spread-explanation').hidden=selected!=='pearl-spread';
  const filtered=rows.filter(r=>matches(r) && matchesResult(r,selected));
  filtered.sort((a,b)=>score(a)-score(b));
  renderMargins(filtered);
  renderOutcomes(filtered);
  const offerEmpty=rows.length ? 'No offers match these filters. Select all results to see the nearest alternatives.'
    : 'No matching rental offers were returned in this scan. Source status and coverage appear below.';
  renderPage('offer',el('offer-body'),filtered,9,offerEmpty,(tr,r)=>{
    details(add(tr,'td'),r.coin || '—',r.gpu);
    const offer=add(tr,'td',null,'record');
    link(offer,(r.provider || 'Offer')+' #'+(r.id ?? '—'),r.url);
    add(offer,'span',[label(r.kind),r.location].filter(Boolean).join(' · '),'detail');
    const model=add(tr,'td');
    link(model,fmt(r.hashrate)+' '+(r.unit || ''),r.benchmark_url);
    if(number(r.power_w)) add(model,'span',fmt(r.power_w,0)+' W cap','detail');
    if(r.profile_note) model.title=r.profile_note;
    const hourly=add(tr,'td',null,'num');
    details(hourly,money(r.total_hour),number(r.price_hour) ?
      money(r.price_hour)+(r.kind==='interruptible' ? ' bid floor' : ' rental') : '');
    if(number(r.cost_coin)) add(hourly,'span',money(r.cost_coin,4)+' cost/'+r.coin,'detail');
    const proceeds=add(tr,'td',null,'num');
    details(proceeds,money(r.revenue_hour),
      number(r.coins_day) ? fmt(r.coins_day,4)+' '+r.coin+'/day' : '');
    if(number(r.sale_coin)) add(proceeds,'span',money(r.sale_coin,4)+' net/'+r.coin,'detail');
    const net=add(tr,'td',null,'num');
    add(net,'span',signed(r.profit_hour),r.state==='positive' ? 'gain' : (r.state==='negative' ? 'loss' : ''));
    add(net,'span',fieldNames[r.state] || 'Unknown','detail');
    if(r.state!=='unknown' && number(r.profit_hour) && number(r.total_hour) && r.total_hour>0) {
      const rate=r.profit_hour/r.total_hour*100;
      if(number(rate)) add(net,'span',(rate>0 ? '+' : '')+fmt(rate,1)+'% on cost','detail');
    }
    add(tr,'td',signed(r.daily_profit,2),'num');
    const period=add(tr,'td');
    if(r.state==='positive') {
      details(period,duration(r.seconds),fmt(r.samples,0)+' scan(s)');
      if(number(r.payback_minutes)) add(period,'span','Transfer recovery ≈ '+fmt(r.payback_minutes,1)+'m','detail');
    }
    else if(r.state==='unknown') add(period,'span',r.reason || 'Insufficient inputs','detail');
    else period.textContent='—';
    add(tr,'td',r.cash_timing || '—');
  });
  const wf=el('history-filter').value;
  const history=windows.filter(w=>matches(w) && (!wf || (wf==='open')===(w.end==null)));
  history.sort((a,b)=>(b.last ?? b.start ?? 0)-(a.last ?? a.start ?? 0));
  renderTimeline(history);
  const historyEmpty=windows.length ? 'No recorded windows match these filters.'
    : 'No profitable windows recorded yet. A first positive observation starts a window.';
  renderPage('window',el('window-body'),history,7,historyEmpty,(tr,w)=>{
    details(add(tr,'td'),w.coin || '—',w.gpu);
    details(add(tr,'td',null,'record'),'#'+(w.id ?? '—'),label(w.kind));
    add(tr,'td',stamp(w.start)); add(tr,'td',stamp(w.last));
    details(add(tr,'td'),duration(w.seconds),fmt(w.samples,0)+' scan(s)');
    add(tr,'td',signed(w.peak_profit),'num');
    const outcome = /missing|omitted|disappear|left|absent|not.seen/i.test(w.reason) ?
      'Left observed results' : (/gap/i.test(w.reason) ? 'Coverage gap' : label(w.reason));
    details(add(tr,'td'),w.end==null ? 'Open at last scan' : outcome,
      w.end==null ? '' : 'Closed '+stamp(w.end));
  });
  persist();
}
controls.forEach(k=>el(k).addEventListener('change',()=>{pages.offer=0;pages.window=0;render();}));
for(const k of Object.keys(pages)) for(const [dir,step] of [['prev',-1],['next',1]])
  el(k+'-'+dir).addEventListener('click',()=>{pages[k]+=step;render();});
const a=scan.assumptions || {};
const percent=v=>number(v) ? fmt(100*v,2)+'%' : '—';
text('assumptions','Productive time '+percent(a.productive)+' · sale fee '+percent(a.sell_fee)
  +(number(a.qtc_miner_fee) ? ' · QTC miner fee reserve '+percent(a.qtc_miner_fee) : '')
  +' · modeled downloads '+fmt(a.download_gb)+' GB and uploads '+fmt(a.upload_gb)+' GB over '
  +fmt(a.average_hours)+' hours. The 24-hour column extrapolates the session’s hourly net.');
Object.entries(scan.market_info || {}).forEach(([coin,m])=>{
  const card=add(el('market'),'div',null,'source');
  add(card,'h3',coin); const bid=Array.isArray(m.bids) ? m.bids[0] : null;
  if(number(m.coins_per_unit_day)) add(card,'p','Pool yield '+fmt(m.coins_per_unit_day,7)+' '+coin+
    ' per benchmark unit per day');
  if (Array.isArray(bid) && number(bid[0])) add(card,'p','Best spot buy bid '+money(bid[0],5)+
    (number(bid[1]) ? ' · '+fmt(bid[1])+' '+coin+' at that price' : ''));
  else add(card,'p','Spot buy bid unavailable');
  add(card,'p','Pool observation '+stamp(m.pool_time)); add(card,'p','Order book '+stamp(m.book_time));
  if(m.payout_note) add(card,'p',m.payout_note);
  const limits=m.settlement;
  if(limits) {
    add(card,'p','Pool minimum '+fmt(limits.payout_min,6)+' '+coin+' · default payout '+
      fmt(limits.payout_default,6)+' '+coin+' · '+(limits.cadence || 'schedule unknown'));
    if(number(limits.maturity_blocks)) {
      add(card,'p','Block maturity '+fmt(limits.maturity_blocks,0)+' confirmations'+
        (number(limits.block_seconds) ? ' (about '+duration(limits.block_seconds*limits.maturity_blocks)+')' : '')+
        '. '+(limits.maturity_note || ''));
    }
    if(number(limits.order_min_quote)) {
      const minCoin=number(limits.order_min_coins) ? fmt(limits.order_min_coins,8)+' '+coin+' and ' : '';
      add(card,'p','Minimum order '+minCoin+fmt(limits.order_min_quote,8)+' '+limits.quote_currency+
        ' · rules observed '+stamp(limits.exchange_rules_at));
    } else add(card,'p','Exchange minimum order unavailable');
    if(limits.pool_rules_source) link(card,'Payout rules',limits.pool_rules_source);
    if(limits.exchange_rules_source) link(card,'Order minimums',limits.exchange_rules_source);
    add(card,'p','Session cash timing assumes one GPU and zero starting balances. Deposit and settlement timing can add delay.');
  }
  if(m.pool_source) link(card,'Pool data',m.pool_source);
  if(m.book_source) link(card,'Order book source',m.book_source);
});
(scan.coverage || []).forEach(value=>add(el('coverage'),'li',value));
text('run','First recorded scan '+stamp(scan.started_at)+' · '+fmt(scan.polls,0)+' scan(s). Times use your device’s time zone.');
render(); freshness();
setInterval(freshness,5000);
setTimeout(()=>location.reload(),60000);
</script>
</body>
</html>
"""

"""Render an offline, read-only GPU rental scan."""

import json
import os
import tempfile
from pathlib import Path


def write_report(path, data):
    """Atomically replace the dashboard, even while a browser is reading it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            temp_name = handle.name
            handle.write(_PAGE.replace("__SCAN_PAYLOAD__", payload))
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
  <title>GPU rental scanner</title>
  <style>
    :root{color-scheme:light;--page:#f6f7f4;--ink:#172720;--sub:#485a51;
      --rule:#d4dcd4;--green:#16623f;--pale:#e0f2e7;--red:#943e2b;
      --warm:#fff1d1;--card:#fff;--mono:"IBM Plex Mono",ui-monospace,Menlo,monospace}
    *{box-sizing:border-box}
    body{margin:0;background:var(--page);color:var(--ink);
      font:15px/1.5 "Inter",system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
    main{max-width:1536px;margin:auto;padding:40px clamp(16px,4.5vw,72px) 72px}
    header,.section-head,.navline,.controls,.page-control{display:flex;align-items:center;
      justify-content:space-between;gap:16px;flex-wrap:wrap}
    header{align-items:flex-end;border-bottom:2px solid #243e2e;padding-bottom:22px}
    h1,h2,h3,p{margin:0} h1{font-size:clamp(2.1rem,4.3vw,3.7rem);line-height:1.05;
      font-weight:680;letter-spacing:-.057em}
    h2{font-size:clamp(1.45rem,3vw,2rem);font-weight:650;letter-spacing:-.04em}
    h3{font-size:1rem} .meta,.note,small,.page-control{color:var(--sub)}
    a{color:var(--green);text-underline-offset:3px}
    a:hover{text-decoration-thickness:2px} :focus-visible{outline:3px solid #1668aa;outline-offset:3px}
    .skip{position:absolute;left:12px;top:-60px;background:white;padding:8px;z-index:1}
    .skip:focus{top:8px}
    .status{font-size:.88rem;font-weight:650;display:inline-block;border-radius:4px;padding:5px 10px}
    .neutral{background:#e9ede9;color:#39473f}.good{background:var(--pale);color:var(--green)}
    .warn{background:var(--warm);color:#6a4800}.bad{background:#fae9e4;color:#873622}
    .navline{margin:14px 0 22px;font-size:.88rem}
    .navline nav{display:flex;gap:18px}.navline nav a{color:var(--ink)}
    #errors:empty{display:none}#errors{background:var(--warm);border-left:4px solid #aa7d26;
      padding:12px 18px;margin:0 0 18px}#errors ul{margin:4px 0 0;padding-left:20px}
    .metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border:1px solid var(--rule);
      border-radius:8px;overflow:hidden;background:var(--card)}
    .metric{padding:18px 20px;min-width:0}.metric+.metric{border-left:1px solid var(--rule)}
    .metric strong{display:block;margin:3px 0 0;font:600 clamp(1.5rem,3vw,2.35rem)/1.2 var(--mono);
      letter-spacing:-.055em;overflow-wrap:anywhere}.metric small{display:block;margin-top:5px}
    section{margin-top:32px;scroll-margin-top:16px}.section-head{margin-bottom:5px}
    .controls{justify-content:flex-start;margin:16px 0 12px;align-items:flex-end;gap:10px}
    label{display:grid;gap:3px;color:var(--sub);font-size:.82rem;font-weight:600}
    select,button{font:inherit;background:white;color:var(--ink);padding:7px 10px;
      border:1px solid #9caaa1;border-radius:4px;min-height:36px}
    select{font-size:.9rem}button{cursor:pointer}button:disabled{opacity:.45;cursor:default}
    .container{border:1px solid var(--rule);border-radius:7px;background:var(--card);overflow:hidden}
    .scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.88rem}
    th,td{padding:10px 13px;text-align:left;border-bottom:1px solid var(--rule);vertical-align:top}
    thead{background:#edf1ec}th{font-weight:650;color:#35453c;white-space:nowrap}
    tbody tr:last-child td{border-bottom:0}tr:focus-within{background:#f5faf6}
    .num{text-align:right;white-space:nowrap;font-family:var(--mono);font-variant-numeric:tabular-nums}
    .gain{color:var(--green);font-weight:650}.loss{color:var(--red);font-weight:600}
    .primary{display:block;font-weight:650}.detail{display:block;color:var(--sub);font-size:.78rem;
      line-height:1.4;margin-top:2px;font-weight:400}.record{overflow-wrap:anywhere;min-width:118px}
    .empty{padding:22px;color:var(--sub)}.note{font-size:.88rem;max-width:94ch}
    .page-control{font-size:.84rem;padding:7px 12px;border-top:1px solid var(--rule)}
    .buttons{display:flex;gap:6px}.buttons button{padding:3px 9px;min-height:30px}
    details{border-bottom:1px solid var(--rule);padding:10px 0}summary{cursor:pointer;font-weight:650}
    .sourcegrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;
      margin:12px 0}.source{padding:12px 15px;border:1px solid var(--rule);border-radius:5px;background:white}
    .source p{margin:5px 0;color:var(--sub);font-size:.86rem}.source a+a{margin-left:12px}
    #coverage{margin:6px 0;padding-left:22px}.sr{position:absolute;width:1px;height:1px;
      padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
    @media(max-width:650px){main{padding-top:22px}.metrics{grid-template-columns:1fr}
      .metric+.metric{border-left:0;border-top:1px solid var(--rule)}.metric{padding:10px 14px}
      .metric strong{font-size:1.6rem}.controls{gap:8px}.navline{gap:7px}.note{font-size:.84rem}}
  </style>
</head>
<body>
<a class="skip" href="#offers">Skip to rental offers</a>
<main>
  <header>
    <h1>GPU rental scanner</h1>
    <span id="freshness" class="status neutral">Saved scan</span>
  </header>
  <div class="navline">
    <span id="asof" class="meta"></span>
    <nav aria-label="Dashboard sections"><a href="#offers">Offers</a><a href="#history">History</a>
      <a href="#sources">Sources</a></nav>
  </div>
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
        <option value="negative">Below break-even</option><option value="flat">Break-even</option>
        <option value="unknown">Unknown</option></select></label>
      <label>Sort<select id="sort"><option value="profit">Highest net / hour</option>
        <option value="gap">Closest to break-even</option><option value="duration">Longest observed</option>
        <option value="cost">Lowest rental cost</option></select></label>
    </div>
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
function render() {
  const filtered=rows.filter(r=>matches(r) && (!el('result').value || r.state===el('result').value));
  filtered.sort((a,b)=>score(a)-score(b));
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

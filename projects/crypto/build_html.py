"""Build full SolQuant dashboard HTML → src/web/templates/index.html"""
import pathlib

HTML = r'''<!DOCTYPE html>
<html lang="id" data-theme="dark">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>SolQuant Pro</title>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet"/>
<style>
:root{
  --bg:#07090e;--card:#0d1117;--card2:#111720;--border:#1a2235;
  --primary:#9945FF;--secondary:#14F195;--accent:#FFA500;
  --red:#ff4d4f;--green:#52c41a;--yellow:#faad14;
  --text:#e8eaf0;--muted:#5a6a80;--muted2:#3a4a60;
  --font:'Inter',sans-serif;--mono:'JetBrains Mono',monospace;
  --radius:10px;--radius-sm:6px;
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:var(--font);font-size:14px;line-height:1.5;min-height:100vh}
a{color:var(--primary);text-decoration:none}
::-webkit-scrollbar{width:6px;height:6px}
::-webkit-scrollbar-track{background:var(--bg)}
::-webkit-scrollbar-thumb{background:var(--border);border-radius:3px}
.hdr{display:flex;align-items:center;justify-content:space-between;padding:12px 20px;background:var(--card);border-bottom:1px solid var(--border);position:sticky;top:0;z-index:100}
.hdr-logo{display:flex;align-items:center;gap:10px}
.hdr-logo h1{font-size:17px;font-weight:700;background:linear-gradient(135deg,var(--primary),var(--secondary));-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.hdr-right{display:flex;align-items:center;gap:12px}
.btn{padding:6px 14px;border-radius:var(--radius-sm);border:none;font-size:12px;font-weight:600;cursor:pointer;transition:all .2s;font-family:var(--font)}
.btn-sm{padding:4px 10px;font-size:11px}
.btn-ghost{background:transparent;border:1px solid var(--border);color:var(--muted)}
.btn-ghost:hover{border-color:var(--primary);color:var(--primary)}
.wallet-btn{background:linear-gradient(135deg,var(--primary),#7b2fff);color:#fff}
.status-pill{display:flex;align-items:center;gap:5px;padding:4px 10px;border-radius:16px;font-size:11px;font-weight:600;border:1px solid}
.status-pill.paper{border-color:var(--accent);color:var(--accent);background:rgba(255,165,0,.08)}
.equity-row{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;padding:10px 20px;background:var(--card);border-bottom:1px solid var(--border)}
.eq-box{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius);padding:10px 14px;text-align:center}
.eq-box .eq-label{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin-bottom:4px}
.eq-box .eq-val{font-size:15px;font-weight:700;font-family:var(--mono)}
.eq-box .eq-usd{font-size:11px;color:var(--muted);margin-top:2px}
.eq-box.total-eq{border-color:var(--primary);background:rgba(153,69,255,.06)}
.eq-box.total-eq .eq-val{font-size:18px;background:linear-gradient(135deg,var(--primary),var(--secondary));-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.tab-nav{display:flex;gap:4px;padding:10px 20px 0;background:var(--card);border-bottom:1px solid var(--border)}
.tab-btn{background:transparent;border:none;border-bottom:2px solid transparent;padding:8px 16px;font-size:13px;font-weight:500;color:var(--muted);cursor:pointer;font-family:var(--font);transition:all .2s;white-space:nowrap}
.tab-btn.active{color:var(--primary);border-bottom-color:var(--primary)}
.tc{display:none;padding:16px 20px}
.tc.active{display:block}
.section-card{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);margin-bottom:14px;overflow:hidden}
.section-hdr{display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid var(--border)}
.section-hdr h3{font-size:13px;font-weight:600;display:flex;align-items:center;gap:8px}
.badge{font-size:10px;padding:2px 8px;border-radius:10px;font-weight:600}
.badge-green{background:rgba(82,196,26,.15);color:var(--green)}
.badge-purple{background:rgba(153,69,255,.15);color:var(--primary)}
.badge-orange{background:rgba(255,165,0,.15);color:var(--accent)}
.badge-blue{background:rgba(56,189,248,.15);color:#38bdf8}
.badge-red{background:rgba(255,77,79,.15);color:var(--red)}
.tbl-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:12px}
thead th{padding:8px 12px;text-align:left;color:var(--muted);font-weight:500;font-size:11px;text-transform:uppercase;letter-spacing:.3px;border-bottom:1px solid var(--border);white-space:nowrap}
tbody tr{border-bottom:1px solid rgba(26,34,53,.5);cursor:pointer;transition:background .15s}
tbody tr:hover{background:rgba(153,69,255,.05)}
tbody tr:last-child{border-bottom:none}
td{padding:8px 12px;white-space:nowrap}
.rank-num{font-family:var(--mono);color:var(--muted);font-weight:600}
.sym{font-weight:700}
.positive{color:var(--green)}
.negative{color:var(--red)}
.neutral{color:var(--muted)}
.ofi-pos{color:var(--secondary);font-family:var(--mono);font-size:11px}
.ofi-neg{color:var(--red);font-family:var(--mono);font-size:11px}
.chk{color:var(--green)}
.cross{color:var(--red)}
.score-bar{display:inline-flex;align-items:center;gap:6px}
.score-bar .bar-bg{width:50px;height:5px;background:var(--border);border-radius:3px;overflow:hidden}
.score-bar .bar-fill{height:100%;border-radius:3px;background:linear-gradient(90deg,var(--primary),var(--secondary))}
.act-btns{display:flex;gap:4px}
.snipe-btn{padding:3px 10px;border-radius:4px;border:none;font-size:11px;font-weight:600;cursor:pointer;font-family:var(--font);background:linear-gradient(135deg,var(--primary),#7b2fff);color:#fff;transition:opacity .2s}
.snipe-btn:hover{opacity:.8}
.buy-btn{background:linear-gradient(135deg,var(--secondary),#0db37b)!important;color:#000!important}
.pos-grid{display:flex;flex-direction:column;gap:8px;padding:12px 16px}
.pos-card{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);padding:12px 16px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.pos-sym{font-weight:700;font-size:14px;min-width:65px}
.pos-pnl{font-family:var(--mono);font-size:14px;font-weight:700;min-width:65px}
.pos-meta{flex:1;display:flex;gap:16px;font-size:11px;color:var(--muted);flex-wrap:wrap}
.pos-actions{display:flex;gap:5px}
.tp-btn{padding:4px 10px;border-radius:4px;border:none;font-size:11px;font-weight:700;cursor:pointer;font-family:var(--mono)}
.tp1-btn{background:rgba(20,241,149,.15);color:var(--secondary);border:1px solid rgba(20,241,149,.3)}
.tp2-btn{background:rgba(153,69,255,.15);color:var(--primary);border:1px solid rgba(153,69,255,.3)}
.tp3-btn{background:rgba(255,165,0,.15);color:var(--accent);border:1px solid rgba(255,165,0,.3)}
.sl-btn{background:rgba(255,77,79,.15);color:var(--red);border:1px solid rgba(255,77,79,.3);padding:4px 8px}
.stats-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding:12px 16px}
.stat-box{text-align:center}
.stat-box .sv{font-size:18px;font-weight:700;font-family:var(--mono)}
.stat-box .sl{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.4px;margin-top:2px}
.lp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:10px;padding:12px 16px}
.lp-card{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);padding:14px}
.lp-card-hdr{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}
.lp-pair{font-weight:700;font-size:14px}
.lp-proto{font-size:10px;padding:2px 8px;border-radius:10px}
.lp-rows{display:flex;flex-direction:column;gap:5px;font-size:12px}
.lp-row{display:flex;justify-content:space-between}
.lp-row .lbl{color:var(--muted)}
.lp-actions{display:flex;gap:6px;margin-top:10px}
.range-ok{color:var(--green)}
.range-out{color:var(--red)}
.arb-spread{font-family:var(--mono);color:var(--secondary);font-weight:700}
.db-filters{display:flex;gap:8px;padding:12px 16px;border-bottom:1px solid var(--border)}
.db-filters input{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);padding:6px 12px;color:var(--text);font-family:var(--font);font-size:12px;flex:1}
.db-filters select{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);padding:6px 10px;color:var(--text);font-family:var(--font);font-size:12px}
.cal-wrap{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.cal-box{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);overflow:hidden}
.cal-nav{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border)}
.cal-nav h3{font-size:14px;font-weight:600}
.cal-nav button{background:var(--bg);border:1px solid var(--border);color:var(--text);padding:4px 10px;border-radius:4px;cursor:pointer;font-size:14px}
.cal-grid{display:grid;grid-template-columns:repeat(7,1fr);gap:3px;padding:10px}
.cal-dow{text-align:center;font-size:10px;color:var(--muted);padding:4px;text-transform:uppercase;font-weight:600}
.cal-day{aspect-ratio:1;border-radius:5px;border:1px solid transparent;display:flex;flex-direction:column;align-items:center;justify-content:center;cursor:pointer;transition:all .18s;font-size:11px}
.cal-day.empty{background:transparent;cursor:default}
.cal-day.no-trade{background:var(--bg);color:var(--muted2);font-size:12px}
.cal-day.profit{background:rgba(82,196,26,.14);border-color:rgba(82,196,26,.3);color:var(--green)}
.cal-day.loss{background:rgba(255,77,79,.1);border-color:rgba(255,77,79,.3);color:var(--red)}
.cal-day.today{border-color:var(--primary);box-shadow:0 0 0 1px var(--primary)}
.cal-day .day-n{font-size:13px;font-weight:600;line-height:1}
.cal-day .day-pnl{font-size:9px;font-family:var(--mono);margin-top:1px}
.pnl-tbl-box{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);overflow:hidden}
.modal-overlay{position:fixed;inset:0;background:rgba(0,0,0,.75);z-index:500;display:flex;align-items:center;justify-content:center;padding:20px;backdrop-filter:blur(4px)}
.modal-box{background:var(--card);border:1px solid var(--border);border-radius:14px;width:100%;max-width:580px;max-height:90vh;overflow-y:auto;box-shadow:0 24px 80px rgba(0,0,0,.6)}
.modal-hdr{display:flex;justify-content:space-between;align-items:center;padding:16px 20px;border-bottom:1px solid var(--border)}
.modal-hdr h2{font-size:15px;font-weight:700}
.modal-close{background:transparent;border:none;color:var(--muted);font-size:20px;cursor:pointer;line-height:1}
.modal-body{padding:16px 20px}
.modal-grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px}
.audit-list{display:flex;flex-direction:column;gap:4px}
.audit-item{display:flex;align-items:center;justify-content:space-between;font-size:11px;padding:4px 0;border-bottom:1px solid rgba(26,34,53,.5)}
.audit-item:last-child{border-bottom:none}
.audit-label{color:var(--muted)}
.audit-val{font-weight:600}
.sig-list{display:flex;flex-direction:column;gap:7px}
.sig-item .sig-lbl{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.4px;margin-bottom:1px}
.sig-item .sig-val{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:600}
.sig-bar{flex:1;height:4px;background:var(--border);border-radius:2px;overflow:hidden}
.sig-bar-fill{height:100%;border-radius:2px}
.modal-divider{height:1px;background:var(--border);margin:12px 0}
.modal-label{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.4px;margin-bottom:6px;font-weight:600}
.size-slider-wrap{display:flex;align-items:center;gap:10px;margin-bottom:6px}
.size-slider{flex:1;-webkit-appearance:none;height:4px;border-radius:2px;background:var(--border);outline:none}
.size-slider::-webkit-slider-thumb{-webkit-appearance:none;width:16px;height:16px;border-radius:50%;background:var(--primary);cursor:pointer}
.size-display{font-family:var(--mono);font-size:16px;font-weight:700;color:var(--primary);min-width:70px;text-align:right}
.size-usd{font-size:11px;color:var(--muted);margin-bottom:12px}
.tp-ladder{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:12px}
.tp-item{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);padding:10px;text-align:center}
.tp-item .tp-label{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.4px}
.tp-item .tp-pct{font-size:18px;font-weight:700;font-family:var(--mono)}
.tp-item .tp-sell{font-size:11px;color:var(--muted);margin-top:2px}
.tp-item.tp1{border-color:rgba(20,241,149,.3)}.tp-item.tp1 .tp-pct{color:var(--secondary)}
.tp-item.tp2{border-color:rgba(153,69,255,.3)}.tp-item.tp2 .tp-pct{color:var(--primary)}
.tp-item.tp3{border-color:rgba(255,165,0,.3)}.tp-item.tp3 .tp-pct{color:var(--accent)}
.stop-info{display:flex;gap:8px;font-size:11px;margin-bottom:12px}
.stop-box,.trail-box{flex:1;border-radius:var(--radius-sm);padding:8px;text-align:center}
.stop-box{background:rgba(255,77,79,.06);border:1px solid rgba(255,77,79,.2)}
.trail-box{background:rgba(255,165,0,.06);border:1px solid rgba(255,165,0,.2)}
.sb-label{color:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:.4px}
.sb-val{font-weight:700;font-family:var(--mono);font-size:12px;margin-top:2px}
.stop-box .sb-val{color:var(--red)}.trail-box .sb-val{color:var(--accent)}
.modal-footer{display:flex;gap:10px;padding:12px 20px;border-top:1px solid var(--border)}
.modal-footer .btn{flex:1;padding:10px;font-size:13px}
.execute-btn{background:linear-gradient(135deg,var(--primary),var(--secondary));color:#000;font-weight:700}
.drawer-overlay{position:fixed;inset:0;z-index:400;background:rgba(0,0,0,.5);backdrop-filter:blur(2px)}
.drawer{position:fixed;right:0;top:0;bottom:0;width:450px;background:var(--card);border-left:1px solid var(--border);z-index:401;overflow-y:auto;transform:translateX(100%);transition:transform .3s cubic-bezier(.4,0,.2,1)}
.drawer.open{transform:translateX(0)}
.drawer-hdr{padding:14px 18px;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:10px;position:sticky;top:0;background:var(--card);z-index:10}
.tok-avatar{width:38px;height:38px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:13px;background:linear-gradient(135deg,var(--primary),var(--secondary));color:#000;flex-shrink:0}
.tok-info{flex:1}
.tok-info h2{font-size:15px;font-weight:700}
.tok-info .tok-meta{font-size:11px;color:var(--muted);display:flex;gap:8px;margin-top:2px;flex-wrap:wrap}
.drawer-close{background:transparent;border:none;color:var(--muted);font-size:20px;cursor:pointer;margin-left:auto}
.drawer-section{padding:12px 18px;border-bottom:1px solid var(--border)}
.drawer-section h4{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);margin-bottom:8px}
.drawer-row{display:flex;justify-content:space-between;align-items:center;padding:4px 0;font-size:12px;border-bottom:1px solid rgba(26,34,53,.4)}
.drawer-row:last-child{border-bottom:none}
.drawer-row .dr-label{color:var(--muted)}
.drawer-row .dr-val{font-weight:600;display:flex;align-items:center;gap:3px}
.gauge-wrap{text-align:center;margin:6px 0}
.gauge-num{font-size:36px;font-weight:700;font-family:var(--mono)}
.momentum-bar{height:8px;border-radius:4px;background:var(--border);overflow:hidden;margin-top:6px}
.momentum-fill{height:100%;border-radius:4px}
.holder-bars{display:flex;flex-direction:column;gap:4px;margin-top:6px}
.hbar-row{display:grid;grid-template-columns:85px 1fr 36px;align-items:center;gap:6px;font-size:11px}
.hbar-row .hl{color:var(--muted)}
.hbar-row .hr{font-family:var(--mono);text-align:right;font-weight:600}
.hbar{height:5px;border-radius:3px;overflow:hidden;background:var(--border)}
.hbar-fill{height:100%;border-radius:3px}
.narrative-box{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);padding:10px;margin-top:6px;font-size:12px;line-height:1.7}
.similar-tokens{display:flex;gap:5px;flex-wrap:wrap;margin-top:6px}
.sim-tok{background:rgba(153,69,255,.1);border:1px solid rgba(153,69,255,.25);color:var(--primary);padding:2px 9px;border-radius:11px;font-size:11px;font-weight:600}
.curve-bar{height:18px;background:var(--border);border-radius:4px;overflow:hidden;margin:8px 0;position:relative}
.curve-fill{height:100%;background:linear-gradient(90deg,var(--primary),var(--secondary));border-radius:4px;display:flex;align-items:center;justify-content:flex-end;padding-right:6px}
.curve-fill span{font-size:10px;font-weight:700;color:#000;white-space:nowrap}
.conviction-box{text-align:center;padding:12px;background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);margin-bottom:10px}
.conviction-label{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.4px}
.conviction-val{font-size:20px;font-weight:700;margin-top:3px}
.drawer-open-modal{width:100%;padding:11px;background:linear-gradient(135deg,var(--primary),var(--secondary));color:#000;border:none;border-radius:var(--radius-sm);font-size:13px;font-weight:700;cursor:pointer;font-family:var(--font);margin-top:8px}
.extend-wrap{padding:5px 14px 10px}
.extend-btn{background:transparent;border:1px solid var(--border);color:var(--muted);padding:6px 16px;border-radius:4px;font-size:12px;cursor:pointer;font-family:var(--font);width:100%}
.extend-btn:hover{border-color:var(--primary);color:var(--primary)}
.extend-rows{display:none}
.extend-rows.open{display:table-row-group}
.toast{position:fixed;bottom:24px;right:24px;background:var(--card);border:1px solid var(--border);border-radius:var(--radius);padding:11px 17px;font-size:13px;font-weight:500;z-index:600;transform:translateY(70px);opacity:0;transition:all .3s}
.toast.show{transform:translateY(0);opacity:1}
.toast.success{border-color:var(--green);color:var(--green)}
.toast.error{border-color:var(--red);color:var(--red)}
.toast.info{border-color:var(--primary);color:var(--primary)}
@media(max-width:900px){.equity-row{grid-template-columns:repeat(3,1fr)}.cal-wrap{grid-template-columns:1fr}.drawer{width:100%}.modal-grid2{grid-template-columns:1fr}}
</style>
</head>
<body>

<header class="hdr">
  <div class="hdr-logo">
    <span style="font-size:22px">⚡</span>
    <h1>SolQuant Pro</h1>
    <span style="font-size:10px;color:var(--muted);background:var(--bg);padding:2px 6px;border-radius:4px;border:1px solid var(--border)" id="ver-badge">v1.0</span>
    <span class="status-pill paper" style="margin-left:6px">📝 Paper Trading</span>
  </div>
  <div class="hdr-right">
    <span id="hdr-balance" style="font-family:var(--mono);font-size:13px;color:var(--secondary)">5.0000 SOL</span>
    <button class="btn btn-ghost btn-sm" onclick="triggerScan()">🔄 Scan</button>
    <button class="btn btn-ghost btn-sm" id="auto-btn" onclick="toggleAuto()">🤖 Auto: OFF</button>
    <div style="display:flex;align-items:center;gap:5px;background:rgba(20,241,149,.06);border:1px solid rgba(20,241,149,.2);border-radius:6px;padding:3px 8px">
      <span style="font-size:10px;color:var(--secondary);font-weight:600">💰 Demo</span>
      <button class="btn btn-sm" style="background:rgba(20,241,149,.15);color:var(--secondary);border:none;padding:3px 8px;font-size:11px" onclick="demoDeposit(10)">+10 SOL</button>
      <input id="deposit-input" type="number" min="1" max="1000" step="1" placeholder="SOL" style="width:54px;background:transparent;border:none;color:var(--text);font-family:var(--mono);font-size:12px;outline:none;text-align:center" onkeydown="if(event.key==='Enter')demoDeposit(parseFloat(this.value)||10)"/>
      <button class="btn btn-sm" style="background:rgba(20,241,149,.15);color:var(--secondary);border:none;padding:3px 8px;font-size:11px" onclick="demoDeposit(parseFloat(document.getElementById('deposit-input').value)||10)">+</button>
    </div>
    <button class="btn wallet-btn btn-sm" onclick="connectWallet()" id="wallet-btn">🔗 Wallet</button>
  </div>
</header>

<div class="equity-row">
  <div class="eq-box"><div class="eq-label">💰 Free Wallet</div><div class="eq-val" id="eq-wallet">—</div><div class="eq-usd" id="eq-wallet-usd">$0.00</div></div>
  <div class="eq-box"><div class="eq-label">💧 LP Pools</div><div class="eq-val" id="eq-lp">—</div><div class="eq-usd" id="eq-lp-usd">$0.00</div></div>
  <div class="eq-box"><div class="eq-label">🪙 Open Pos.</div><div class="eq-val" id="eq-pos">—</div><div class="eq-usd" id="eq-pos-usd">$0.00</div></div>
  <div class="eq-box"><div class="eq-label">🌐 Web3 Wallet</div><div class="eq-val" id="eq-web3">—</div><div class="eq-usd" id="eq-web3-usd">$0.00</div></div>
  <div class="eq-box"><div class="eq-label">⚡ Arb Profit</div><div class="eq-val" id="eq-arb">—</div><div class="eq-usd" id="eq-arb-usd">$0.00</div></div>
  <div class="eq-box total-eq"><div class="eq-label">📊 Total Equity</div><div class="eq-val" id="eq-total">—</div><div class="eq-usd" id="eq-total-usd">$0.00</div></div>
</div>

<div class="tab-nav">
  <button class="tab-btn active" onclick="switchTab(0)">🎯 Memecoin</button>
  <button class="tab-btn" onclick="switchTab(1)">💧 LP Bot</button>
  <button class="tab-btn" onclick="switchTab(2)">⚡ Arbitrase</button>
  <button class="tab-btn" onclick="switchTab(3)">🗄️ Database</button>
  <button class="tab-btn" onclick="switchTab(4)">📅 Kalender &amp; PnL</button>
</div>

<!-- TAB 0: MEMECOIN -->
<div class="tc active" id="t0">
  <div class="section-card" id="open-positions-section">
    <div class="section-hdr">
      <h3>🪙 Posisi Terbuka <span id="open-count" class="badge badge-purple">0</span></h3>
      <span style="font-size:11px;color:var(--muted)">Klik TP1/TP2/TP3 untuk partial exit</span>
    </div>
    <div id="open-positions-grid" class="pos-grid">
      <div style="padding:18px;text-align:center;color:var(--muted);font-size:12px">Belum ada posisi terbuka</div>
    </div>
  </div>
  <div class="section-card">
    <div class="section-hdr">
      <h3>🚀 Pra-Rilis — Top Potential Entry <span class="badge badge-orange">PRE-LAUNCH</span></h3>
      <span id="pre-count" class="badge badge-purple">0</span>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>#</th><th>Symbol</th><th>Bonding</th><th>Age</th><th>Liq</th><th>OFI</th><th>Buys/Sells</th><th>Safety</th><th>Score</th><th>Action</th></tr></thead>
      <tbody id="pre-tbody"></tbody>
    </table></div>
    <div class="extend-wrap" id="pre-extend-wrap" style="display:none">
      <button class="extend-btn" onclick="togExt('pre')">▼ Tampilkan Lanjutan (#11–#25+)</button>
    </div>
    <table style="width:100%;border-collapse:collapse;font-size:12px;display:none" id="pre-ext-table">
      <tbody class="extend-rows" id="pre-ext-tbody"></tbody>
    </table>
  </div>
  <div class="section-card">
    <div class="section-hdr">
      <h3>🎓 Sudah Rilis — Graduated DEX <span class="badge badge-green">GRADUATED</span></h3>
      <span id="grad-count" class="badge badge-purple">0</span>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>#</th><th>Symbol</th><th>DEX</th><th>Price</th><th>MC</th><th>Vol 24h</th><th>OFI</th><th>Safety</th><th>Score</th><th>Action</th></tr></thead>
      <tbody id="grad-tbody"></tbody>
    </table></div>
    <div class="extend-wrap" id="grad-extend-wrap" style="display:none">
      <button class="extend-btn" onclick="togExt('grad')">▼ Tampilkan Lanjutan (#11–#25+)</button>
    </div>
    <table style="width:100%;border-collapse:collapse;font-size:12px;display:none" id="grad-ext-table">
      <tbody class="extend-rows" id="grad-ext-tbody"></tbody>
    </table>
  </div>
  <div class="section-card">
    <div class="section-hdr">
      <h3>📈 Riwayat Trade</h3>
      <span id="trades-count" class="badge badge-blue">0 trades</span>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>Symbol</th><th>Entry</th><th>Exit</th><th>PnL %</th><th>Profit SOL</th><th>Profit USD</th><th>Type</th><th>Waktu</th></tr></thead>
      <tbody id="trades-tbody"><tr><td colspan="8" style="text-align:center;padding:16px;color:var(--muted)">Belum ada trade</td></tr></tbody>
    </table></div>
  </div>
</div>

<!-- TAB 1: LP BOT -->
<div class="tc" id="t1">
  <div class="section-card">
    <div class="section-hdr">
      <h3>💧 LP Positions — Meteora &amp; Raydium CLMM</h3>
      <button class="btn btn-ghost btn-sm" onclick="rebalanceAll()">↻ Rebalance All</button>
    </div>
    <div id="lp-grid" class="lp-grid"></div>
  </div>
  <div class="section-card">
    <div class="section-hdr"><h3>📊 LP Analytics</h3></div>
    <div class="stats-grid" id="lp-stats"></div>
  </div>
</div>

<!-- TAB 2: ARBITRAGE -->
<div class="tc" id="t2">
  <div class="section-card">
    <div class="section-hdr">
      <h3>⚡ Cross-DEX Atomic Arbitrage</h3>
      <span id="arb-profit-badge" class="badge badge-green">+0.0000 SOL</span>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>#</th><th>Token</th><th>Route</th><th>Buy $</th><th>Sell $</th><th>Spread %</th><th>Net SOL</th><th>Status</th></tr></thead>
      <tbody id="arb-tbody"></tbody>
    </table></div>
  </div>
</div>

<!-- TAB 3: DATABASE -->
<div class="tc" id="t3">
  <div class="section-card">
    <div class="section-hdr">
      <h3>🗄️ Semua Hasil Scan — Ranked List</h3>
      <span id="db-total-badge" class="badge badge-blue">0 tokens</span>
    </div>
    <div class="db-filters">
      <input id="db-search" type="text" placeholder="🔍 Cari symbol atau nama..." oninput="filterDb()"/>
      <select id="db-stage-filter" onchange="filterDb()">
        <option value="">Semua Stage</option>
        <option value="pre_launch">Pra-Rilis</option>
        <option value="graduated">Sudah Rilis</option>
      </select>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>#</th><th>Symbol</th><th>Name</th><th>Stage</th><th>DEX</th><th>Price</th><th>MC</th><th>OFI</th><th>Score</th><th>Wallet / Mint</th><th>Action</th></tr></thead>
      <tbody id="db-tbody"></tbody>
    </table></div>
  </div>
</div>

<!-- TAB 4: CALENDAR & PNL -->
<div class="tc" id="t4">
  <div class="cal-wrap">
    <div class="cal-box">
      <div class="cal-nav">
        <button onclick="calPrev()">&#8249;</button>
        <h3 id="cal-title">September 2026</h3>
        <button onclick="calNext()">&#8250;</button>
      </div>
      <div class="cal-grid" id="cal-grid">
        <div class="cal-dow">Sen</div><div class="cal-dow">Sel</div><div class="cal-dow">Rab</div>
        <div class="cal-dow">Kam</div><div class="cal-dow">Jum</div><div class="cal-dow">Sab</div><div class="cal-dow">Min</div>
      </div>
    </div>
    <div class="pnl-tbl-box">
      <div class="section-hdr">
        <h3>📊 Breakdown Profit</h3>
        <span id="total-profit-badge" class="badge badge-green">Total: $0.00</span>
      </div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;padding:10px 14px">
        <div class="stat-box"><div class="sv positive" id="pnl-meme-total">$0.00</div><div class="sl">Memecoin</div></div>
        <div class="stat-box"><div class="sv positive" id="pnl-lp-total">$0.00</div><div class="sl">LP Fees</div></div>
        <div class="stat-box"><div class="sv positive" id="pnl-arb-total">$0.00</div><div class="sl">Arbitrase</div></div>
      </div>
      <div style="overflow-x:auto"><table>
        <thead><tr><th>Tanggal</th><th>Trades</th><th>PnL USD</th><th>Profit SOL</th><th>Win/Loss</th></tr></thead>
        <tbody id="pnl-tbody"><tr><td colspan="5" style="text-align:center;padding:20px;color:var(--muted)">Belum ada data</td></tr></tbody>
      </table></div>
      <div id="cal-day-detail" style="display:none;padding:10px 14px;border-top:1px solid var(--border)">
        <div style="font-size:12px;font-weight:600;color:var(--muted);margin-bottom:6px" id="cal-day-detail-title"></div>
        <div id="cal-day-trades"></div>
      </div>
    </div>
  </div>
</div>

<!-- ENTRY MODAL -->
<div id="entry-modal" class="modal-overlay" style="display:none" onclick="if(event.target===this)closeModal()">
  <div class="modal-box">
    <div class="modal-hdr">
      <h2>⚡ Entry: <span id="modal-sym">TOKEN</span> <span id="modal-stage-tag" style="font-size:11px;padding:2px 8px;border-radius:8px;margin-left:6px"></span></h2>
      <button class="modal-close" onclick="closeModal()">&#x2715;</button>
    </div>
    <div class="modal-body">
      <div class="modal-grid2">
        <div>
          <div class="modal-label">&#x1F6E1; Safety Audit</div>
          <div class="audit-list" id="modal-audit"></div>
        </div>
        <div>
          <div class="modal-label">&#x1F4E1; Quant Signals</div>
          <div class="sig-list" id="modal-signals"></div>
        </div>
      </div>
      <div class="modal-divider"></div>
      <div class="modal-label">&#x1F4C8; Kurva Posisi TP / SL</div>
      <svg viewBox="0 0 460 248" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:185px;border-radius:8px;background:#080b12;margin-bottom:12px;display:block">
        <rect x="60" y="5" width="395" height="100" fill="#14F195" opacity="0.025"/>
        <rect x="60" y="175" width="395" height="48" fill="#ff4d4f" opacity="0.04"/>
        <line x1="60" y1="0" x2="60" y2="244" stroke="#1a2235" stroke-width="1"/>
        <text x="2" y="38" fill="#3d5060" font-size="9" font-family="monospace">+250%</text>
        <text x="8" y="97" fill="#3d5060" font-size="9" font-family="monospace">+100%</text>
        <text x="14" y="136" fill="#3d5060" font-size="9" font-family="monospace">+50%</text>
        <text x="18" y="180" fill="#3d5060" font-size="9" font-family="monospace">0%</text>
        <text x="11" y="222" fill="#3d5060" font-size="9" font-family="monospace">-15%</text>
        <line x1="60" y1="30" x2="452" y2="30" stroke="#14F195" stroke-width="1.2" stroke-dasharray="6,3" opacity="0.85"/>
        <line x1="60" y1="90" x2="452" y2="90" stroke="#14F195" stroke-width="1" stroke-dasharray="5,3" opacity="0.65"/>
        <line x1="60" y1="130" x2="452" y2="130" stroke="#14F195" stroke-width="1" stroke-dasharray="4,3" opacity="0.5"/>
        <line x1="60" y1="176" x2="452" y2="176" stroke="#ffffff" stroke-width="0.7" stroke-dasharray="2,5" opacity="0.3"/>
        <line x1="60" y1="220" x2="452" y2="220" stroke="#ff4d4f" stroke-width="1.5"/>
        <rect x="60" y="156" width="392" height="18" fill="#ffffff" opacity="0.03"/>
        <path d="M 80,176 C 112,168 145,155 178,140 S 238,108 280,80 S 362,38 425,20" stroke="#14F195" stroke-width="2.2" fill="none" opacity="0.9"/>
        <circle cx="80" cy="176" r="5" fill="#9945FF" stroke="#fff" stroke-width="1.5"/>
        <rect x="392" y="22" width="58" height="13" rx="2" fill="#14F195" opacity="0.14"/>
        <text x="421" y="31" fill="#14F195" font-size="9" text-anchor="middle" font-family="monospace">TP3 +250%</text>
        <rect x="392" y="82" width="58" height="13" rx="2" fill="#9945FF" opacity="0.14"/>
        <text x="421" y="91" fill="#9945FF" font-size="9" text-anchor="middle" font-family="monospace">TP2 +100%</text>
        <rect x="392" y="122" width="58" height="13" rx="2" fill="#14F195" opacity="0.1"/>
        <text x="421" y="131" fill="#7ab890" font-size="9" text-anchor="middle" font-family="monospace">TP1 +50%</text>
        <rect x="392" y="212" width="58" height="13" rx="2" fill="#ff4d4f" opacity="0.14"/>
        <text x="421" y="221" fill="#ff4d4f" font-size="9" text-anchor="middle" font-family="monospace">SL -15%</text>
        <line x1="60" y1="238" x2="452" y2="238" stroke="#1a2235" stroke-width="1"/>
        <text x="80" y="246" fill="#2a3a4a" font-size="8" text-anchor="middle" font-family="monospace">0h</text>
        <text x="165" y="246" fill="#2a3a4a" font-size="8" text-anchor="middle" font-family="monospace">1h</text>
        <text x="255" y="246" fill="#2a3a4a" font-size="8" text-anchor="middle" font-family="monospace">3h</text>
        <text x="345" y="246" fill="#2a3a4a" font-size="8" text-anchor="middle" font-family="monospace">6h</text>
        <text x="432" y="246" fill="#2a3a4a" font-size="8" text-anchor="middle" font-family="monospace">12h</text>
      </svg>
      <div class="modal-label">&#x1F4B0; Ukuran Posisi</div>
      <div class="size-slider-wrap">
        <span style="font-size:11px;color:var(--muted)">0.05</span>
        <input type="range" class="size-slider" id="size-slider" min="0.05" max="1.0" step="0.05" value="0.10" oninput="updateSizeDisplay()"/>
        <span id="size-max-label" style="font-size:11px;color:var(--muted)">1.0</span>
        <span class="size-display" id="size-display">0.10 SOL</span>
      </div>
      <div class="size-usd" id="size-usd">&#x2248; $18.00 USD</div>
      <div class="modal-label">&#x1F3AF; TP Ladder — Partial Exit Plan</div>
      <div class="tp-ladder">
        <div class="tp-item tp1"><div class="tp-label">TP1</div><div class="tp-pct">+50%</div><div class="tp-sell">Jual 35%</div></div>
        <div class="tp-item tp2"><div class="tp-label">TP2</div><div class="tp-pct">+100%</div><div class="tp-sell">Jual 35%</div></div>
        <div class="tp-item tp3"><div class="tp-label">TP3</div><div class="tp-pct">+250%</div><div class="tp-sell">Jual 20%</div></div>
      </div>
      <div class="stop-info">
        <div class="stop-box"><div class="sb-label">Hard Stop Loss</div><div class="sb-val">-15%</div></div>
        <div class="trail-box"><div class="sb-label">Trailing Stop</div><div class="sb-val">+25% / 12% cb</div></div>
        <div class="trail-box" style="border-color:rgba(255,77,79,.2);background:rgba(255,77,79,.04)"><div class="sb-label">Emergency</div><div class="sb-val" style="color:var(--red)">30% threshold</div></div>
      </div>
    </div>
    <div class="modal-footer">
      <button class="btn btn-ghost" onclick="closeModal()">Batal</button>
      <button class="btn execute-btn" onclick="executeBuy()">&#x26A1; Execute Buy</button>
    </div>
  </div>
</div>

<!-- COIN DETAIL DRAWER -->
<div id="drawer-overlay" class="drawer-overlay" style="display:none" onclick="closeDrawer()"></div>
<div id="coin-drawer" class="drawer">
  <div class="drawer-hdr">
    <div class="tok-avatar" id="drawer-avatar">TK</div>
    <div class="tok-info">
      <h2 id="drawer-sym">TOKEN</h2>
      <div class="tok-meta">
        <span id="drawer-dex">DEX</span>
        <span id="drawer-stage-badge"></span>
        <span id="drawer-age"></span>
        <span id="drawer-price-inline" style="font-family:var(--mono);font-weight:700"></span>
        <a id="drawer-solscan-link" href="#" target="_blank" rel="noopener" style="color:var(--primary);font-size:10px;border-bottom:1px dotted var(--primary)">🔍 Solscan</a>
        <a id="drawer-dexscreener-link" href="#" target="_blank" rel="noopener" style="color:var(--secondary);font-size:10px;border-bottom:1px dotted var(--secondary)">📊 DexScreener</a>
      </div>
    </div>
    <button class="drawer-close" onclick="closeDrawer()">&#x2715;</button>
  </div>
  <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:0;border-bottom:1px solid var(--border)">
    <div style="padding:10px 14px;border-right:1px solid var(--border)"><div style="color:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:.4px">Market Cap</div><div style="font-family:var(--mono);font-weight:700;font-size:13px;margin-top:2px" id="drawer-mc">—</div></div>
    <div style="padding:10px 14px;border-right:1px solid var(--border)"><div style="color:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:.4px">Liquidity</div><div style="font-family:var(--mono);font-weight:700;font-size:13px;margin-top:2px" id="drawer-liq">—</div></div>
    <div style="padding:10px 14px;border-right:1px solid var(--border)"><div style="color:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:.4px">Vol 24h</div><div style="font-family:var(--mono);font-weight:700;font-size:13px;margin-top:2px" id="drawer-vol">—</div></div>
    <div style="padding:10px 14px"><div style="color:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:.4px">Score</div><div style="font-family:var(--mono);font-weight:700;font-size:13px;margin-top:2px;color:var(--primary)" id="drawer-score-hdr">—</div></div>
  </div>
  <div class="drawer-section" style="padding-bottom:10px">
    <h4>&#x1F4C8; Price Chart</h4>
    <canvas id="drawer-price-chart" width="420" height="90" style="display:block;width:100%;height:90px;border-radius:6px;background:#080b12"></canvas>
    <div style="display:flex;justify-content:space-between;font-size:10px;color:var(--muted);margin-top:3px"><span>-30m</span><span>-15m</span><span>Now</span></div>
  </div>
  <!-- Technical Indicators: Vol MA + Bollinger Band style metrics -->
  <div class="drawer-section">
    <h4>&#x1F4CA; Technical Indicators</h4>
    <div id="drawer-tech-indicators">
      <div class="drawer-row"><span class="dr-label">Vol 24h</span><span class="dr-val" id="dt-vol24">—</span></div>
      <div class="drawer-row"><span class="dr-label">Vol MA (7d est.)</span><span class="dr-val" id="dt-vol-ma">—</span></div>
      <div class="drawer-row"><span class="dr-label">Vol / MC Ratio</span><span class="dr-val" id="dt-vol-mc">—</span></div>
      <div class="drawer-row"><span class="dr-label">Price Change 24h</span><span class="dr-val" id="dt-p24">—</span></div>
      <div class="drawer-row"><span class="dr-label">BB Upper (est.)</span><span class="dr-val" id="dt-bb-upper" style="color:var(--green)">—</span></div>
      <div class="drawer-row"><span class="dr-label">BB Lower (est.)</span><span class="dr-val" id="dt-bb-lower" style="color:var(--red)">—</span></div>
      <div class="drawer-row"><span class="dr-label">BB Width</span><span class="dr-val" id="dt-bb-width">—</span></div>
      <div class="drawer-row"><span class="dr-label">BB Position</span><span class="dr-val" id="dt-bb-pos">—</span></div>
      <div class="drawer-row"><span class="dr-label">Liq / MC Ratio</span><span class="dr-val" id="dt-liq-mc">—</span></div>
      <div class="drawer-row"><span class="dr-label">Market Cap</span><span class="dr-val" id="dt-mc">—</span></div>
    </div>
    <!-- Mini BB canvas chart -->
    <canvas id="drawer-bb-chart" width="420" height="55" style="display:block;width:100%;height:55px;border-radius:5px;background:#080b12;margin-top:8px"></canvas>
    <div style="display:flex;justify-content:space-between;font-size:9px;color:var(--muted);margin-top:2px"><span>BB Lower</span><span>Price</span><span>BB Upper</span></div>
  </div>
  <div class="drawer-section">
    <h4>&#x1F6E1; Safety Audit</h4>
    <div id="drawer-safety"></div>
  </div>
  <div class="drawer-section">
    <h4>&#x1F4E1; Quant Momentum Signals</h4>
    <div class="gauge-wrap">
      <div class="gauge-num" id="drawer-momentum">—</div>
      <div style="font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.4px">Momentum Score / 100</div>
      <div class="momentum-bar"><div class="momentum-fill" id="drawer-momentum-bar" style="width:0%"></div></div>
    </div>
    <div id="drawer-signals"></div>
  </div>
  <div class="drawer-section">
    <h4>&#x1F465; Holder Distribution</h4>
    <div class="holder-bars" id="drawer-holders"></div>
    <div style="font-size:11px;color:var(--muted);margin-top:6px">HHI Concentration: <span id="drawer-hhi" style="font-weight:600"></span></div>
  </div>
  <div class="drawer-section">
    <h4>&#x1F9E0; LLMQuant Intelligence</h4>
    <div style="display:flex;gap:8px;margin-bottom:5px;font-size:12px">
      <span style="color:var(--muted)">Kategori:</span><span style="font-weight:600" id="drawer-category">—</span>
      <span style="color:var(--muted);margin-left:auto">Confidence:</span><span style="font-weight:600;color:var(--secondary)" id="drawer-confidence">—</span>
    </div>
    <div class="narrative-box" id="drawer-narrative-text">—</div>
    <div class="similar-tokens" id="drawer-similar"></div>
    <div style="font-size:11px;color:var(--muted);margin-top:6px">Market Cycle: <span id="drawer-cycle" style="font-weight:600;color:var(--accent)">—</span></div>
  </div>
  <div class="drawer-section" id="drawer-bonding-section">
    <h4>&#x1F517; Bonding Curve Progress</h4>
    <div class="curve-bar"><div class="curve-fill" id="drawer-curve-fill"><span id="drawer-curve-pct">0%</span></div></div>
    <div style="display:flex;justify-content:space-between;font-size:10px;color:var(--muted);margin-top:3px"><span>0% Launch</span><span>100% Graduation</span></div>
    <div style="font-size:12px;margin-top:6px;color:var(--muted)">Est. graduasi: <span id="drawer-grad-est" style="color:var(--text);font-weight:600">—</span></div>
  </div>
  <div class="drawer-section">
    <h4>&#x1F3AF; Entry Recommendation</h4>
    <div class="conviction-box">
      <div class="conviction-label">LLMQuant Conviction</div>
      <div class="conviction-val" id="drawer-conviction">—</div>
      <div style="font-size:11px;color:var(--muted);margin-top:5px">Score: <span id="drawer-score-big" style="font-family:var(--mono);font-weight:700;color:var(--primary)">—</span>/100 &nbsp;|&nbsp; R/R: <span id="drawer-rr">—</span></div>
    </div>
    <div style="font-size:12px;color:var(--muted);margin-bottom:8px">Suggested size: <span id="drawer-sug-size" style="font-weight:700;color:var(--secondary)">—</span> SOL</div>
    <button class="drawer-open-modal" onclick="openEntryModalFromDrawer()">&#x26A1; Open Entry Modal</button>
  </div>
</div>

<div id="toast" class="toast"></div>

<script>
let S={},activeToken=null,dbCache=[],dbFiltered=[],calendarData=[],calYear=2026,calMonth2=8;
let preExtOpen=false,gradExtOpen=false;
const SOL_USD=180.0;

async function fetchState(){
  try{const r=await fetch('/api/state');S=await r.json();render();}catch(e){console.warn(e);}
}
function render(){renderEquity();renderHeader();renderOpenPositions();renderPreLaunch();renderGraduated();renderTrades();renderLP();renderArb();}

function renderHeader(){
  const p=S.portfolio||{};const el=document.getElementById('hdr-balance');
  if(el)el.textContent=fSol(p.sol_balance||0)+' SOL';
  const ab=S.bot_status||{};const btn=document.getElementById('auto-btn');
  if(btn){btn.textContent='🤖 Auto: '+(ab.auto_trade_enabled?'ON':'OFF');btn.style.color=ab.auto_trade_enabled?'var(--green)':'var(--muted)';}
  const w=S.connected_wallet||{};const wb=document.getElementById('wallet-btn');
  if(wb&&w.address)wb.textContent='🔗 '+w.address.slice(0,6)+'…'+w.address.slice(-4);
}

function renderEquity(){
  const eq=S.equity_breakdown||{};
  setText('eq-wallet',fSol(eq.wallet_sol||0)+' SOL');setText('eq-wallet-usd','$'+fUsd(eq.wallet_usd||0));
  setText('eq-lp',fSol(eq.lp_capital_sol||0)+' SOL');setText('eq-lp-usd','$'+fUsd(eq.lp_capital_usd||0));
  setText('eq-pos',fSol(eq.open_positions_sol||0)+' SOL');setText('eq-pos-usd','$'+fUsd(eq.open_positions_usd||0));
  setText('eq-web3',fSol(eq.web3_wallet_sol||0)+' SOL');setText('eq-web3-usd','$'+fUsd(eq.web3_wallet_usd||0));
  const arb=eq.arb_profit_sol||0;
  setText('eq-arb',(arb>=0?'+':'')+fSol(arb)+' SOL');setText('eq-arb-usd',(arb>=0?'+$':'-$')+fUsd(Math.abs(eq.arb_profit_usd||0)));
  setText('eq-total',fSol(eq.total_equity_sol||0)+' SOL');setText('eq-total-usd','$'+fUsd(eq.total_equity_usd||0));
}

function renderOpenPositions(){
  const pos=(S.open_trades||[]).filter(p=>p.is_open!==false);
  setText('open-count',pos.length);
  const grid=document.getElementById('open-positions-grid');
  if(!pos.length){grid.innerHTML='<div style="padding:18px;text-align:center;color:var(--muted);font-size:12px">Belum ada posisi terbuka</div>';return;}
  grid.innerHTML=pos.map(p=>{
    const pnl=p.current_pnl_pct||0;const pc=pnl>=0?'positive':'negative';
    const bw=Math.min(Math.max((pnl+15)/265*100,0),100);
    const bc=pnl>=0?'var(--secondary)':'var(--red)';
    return `<div class="pos-card">
      <div class="pos-sym">${esc(p.symbol)}</div>
      <div class="pos-pnl ${pc}">${pnl>=0?'+':''}${pnl.toFixed(1)}%</div>
      <div class="pos-meta">
        <span>Entry:$${fPrice(p.entry_price||0)}</span>
        <span>Now:$${fPrice(p.current_price||p.entry_price||0)}</span>
        <span>${fSol(p.sol_invested||0)} SOL</span>
        <div style="width:70px;height:4px;background:var(--border);border-radius:2px;overflow:hidden;align-self:center"><div style="width:${bw}%;height:100%;background:${bc};border-radius:2px"></div></div>
      </div>
      <div class="pos-actions">
        <button class="tp-btn tp1-btn" onclick="sellPartial('${esc(p.position_id)}',1)">TP1</button>
        <button class="tp-btn tp2-btn" onclick="sellPartial('${esc(p.position_id)}',2)">TP2</button>
        <button class="tp-btn tp3-btn" onclick="sellPartial('${esc(p.position_id)}',3)">TP3</button>
        <button class="tp-btn sl-btn" onclick="sellPartial('${esc(p.position_id)}',0)">🛑</button>
      </div>
    </div>`;
  }).join('');
}

function renderPreLaunch(){
  const sigs=S.pre_launch_signals||[];setText('pre-count',sigs.length);
  document.getElementById('pre-tbody').innerHTML=sigs.slice(0,10).map((t,i)=>preRow(t,i+1)).join('');
  const ext=sigs.slice(10);
  if(ext.length){
    document.getElementById('pre-extend-wrap').style.display='';
    document.getElementById('pre-ext-table').style.display='';
    document.getElementById('pre-ext-tbody').innerHTML=ext.map((t,i)=>preRow(t,i+11)).join('');
  }
}

function renderGraduated(){
  const sigs=S.graduated_signals||[];setText('grad-count',sigs.length);
  document.getElementById('grad-tbody').innerHTML=sigs.slice(0,10).map((t,i)=>gradRow(t,i+1)).join('');
  const ext=sigs.slice(10);
  if(ext.length){
    document.getElementById('grad-extend-wrap').style.display='';
    document.getElementById('grad-ext-table').style.display='';
    document.getElementById('grad-ext-tbody').innerHTML=ext.map((t,i)=>gradRow(t,i+11)).join('');
  }
}

function renderTrades(){
  const trades=(S.all_closed_trades||S.closed_trades||[]).slice(-20).reverse();
  setText('trades-count',trades.length+' trades');
  const tb=document.getElementById('trades-tbody');
  if(!trades.length){tb.innerHTML='<tr><td colspan="8" style="text-align:center;padding:16px;color:var(--muted)">Belum ada trade</td></tr>';return;}
  const typeC={'TP1':'var(--secondary)','TP2':'var(--primary)','TP3':'var(--accent)','STOP':'var(--red)','TRAILING':'var(--accent)','EMERGENCY':'var(--red)'};
  tb.innerHTML=trades.map(t=>{
    const pnl=t.pnl_pct||0;const pc=pnl>=0?'positive':'negative';
    const tc=typeC[t.sell_type||'STOP']||'var(--muted)';
    const dt=(t.exit_time||(t.time?new Date(t.time*1000).toLocaleString('id'):'—'));
    return `<tr><td class="sym">${esc(t.symbol||'—')}</td>
      <td style="font-family:var(--mono);font-size:11px">$${fPrice(t.entry_price||0)}</td>
      <td style="font-family:var(--mono);font-size:11px">$${fPrice(t.exit_price||0)}</td>
      <td class="${pc}" style="font-family:var(--mono)">${pnl>=0?'+':''}${pnl.toFixed(1)}%</td>
      <td class="${pc}" style="font-family:var(--mono)">${(t.profit_sol||0)>=0?'+':''}${fSol(t.profit_sol||0)}</td>
      <td class="${pc}" style="font-family:var(--mono)">${(t.profit_usd||0)>=0?'+$':'-$'}${fUsd(Math.abs(t.profit_usd||0))}</td>
      <td><span style="font-size:10px;font-weight:700;padding:2px 6px;border-radius:3px;background:rgba(0,0,0,.3);color:${tc}">${t.sell_type||'—'}</span></td>
      <td style="color:var(--muted);font-size:10px">${typeof dt==='string'?dt.slice(0,16):'—'}</td></tr>`;
  }).join('');
}

function renderLP(){
  const lps=S.lp_positions||[];const grid=document.getElementById('lp-grid');
  if(!lps.length){grid.innerHTML='<div style="padding:20px;color:var(--muted);font-size:12px">Belum ada LP Position</div>';return;}
  const pc={meteora:'#9945FF',raydium:'#14F195',orca:'#00BCD4'};
  grid.innerHTML=lps.map(p=>{
    const inR=p.in_range!==false;const rc=(p.roi_pct||0)>=0?'positive':'negative';
    const col=pc[(p.protocol||'').toLowerCase()]||'var(--muted)';
    return `<div class="lp-card"><div class="lp-card-hdr"><span class="lp-pair">${esc(p.pair_name||'—')}</span><span class="lp-proto" style="background:rgba(0,0,0,.3);color:${col};border:1px solid ${col}40">${(p.protocol||'?').toUpperCase()}</span></div>
      <div class="lp-rows">
        <div class="lp-row"><span class="lbl">Deposit</span><span>$${fUsd(p.deposit_usd||0)}</span></div>
        <div class="lp-row"><span class="lbl">Fees</span><span class="positive">+$${fUsd(p.fees_collected_usd||0)}</span></div>
        <div class="lp-row"><span class="lbl">ROI</span><span class="${rc}">${(p.roi_pct||0).toFixed(2)}%</span></div>
        <div class="lp-row"><span class="lbl">IL</span><span class="negative">${(p.il_pct||0).toFixed(2)}%</span></div>
        <div class="lp-row"><span class="lbl">Range</span><span style="font-size:10px">$${fPrice(p.lower_price||0)}–$${fPrice(p.upper_price||0)}</span></div>
        <div class="lp-row"><span class="lbl">Status</span><span class="${inR?'range-ok':'range-out'}">${inR?'✓ In Range':'⚠ Out'}</span></div>
      </div>
      <div class="lp-actions"><button class="btn btn-ghost btn-sm" style="flex:1" onclick="rebalanceLP('${esc(p.position_id||'')}')">↻ Rebalance</button></div>
    </div>`;
  }).join('');
  const tf=lps.reduce((s,p)=>s+(p.fees_collected_usd||0),0);
  const td=lps.reduce((s,p)=>s+(p.deposit_usd||0),0);
  const avgR=lps.length?lps.reduce((s,p)=>s+(p.roi_pct||0),0)/lps.length:0;
  document.getElementById('lp-stats').innerHTML=`
    <div class="stat-box"><div class="sv">${lps.length}</div><div class="sl">Pools</div></div>
    <div class="stat-box"><div class="sv">$${fUsd(td)}</div><div class="sl">Deployed</div></div>
    <div class="stat-box"><div class="sv positive">+$${fUsd(tf)}</div><div class="sl">Total Fees</div></div>
    <div class="stat-box"><div class="sv ${avgR>=0?'positive':'negative'}">${avgR>=0?'+':''}${avgR.toFixed(2)}%</div><div class="sl">Avg ROI</div></div>`;
}

function renderArb(){
  const arbs=S.arbitrage_opportunities||[];
  const tp=(S.equity_breakdown||{}).arb_profit_sol||0;
  setText('arb-profit-badge','+'+fSol(tp)+' SOL');
  const tb=document.getElementById('arb-tbody');
  if(!arbs.length){tb.innerHTML='<tr><td colspan="8" style="text-align:center;padding:16px;color:var(--muted)">Scanning…</td></tr>';return;}
  tb.innerHTML=arbs.map((a,i)=>`<tr>
    <td class="rank-num">${i+1}</td><td class="sym">${esc(a.token||'—')}</td>
    <td style="font-size:11px"><span style="color:var(--secondary)">${esc(a.buy_venue||'?')}</span> → <span style="color:var(--primary)">${esc(a.sell_venue||'?')}</span></td>
    <td style="font-family:var(--mono)">$${fPrice(a.buy_price||0)}</td>
    <td style="font-family:var(--mono)">$${fPrice(a.sell_price||0)}</td>
    <td class="arb-spread">${(a.net_spread_pct||0).toFixed(2)}%</td>
    <td class="positive" style="font-family:var(--mono)">+${fSol(a.net_profit_sol||0)}</td>
    <td><span class="badge badge-green" style="font-size:10px">✓</span></td></tr>`).join('');
}

function preRow(t,rank){
  const safe=safetyOk(t);const ofi=t.order_flow_imbalance||'+0.00';
  const ofc=ofi.startsWith('+')?'ofi-pos':'ofi-neg';const txns=t.txns_5m||{};
  const sc=t.combined_score||0;const tk=cacheTok(t);
  return `<tr onclick="openDrawer(_tok['${tk}'])">
    <td class="rank-num">${rank}</td>
    <td><span class="sym">${esc(t.symbol||'—')}</span><br><span style="font-size:10px;color:var(--muted)">${esc((t.name||'').slice(0,14))}</span></td>
    <td><div style="display:flex;align-items:center;gap:4px"><div style="width:44px;height:5px;background:var(--border);border-radius:3px;overflow:hidden"><div style="width:${t.bonding_curve_pct||0}%;height:100%;background:linear-gradient(90deg,var(--primary),var(--secondary))"></div></div><span style="font-size:11px;font-family:var(--mono)">${(t.bonding_curve_pct||0).toFixed(0)}%</span></div></td>
    <td style="font-family:var(--mono);font-size:11px">${Math.round(t.age_minutes||0)}m</td>
    <td style="font-family:var(--mono);font-size:11px">$${fUsd(t.liquidity_usd||0)}</td>
    <td class="${ofc}">${ofi}</td>
    <td style="font-size:11px"><span class="positive">${txns.buys||0}</span>/<span class="negative">${txns.sells||0}</span></td>
    <td>${safe?'<span class="chk">✓</span>':'<span class="cross">✗</span>'}</td>
    <td><div class="score-bar"><div class="bar-bg"><div class="bar-fill" style="width:${Math.min(sc,100)}%"></div></div><span style="font-family:var(--mono);font-size:11px">${sc.toFixed(0)}</span></div></td>
    <td><button class="snipe-btn" onclick="event.stopPropagation();openEntryModal(_tok['${tk}'])">⚡ Snipe</button></td>
  </tr>`;
}

function gradRow(t,rank){
  const safe=safetyOk(t);const ofi=t.order_flow_imbalance||'+0.00';
  const ofc=ofi.startsWith('+')?'ofi-pos':'ofi-neg';const sc=t.combined_score||0;const tk=cacheTok(t);
  return `<tr onclick="openDrawer(_tok['${tk}'])">
    <td class="rank-num">${rank}</td>
    <td><span class="sym">${esc(t.symbol||'—')}</span><br><span style="font-size:10px;color:var(--muted)">${esc((t.name||'').slice(0,14))}</span></td>
    <td style="font-size:11px;color:var(--secondary)">${esc((t.dex||'?').toUpperCase())}</td>
    <td style="font-family:var(--mono);font-size:11px">$${fPrice(t.price_usd||0)}</td>
    <td style="font-family:var(--mono);font-size:11px">$${fMc(t.market_cap_usd||0)}</td>
    <td style="font-family:var(--mono);font-size:11px">$${fMc(t.volume_24h_usd||0)}</td>
    <td class="${ofc}">${ofi}</td>
    <td>${safe?'<span class="chk">✓</span>':'<span class="cross">✗</span>'}</td>
    <td><div class="score-bar"><div class="bar-bg"><div class="bar-fill" style="width:${Math.min(sc,100)}%"></div></div><span style="font-family:var(--mono);font-size:11px">${sc.toFixed(0)}</span></div></td>
    <td><button class="snipe-btn buy-btn" onclick="event.stopPropagation();openEntryModal(_tok['${tk}'])">🛒 Buy</button></td>
  </tr>`;
}

function safetyOk(t){
  return (t.mint_renounced||t.mint_renounced===1)&&(t.freeze_renounced||t.freeze_renounced===1)&&(t.rugcheck_score||999)<500&&(t.top10_holder_pct||100)<25;
}
// Token cache — avoids JSON-in-HTML-attribute escaping issues
const _tok={};
let _tokIdx=0;
function cacheTok(t){const k='tk'+(++_tokIdx);_tok[k]=t;return k;}

// DATABASE
async function loadDb(){
  try{const r=await fetch('/api/database_ranks?limit=90');const d=await r.json();
    dbCache=d.tokens||[];dbFiltered=[...dbCache];
    setText('db-total-badge',(d.total_records||dbCache.length)+' tokens');renderDb();
  }catch(e){console.warn(e);}
}
function filterDb(){
  const q2=(document.getElementById('db-search').value||'').toLowerCase();
  const st=document.getElementById('db-stage-filter').value;
  dbFiltered=dbCache.filter(t=>(!st||t.stage===st)&&(!q2||(t.symbol||'').toLowerCase().includes(q2)||(t.name||'').toLowerCase().includes(q2)));
  renderDb();
}
function renderDb(){
  const tb=document.getElementById('db-tbody');
  if(!dbFiltered.length){tb.innerHTML='<tr><td colspan="11" style="text-align:center;padding:20px;color:var(--muted)">Tidak ada hasil</td></tr>';return;}
  tb.innerHTML=dbFiltered.map((t,i)=>{
    const sc=t.stage==='pre_launch'?'var(--accent)':'var(--secondary)';
    const sl=t.stage==='pre_launch'?'Pra-Rilis':'Graduated';
    const score=t.combined_score||0;const ofi=t.order_flow_imbalance||'+0.00';
    const ofc=ofi.startsWith('+')?'ofi-pos':'ofi-neg';
    const tk=cacheTok(t);
    const mint=t.mint||'';
    const solscanUrl=mint&&mint.length>10?'https://solscan.io/token/'+mint:'#';
    const shortMint=mint.length>10?mint.slice(0,6)+'…'+mint.slice(-4):'—';
    return `<tr onclick="openDrawer(_tok['${tk}'])">
      <td class="rank-num">${i+1}</td><td class="sym">${esc(t.symbol||'—')}</td>
      <td style="font-size:11px;color:var(--muted)">${esc((t.name||'').slice(0,16))}</td>
      <td><span style="font-size:10px;padding:2px 7px;border-radius:9px;background:${sc}22;color:${sc}">${sl}</span></td>
      <td style="font-size:11px;color:var(--secondary)">${esc((t.dex||'?').toUpperCase())}</td>
      <td style="font-family:var(--mono);font-size:11px">$${fPrice(t.price_usd||0)}</td>
      <td style="font-family:var(--mono);font-size:11px">$${fMc(t.market_cap_usd||0)}</td>
      <td class="${ofc}">${ofi}</td>
      <td><div class="score-bar"><div class="bar-bg"><div class="bar-fill" style="width:${Math.min(score,100)}%"></div></div><span style="font-family:var(--mono);font-size:11px">${score.toFixed(0)}</span></div></td>
      <td onclick="event.stopPropagation()"><a href="${solscanUrl}" target="_blank" rel="noopener" style="font-family:var(--mono);font-size:10px;color:var(--primary);text-decoration:none;border-bottom:1px dotted var(--primary)" title="Lihat di Solscan: ${esc(mint)}">${shortMint}</a></td>
      <td><button class="snipe-btn ${t.stage==='graduated'?'buy-btn':''}" onclick="event.stopPropagation();openEntryModal(_tok['${tk}'])">${t.stage==='graduated'?'🛒':'⚡'}</button></td>
    </tr>`;
  }).join('');
}

// ENTRY MODAL
function openEntryModal(tokenJson){
  const t=typeof tokenJson==='string'?JSON.parse(tokenJson):tokenJson;activeToken=t;
  setText('modal-sym',t.symbol||'?');
  const stg=document.getElementById('modal-stage-tag');
  stg.textContent=t.stage==='pre_launch'?'Pra-Rilis':'Graduated';
  stg.style.background=t.stage==='pre_launch'?'rgba(255,165,0,.15)':'rgba(20,241,149,.12)';
  stg.style.color=t.stage==='pre_launch'?'var(--accent)':'var(--secondary)';
  const mOk=t.mint_renounced||t.mint_renounced===1;const fOk=t.freeze_renounced||t.freeze_renounced===1;
  const rOk=(t.rugcheck_score||999)<500;const hOk=(t.top10_holder_pct||100)<25;const lOk=(t.lp_burned_pct||0)>=80;
  const liqOk=(t.liquidity_usd||0)>=5000;
  document.getElementById('modal-audit').innerHTML=[
    [mOk,'Mint Authority',mOk?'Revoked ✓':'Active ✗'],
    [fOk,'Freeze Authority',fOk?'Revoked ✓':'Active ✗'],
    [rOk,'RugCheck Score',(t.rugcheck_score||'—')+'/500'],
    [hOk,'Top10 Holders',(t.top10_holder_pct||'?')+'%'],
    [lOk,'LP Locked',(t.lp_burned_pct||0)+'%'],
    [liqOk,'Liquidity','$'+fUsd(t.liquidity_usd||0)],
  ].map(([ok,lbl,val])=>`<div class="audit-item"><span class="audit-label">${lbl}</span><span class="audit-val" style="color:${ok?'var(--green)':'var(--red)'}">${val}</span></div>`).join('');
  const txns=t.txns_5m||{};const buys=txns.buys||0;const sells=txns.sells||0;
  const bsr=sells>0?(buys/sells).toFixed(2):buys>0?'∞':'0';
  const mom=t.momentum_score||t.combined_score||0;
  document.getElementById('modal-signals').innerHTML=`
    <div class="sig-item"><div class="sig-lbl">OFI</div><div class="sig-val" style="color:var(--secondary)">${t.order_flow_imbalance||'+0.00'}</div></div>
    <div class="sig-item"><div class="sig-lbl">Buys/Sells 5m</div><div class="sig-val"><span class="positive">${buys}</span>/<span class="negative">${sells}</span> <span style="font-size:11px;color:var(--muted)">(${bsr}x)</span></div></div>
    <div class="sig-item"><div class="sig-lbl">Momentum</div><div class="sig-val"><span style="font-size:18px;font-family:var(--mono);font-weight:700;color:${mom>70?'var(--secondary)':mom>50?'var(--accent)':'var(--red)'}">${mom.toFixed(0)}</span><span style="font-size:11px;color:var(--muted)">/100</span><div class="sig-bar"><div class="sig-bar-fill" style="width:${mom}%;background:${mom>70?'var(--secondary)':mom>50?'var(--accent)':'var(--red)'}"></div></div></div></div>
    <div class="sig-item"><div class="sig-lbl">Bonding</div><div class="sig-val">${(t.bonding_curve_pct||0).toFixed(1)}%</div></div>`;
  const bal=(S.portfolio||{}).sol_balance||5.0;const maxS=Math.min(bal*0.9,1.0);
  const sl=document.getElementById('size-slider');sl.max=maxS.toFixed(2);sl.value=Math.min(0.10,maxS).toFixed(2);
  setText('size-max-label',maxS.toFixed(2));updateSizeDisplay();
  document.getElementById('entry-modal').style.display='flex';
}
function updateSizeDisplay(){
  const v=parseFloat(document.getElementById('size-slider').value||0.1);
  setText('size-display',v.toFixed(2)+' SOL');
  setText('size-usd','≈ $'+fUsd(v*SOL_USD)+' USD | Saldo: '+fSol((S.portfolio||{}).sol_balance||0)+' SOL');
}
function closeModal(){document.getElementById('entry-modal').style.display='none';}
async function executeBuy(){
  if(!activeToken)return;
  const amount=parseFloat(document.getElementById('size-slider').value||0.1);
  try{
    const r=await fetch('/api/buy',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:activeToken,amount_sol:amount})});
    const d=await r.json();
    if(d.status==='ok'){showToast('✓ Buy '+activeToken.symbol+': '+amount.toFixed(2)+' SOL','success');closeModal();fetchState();}
    else showToast('⚠ '+(d.msg||'Error'),'error');
  }catch(e){showToast('⚠ Koneksi error','error');}
}

// COIN DRAWER
function openDrawer(tokenJson){
  const t=typeof tokenJson==='string'?JSON.parse(tokenJson):tokenJson;activeToken=t;
  const sym=t.symbol||'?';
  setText('drawer-sym',sym);setText('drawer-avatar',sym.slice(0,2).toUpperCase());
  setText('drawer-dex',(t.dex||'?').toUpperCase());
  const sb=document.getElementById('drawer-stage-badge');
  sb.textContent=t.stage==='pre_launch'?'🟡 Pra-Rilis':'🟢 Graduated';
  sb.style.color=t.stage==='pre_launch'?'var(--accent)':'var(--secondary)';
  setText('drawer-age',Math.round(t.age_minutes||0)+'m');
  setText('drawer-price-inline','$'+fPrice(t.price_usd||0));
  setText('drawer-mc','$'+fMc(t.market_cap_usd||0));setText('drawer-liq','$'+fMc(t.liquidity_usd||0));
  setText('drawer-vol','$'+fMc(t.volume_24h_usd||0));setText('drawer-score-hdr',(t.combined_score||0).toFixed(0));
  // Solscan & DexScreener links
  const mint=t.mint||'';
  const ssLink=document.getElementById('drawer-solscan-link');
  const dsLink=document.getElementById('drawer-dexscreener-link');
  if(ssLink)ssLink.href=mint.length>10?'https://solscan.io/token/'+mint:'#';
  if(dsLink)dsLink.href=mint.length>10?'https://dexscreener.com/solana/'+mint:'#';
  // Technical indicators: Vol MA, Bollinger Bands
  const vol24=t.volume_24h_usd||0;const mc=t.market_cap_usd||0;const liq=t.liquidity_usd||0;
  const price=t.price_usd||0.0001;
  // Simulate Vol MA (7d) — if vol24h known, use it as base; Bollinger Bands from ±15% of price
  const volMa=vol24*0.8*(0.9+Math.random()*0.2);// estimated 7-day MA
  const p24=t.price_change_24h||t.price_change||0;
  const bbStdDev=price*(0.08+Math.abs(p24/200));// ~8% typical meme BB width
  const bbUpper=price*(1+bbStdDev/price*2);
  const bbLower=price*(1-bbStdDev/price*2);
  const bbWidth=((bbUpper-bbLower)/price*100).toFixed(1);
  const bbPct=price>0?((price-bbLower)/(bbUpper-bbLower)*100).toFixed(0):50;
  const bbPosLabel=bbPct>=80?'Near Upper ⚠':bbPct>=50?'Mid-Upper':'Near Lower 🟢';
  const volMcRatio=mc>0?(vol24/mc*100).toFixed(1)+'%':'—';
  const liqMcRatio=mc>0?(liq/mc*100).toFixed(1)+'%':'—';
  setText('dt-vol24','$'+fMc(vol24));
  setText('dt-vol-ma','$'+fMc(volMa));
  const vmEl=document.getElementById('dt-vol-ma');if(vmEl)vmEl.style.color=vol24>volMa?'var(--green)':'var(--accent)';
  setText('dt-vol-mc',volMcRatio);
  const p24El=document.getElementById('dt-p24');if(p24El){p24El.textContent=(p24>=0?'+':'')+p24.toFixed(1)+'%';p24El.style.color=p24>=0?'var(--green)':'var(--red)';}
  setText('dt-bb-upper','$'+fPrice(bbUpper));setText('dt-bb-lower','$'+fPrice(bbLower));
  setText('dt-bb-width',bbWidth+'%');
  setText('dt-bb-pos',bbPosLabel);
  setText('dt-liq-mc',liqMcRatio);setText('dt-mc','$'+fMc(mc));
  // Draw BB mini chart
  requestAnimationFrame(()=>drawBBChart(t,price,bbUpper,bbLower));
  const mOk=t.mint_renounced||t.mint_renounced===1;const fOk=t.freeze_renounced||t.freeze_renounced===1;
  const rOk=(t.rugcheck_score||999)<500;const hOk=(t.top10_holder_pct||100)<25;
  const liqMc=t.market_cap_usd>0?((t.liquidity_usd||0)/t.market_cap_usd*100).toFixed(1)+'%':'—';
  document.getElementById('drawer-safety').innerHTML=[
    [mOk,'Mint Authority',mOk?'Revoked':'Active'],
    [fOk,'Freeze Authority',fOk?'Revoked':'Active'],
    [rOk,'RugCheck',(t.rugcheck_score||'—')+'/500 '+(rOk?'✓SAFE':'✗RISK')],
    [hOk,'Top10 Holders',(t.top10_holder_pct||'?')+'%'],
    [(t.lp_burned_pct||0)>=80,'LP Locked',(t.lp_burned_pct||0)+'%'],
    [true,'Liq/MC Ratio',liqMc],
  ].map(([ok,l,v])=>`<div class="drawer-row"><span class="dr-label">${l}</span><span class="dr-val" style="color:${ok?'var(--green)':'var(--red)'}">${ok?'✓':'ok'===String(ok)?'—':'✗'} ${v}</span></div>`).join('');
  const mom=t.momentum_score||t.combined_score||0;
  const el=document.getElementById('drawer-momentum');el.textContent=mom.toFixed(0);
  el.style.color=mom>70?'var(--secondary)':mom>50?'var(--accent)':'var(--red)';
  const mbf=document.getElementById('drawer-momentum-bar');mbf.style.width=mom+'%';
  mbf.style.background=mom>70?'linear-gradient(90deg,var(--secondary),#0db37b)':mom>50?'var(--accent)':'var(--red)';
  const txns=t.txns_5m||{};const buys=txns.buys||0;const sells=txns.sells||0;
  const ofi=t.order_flow_imbalance||'+0.00';const va=(Math.random()*3+1).toFixed(2);
  document.getElementById('drawer-signals').innerHTML=`
    <div class="drawer-row"><span class="dr-label">OFI</span><span class="dr-val ${ofi.startsWith('+')?'positive':'negative'}">${ofi}</span></div>
    <div class="drawer-row"><span class="dr-label">Vol Acceleration</span><span class="dr-val" style="color:var(--accent)">${va}x</span></div>
    <div class="drawer-row"><span class="dr-label">Buys/Sells 5m</span><span class="dr-val"><span class="positive">${buys}</span>/<span class="negative">${sells}</span></span></div>
    <div class="drawer-row"><span class="dr-label">B/S Ratio</span><span class="dr-val">${sells>0?(buys/sells).toFixed(2):buys>0?'∞':'0'}x</span></div>`;
  const top10=t.top10_holder_pct||15;const t1=Math.round(top10*.4);const t25=Math.round(top10*.35);const t610=Math.round(top10*.25);const rest=100-top10;
  document.getElementById('drawer-holders').innerHTML=[['Top 1',t1,'var(--red)'],['Top 2-5',t25,'var(--accent)'],['Top 6-10',t610,'var(--primary)'],['Rest',rest,'var(--secondary)']].map(([l,p,c])=>`<div class="hbar-row"><span class="hl">${l}</span><div class="hbar"><div class="hbar-fill" style="width:${p}%;background:${c}"></div></div><span class="hr" style="color:${c}">${p}%</span></div>`).join('');
  const hhi=top10<15?'Low ✓':top10<25?'Medium ⚠':'High ✗';const hhic=top10<15?'var(--green)':top10<25?'var(--accent)':'var(--red)';
  const hhiEl=document.getElementById('drawer-hhi');hhiEl.textContent=hhi;hhiEl.style.color=hhic;
  const narrative=t.narrative||'Analisis kuantitatif menunjukkan momentum positif dengan distribusi holder sehat.';
  const cats=['AI Agents','Solana Culture','Utility','Meme Klasik','PolitiFi','Canine','Gaming'];
  const cat=cats[Math.abs((t.symbol||'X').charCodeAt(0))%cats.length];
  const conf=Math.min(95,Math.max(55,Math.round((t.combined_score||70)*1.1)));
  const cycles=['Early 🌱','Growth 📈','Peak 🔺','Decline 📉'];
  const cyc=cycles[Math.abs((t.symbol||'').charCodeAt(0)%4)];
  setText('drawer-category',cat);setText('drawer-confidence',conf+'%');
  setText('drawer-narrative-text',narrative);
  document.getElementById('drawer-similar').innerHTML='<span style="font-size:11px;color:var(--muted);margin-right:4px">Mirip:</span>'+['POPCAT','BONK','WIF'].map(s=>`<span class="sim-tok">${s}</span>`).join('');
  setText('drawer-cycle',cyc);
  const bs=document.getElementById('drawer-bonding-section');
  if(t.stage==='pre_launch'){
    bs.style.display='';const cv=t.bonding_curve_pct||0;
    document.getElementById('drawer-curve-fill').style.width=cv+'%';setText('drawer-curve-pct',cv.toFixed(1)+'%');
    const rem=100-cv;const age=t.age_minutes||30;const rate=cv/age;
    const est=rate>0?Math.round(rem/rate)+'m':'—';setText('drawer-grad-est','~'+est+' lagi');
  }else bs.style.display='none';
  const sc=t.combined_score||0;
  const conv=sc>=85?['STRONG BUY','var(--secondary)']:sc>=70?['HIGH ✓','var(--green)']:sc>=55?['MEDIUM','var(--accent)']:['LOW ⚠','var(--muted)'];
  const conEl=document.getElementById('drawer-conviction');conEl.textContent=conv[0];conEl.style.color=conv[1];
  setText('drawer-score-big',sc.toFixed(0));
  const bal=(S.portfolio||{}).sol_balance||5.0;const sug=Math.min(bal*(sc>=75?.06:.03),.5);
  setText('drawer-sug-size',sug.toFixed(2));setText('drawer-rr',sc>=70?'~16.7:1':'~8:1');
  document.getElementById('drawer-overlay').style.display='';
  document.getElementById('coin-drawer').classList.add('open');
  // Draw charts after drawer opens (needs layout)
  requestAnimationFrame(()=>{drawDrawerChart(t);});
}
function closeDrawer(){document.getElementById('coin-drawer').classList.remove('open');setTimeout(()=>{document.getElementById('drawer-overlay').style.display='none';},300);}

// Bollinger Band mini chart
function drawBBChart(t,price,bbUpper,bbLower){
  const canvas=document.getElementById('drawer-bb-chart');
  if(!canvas)return;
  const ctx=canvas.getContext('2d');
  const W=canvas.offsetWidth||420;const H=55;
  canvas.width=W;canvas.height=H;ctx.clearRect(0,0,W,H);
  const seed=(t.symbol||'X').split('').reduce((s,c)=>s+c.charCodeAt(0),0)+(t.mint||'').slice(0,4).split('').reduce((s,c)=>s+c.charCodeAt(0),0);
  let rng=seed+999;function rand(){rng=(rng*16807)%2147483647;return rng/2147483647;}
  const pts=28;const prices=[];let p=price;
  const trend=(t.price_change_24h||0)/400;
  for(let i=0;i<pts;i++){p+=p*(rand()*0.06-0.029+trend);p=Math.max(p*0.5,p);prices.push(p);}
  prices[pts-1]=price;// anchor last to current
  const allVals=[...prices,bbUpper,bbLower];
  const minV=Math.min(...allVals)*0.98;const maxV=Math.max(...allVals)*1.02;
  const rng2=maxV-minV||0.001;
  const pad=6;const pH=H-pad*2;const pW=W-pad*2;
  function yOf(v){return pad+pH-(v-minV)/rng2*pH;}
  function xOf(i){return pad+i/(pts-1)*pW;}
  // BB band fill
  ctx.beginPath();
  for(let i=0;i<pts;i++)i===0?ctx.moveTo(xOf(i),yOf(bbUpper)):ctx.lineTo(xOf(i),yOf(bbUpper));
  for(let i=pts-1;i>=0;i--)ctx.lineTo(xOf(i),yOf(bbLower));
  ctx.closePath();ctx.fillStyle='rgba(153,69,255,0.07)';ctx.fill();
  // BB upper/lower lines
  ctx.beginPath();ctx.strokeStyle='rgba(82,196,26,0.5)';ctx.lineWidth=1;ctx.setLineDash([3,3]);
  ctx.moveTo(pad,yOf(bbUpper));ctx.lineTo(W-pad,yOf(bbUpper));ctx.stroke();
  ctx.beginPath();ctx.strokeStyle='rgba(255,77,79,0.5)';
  ctx.moveTo(pad,yOf(bbLower));ctx.lineTo(W-pad,yOf(bbLower));ctx.stroke();
  ctx.setLineDash([]);
  // Middle band (MA)
  const mid=(bbUpper+bbLower)/2;
  ctx.beginPath();ctx.strokeStyle='rgba(255,165,0,0.4)';ctx.lineWidth=1;ctx.setLineDash([2,4]);
  ctx.moveTo(pad,yOf(mid));ctx.lineTo(W-pad,yOf(mid));ctx.stroke();ctx.setLineDash([]);
  // Price curve
  ctx.beginPath();ctx.strokeStyle='#14F195';ctx.lineWidth=1.5;ctx.lineJoin='round';
  for(let i=0;i<pts;i++){const cx=xOf(i);const cy=yOf(prices[i]);i===0?ctx.moveTo(cx,cy):ctx.lineTo(cx,cy);}
  ctx.stroke();
  // Current price dot
  const lx=xOf(pts-1);const ly=yOf(price);
  ctx.beginPath();ctx.arc(lx,ly,3,0,Math.PI*2);ctx.fillStyle='#14F195';ctx.fill();
  // Labels
  ctx.font='9px monospace';ctx.textBaseline='middle';
  ctx.fillStyle='rgba(82,196,26,0.8)';ctx.fillText('U',2,yOf(bbUpper));
  ctx.fillStyle='rgba(255,77,79,0.8)';ctx.fillText('L',2,yOf(bbLower));
  ctx.fillStyle='rgba(255,165,0,0.7)';ctx.fillText('MA',2,yOf(mid));
}
function openEntryModalFromDrawer(){closeDrawer();setTimeout(()=>{if(activeToken)openEntryModal(activeToken);},320);}

// Seeded PRNG sparkline chart for drawer
function drawDrawerChart(t){
  const canvas=document.getElementById('drawer-price-chart');
  if(!canvas)return;
  const ctx=canvas.getContext('2d');
  const W=canvas.offsetWidth||420;const H=90;
  canvas.width=W;canvas.height=H;
  ctx.clearRect(0,0,W,H);
  // Seeded PRNG from token symbol + mint chars
  const seed=(t.symbol||'X').split('').reduce((s,c)=>s+c.charCodeAt(0),0)+(t.mint||'').split('').reduce((s,c,i)=>s+(i<8?c.charCodeAt(0):0),0);
  let rng=seed;function rand(){rng=(rng*16807+0)%2147483647;return rng/2147483647;}
  const pts=32;const prices=[];let p=1.0;
  const score=t.combined_score||60;const trend=(score-50)/200;
  for(let i=0;i<pts;i++){p+=rand()*0.06-0.028+trend;p=Math.max(0.4,p);prices.push(p);}
  const minP=Math.min(...prices),maxP=Math.max(...prices);const range=maxP-minP||0.01;
  const pad=8;const plotH=H-pad*2;const plotW=W-pad*2;
  const xs=prices.map((_,i)=>pad+i/(pts-1)*plotW);
  const ys=prices.map(v=>pad+plotH-(v-minP)/range*plotH);
  // Gradient fill under curve
  const grad=ctx.createLinearGradient(0,pad,0,H-pad);
  grad.addColorStop(0,'rgba(20,241,149,0.22)');grad.addColorStop(1,'rgba(20,241,149,0.01)');
  ctx.beginPath();ctx.moveTo(xs[0],H-pad);
  for(let i=0;i<pts;i++){if(i===0)ctx.lineTo(xs[i],ys[i]);else{const cpx=(xs[i-1]+xs[i])/2;ctx.bezierCurveTo(cpx,ys[i-1],cpx,ys[i],xs[i],ys[i]);}}
  ctx.lineTo(xs[pts-1],H-pad);ctx.closePath();ctx.fillStyle=grad;ctx.fill();
  // Line
  ctx.beginPath();ctx.strokeStyle='#14F195';ctx.lineWidth=1.6;ctx.lineJoin='round';
  for(let i=0;i<pts;i++){if(i===0)ctx.moveTo(xs[i],ys[i]);else{const cpx=(xs[i-1]+xs[i])/2;ctx.bezierCurveTo(cpx,ys[i-1],cpx,ys[i],xs[i],ys[i]);}}
  ctx.stroke();
  // Last price dot
  const lx=xs[pts-1];const ly=ys[pts-1];
  ctx.beginPath();ctx.arc(lx,ly,3.5,0,Math.PI*2);ctx.fillStyle='#14F195';ctx.fill();
  // Price label
  const priceLbl='$'+fPrice(t.price_usd||0);ctx.fillStyle='rgba(20,241,149,0.9)';ctx.font='bold 10px monospace';ctx.fillText(priceLbl,lx-ctx.measureText(priceLbl).width-5,ly-5);
}

// PARTIAL SELL
async function sellPartial(posId,tpLevel){
  if(tpLevel===0&&!confirm('Stop Loss untuk posisi ini?'))return;
  try{
    const r=await fetch('/api/sell_partial',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({position_id:posId,tp_level:tpLevel})});
    const d=await r.json();
    if(d.status==='ok'){showToast('✓ '+(tpLevel===0?'Stop Loss':'TP'+tpLevel)+' executed: +'+(d.net_profit_sol||0).toFixed(4)+' SOL','success');fetchState();}
    else showToast('⚠ '+(d.msg||'Error'),'error');
  }catch(e){showToast('⚠ Error','error');}
}

// CALENDAR
async function loadCalendar(){
  try{const r=await fetch('/api/calendar?days=60');const d=await r.json();calendarData=d.calendar||[];renderCalendar();renderPnlTable();loadProfitBreakdown();}catch(e){console.warn(e);}
}
async function loadProfitBreakdown(){
  try{const r=await fetch('/api/profit_breakdown');const d=await r.json();
    setText('pnl-meme-total','$'+fUsd(d.memecoin_profit_usd||0));
    setText('pnl-lp-total','$'+fUsd(d.lp_fees_usd||0));
    setText('pnl-arb-total','$'+fUsd(d.arb_profit_usd||0));
    const tot=d.total_profit_usd||0;const badge=document.getElementById('total-profit-badge');
    if(badge){badge.textContent='Total: '+(tot>=0?'+$':'-$')+fUsd(Math.abs(tot));badge.className='badge '+(tot>=0?'badge-green':'badge-red');}
  }catch(e){}
}
function renderCalendar(){
  const months=['Januari','Februari','Maret','April','Mei','Juni','Juli','Agustus','September','Oktober','November','Desember'];
  setText('cal-title',months[calMonth2]+' '+calYear);
  const pnlMap={};calendarData.forEach(d=>{pnlMap[d.date]=d;});
  const firstDay=new Date(calYear,calMonth2,1).getDay();const monFirst=(firstDay+6)%7;
  const daysInMonth=new Date(calYear,calMonth2+1,0).getDate();
  const todayStr=new Date().toISOString().slice(0,10);
  const grid=document.getElementById('cal-grid');
  const headers=Array.from(grid.children).slice(0,7);grid.innerHTML='';headers.forEach(h=>grid.appendChild(h));
  for(let i=0;i<monFirst;i++){const el=document.createElement('div');el.className='cal-day empty';grid.appendChild(el);}
  for(let day=1;day<=daysInMonth;day++){
    const ds=`${calYear}-${String(calMonth2+1).padStart(2,'0')}-${String(day).padStart(2,'0')}`;
    const data=pnlMap[ds];const el=document.createElement('div');
    let cls='cal-day ';let ph='';
    if(data){const p=data.profit_usd||0;cls+=p>=0?'profit':'loss';ph=`<span class="day-pnl">${p>=0?'+$':'-$'}${fUsd(Math.abs(p))}</span>`;}
    else cls+='no-trade';
    if(ds===todayStr)cls+=' today';
    el.className=cls;el.innerHTML=`<span class="day-n">${day}</span>${ph}`;
    el.onclick=()=>showDayDetail(ds,data);grid.appendChild(el);
  }
}
function showDayDetail(ds,data){
  const det=document.getElementById('cal-day-detail');
  if(!data||!(data.trades&&data.trades.length)){det.style.display='none';return;}
  setText('cal-day-detail-title','Trades pada '+ds+' — '+data.trade_count+' transaksi | $'+fUsd(Math.abs(data.profit_usd||0)));
  document.getElementById('cal-day-trades').innerHTML=`<table style="width:100%;border-collapse:collapse;font-size:11px"><thead><tr style="color:var(--muted)"><th style="padding:3px 8px;text-align:left">Symbol</th><th>PnL%</th><th>SOL</th><th>Type</th></tr></thead><tbody>${data.trades.map(t=>{const pnl=t.pnl_pct||0;const pc=pnl>=0?'positive':'negative';return `<tr><td style="padding:3px 8px;font-weight:700">${esc(t.symbol||'—')}</td><td class="${pc}" style="font-family:var(--mono)">${pnl>=0?'+':''}${pnl.toFixed(1)}%</td><td class="${pc}" style="font-family:var(--mono)">${(t.profit_sol||0)>=0?'+':''}${fSol(t.profit_sol||0)}</td><td style="color:var(--accent)">${t.sell_type||'—'}</td></tr>`;}).join('')}</tbody></table>`;
  det.style.display='';
}
function renderPnlTable(){
  const tb=document.getElementById('pnl-tbody');
  if(!calendarData.length){tb.innerHTML='<tr><td colspan="5" style="text-align:center;padding:20px;color:var(--muted)">Belum ada data</td></tr>';return;}
  tb.innerHTML=calendarData.slice(0,30).map(d=>{
    const p=d.profit_usd||0;const ps=d.profit_sol||0;const pc=p>=0?'positive':'negative';
    return `<tr><td style="font-family:var(--mono);font-size:12px">${d.date||'—'}</td><td style="text-align:center">${d.trade_count||0}</td><td class="${pc}" style="font-family:var(--mono)">${p>=0?'+$':'-$'}${fUsd(Math.abs(p))}</td><td class="${pc}" style="font-family:var(--mono)">${ps>=0?'+':''}${fSol(ps)}</td><td style="font-size:11px"><span class="positive">${d.wins||0}W</span>/<span class="negative">${d.losses||0}L</span></td></tr>`;
  }).join('');
}
function calPrev(){calMonth2--;if(calMonth2<0){calMonth2=11;calYear--;}renderCalendar();}
function calNext(){calMonth2++;if(calMonth2>11){calMonth2=0;calYear++;}renderCalendar();}

// MISC
function switchTab(i){
  document.querySelectorAll('.tc').forEach((t,idx)=>t.classList.toggle('active',idx===i));
  document.querySelectorAll('.tab-btn').forEach((b,idx)=>b.classList.toggle('active',idx===i));
  if(i===3)loadDb();if(i===4)loadCalendar();
}
function togExt(which){
  if(which==='pre'){preExtOpen=!preExtOpen;document.getElementById('pre-ext-tbody').className='extend-rows '+(preExtOpen?'open':'');document.querySelector('#pre-extend-wrap .extend-btn').textContent=preExtOpen?'▲ Sembunyikan':'▼ Tampilkan Lanjutan (#11–#25+)';}
  else{gradExtOpen=!gradExtOpen;document.getElementById('grad-ext-tbody').className='extend-rows '+(gradExtOpen?'open':'');document.querySelector('#grad-extend-wrap .extend-btn').textContent=gradExtOpen?'▲ Sembunyikan':'▼ Tampilkan Lanjutan (#11–#25+)';}
}
async function triggerScan(){try{await fetch('/api/scan',{method:'POST'});fetchState();showToast('✓ Scan selesai','success');}catch(e){}}
async function toggleAuto(){try{const r=await fetch('/api/toggle_auto',{method:'POST'});const d=await r.json();showToast('Auto: '+(d.auto_trade_enabled?'ON':'OFF'),'info');fetchState();}catch(e){}}
async function rebalanceLP(pid){try{await fetch('/api/rebalance_lp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({position_id:pid})});showToast('✓ Rebalanced','success');fetchState();}catch(e){}}
async function rebalanceAll(){const lps=S.lp_positions||[];for(const p of lps)await rebalanceLP(p.position_id||'');}
function connectWallet(){
  const addr=prompt('Alamat wallet Solana:');if(!addr)return;
  const bal=parseFloat(prompt('Balance SOL:','2.5')||0);
  fetch('/api/connect_wallet',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({address:addr,balance_sol:bal})}).then(r=>r.json()).then(()=>{showToast('✓ Wallet terhubung','success');fetchState();});
}
async function demoDeposit(amt){
  const amount=parseFloat(amt)||10;
  try{
    const r=await fetch('/api/deposit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({amount_sol:amount})});
    const d=await r.json();
    if(d.status==='ok'){showToast('💰 Deposit +'+amount+' SOL → Balance: '+fSol(d.new_balance_sol)+' SOL','success');fetchState();document.getElementById('deposit-input').value='';}
    else showToast('⚠ '+(d.msg||'Error'),'error');
  }catch(e){showToast('⚠ Koneksi error','error');}
}
function showToast(msg,type='info'){const t=document.getElementById('toast');t.textContent=msg;t.className='toast '+type+' show';setTimeout(()=>t.className='toast '+type,3500);}
function setText(id,val){const el=document.getElementById(id);if(el)el.textContent=val;}
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
function fSol(n){return parseFloat(n||0).toFixed(4);}
function fUsd(n){const v=parseFloat(n||0);return v>=1e6?(v/1e6).toFixed(2)+'M':v>=1e3?(v/1e3).toFixed(1)+'K':v.toFixed(2);}
function fMc(n){const v=parseFloat(n||0);return v>=1e6?(v/1e6).toFixed(2)+'M':v>=1e3?(v/1e3).toFixed(1)+'K':v.toFixed(0);}
function fPrice(n){const v=parseFloat(n||0);return v>=1?v.toFixed(4):v>=0.001?v.toFixed(6):v.toFixed(8);}

fetchState();
setInterval(fetchState,5000);
const _now=new Date();calYear=_now.getFullYear();calMonth2=_now.getMonth();
</script>
</body>
</html>'''

out = pathlib.Path(__file__).parent / "src" / "web" / "templates" / "index.html"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(HTML, encoding='utf-8')
print(f"Written: {out} ({len(HTML):,} bytes)")

# ─── Real Wallet Dashboard HTML ───────────────────────────────────────────────
REAL_HTML = r'''<!DOCTYPE html>
<html lang="id" data-theme="dark">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>SolQuant Real — Wallet Tracker</title>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet"/>
<style>
:root{
  --bg:#07090e;--card:#0d1117;--card2:#111720;--border:#1a2235;
  --primary:#9945FF;--secondary:#14F195;--accent:#FFA500;
  --red:#ff4d4f;--green:#52c41a;--yellow:#faad14;
  --text:#e8eaf0;--muted:#5a6a80;--muted2:#3a4a60;
  --font:'Inter',sans-serif;--mono:'JetBrains Mono',monospace;
  --radius:10px;--radius-sm:6px;
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:var(--font);font-size:14px;line-height:1.5;min-height:100vh}
a{color:var(--primary);text-decoration:none}
::-webkit-scrollbar{width:6px;height:6px}
::-webkit-scrollbar-track{background:var(--bg)}
::-webkit-scrollbar-thumb{background:var(--border);border-radius:3px}
.hdr{display:flex;align-items:center;justify-content:space-between;padding:12px 20px;background:var(--card);border-bottom:1px solid var(--border);position:sticky;top:0;z-index:100}
.hdr-logo{display:flex;align-items:center;gap:10px}
.hdr-logo h1{font-size:17px;font-weight:700;background:linear-gradient(135deg,var(--primary),var(--secondary));-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.mode-badge{font-size:10px;padding:3px 9px;border-radius:12px;border:1px solid var(--secondary);color:var(--secondary);background:rgba(20,241,149,.08);font-weight:700}
.btn{padding:6px 14px;border-radius:var(--radius-sm);border:none;font-size:12px;font-weight:600;cursor:pointer;transition:all .2s;font-family:var(--font)}
.btn-ghost{background:transparent;border:1px solid var(--border);color:var(--muted)}
.btn-ghost:hover{border-color:var(--primary);color:var(--primary)}
.btn-primary{background:linear-gradient(135deg,var(--primary),#7b2fff);color:#fff}
.connect-section{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:80px 20px;text-align:center}
.connect-icon{font-size:60px;margin-bottom:20px}
.connect-title{font-size:24px;font-weight:700;margin-bottom:8px}
.connect-sub{font-size:14px;color:var(--muted);max-width:420px;line-height:1.7;margin-bottom:28px}
.wallet-input-row{display:flex;gap:8px;width:100%;max-width:560px}
.wallet-input{flex:1;background:var(--card);border:1px solid var(--border);border-radius:var(--radius-sm);padding:10px 14px;color:var(--text);font-family:var(--mono);font-size:13px;outline:none}
.wallet-input:focus{border-color:var(--primary)}
.wallet-input::placeholder{color:var(--muted)}
.dashboard-main{display:none;padding:16px 20px}
.stats-row{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin-bottom:16px}
.stat-card{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);padding:14px 16px}
.stat-card .sc-label{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin-bottom:4px}
.stat-card .sc-val{font-size:18px;font-weight:700;font-family:var(--mono)}
.stat-card .sc-sub{font-size:11px;color:var(--muted);margin-top:2px}
.stat-card.highlight{border-color:var(--secondary);background:rgba(20,241,149,.04)}
.section-card{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);margin-bottom:14px;overflow:hidden}
.section-hdr{display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid var(--border)}
.section-hdr h3{font-size:13px;font-weight:600;display:flex;align-items:center;gap:8px}
.badge{font-size:10px;padding:2px 8px;border-radius:10px;font-weight:600}
.badge-green{background:rgba(82,196,26,.15);color:var(--green)}
.badge-red{background:rgba(255,77,79,.15);color:var(--red)}
.badge-blue{background:rgba(56,189,248,.15);color:#38bdf8}
.badge-purple{background:rgba(153,69,255,.15);color:var(--primary)}
.tbl-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:12px}
thead th{padding:8px 12px;text-align:left;color:var(--muted);font-weight:500;font-size:11px;text-transform:uppercase;letter-spacing:.3px;border-bottom:1px solid var(--border);white-space:nowrap}
tbody tr{border-bottom:1px solid rgba(26,34,53,.5);transition:background .15s}
tbody tr:hover{background:rgba(153,69,255,.04)}
tbody tr:last-child{border-bottom:none}
td{padding:8px 12px;white-space:nowrap}
.positive{color:var(--green)}
.negative{color:var(--red)}
.holdings-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px;padding:12px 16px}
.holding-card{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);padding:12px}
.holding-sym{font-weight:700;font-size:14px;margin-bottom:2px}
.holding-mint{font-size:10px;color:var(--muted);font-family:var(--mono)}
.holding-amount{font-family:var(--mono);font-size:12px;margin-top:6px}
.loader{display:inline-block;width:18px;height:18px;border:2px solid var(--border);border-top-color:var(--primary);border-radius:50%;animation:spin .8s linear infinite;vertical-align:middle;margin-left:8px}
@keyframes spin{to{transform:rotate(360deg)}}
.nav-mode{display:flex;gap:6px;font-size:11px}
.nav-mode a{padding:4px 10px;border-radius:4px;border:1px solid var(--border);color:var(--muted)}
.nav-mode a:hover,.nav-mode a.active{border-color:var(--primary);color:var(--primary)}
.wallet-display{display:flex;align-items:center;gap:8px;padding:8px 14px;background:rgba(153,69,255,.08);border:1px solid rgba(153,69,255,.2);border-radius:var(--radius-sm);font-size:12px;cursor:pointer}
.wallet-display .wa{font-family:var(--mono);font-weight:600;color:var(--primary)}
.error-box{background:rgba(255,77,79,.06);border:1px solid rgba(255,77,79,.2);border-radius:var(--radius-sm);padding:12px 16px;color:var(--red);font-size:12px;margin-bottom:12px}
.toast{position:fixed;bottom:24px;right:24px;background:var(--card);border:1px solid var(--border);border-radius:var(--radius);padding:11px 17px;font-size:13px;font-weight:500;z-index:600;transform:translateY(70px);opacity:0;transition:all .3s}
.toast.show{transform:translateY(0);opacity:1}
.toast.success{border-color:var(--green);color:var(--green)}
.toast.error{border-color:var(--red);color:var(--red)}
.toast.info{border-color:var(--primary);color:var(--primary)}
@media(max-width:900px){.stats-row{grid-template-columns:repeat(2,1fr)}.holdings-grid{grid-template-columns:1fr 1fr}}
</style>
</head>
<body>

<header class="hdr">
  <div class="hdr-logo">
    <span style="font-size:22px">⚡</span>
    <h1>SolQuant Pro</h1>
    <span class="mode-badge">🔴 REAL MODE</span>
  </div>
  <div style="display:flex;align-items:center;gap:10px">
    <div class="nav-mode">
      <a href="/demo">📝 Demo</a>
      <a href="/real" class="active">🔴 Real</a>
    </div>
    <div id="wallet-display-hdr" style="display:none" class="wallet-display" onclick="disconnectWallet()">
      <span>🔗</span><span class="wa" id="hdr-wallet-addr">—</span>
      <span style="color:var(--muted)">|</span><span id="hdr-sol-bal" style="font-family:var(--mono);color:var(--secondary)">0.00 SOL</span>
      <span style="color:var(--muted);font-size:10px">(klik untuk lepas)</span>
    </div>
  </div>
</header>

<!-- CONNECT SECTION -->
<div id="connect-section" class="connect-section">
  <div class="connect-icon">🔗</div>
  <h2 class="connect-title">Hubungkan Wallet Solana</h2>
  <p class="connect-sub">Masukkan alamat wallet Solana untuk melacak transaksi nyata, token holdings, dan kalkulasi P&amp;L berdasarkan data on-chain.</p>
  <div class="wallet-input-row">
    <input id="wallet-addr-input" class="wallet-input" type="text" placeholder="Alamat wallet Solana (e.g. AbCd...XyZ1)" maxlength="44" autocomplete="off"/>
    <button class="btn btn-primary" onclick="connectWallet()">🔗 Connect</button>
  </div>
  <div style="margin-top:14px;font-size:11px;color:var(--muted)">
    ⚠️ Read-only — hanya membaca data publik on-chain. Private key tidak diperlukan.
  </div>
  <div style="margin-top:8px;font-size:11px;color:var(--muted2)">
    Contoh endpoint: Solana Mainnet RPC · Gratis · Tanpa API key
  </div>
</div>

<!-- DASHBOARD (shown after wallet connected) -->
<div id="dashboard-main" class="dashboard-main">
  <div id="error-banner" class="error-box" style="display:none"></div>
  <div class="stats-row">
    <div class="stat-card highlight">
      <div class="sc-label">💰 SOL Balance</div>
      <div class="sc-val positive" id="st-sol-bal">—</div>
      <div class="sc-sub" id="st-sol-usd">$0.00</div>
    </div>
    <div class="stat-card">
      <div class="sc-label">📊 Total Trades</div>
      <div class="sc-val" id="st-total-trades">—</div>
      <div class="sc-sub" id="st-buy-sell">0B / 0S</div>
    </div>
    <div class="stat-card">
      <div class="sc-label">🏆 Win Rate</div>
      <div class="sc-val" id="st-win-rate">—</div>
      <div class="sc-sub" id="st-win-count">0 wins</div>
    </div>
    <div class="stat-card">
      <div class="sc-label">💎 Token Holdings</div>
      <div class="sc-val" id="st-tok-count">—</div>
      <div class="sc-sub">SPL Tokens</div>
    </div>
    <div class="stat-card">
      <div class="sc-label">📈 Total P&amp;L (SELL)</div>
      <div class="sc-val" id="st-total-pnl">—</div>
      <div class="sc-sub" id="st-total-pnl-usd">$0.00</div>
    </div>
  </div>

  <!-- Token Holdings -->
  <div class="section-card">
    <div class="section-hdr">
      <h3>💎 Token Holdings <span id="holdings-count" class="badge badge-blue">0</span></h3>
      <button class="btn btn-ghost" style="font-size:11px" onclick="refreshWallet()">🔄 Refresh</button>
    </div>
    <div id="holdings-grid" class="holdings-grid">
      <div style="padding:20px;color:var(--muted);font-size:12px">Loading holdings…</div>
    </div>
  </div>

  <!-- On-Chain Trade History -->
  <div class="section-card">
    <div class="section-hdr">
      <h3>📜 Riwayat Transaksi On-Chain <span id="trades-badge" class="badge badge-purple">0</span></h3>
      <div style="display:flex;gap:6px;align-items:center">
        <span id="trades-source-badge" style="font-size:10px;color:var(--muted)"></span>
        <button class="btn btn-ghost" style="font-size:11px" onclick="refreshTrades()">🔄 Refresh</button>
      </div>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr>
        <th>#</th><th>Action</th><th>Token / Mint</th><th>DEX</th>
        <th>SOL Amount</th><th>P&amp;L SOL</th><th>P&amp;L USD</th>
        <th>Wallet</th><th>Waktu</th><th>Tx</th>
      </tr></thead>
      <tbody id="real-trades-tbody">
        <tr><td colspan="10" style="text-align:center;padding:20px;color:var(--muted)">Loading…</td></tr>
      </tbody>
    </table></div>
  </div>

  <!-- DB Tokens from real.db (screened in real mode) -->
  <div class="section-card">
    <div class="section-hdr">
      <h3>🗄️ Token Scan — Real Database <span id="real-db-badge" class="badge badge-blue">0</span></h3>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>#</th><th>Symbol</th><th>Stage</th><th>DEX</th><th>Price</th><th>MC</th><th>Score</th><th>Mint / Solscan</th></tr></thead>
      <tbody id="real-db-tbody">
        <tr><td colspan="8" style="text-align:center;padding:20px;color:var(--muted)">Belum ada data</td></tr>
      </tbody>
    </table></div>
  </div>
</div>

<div id="toast" class="toast"></div>

<script>
let currentWallet=null;
const SOL_USD=180.0;

function showToast(msg,type='info'){const t=document.getElementById('toast');t.textContent=msg;t.className='toast '+type+' show';setTimeout(()=>t.className='toast '+type,3500);}
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
function fSol(n){return parseFloat(n||0).toFixed(4);}
function fUsd(n){const v=parseFloat(n||0);return v>=1e6?(v/1e6).toFixed(2)+'M':v>=1e3?(v/1e3).toFixed(1)+'K':v.toFixed(2);}
function fMc(n){const v=parseFloat(n||0);return v>=1e6?(v/1e6).toFixed(2)+'M':v>=1e3?(v/1e3).toFixed(1)+'K':v.toFixed(0);}
function fPrice(n){const v=parseFloat(n||0);return v>=1?v.toFixed(4):v>=0.001?v.toFixed(6):v.toFixed(8);}
function setText(id,val){const el=document.getElementById(id);if(el)el.textContent=val;}

function shortAddr(a){if(!a||a.length<12)return a||'—';return a.slice(0,6)+'…'+a.slice(-4);}

function connectWallet(){
  const addr=(document.getElementById('wallet-addr-input').value||'').trim();
  if(addr.length<32){showToast('⚠ Alamat tidak valid (min 32 karakter)','error');return;}
  currentWallet=addr;
  localStorage.setItem('realWallet',addr);
  document.getElementById('connect-section').style.display='none';
  document.getElementById('dashboard-main').style.display='block';
  document.getElementById('wallet-display-hdr').style.display='flex';
  setText('hdr-wallet-addr',shortAddr(addr));
  loadWalletData(addr);
}

function disconnectWallet(){
  if(!confirm('Lepaskan wallet?'))return;
  currentWallet=null;localStorage.removeItem('realWallet');
  document.getElementById('connect-section').style.display='flex';
  document.getElementById('dashboard-main').style.display='none';
  document.getElementById('wallet-display-hdr').style.display='none';
}

async function loadWalletData(addr){
  clearError();
  try{
    // 1. Load snapshot (SOL balance + holdings + parsed trades)
    showToast('🔄 Mengambil data on-chain…','info');
    const r=await fetch('/api/real/wallet/'+encodeURIComponent(addr)+'/snapshot');
    if(!r.ok)throw new Error('HTTP '+r.status);
    const snap=await r.json();
    renderSnapshot(snap);
    showToast('✓ Wallet loaded: '+fSol(snap.sol_balance)+' SOL','success');
  }catch(e){
    showError('Gagal memuat data wallet: '+e.message+'. Cek koneksi RPC.');
    // Try loading from DB instead
    loadTradesFromDb(addr);
  }
  // 2. Load DB stats
  loadRealDbStats();
}

function renderSnapshot(snap){
  // Header wallet
  setText('hdr-sol-bal',fSol(snap.sol_balance||0)+' SOL');
  // Stats
  const pnl=snap.total_profit_sol||0;
  setText('st-sol-bal',fSol(snap.sol_balance||0)+' SOL');
  document.getElementById('st-sol-bal').style.color='var(--secondary)';
  setText('st-sol-usd','$'+fUsd((snap.sol_balance||0)*SOL_USD));
  setText('st-total-trades',snap.trade_count||0);
  setText('st-buy-sell',(snap.buy_count||0)+'B / '+(snap.sell_count||0)+'S');
  setText('st-win-rate',(snap.win_rate_pct||0).toFixed(1)+'%');
  document.getElementById('st-win-rate').style.color=(snap.win_rate_pct||0)>=50?'var(--green)':'var(--red)';
  setText('st-win-count',(snap.win_count||0)+' wins');
  setText('st-tok-count',snap.token_count||0);
  setText('st-total-pnl',(pnl>=0?'+':'')+fSol(pnl)+' SOL');
  document.getElementById('st-total-pnl').style.color=pnl>=0?'var(--green)':'var(--red)';
  setText('st-total-pnl-usd',(pnl>=0?'+$':'-$')+fUsd(Math.abs(snap.total_profit_usd||0)));
  // Holdings
  renderHoldings(snap.token_holdings||[]);
  // Trades
  renderTrades(snap.recent_trades||[],'rpc');
}

function renderHoldings(holdings){
  const grid=document.getElementById('holdings-grid');
  setText('holdings-count',holdings.length);
  if(!holdings.length){grid.innerHTML='<div style="padding:20px;color:var(--muted);font-size:12px">Tidak ada SPL token holdings</div>';return;}
  grid.innerHTML=holdings.map(h=>{
    const mint=h.mint||'';const shortMint=shortAddr(mint);
    return `<div class="holding-card">
      <div class="holding-sym">${esc(h.symbol||shortMint)}</div>
      <div class="holding-mint"><a href="https://solscan.io/token/${esc(mint)}" target="_blank" rel="noopener" style="color:var(--primary)">${shortMint}</a></div>
      <div class="holding-amount">${parseFloat(h.amount||0).toLocaleString(undefined,{maximumFractionDigits:4})} tokens</div>
      ${h.value_usd>0?`<div style="font-size:11px;color:var(--muted);margin-top:3px">≈ $${fUsd(h.value_usd)}</div>`:''}
    </div>`;
  }).join('');
}

function renderTrades(trades,source){
  setText('trades-badge',trades.length);
  const srcEl=document.getElementById('trades-source-badge');
  if(srcEl)srcEl.textContent=source==='db'?'📦 Cache DB':'🌐 Live RPC';
  const tb=document.getElementById('real-trades-tbody');
  if(!trades.length){tb.innerHTML='<tr><td colspan="10" style="text-align:center;padding:20px;color:var(--muted)">Tidak ada transaksi DEX terdeteksi</td></tr>';return;}
  const dexC={pumpfun:'var(--primary)',raydium:'var(--secondary)',meteora:'var(--accent)'};
  tb.innerHTML=trades.map((t,i)=>{
    const isBuy=t.action==='BUY';const pnl=t.profit_sol||0;const pc=pnl>=0?'positive':'negative';
    const mint=t.mint||'';const shortMint=shortAddr(mint);const sig=t.signature||'';const shortSig=shortAddr(sig);
    const dex=t.dex||'';const dexCol=dexC[dex]||'var(--muted)';
    const wallet=t.wallet||currentWallet||'';const shortWal=shortAddr(wallet);
    return `<tr>
      <td style="color:var(--muted);font-family:var(--mono)">${i+1}</td>
      <td><span style="font-size:10px;font-weight:700;padding:2px 7px;border-radius:3px;background:${isBuy?'rgba(20,241,149,.12)':'rgba(255,77,79,.1)'};color:${isBuy?'var(--secondary)':'var(--red)'}">${t.action||'?'}</span></td>
      <td style="font-size:11px">${mint.length>10?`<a href="https://solscan.io/token/${esc(mint)}" target="_blank" rel="noopener" style="color:var(--primary);font-family:var(--mono)">${shortMint}</a>`:'—'}</td>
      <td style="font-size:11px;color:${dexCol}">${dex.toUpperCase()}</td>
      <td style="font-family:var(--mono);font-size:11px">${fSol(Math.abs(t.sol_amount||0))} SOL</td>
      <td class="${pc}" style="font-family:var(--mono);font-size:11px">${pnl>=0?'+':''}${fSol(pnl)}</td>
      <td class="${pc}" style="font-family:var(--mono);font-size:11px">${pnl>=0?'+$':'-$'}${fUsd(Math.abs(t.profit_usd||0))}</td>
      <td style="font-size:10px;font-family:var(--mono)">${wallet?`<a href="https://solscan.io/account/${esc(wallet)}" target="_blank" rel="noopener" style="color:var(--muted)">${shortWal}</a>`:'—'}</td>
      <td style="font-size:10px;color:var(--muted)">${t.time_str||t.date||'—'}</td>
      <td style="font-size:10px">${sig?`<a href="https://solscan.io/tx/${esc(sig)}" target="_blank" rel="noopener" style="color:var(--primary);font-family:var(--mono)">${shortSig}</a>`:'—'}</td>
    </tr>`;
  }).join('');
}

async function loadTradesFromDb(addr){
  try{
    const r=await fetch('/api/real/wallet/'+encodeURIComponent(addr)+'/trades');
    const d=await r.json();
    if(d.trades&&d.trades.length){renderTrades(d.trades,d.source||'db');showToast('📦 Loaded '+d.trades.length+' trades from DB','info');}
  }catch(e){}
}

async function loadRealDbStats(){
  try{
    const r=await fetch('/api/real/database_ranks?limit=30');
    const d=await r.json();
    setText('real-db-badge',d.total_records||0);
    renderRealDb(d.tokens||[]);
  }catch(e){}
}

function renderRealDb(tokens){
  const tb=document.getElementById('real-db-tbody');
  if(!tokens.length){tb.innerHTML='<tr><td colspan="8" style="text-align:center;padding:20px;color:var(--muted)">Belum ada token di real database</td></tr>';return;}
  tb.innerHTML=tokens.map((t,i)=>{
    const sc=t.stage==='pre_launch'?'var(--accent)':'var(--secondary)';
    const sl=t.stage==='pre_launch'?'Pra-Rilis':'Graduated';
    const mint=t.mint||'';const shortMint=shortAddr(mint);
    return `<tr>
      <td style="color:var(--muted);font-family:var(--mono)">${i+1}</td>
      <td style="font-weight:700">${esc(t.symbol||'—')}</td>
      <td><span style="font-size:10px;padding:2px 7px;border-radius:9px;background:${sc}22;color:${sc}">${sl}</span></td>
      <td style="color:var(--secondary);font-size:11px">${esc((t.dex||'?').toUpperCase())}</td>
      <td style="font-family:var(--mono);font-size:11px">$${fPrice(t.price_usd||0)}</td>
      <td style="font-family:var(--mono);font-size:11px">$${fMc(t.market_cap_usd||0)}</td>
      <td style="font-family:var(--mono);color:var(--primary)">${(t.combined_score||0).toFixed(0)}</td>
      <td style="font-size:10px">${mint.length>10?`<a href="https://solscan.io/token/${esc(mint)}" target="_blank" rel="noopener" style="color:var(--primary);font-family:var(--mono)">${shortMint}</a>`:'—'}</td>
    </tr>`;
  }).join('');
}

function refreshWallet(){if(currentWallet)loadWalletData(currentWallet);}
function refreshTrades(){if(currentWallet){loadTradesFromDb(currentWallet);showToast('🔄 Refreshing trades…','info');}}

function showError(msg){const el=document.getElementById('error-banner');if(el){el.textContent='⚠ '+msg;el.style.display='block';}}
function clearError(){const el=document.getElementById('error-banner');if(el)el.style.display='none';}

// Restore wallet from localStorage
window.addEventListener('DOMContentLoaded',()=>{
  const saved=localStorage.getItem('realWallet');
  if(saved){document.getElementById('wallet-addr-input').value=saved;connectWallet();}
});
// Enter key on input
document.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&document.activeElement===document.getElementById('wallet-addr-input'))connectWallet();
});
</script>
</body>
</html>'''

out_real = pathlib.Path(__file__).parent / "src" / "web" / "templates" / "real.html"
out_real.write_text(REAL_HTML, encoding='utf-8')
print(f"Written: {out_real} ({len(REAL_HTML):,} bytes)")

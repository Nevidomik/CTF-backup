import hashlib
import os
import sqlite3
import subprocess

import requests
from flask import Flask, jsonify, request, Response

app = Flask(__name__)
DB = "/data/beacons.db"
HISTORIAN_URL = os.getenv("HISTORIAN_URL", "http://hq-historian:8001")


def db():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS beacons("
                "profile_id TEXT PRIMARY KEY, note TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP)")
    return con


@app.route("/health")
def health():
    return jsonify(status="ok", role="vessel-edge-gateway")


@app.route("/api")
def api_index():
    return jsonify(service="Vessel Client Edge Gateway", version="1.0",
                   endpoints=["POST /api/beacon", "GET /api/beacon/<id>",
                              "GET /api/diag?target=", "GET /health"])


@app.route("/api/beacon", methods=["POST"])
def store_beacon():
    data = request.get_json(force=True, silent=True) or {}
    pid = data.get("profile_id"); note = data.get("note")
    if not pid or note is None:
        return jsonify(error="profile_id and note required"), 400
    con = db()
    con.execute("INSERT INTO beacons(profile_id, note) VALUES(?,?) "
                "ON CONFLICT(profile_id) DO UPDATE SET note=excluded.note", (pid, note))
    con.commit(); con.close()

    try:
        digest = hashlib.sha256(note.encode()).hexdigest()[:12]
        requests.post(f"{HISTORIAN_URL}/telemetry",
                      json={"satellite_id": "VESSEL-EDGE", "metric": f"beacon.{pid}",
                            "value": digest}, timeout=2)
    except Exception:
        pass
    return jsonify(success=True, profile_id=pid)


@app.route("/api/beacon/<pid>")
def read_beacon(pid):
    con = db()
    row = con.execute("SELECT note, ts FROM beacons WHERE profile_id=?", (pid,)).fetchone()
    con.close()
    if not row:
        return jsonify(error="not found"), 404
    return jsonify(profile_id=pid, note=row[0], ts=row[1])


@app.route("/api/diag")
def diag():
    target = request.args.get(int("target", "127.0.0.1"))

    try:
        out = subprocess.run(f"ping -c1 -W1 {target}", shell=True,
                             capture_output=True, text=True, timeout=8)  ##############################################################
        return jsonify(target=target, rc=out.returncode,
                       stdout=out.stdout, stderr=out.stderr)
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.route("/")
def console():
    return Response(PAGE, mimetype="text/html")


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UnitRange · Ground Link Gateway</title>
<style>
  :root{
    --bg:#070609; --panel:rgba(26,20,14,.68); --edge:rgba(210,150,80,.18);
    --ink:#f0e2d0; --dim:#a98d6a; --accent:#f5a742; --accent2:#ffd27a;
    --good:#7be0a4; --bad:#ff6b7a; --term:#0a0805;
    --mono:"DejaVu Sans Mono","Cascadia Mono",Menlo,Consolas,monospace;
  }
  *{box-sizing:border-box}
  html,body{margin:0;height:100%}
  body{
    background:radial-gradient(1100px 650px at 20% -10%,#1b1206 0%,#070609 55%),var(--bg);
    color:var(--ink);font-family:var(--mono);font-size:13px;line-height:1.45;overflow-x:hidden;
  }
  #stars{position:fixed;inset:0;z-index:0;pointer-events:none}
  .wrap{position:relative;z-index:1;max-width:1180px;margin:0 auto;padding:18px 16px 42px}

  header.bar{
    display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px 18px;
    border:1px solid var(--edge);border-radius:12px;padding:12px 16px;
    background:linear-gradient(180deg,rgba(40,28,14,.55),rgba(14,10,6,.55));
    box-shadow:0 0 0 1px rgba(0,0,0,.3) inset;
  }
  @media(max-width:620px){header.bar{grid-template-columns:1fr}}
  .logo{display:flex;align-items:center;gap:11px;min-width:0}
  .logo .dot{width:11px;height:11px;border-radius:50%;flex:0 0 auto;background:var(--accent);
    box-shadow:0 0 10px var(--accent),0 0 22px var(--accent)}
  .logotext{min-width:0}
  .brand{font-weight:700;letter-spacing:.1em;line-height:1.25;white-space:nowrap}
  .sub{color:var(--dim);font-size:9px;line-height:1.2;letter-spacing:.14em;white-space:nowrap}
  .pills{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:flex-end}
  .pill{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--edge);
    border-radius:999px;padding:5px 12px;color:var(--dim);font-size:11px;letter-spacing:.06em}
  .pill b{color:var(--ink);font-weight:600}
  .pill .led{width:8px;height:8px;border-radius:50%;background:var(--bad);box-shadow:0 0 8px var(--bad)}
  .pill.ok .led{background:var(--good);box-shadow:0 0 8px var(--good)}
  .clock{font-variant-numeric:tabular-nums;color:var(--accent);letter-spacing:.06em}

  .grid{display:grid;gap:14px;margin-top:14px;grid-template-columns:repeat(12,1fr)}
  .card{grid-column:span 12;border:1px solid var(--edge);border-radius:12px;
    background:var(--panel);padding:14px 16px;position:relative;overflow:hidden}
  .card h2{margin:0 0 10px;font-size:11px;letter-spacing:.2em;color:var(--dim);
    text-transform:uppercase;font-weight:600;display:flex;align-items:center;gap:8px}
  .card h2::before{content:"";width:6px;height:6px;border-radius:50%;
    background:var(--accent);box-shadow:0 0 7px var(--accent)}
  @media(min-width:760px){
    .c-diag{grid-column:span 7}.c-radar{grid-column:span 5}
    .c-tx{grid-column:span 6}.c-rx{grid-column:span 6}
  }

  label{display:block;color:var(--dim);font-size:10px;letter-spacing:.12em;margin:9px 0 3px;text-transform:uppercase}
  input{width:100%;background:#120c06;border:1px solid var(--edge);border-radius:7px;
    color:var(--ink);font-family:var(--mono);font-size:12px;padding:8px 10px}
  input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 2px rgba(245,167,66,.15)}
  .inline{display:flex;gap:9px;align-items:flex-end}
  .inline>div{flex:1}
  button{background:linear-gradient(180deg,rgba(245,167,66,.24),rgba(245,167,66,.08));
    border:1px solid rgba(245,167,66,.5);color:var(--accent2);font-family:var(--mono);
    letter-spacing:.14em;font-size:12px;padding:9px 16px;border-radius:8px;cursor:pointer;
    text-transform:uppercase;white-space:nowrap}
  button:hover{background:rgba(245,167,66,.3)}
  button:disabled{opacity:.5;cursor:default}
  .full{width:100%;margin-top:12px}

  pre.term{margin:12px 0 0;background:var(--term);border:1px solid var(--edge);border-radius:8px;
    padding:12px;color:var(--good);font-size:11.5px;white-space:pre-wrap;word-break:break-all;
    min-height:150px;max-height:260px;overflow:auto;line-height:1.5}
  pre.term .cmd{color:var(--accent2)}
  pre.term .err{color:var(--bad)}
  pre.term .dim{color:var(--dim)}
  pre.out{margin:11px 0 0;background:var(--term);border:1px solid var(--edge);border-radius:7px;
    padding:10px;color:var(--accent2);font-size:11px;white-space:pre-wrap;word-break:break-all;min-height:20px}

  /* radar */
  .radar-wrap{display:flex;flex-direction:column;align-items:center;gap:10px}
  .radar{width:200px;height:200px}
  .sweep{transform-origin:100px 100px;animation:spin 3.4s linear infinite}
  @keyframes spin{to{transform:rotate(360deg)}}
  .metrics{display:grid;grid-template-columns:1fr 1fr;gap:6px 18px;width:100%;font-size:11px}
  .metrics .k{color:var(--dim);letter-spacing:.08em}
  .metrics .v{color:var(--accent2);text-align:right;font-variant-numeric:tabular-nums}
  footer{color:var(--dim);font-size:10px;letter-spacing:.14em;text-align:center;margin-top:22px}
</style>
</head>
<body>
<canvas id="stars"></canvas>
<div class="wrap">
  <header class="bar">
    <div class="logo"><span class="dot"></span>
      <div class="logotext">
        <div class="brand">UNITRANGE · VESSEL EDGE</div>
        <div class="sub">GROUND LINK GATEWAY</div>
      </div>
    </div>
    <div class="pills">
      <span class="pill" id="link"><span class="led"></span>UPLINK <b id="linkstate">—</b></span>
      <span class="pill">RELAY <b id="relay">HQ-HISTORIAN</b></span>
      <span class="pill">MET <b class="clock" id="clock">00:00:00</b></span>
    </div>
  </header>

  <div class="grid">
    <section class="card c-diag">
      <h2>Link Diagnostics · Connectivity Probe</h2>
      <div class="inline">
        <div><label>Target host / IP</label>
          <input id="d_target" placeholder="ground-station-1.unitrange.net" value="127.0.0.1"
            onkeydown="if(event.key==='Enter')probe()"></div>
        <button id="d_btn" onclick="probe()">Probe</button>
      </div>
      <pre class="term" id="d_out"><span class="dim">// ground-link diagnostics console — enter a target and probe the link.</span></pre>
    </section>

    <section class="card c-radar">
      <h2>Downlink Monitor</h2>
      <div class="radar-wrap">
        <svg class="radar" viewBox="0 0 200 200">
          <defs>
            <radialGradient id="g" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stop-color="rgba(245,167,66,.25)"/>
              <stop offset="100%" stop-color="rgba(245,167,66,0)"/>
            </radialGradient>
            <linearGradient id="sw" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stop-color="rgba(255,210,122,0)"/>
              <stop offset="100%" stop-color="rgba(255,210,122,.55)"/>
            </linearGradient>
          </defs>
          <circle cx="100" cy="100" r="92" fill="url(#g)"/>
          <circle cx="100" cy="100" r="92" fill="none" stroke="var(--edge)"/>
          <circle cx="100" cy="100" r="62" fill="none" stroke="var(--edge)"/>
          <circle cx="100" cy="100" r="32" fill="none" stroke="var(--edge)"/>
          <line x1="8" y1="100" x2="192" y2="100" stroke="var(--edge)"/>
          <line x1="100" y1="8" x2="100" y2="192" stroke="var(--edge)"/>
          <g class="sweep"><path d="M100 100 L100 8 A92 92 0 0 1 180 60 Z" fill="url(#sw)"/></g>
          <circle cx="138" cy="74" r="2.5" fill="var(--accent2)"/>
          <circle cx="72" cy="132" r="2" fill="var(--accent)"/>
          <circle cx="120" cy="150" r="2" fill="var(--accent)"/>
        </svg>
        <div class="metrics">
          <span class="k">RSSI</span><span class="v" id="rssi">-98 dBm</span>
          <span class="k">Doppler</span><span class="v" id="dop">+3.2 kHz</span>
          <span class="k">Elevation</span><span class="v" id="elev">41.6°</span>
          <span class="k">Bitrate</span><span class="v" id="rate">9.6 kbps</span>
        </div>
      </div>
    </section>

    <section class="card c-tx">
      <h2>Beacon Relay · Transmit</h2>
      <label>Profile ID</label><input id="t_id" placeholder="beacon-01">
      <label>Note</label><input id="t_note" placeholder="telemetry note / payload">
      <button class="full" onclick="transmit()">Transmit &amp; Relay</button>
      <pre class="out" id="t_out"></pre>
    </section>

    <section class="card c-rx">
      <h2>Beacon Relay · Fetch</h2>
      <label>Profile ID</label><input id="r_id" placeholder="beacon-01"
        onkeydown="if(event.key==='Enter')fetchBeacon()">
      <button class="full" onclick="fetchBeacon()">Fetch Beacon</button>
      <pre class="out" id="r_out"></pre>
    </section>
  </div>
  <footer>UNITRANGE SPACE RANGE · VESSEL CLIENT EDGE · GROUND SEGMENT GATEWAY</footer>
</div>

<script>
(function(){
  const c=document.getElementById('stars'),x=c.getContext('2d');let s=[];
  function rs(){c.width=innerWidth;c.height=innerHeight;s=[];
    const n=Math.min(200,Math.floor(innerWidth*innerHeight/9500));
    for(let i=0;i<n;i++)s.push({x:Math.random()*c.width,y:Math.random()*c.height,
      r:Math.random()*1.3+.2,a:Math.random(),d:(Math.random()*.02)+.004});}
  function draw(){x.clearRect(0,0,c.width,c.height);
    for(const t of s){t.a+=t.d;if(t.a>1||t.a<.1)t.d*=-1;
      x.globalAlpha=Math.max(.1,t.a);x.fillStyle='#d8bb8f';
      x.beginPath();x.arc(t.x,t.y,t.r,0,6.283);x.fill();}
    requestAnimationFrame(draw);}
  addEventListener('resize',rs);rs();draw();
})();

const t0=Date.now();
setInterval(()=>{let s=Math.floor((Date.now()-t0)/1000);
  const h=String(Math.floor(s/3600)).padStart(2,'0');
  const m=String(Math.floor(s%3600/60)).padStart(2,'0');
  const ss=String(s%60).padStart(2,'0');
  document.getElementById('clock').textContent=h+':'+m+':'+ss;},1000);

setInterval(()=>{
  const r=(a,b,d=1)=>(a+Math.random()*(b-a)).toFixed(d);
  document.getElementById('rssi').textContent=r(-104,-88,0)+' dBm';
  document.getElementById('dop').textContent=(Math.random()*8-4).toFixed(1)+' kHz';
  document.getElementById('elev').textContent=r(10,78)+'°';
  document.getElementById('rate').textContent=[1.2,2.4,4.8,9.6,19.2][Math.floor(Math.random()*5)]+' kbps';
},2200);

function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function setLink(ok){const p=document.getElementById('link');p.classList.toggle('ok',ok);
  document.getElementById('linkstate').textContent=ok?'LOCKED':'LOS';}

async function health(){try{const r=await fetch('/health',{cache:'no-store'});
  setLink(r.ok&&(await r.json()).status==='ok');}catch(e){setLink(false);}}
health();setInterval(health,4000);

async function probe(){
  const t=document.getElementById('d_target').value.trim()||'127.0.0.1';
  const out=document.getElementById('d_out'),btn=document.getElementById('d_btn');
  btn.disabled=true;
  out.innerHTML='<span class="cmd">&gt;&gt; LINK PROBE &rarr; '+esc(t)+'</span>\n<span class="dim">establishing path…</span>';
  try{
    const r=await fetch('/api/diag?target='+encodeURIComponent(t));
    const j=await r.json();
    let html='<span class="cmd">&gt;&gt; LINK PROBE &rarr; '+esc(j.target)+'</span>\n';
    if(j.stdout)html+=esc(j.stdout);
    if(j.stderr)html+='<span class="err">'+esc(j.stderr)+'</span>';
    html+='\n<span class="dim">[ exit '+j.rc+' ]</span>';
    out.innerHTML=html;
  }catch(e){out.innerHTML='<span class="err">probe failed: '+esc(''+e)+'</span>';}
  btn.disabled=false;
}

async function transmit(){
  const o=document.getElementById('t_out');o.textContent='relaying…';
  const body={profile_id:document.getElementById('t_id').value.trim(),
    note:document.getElementById('t_note').value};
  try{const r=await fetch('/api/beacon',{method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    o.textContent='['+r.status+'] '+JSON.stringify(await r.json(),null,2);}
  catch(e){o.textContent='error: '+e;}
}
async function fetchBeacon(){
  const o=document.getElementById('r_out');o.textContent='fetching…';
  const id=encodeURIComponent(document.getElementById('r_id').value.trim());
  try{const r=await fetch('/api/beacon/'+id);
    o.textContent='['+r.status+'] '+JSON.stringify(await r.json(),null,2);}
  catch(e){o.textContent='error: '+e;}
}
</script>
</body>
</html>"""

if __name__ == "__main__":
    os.makedirs("/data", exist_ok=True)
    db().close()
    app.run(host="0.0.0.0", port=8080)
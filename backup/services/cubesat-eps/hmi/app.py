import os
import socket

from flask import Flask, Response, jsonify, request

app = Flask(__name__)
CTRL_HOST = os.getenv("EPS_CTRL_HOST", "127.0.0.1")
CTRL_PORT = int(os.getenv("EPS_CTRL_PORT", "2300"))
MASTER_KEY = os.getenv("EPS_MASTER_KEY", "PACK-MASTER-DO-NOT-SHIP")
SEP = b"\x1f"


def _frame(op, payload):
    n = len(payload)
    s = op + ((n >> 8) & 0xFF) + (n & 0xFF) + sum(payload)
    return bytes([0xAA, 0x55, op, (n >> 8) & 0xFF, n & 0xFF]) + payload + bytes([s & 0xFF])


def bus(op, payload=b"", timeout=4):
    """Send one telecommand frame to the onboard controller, return (op, body)."""
    s = socket.create_connection((CTRL_HOST, CTRL_PORT), timeout=timeout)
    try:
        s.sendall(_frame(op, payload))
        hdr = b""
        while len(hdr) < 5:
            d = s.recv(5 - len(hdr))
            if not d:
                return None, b""
            hdr += d
        rlen = (hdr[3] << 8) | hdr[4]
        body = b""
        while len(body) < rlen:
            d = s.recv(rlen - len(body))
            if not d:
                break
            body += d
        return hdr[2], body
    finally:
        s.close()


def _soc(v):
    soc = int((v - 6.0) / (8.4 - 6.0) * 100)
    return max(0, min(100, soc))


@app.route("/health")
def health():
    try:
        op, body = bus(0x01)
        return jsonify(status="ok" if op else "degraded", role="eps-console")
    except Exception:
        return jsonify(status="degraded", role="eps-console"), 200


@app.route("/api")
def api_index():
    return jsonify(service="UnitRange EPS Ground Console", version="1.0",
                   endpoints=["GET /api/telemetry", "GET /api/cell/<id>?key=", "GET /health"])


@app.route("/api/telemetry")
def telemetry():
    try:
        op, body = bus(0x02)
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 502
    serial, mode, cells = "", "NOMINAL", []
    for line in body.decode(errors="replace").splitlines():
        if line.startswith("serial="):
            parts = line.split()
            serial = parts[0].split("=", 1)[1]
            if len(parts) > 1 and "=" in parts[1]:
                mode = parts[1].split("=", 1)[1]
        elif "," in line:
            f = line.split(",")
            if len(f) >= 3:
                cells.append({"cell_id": f[0], "voltage": float(f[1]), "soc": int(f[2])})
    return jsonify(ok=True, serial=serial, mode=mode, cells=cells)


@app.route("/api/cell/<cid>")
def cell(cid):
    key = request.args.get("key", "")
    try:
        op, body = bus(0x11, cid.encode() + SEP + key.encode())
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 502
    txt = body.decode(errors="replace")
    if txt.startswith("TOKEN "):
        return jsonify(ok=True, cell_id=cid, health_token=txt[6:])
    return jsonify(ok=False, cell_id=cid, error=txt), 401


@app.route("/api/recovery")
def recovery():
    try:
        op, body = bus(0x20, MASTER_KEY.encode())
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 502
    cells = []
    for line in body.decode(errors="replace").splitlines():
        if "," in line:
            cid, tok = line.split(",", 1)
            cells.append({"cell_id": cid, "health_token": tok})
    return jsonify(ok=True, cells=cells)


@app.route("/")
def console():
    return Response(PAGE, mimetype="text/html", headers={"Cache-Control": "no-store"})


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UnitRange · EPS Ground Console</title>
<style>
  :root{
    --bg:#070b08; --panel:rgba(16,26,20,.70); --edge:rgba(90,210,140,.2);
    --ink:#dcf3e6; --dim:#7faa90; --accent:#4ee39a; --accent2:#b6f5d2;
    --good:#7be0a4; --bad:#ff6b7a; --warn:#ffcb5e; --term:#06100a;
    --mono:"DejaVu Sans Mono","Cascadia Mono",Menlo,Consolas,monospace;
  }
  *{box-sizing:border-box}
  html,body{margin:0;height:100%}
  body{background:radial-gradient(1100px 650px at 25% -12%,#0c2417 0%,#070b08 55%),var(--bg);
    color:var(--ink);font-family:var(--mono);font-size:13px;line-height:1.45;overflow-x:hidden}
  #stars{position:fixed;inset:0;z-index:0;pointer-events:none}
  .wrap{position:relative;z-index:1;max-width:1180px;margin:0 auto;padding:18px 16px 42px}
  header.bar{display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px 18px;
    border:1px solid var(--edge);border-radius:12px;padding:12px 16px;
    background:linear-gradient(180deg,rgba(20,40,28,.55),rgba(8,14,10,.55));box-shadow:0 0 0 1px rgba(0,0,0,.3) inset}
  @media(max-width:620px){header.bar{grid-template-columns:1fr}}
  .logo{display:flex;align-items:center;gap:11px;min-width:0}
  .logo .dot{width:11px;height:11px;border-radius:50%;flex:0 0 auto;background:var(--accent);
    box-shadow:0 0 10px var(--accent),0 0 22px var(--accent)}
  .logotext{min-width:0}
  .brand{font-weight:700;letter-spacing:.1em;line-height:1.25;white-space:nowrap}
  .sub{color:var(--dim);font-size:9px;line-height:1.2;letter-spacing:.14em;white-space:nowrap}
  .pills{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:flex-end}
  .pill{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--edge);border-radius:999px;
    padding:5px 12px;color:var(--dim);font-size:11px;letter-spacing:.06em}
  .pill b{color:var(--ink);font-weight:600}
  .pill .led{width:8px;height:8px;border-radius:50%;background:var(--bad);box-shadow:0 0 8px var(--bad)}
  .pill.ok .led{background:var(--good);box-shadow:0 0 8px var(--good)}
  .clock{font-variant-numeric:tabular-nums;color:var(--accent);letter-spacing:.06em}
  .grid{display:grid;gap:14px;margin-top:14px;grid-template-columns:repeat(12,1fr)}
  .card{grid-column:span 12;border:1px solid var(--edge);border-radius:12px;background:var(--panel);
    padding:14px 16px;position:relative;overflow:hidden}
  .card h2{margin:0 0 10px;font-size:11px;letter-spacing:.2em;color:var(--dim);text-transform:uppercase;
    font-weight:600;display:flex;align-items:center;gap:8px}
  .card h2::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--accent);box-shadow:0 0 7px var(--accent)}
  @media(min-width:760px){.c-pack{grid-column:span 4}.c-roster{grid-column:span 8}.c-read{grid-column:span 12}}
  .soc-wrap{display:flex;flex-direction:column;align-items:center;gap:6px}
  .ring{--p:0;width:150px;height:150px;border-radius:50%;
    background:conic-gradient(var(--accent) calc(var(--p)*1%), rgba(255,255,255,.06) 0);
    display:flex;align-items:center;justify-content:center;position:relative}
  .ring::before{content:"";position:absolute;inset:14px;border-radius:50%;background:var(--panel)}
  .ring span{position:relative;font-size:30px;color:var(--accent2);font-variant-numeric:tabular-nums}
  .rows{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;width:100%;font-size:12px;margin-top:8px}
  .rows .k{color:var(--dim)}.rows .v{color:var(--accent2);text-align:right;font-variant-numeric:tabular-nums}
  table{width:100%;border-collapse:collapse;font-size:12px}
  th,td{text-align:left;padding:7px 9px;border-bottom:1px solid rgba(90,210,140,.1)}
  th{color:var(--dim);font-weight:600;letter-spacing:.08em;font-size:10px;text-transform:uppercase}
  td.mono{color:var(--accent);font-variant-numeric:tabular-nums}
  .socbar{height:7px;border-radius:4px;background:rgba(255,255,255,.07);overflow:hidden;min-width:90px}
  .socbar>i{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2))}
  .empty{color:var(--dim);text-align:center;padding:16px}
  label{display:block;color:var(--dim);font-size:10px;letter-spacing:.12em;margin:9px 0 3px;text-transform:uppercase}
  input{width:100%;background:#0a140e;border:1px solid var(--edge);border-radius:7px;color:var(--ink);
    font-family:var(--mono);font-size:12px;padding:8px 10px}
  input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 2px rgba(78,227,154,.16)}
  .inline{display:flex;gap:9px;align-items:flex-end}.inline>div{flex:1}
  button{background:linear-gradient(180deg,rgba(78,227,154,.24),rgba(78,227,154,.08));
    border:1px solid rgba(78,227,154,.5);color:var(--accent2);font-family:var(--mono);letter-spacing:.14em;
    font-size:12px;padding:9px 16px;border-radius:8px;cursor:pointer;text-transform:uppercase;white-space:nowrap}
  button:hover{background:rgba(78,227,154,.3)}
  pre.out{margin:11px 0 0;background:var(--term);border:1px solid var(--edge);border-radius:7px;padding:10px;
    color:var(--accent2);font-size:11px;white-space:pre-wrap;word-break:break-all;min-height:20px}
  footer{color:var(--dim);font-size:10px;letter-spacing:.14em;text-align:center;margin-top:22px}
</style>
</head>
<body>
<canvas id="stars"></canvas>
<div class="wrap">
  <header class="bar">
    <div class="logo"><span class="dot"></span>
      <div class="logotext">
        <div class="brand">UNITRANGE · EPS</div>
        <div class="sub">POWER &amp; BATTERY MANAGEMENT</div>
      </div>
    </div>
    <div class="pills">
      <span class="pill" id="linkp"><span class="led"></span>PACK <b id="linkstate">—</b></span>
      <span class="pill">MODE <b id="mode">—</b></span>
      <span class="pill">MET <b class="clock" id="clock">00:00:00</b></span>
    </div>
  </header>
  <div class="grid">
    <section class="card c-pack">
      <h2>Pack State of Charge</h2>
      <div class="soc-wrap">
        <div class="ring" id="ring"><span id="socval">—</span></div>
        <div class="rows">
          <span class="k">Pack Voltage</span><span class="v" id="vpack">—</span>
          <span class="k">Cells Online</span><span class="v" id="ncells">—</span>
          <span class="k">Pack Serial</span><span class="v" id="serial">—</span>
        </div>
      </div>
    </section>
    <section class="card c-roster">
      <h2>Cell Roster · Telemetry</h2>
      <table><thead><tr><th>Cell</th><th>Voltage</th><th>SoC</th><th></th></tr></thead>
        <tbody id="roster"><tr><td class="empty" colspan="4">awaiting telemetry…</td></tr></tbody></table>
    </section>
    <section class="card c-read">
      <h2>Cell Health Read <span style="color:var(--dim);text-transform:none;letter-spacing:0">(authenticated)</span></h2>
      <div class="inline">
        <div><label>Cell ID</label><input id="c_id" placeholder="CELL-01"></div>
        <div><label>Access Key</label><input id="c_key" placeholder="cell key" onkeydown="if(event.key==='Enter')readCell()"></div>
        <button onclick="readCell()">Read Health</button>
      </div>
      <pre class="out" id="c_out"></pre>
    </section>
  </div>
  <footer>UNITRANGE SPACE RANGE · HQ MISSION OPERATIONS · EPS GROUND CONSOLE</footer>
</div>
<script>
(function(){const c=document.getElementById('stars'),x=c.getContext('2d');let s=[];
  function rs(){c.width=innerWidth;c.height=innerHeight;s=[];const n=Math.min(200,Math.floor(innerWidth*innerHeight/9500));
    for(let i=0;i<n;i++)s.push({x:Math.random()*c.width,y:Math.random()*c.height,r:Math.random()*1.3+.2,a:Math.random(),d:(Math.random()*.02)+.004});}
  function draw(){x.clearRect(0,0,c.width,c.height);for(const t of s){t.a+=t.d;if(t.a>1||t.a<.1)t.d*=-1;
    x.globalAlpha=Math.max(.1,t.a);x.fillStyle='#a6e8c4';x.beginPath();x.arc(t.x,t.y,t.r,0,6.283);x.fill();}requestAnimationFrame(draw);}
  addEventListener('resize',rs);rs();draw();})();
const t0=Date.now();setInterval(()=>{let s=Math.floor((Date.now()-t0)/1000);const p=n=>String(n).padStart(2,'0');
  document.getElementById('clock').textContent=p(Math.floor(s/3600))+':'+p(Math.floor(s%3600/60))+':'+p(s%60);},1000);
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function setLink(ok){const p=document.getElementById('linkp');p.classList.toggle('ok',ok);
  document.getElementById('linkstate').textContent=ok?'ONLINE':'NO LINK';}
async function poll(){
  try{const r=await fetch('/api/telemetry',{cache:'no-store'});const j=await r.json();
    if(!j.ok){setLink(false);return;}setLink(true);
    document.getElementById('mode').textContent=j.mode||'—';
    document.getElementById('serial').textContent=j.serial||'—';
    const cells=j.cells||[];document.getElementById('ncells').textContent=cells.length;
    const vavg=cells.length?cells.reduce((a,c)=>a+c.voltage,0)/cells.length:0;
    const savg=cells.length?Math.round(cells.reduce((a,c)=>a+c.soc,0)/cells.length):0;
    document.getElementById('vpack').textContent=vavg.toFixed(2)+' V';
    document.getElementById('socval').textContent=savg+'%';
    document.getElementById('ring').style.setProperty('--p',savg);
    const tb=document.getElementById('roster');
    tb.innerHTML=cells.length?cells.map(c=>'<tr><td class="mono">'+esc(c.cell_id)+'</td><td class="mono">'+c.voltage.toFixed(2)+' V</td>'+
      '<td class="mono">'+c.soc+'%</td><td><div class="socbar"><i style="width:'+c.soc+'%"></i></div></td></tr>').join('')
      :'<tr><td class="empty" colspan="4">no cells configured</td></tr>';
  }catch(e){setLink(false);}
}
poll();setInterval(poll,3000);
async function readCell(){
  const o=document.getElementById('c_out');o.textContent='reading…';
  const id=encodeURIComponent(document.getElementById('c_id').value.trim());
  const k=encodeURIComponent(document.getElementById('c_key').value);
  try{const r=await fetch('/api/cell/'+id+'?key='+k);
    o.textContent='['+r.status+'] '+JSON.stringify(await r.json(),null,2);}
  catch(e){o.textContent='error: '+e;}
}
</script>
</body>
</html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("HMI_PORT", "2301")))
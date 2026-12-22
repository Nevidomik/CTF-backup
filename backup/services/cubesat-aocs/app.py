from flask import Flask, jsonify, request, Response

app = Flask(__name__)
NODES = {}


@app.route("/health")
def health():
    return jsonify(status="ok", role="cubesat-aocs")


@app.route("/api")
def api_index():
    return jsonify(service="CubeSat AOCS", version="1.0",
                   endpoints=["POST /aocs/config", "GET /aocs/status/<id>?key=",
                              "GET /aocs/telemetry", "GET /health"])


@app.route("/aocs/config", methods=["POST"])
def config():
    d = request.get_json(force=True, silent=True) or {}
    nid, key = d.get("node_id"), d.get("key")
    if not nid or not key or d.get("cal_token") is None:
        return jsonify(error="node_id, key, cal_token required"), 400
    NODES[nid] = {
        "node_id": nid, "key": key, "cal_token": d.get("cal_token"),
        "omega_z": d.get("omega_z", 0.004), "quaternion": d.get("quaternion", [1, 0, 0, 0]),
        "mode": "LOCKED",
    }
    return jsonify(success=True, node_id=nid)


@app.route("/aocs/status/<node_id>")
def status(node_id):
    rec = NODES.get(node_id)
    if not rec:
        return jsonify(error="not found"), 404
    if request.args.get("key") != rec["key"]:
        return jsonify(error="unauthorized"), 401
    return jsonify(node_id=node_id, mode=rec["mode"])


@app.route("/aocs/telemetry")
def telemetry():
    fields = ("node_id", "mode", "omega_z", "quaternion")#
    records = list(NODES.values()) #


    return jsonify(nodes=list(NODES.values()))
    #return jsonify(nodes=[
    #    {field: record[field] for field in fields}
    #    for record in records
    #])


@app.route("/")
def console():
    return Response(PAGE, mimetype="text/html", headers={"Cache-Control": "no-store"})


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UnitRange · AOCS Mission Console</title>
<style>
  :root{
    --bg:#05070f; --panel:rgba(14,20,38,.72); --edge:rgba(90,150,200,.18);
    --ink:#cfe3f2; --dim:#6f88a6; --accent:#39d0d8; --accent2:#7be0a4;
    --warn:#ffcb5e; --bad:#ff6b7a; --grid:rgba(57,208,216,.10);
    --mono:"DejaVu Sans Mono","Cascadia Mono",Menlo,Consolas,monospace;
  }
  *{box-sizing:border-box}
  html,body{margin:0;height:100%}
  body{
    background:radial-gradient(1200px 700px at 78% -8%,#0d1830 0%,#05070f 55%),var(--bg);
    color:var(--ink);font-family:var(--mono);font-size:13px;line-height:1.45;
    overflow-x:hidden;
  }
  #stars{position:fixed;inset:0;z-index:0;pointer-events:none}
  .wrap{position:relative;z-index:1;max-width:1180px;margin:0 auto;padding:18px 16px 42px}
  header.bar{
    display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px 18px;
    border:1px solid var(--edge);border-radius:12px;padding:12px 16px;
    background:linear-gradient(180deg,rgba(20,30,56,.6),rgba(10,14,28,.6));
    box-shadow:0 0 0 1px rgba(0,0,0,.3) inset;
  }
  @media(max-width:620px){header.bar{grid-template-columns:1fr}}
  .logo{display:flex;align-items:center;gap:11px;min-width:0}
  .logo .dot{width:11px;height:11px;border-radius:50%;flex:0 0 auto;background:var(--accent);
    box-shadow:0 0 10px var(--accent),0 0 22px var(--accent)}
  .logotext{min-width:0}
  .brand{font-weight:700;letter-spacing:.1em;line-height:1.25;white-space:nowrap}
  .sub{color:var(--dim);font-weight:400;letter-spacing:.14em;font-size:9px;line-height:1.2;white-space:nowrap}
  .pills{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:flex-end}
  .pill{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--edge);
    border-radius:999px;padding:5px 12px;color:var(--dim);font-size:11px;letter-spacing:.08em}
  .pill b{color:var(--ink);font-weight:600}
  .pill .led{width:8px;height:8px;border-radius:50%;background:var(--bad);box-shadow:0 0 8px var(--bad)}
  .pill.ok .led{background:var(--accent2);box-shadow:0 0 8px var(--accent2)}
  .clock{font-variant-numeric:tabular-nums;color:var(--accent);letter-spacing:.06em}

  .grid{display:grid;gap:14px;margin-top:14px;
    grid-template-columns:repeat(12,1fr);grid-auto-rows:min-content}
  .card{grid-column:span 12;border:1px solid var(--edge);border-radius:12px;
    background:var(--panel);padding:14px 16px;position:relative;overflow:hidden}
  .card h2{margin:0 0 10px;font-size:11px;letter-spacing:.2em;color:var(--dim);
    text-transform:uppercase;font-weight:600;display:flex;align-items:center;gap:8px}
  .card h2::before{content:"";width:6px;height:6px;border-radius:50%;
    background:var(--accent);box-shadow:0 0 7px var(--accent)}
  @media(min-width:760px){
    .c-att{grid-column:span 5}.c-rate{grid-column:span 7}
    .c-roster{grid-column:span 12}.c-prov{grid-column:span 6}.c-look{grid-column:span 6}
  }

  /* attitude ball */
  .adi-wrap{display:flex;gap:16px;align-items:center;flex-wrap:wrap}
  .adi{width:188px;height:188px;flex:0 0 auto}
  .rpy{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;align-items:center}
  .rpy .k{color:var(--dim);letter-spacing:.1em}
  .rpy .v{color:var(--accent);font-size:16px;font-variant-numeric:tabular-nums}
  .quat{color:var(--dim);font-size:11px;margin-top:8px;word-break:break-all}

  /* rate gauges */
  .gauges{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
  .gauge{text-align:center}
  .gauge .num{font-size:22px;color:var(--accent2);font-variant-numeric:tabular-nums}
  .gauge .lbl{color:var(--dim);font-size:10px;letter-spacing:.14em;margin-top:2px}
  .meter{height:7px;border-radius:4px;background:rgba(255,255,255,.06);margin-top:9px;overflow:hidden}
  .meter>i{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2))}

  table{width:100%;border-collapse:collapse;font-size:12px}
  th,td{text-align:left;padding:7px 9px;border-bottom:1px solid rgba(90,150,200,.10)}
  th{color:var(--dim);font-weight:600;letter-spacing:.08em;font-size:10px;text-transform:uppercase}
  td.mono{color:var(--accent);font-variant-numeric:tabular-nums}
  .tag{display:inline-block;padding:2px 8px;border-radius:999px;font-size:10px;letter-spacing:.08em;
    border:1px solid var(--edge)}
  .tag.lock{color:var(--accent2);border-color:rgba(123,224,164,.4)}
  .empty{color:var(--dim);text-align:center;padding:18px}

  label{display:block;color:var(--dim);font-size:10px;letter-spacing:.12em;margin:9px 0 3px;text-transform:uppercase}
  input{width:100%;background:#070b16;border:1px solid var(--edge);border-radius:7px;
    color:var(--ink);font-family:var(--mono);font-size:12px;padding:8px 10px}
  input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 2px rgba(57,208,216,.15)}
  .row{display:grid;grid-template-columns:1fr 1fr;gap:10px}
  button{margin-top:12px;width:100%;background:linear-gradient(180deg,rgba(57,208,216,.22),rgba(57,208,216,.08));
    border:1px solid rgba(57,208,216,.5);color:var(--accent);font-family:var(--mono);
    letter-spacing:.14em;font-size:12px;padding:9px;border-radius:8px;cursor:pointer;text-transform:uppercase}
  button:hover{background:rgba(57,208,216,.3)}
  pre.out{margin:11px 0 0;background:#070b16;border:1px solid var(--edge);border-radius:7px;
    padding:10px;color:var(--accent2);font-size:11px;white-space:pre-wrap;word-break:break-all;min-height:20px}
  footer{color:var(--dim);font-size:10px;letter-spacing:.14em;text-align:center;margin-top:22px}
</style>
</head>
<body>
<canvas id="stars"></canvas>
<div class="wrap">
  <header class="bar">
    <div class="logo"><span class="dot"></span>
      <div class="logotext">
        <div class="brand">UNITRANGE · AOCS</div>
        <div class="sub">ATTITUDE &amp; ORBIT CONTROL</div>
      </div>
    </div>
    <div class="pills">
      <span class="pill" id="link"><span class="led"></span>DOWNLINK <b id="linkstate">—</b></span>
      <span class="pill">SUBSYS <b id="nodecount">0</b></span>
      <span class="pill">MET <b class="clock" id="clock">00:00:00</b></span>
    </div>
  </header>

  <div class="grid">
    <section class="card c-att">
      <h2>Attitude · ADI</h2>
      <div class="adi-wrap">
        <svg class="adi" viewBox="0 0 200 200" id="adi">
          <defs>
            <clipPath id="ball"><circle cx="100" cy="100" r="78"/></clipPath>
          </defs>
          <circle cx="100" cy="100" r="80" fill="none" stroke="rgba(90,150,200,.4)" stroke-width="2"/>
          <g clip-path="url(#ball)">
            <g id="horizon">
              <rect x="-120" y="-120" width="440" height="220" fill="#1a3350"/>
              <rect x="-120" y="100" width="440" height="220" fill="#3a2a16"/>
              <line x1="-120" y1="100" x2="320" y2="100" stroke="#cfe3f2" stroke-width="2"/>
              <line x1="-120" y1="70" x2="320" y2="70" stroke="rgba(207,227,242,.5)" stroke-width="1"/>
              <line x1="-120" y1="130" x2="320" y2="130" stroke="rgba(207,227,242,.5)" stroke-width="1"/>
            </g>
          </g>
          <path d="M60 100 h22 l6 7 l6 -7 h22" fill="none" stroke="var(--accent)" stroke-width="2.5"/>
          <polygon points="100,24 94,36 106,36" fill="var(--accent)"/>
        </svg>
        <div>
          <div class="rpy">
            <span class="k">ROLL</span><span class="v" id="roll">0.0°</span>
            <span class="k">PITCH</span><span class="v" id="pitch">0.0°</span>
            <span class="k">YAW</span><span class="v" id="yaw">0.0°</span>
          </div>
          <div class="quat" id="quat">q = [1, 0, 0, 0]</div>
        </div>
      </div>
    </section>

    <section class="card c-rate">
      <h2>Body Rates · Reaction Wheels</h2>
      <div class="gauges">
        <div class="gauge"><div class="num" id="wz">0.000</div><div class="lbl">ω_Z rad/s</div>
          <div class="meter"><i id="wzbar" style="width:0%"></i></div></div>
        <div class="gauge"><div class="num" id="rw">0</div><div class="lbl">RW RPM</div>
          <div class="meter"><i id="rwbar" style="width:0%"></i></div></div>
        <div class="gauge"><div class="num" id="str">—</div><div class="lbl">STAR TRK</div>
          <div class="meter"><i id="strbar" style="width:0%;background:var(--accent2)"></i></div></div>
      </div>
      <div style="margin-top:14px;color:var(--dim);font-size:11px">
        Primary node: <b id="primary" style="color:var(--ink)">—</b> ·
        control mode <span class="tag lock" id="pmode">—</span>
      </div>
    </section>

    <section class="card c-roster">
      <h2>Subsystem Roster · Telemetry</h2>
      <table>
        <thead><tr><th>Node</th><th>Mode</th><th>ω_Z (rad/s)</th><th>Quaternion</th></tr></thead>
        <tbody id="roster"><tr><td class="empty" colspan="4">awaiting telemetry…</td></tr></tbody>
      </table>
    </section>

    <section class="card c-prov">
      <h2>Provision Node</h2>
      <div class="row">
        <div><label>Node ID</label><input id="p_id" placeholder="ADCS-01"></div>
        <div><label>Access Key</label><input id="p_key" placeholder="key"></div>
      </div>
      <div class="row">
        <div><label>Cal Token</label><input id="p_tok" placeholder="calibration token"></div>
        <div><label>ω_Z</label><input id="p_wz" placeholder="0.004"></div>
      </div>
      <button onclick="provision()">Uplink Config</button>
      <pre class="out" id="p_out"></pre>
    </section>

    <section class="card c-look">
      <h2>Status Lookup <span style="color:var(--dim);text-transform:none;letter-spacing:0">(authenticated)</span></h2>
      <div class="row">
        <div><label>Node ID</label><input id="q_id" placeholder="ADCS-01"></div>
        <div><label>Access Key</label><input id="q_key" placeholder="key"></div>
      </div>
      <button onclick="lookup()">Read Cal Token</button>
      <pre class="out" id="q_out"></pre>
    </section>
  </div>
  <footer>UNITRANGE SPACE RANGE · CUBESAT AOCS · GROUND SEGMENT CONSOLE</footer>
</div>

<script>
(function(){
  const c=document.getElementById('stars'),x=c.getContext('2d');
  let s=[];
  function rs(){c.width=innerWidth;c.height=innerHeight;s=[];
    const n=Math.min(220,Math.floor(innerWidth*innerHeight/9000));
    for(let i=0;i<n;i++)s.push({x:Math.random()*c.width,y:Math.random()*c.height,
      r:Math.random()*1.3+.2,a:Math.random(),d:(Math.random()*.02)+.004});}
  function draw(){x.clearRect(0,0,c.width,c.height);
    for(const t of s){t.a+=t.d;if(t.a>1||t.a<.1)t.d*=-1;
      x.globalAlpha=Math.max(.1,t.a);x.fillStyle='#9fc6e8';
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

function q2e(q){
  const [w,x,y,z]=q.map(Number);
  const roll=Math.atan2(2*(w*x+y*z),1-2*(x*x+y*y));
  let sp=2*(w*y-z*x); sp=Math.max(-1,Math.min(1,sp));
  const pitch=Math.asin(sp);
  const yaw=Math.atan2(2*(w*z+x*y),1-2*(y*y+z*z));
  const d=180/Math.PI;return [roll*d,pitch*d,yaw*d];
}
function setLink(ok){const p=document.getElementById('link');
  p.classList.toggle('ok',ok);
  document.getElementById('linkstate').textContent=ok?'ACQUIRED':'LOS';}

function render(nodes){
  document.getElementById('nodecount').textContent=nodes.length;
  const tb=document.getElementById('roster');
  if(!nodes.length){tb.innerHTML='<tr><td class="empty" colspan="4">no subsystems configured</td></tr>';}
  else{tb.innerHTML=nodes.map(n=>{
    const q=(n.quaternion||[1,0,0,0]).map(v=>(+v).toFixed(3)).join(', ');
    return '<tr><td class="mono">'+esc(n.node_id)+'</td>'+
      '<td><span class="tag lock">'+esc(n.mode||'—')+'</span></td>'+
      '<td class="mono">'+(+n.omega_z).toFixed(4)+'</td>'+
      '<td style="color:var(--dim)">['+q+']</td></tr>';}).join('');}
  const p=nodes[0];
  if(p){
    document.getElementById('primary').textContent=p.node_id;
    document.getElementById('pmode').textContent=p.mode||'—';
    const q=p.quaternion||[1,0,0,0];
    const [r,pi,ya]=q2e(q);
    document.getElementById('roll').textContent=r.toFixed(1)+'°';
    document.getElementById('pitch').textContent=pi.toFixed(1)+'°';
    document.getElementById('yaw').textContent=ya.toFixed(1)+'°';
    document.getElementById('quat').textContent='q = ['+q.map(v=>(+v).toFixed(3)).join(', ')+']';
    const hz=document.getElementById('horizon');
    hz.setAttribute('transform','rotate('+(-r)+' 100 100) translate(0 '+(pi*1.6)+')');
    const wz=+p.omega_z;
    document.getElementById('wz').textContent=wz.toFixed(3);
    document.getElementById('wzbar').style.width=Math.min(100,Math.abs(wz)/0.02*100)+'%';
    const rpm=Math.round(Math.abs(wz)*47746);
    document.getElementById('rw').textContent=rpm;
    document.getElementById('rwbar').style.width=Math.min(100,rpm/6000*100)+'%';
    document.getElementById('str').textContent='LOCK';
    document.getElementById('strbar').style.width='100%';
  }
}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}

async function poll(){
  try{
    const r=await fetch('/aocs/telemetry',{cache:'no-store'});
    const j=await r.json();
    setLink(true);
    render((j.nodes||[]).map(n=>({node_id:n.node_id,mode:n.mode,
      omega_z:n.omega_z,quaternion:n.quaternion})));
  }catch(e){setLink(false);}
}
poll();setInterval(poll,2000);

async function provision(){
  const o=document.getElementById('p_out');o.textContent='uplinking…';
  const body={node_id:document.getElementById('p_id').value.trim(),
    key:document.getElementById('p_key').value,
    cal_token:document.getElementById('p_tok').value,
    omega_z:parseFloat(document.getElementById('p_wz').value)||0.004};
  try{const r=await fetch('/aocs/config',{method:'POST',
      headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    o.textContent=JSON.stringify(await r.json(),null,2);poll();}
  catch(e){o.textContent='error: '+e;}
}
async function lookup(){
  const o=document.getElementById('q_out');o.textContent='querying…';
  const id=encodeURIComponent(document.getElementById('q_id').value.trim());
  const k=encodeURIComponent(document.getElementById('q_key').value);
  try{const r=await fetch('/aocs/status/'+id+'?key='+k);
    o.textContent='['+r.status+'] '+JSON.stringify(await r.json(),null,2);}
  catch(e){o.textContent='error: '+e;}
}
</script>
</body>
</html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=2200)
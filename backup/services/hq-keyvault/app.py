import hashlib
import os

from flask import Flask, jsonify, request, Response

app = Flask(__name__)
MASTER_KEY = os.urandom(32)
NONCE = b"SDLS-UPLINK-0001"
FRAME_HEADER = b"CYSAT-SDLS-UPLINK-FRAME-V1-HEADER-0000000000"
VAULT = {}


def keystream(n: int) -> bytes:
    out = b""
    i = 0
    while len(out) < n:
        out += hashlib.sha256(MASTER_KEY + NONCE + i.to_bytes(4, "big")).digest()
        i += 1
    return out[:n]


def xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def seal(data: bytes) -> bytes:
    return xor(data, keystream(len(data)))


@app.route("/health")
def health():
    return jsonify(status="ok", role="hq-keyvault")


@app.route("/api")
def api_index():
    return jsonify(service="HQ Key Management System (HSM)", version="1.0",
                   endpoints=["POST /seal", "GET /reveal/<id>", "GET /audit", "GET /health"])


@app.route("/seal", methods=["POST"])
def seal_token():
    d = request.get_json(force=True, silent=True) or {}
    tid, token = d.get("id"), d.get("token")
    if not tid or token is None:
        return jsonify(error="id and token required"), 400
    VAULT[tid] = seal(token.encode())
    return jsonify(success=True, id=tid)


@app.route("/reveal/<tid>")
def reveal(tid):
    ct = VAULT.get(tid)
    if ct is None:
        return jsonify(error="not found"), 404
    return jsonify(id=tid, token=seal(ct).decode(errors="replace"))


@app.route("/audit")
def audit():

    return jsonify(nonce=NONCE.hex(),
                   frame_header=FRAME_HEADER.decode(),
                   frame_header_sealed=seal(FRAME_HEADER).hex(),
                   entries=[{"id": k, "ct": v.hex()} for k, v in VAULT.items()])


@app.route("/")
def console():
    return Response(PAGE, mimetype="text/html", headers={"Cache-Control": "no-store"})


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UnitRange · SDLS Key Vault</title>
<style>
  :root{
    --bg:#08060f; --panel:rgba(22,16,38,.70); --edge:rgba(150,120,220,.2);
    --ink:#e8ddf7; --dim:#9b8cc4; --accent:#a981ff; --accent2:#d9c6ff;
    --good:#7be0a4; --bad:#ff6b7a; --term:#0b0716;
    --mono:"DejaVu Sans Mono","Cascadia Mono",Menlo,Consolas,monospace;
  }
  *{box-sizing:border-box}
  html,body{margin:0;height:100%}
  body{
    background:radial-gradient(1100px 650px at 80% -10%,#1a0f30 0%,#08060f 55%),var(--bg);
    color:var(--ink);font-family:var(--mono);font-size:13px;line-height:1.45;overflow-x:hidden;
  }
  #stars{position:fixed;inset:0;z-index:0;pointer-events:none}
  .wrap{position:relative;z-index:1;max-width:1180px;margin:0 auto;padding:18px 16px 42px}

  header.bar{
    display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px 18px;
    border:1px solid var(--edge);border-radius:12px;padding:12px 16px;
    background:linear-gradient(180deg,rgba(34,22,58,.55),rgba(12,8,22,.55));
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
    .c-hsm{grid-column:span 4}.c-seal{grid-column:span 4}.c-reveal{grid-column:span 4}
  }

  label{display:block;color:var(--dim);font-size:10px;letter-spacing:.12em;margin:9px 0 3px;text-transform:uppercase}
  input{width:100%;background:#140d26;border:1px solid var(--edge);border-radius:7px;
    color:var(--ink);font-family:var(--mono);font-size:12px;padding:8px 10px}
  input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 2px rgba(169,129,255,.18)}
  button{width:100%;margin-top:12px;background:linear-gradient(180deg,rgba(169,129,255,.26),rgba(169,129,255,.08));
    border:1px solid rgba(169,129,255,.5);color:var(--accent2);font-family:var(--mono);
    letter-spacing:.14em;font-size:12px;padding:9px;border-radius:8px;cursor:pointer;text-transform:uppercase}
  button:hover{background:rgba(169,129,255,.32)}
  pre.out{margin:11px 0 0;background:var(--term);border:1px solid var(--edge);border-radius:7px;
    padding:10px;color:var(--accent2);font-size:11px;white-space:pre-wrap;word-break:break-all;min-height:20px}

  .shield-wrap{display:flex;flex-direction:column;align-items:center;gap:12px}
  .shield{width:120px;height:140px}
  .shield .pulse{animation:glow 2.6s ease-in-out infinite}
  @keyframes glow{0%,100%{opacity:.5}50%{opacity:1}}
  .rows{display:grid;grid-template-columns:auto 1fr;gap:7px 14px;width:100%;font-size:11.5px;margin-top:2px}
  .rows .k{color:var(--dim);letter-spacing:.06em}
  .rows .v{color:var(--accent2);text-align:right}
  .rows .v.on{color:var(--good)}
  .ent{height:7px;border-radius:4px;background:rgba(255,255,255,.06);overflow:hidden;margin-top:12px}
  .ent>i{display:block;height:100%;width:50%;background:linear-gradient(90deg,var(--accent),var(--accent2));
    animation:ent 3.2s ease-in-out infinite}
  @keyframes ent{0%,100%{width:62%}50%{width:96%}}
  footer{color:var(--dim);font-size:10px;letter-spacing:.14em;text-align:center;margin-top:22px}
</style>
</head>
<body>
<canvas id="stars"></canvas>
<div class="wrap">
  <header class="bar">
    <div class="logo"><span class="dot"></span>
      <div class="logotext">
        <div class="brand">UNITRANGE · HQ KEYVAULT</div>
        <div class="sub">SDLS KEY MANAGEMENT · HSM</div>
      </div>
    </div>
    <div class="pills">
      <span class="pill" id="link"><span class="led"></span>HSM <b id="linkstate">—</b></span>
      <span class="pill">CHANNEL <b>SDLS-UPLINK</b></span>
      <span class="pill">MET <b class="clock" id="clock">00:00:00</b></span>
    </div>
  </header>

  <div class="grid">
    <section class="card c-hsm">
      <h2>HSM Status</h2>
      <div class="shield-wrap">
        <svg class="shield" viewBox="0 0 120 140">
          <path d="M60 6 L112 26 V70 C112 104 90 126 60 136 C30 126 8 104 8 70 V26 Z"
            fill="rgba(169,129,255,.08)" stroke="var(--accent)" stroke-width="2"/>
          <path class="pulse" d="M60 18 L100 33 V70 C100 96 83 114 60 123 C37 114 20 96 20 70 V33 Z"
            fill="none" stroke="rgba(217,198,255,.4)" stroke-width="1"/>
          <rect x="48" y="62" width="24" height="22" rx="3" fill="none" stroke="var(--accent2)" stroke-width="2.5"/>
          <path d="M52 62 V54 a8 8 0 0 1 16 0 V62" fill="none" stroke="var(--accent2)" stroke-width="2.5"/>
          <circle cx="60" cy="71" r="3" fill="var(--accent2)"/>
          <rect x="59" y="71" width="2" height="7" fill="var(--accent2)"/>
        </svg>
        <div class="rows">
          <span class="k">HSM State</span><span class="v on" id="hsmstate">—</span>
          <span class="k">Uplink Channel</span><span class="v on">LOCKED</span>
          <span class="k">Key Ceremony</span><span class="v on">COMPLETE</span>
          <span class="k">Sealed Objects</span><span class="v" id="sealcount">0</span>
        </div>
        <div class="ent"><i></i></div>
      </div>
    </section>

    <section class="card c-seal">
      <h2>Seal Secret</h2>
      <label>Object ID</label><input id="s_id" placeholder="uplink-key-01">
      <label>Secret / Token</label><input id="s_tok" placeholder="material to seal"
        onkeydown="if(event.key==='Enter')doSeal()">
      <button onclick="doSeal()">Seal into Vault</button>
      <pre class="out" id="s_out"></pre>
    </section>

    <section class="card c-reveal">
      <h2>Reveal Secret</h2>
      <label>Object ID</label><input id="r_id" placeholder="uplink-key-01"
        onkeydown="if(event.key==='Enter')doReveal()">
      <button onclick="doReveal()">Reveal from Vault</button>
      <pre class="out" id="r_out"></pre>
    </section>
  </div>
  <footer>UNITRANGE SPACE RANGE · HQ MISSION OPERATIONS · SDLS KEY VAULT</footer>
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
      x.globalAlpha=Math.max(.1,t.a);x.fillStyle='#c4b0ec';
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

let sealed=0;
function setLink(ok){const p=document.getElementById('link');p.classList.toggle('ok',ok);
  document.getElementById('linkstate').textContent=ok?'ONLINE':'OFFLINE';
  const hs=document.getElementById('hsmstate');hs.textContent=ok?'ONLINE':'OFFLINE';
  hs.classList.toggle('on',ok);}
async function health(){try{const r=await fetch('/health',{cache:'no-store'});
  setLink(r.ok&&(await r.json()).status==='ok');}catch(e){setLink(false);}}
health();setInterval(health,4000);

async function doSeal(){
  const o=document.getElementById('s_out');o.textContent='sealing…';
  const body={id:document.getElementById('s_id').value.trim(),
    token:document.getElementById('s_tok').value};
  try{const r=await fetch('/seal',{method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const j=await r.json();
    o.textContent='['+r.status+'] '+JSON.stringify(j,null,2);
    if(j.success){sealed++;document.getElementById('sealcount').textContent=sealed;}}
  catch(e){o.textContent='error: '+e;}
}
async function doReveal(){
  const o=document.getElementById('r_out');o.textContent='revealing…';
  const id=encodeURIComponent(document.getElementById('r_id').value.trim());
  try{const r=await fetch('/reveal/'+id);
    o.textContent='['+r.status+'] '+JSON.stringify(await r.json(),null,2);}
  catch(e){o.textContent='error: '+e;}
}
</script>
</body>
</html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8002)
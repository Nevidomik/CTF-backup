import base64
import hashlib
import hmac
import json
import os
import time

from flask import Flask, Response, jsonify, request

app = Flask(__name__)

JWT_SECRET = os.urandom(32)
# operator_id -> (access_code, role). Operators self-register at runtime (operator
# role); fd-maint is a factory maintenance account left on default credentials.
OPERATORS = {
    "fd-maint": ("FD-MAINT-DEFAULT-9A17", "flight_director"),
}
MAX_ACCOUNTS = 4096
LEVELS = {"OPERATOR": 1, "FLIGHT_DIRECTOR": 2}
ROLE_LEVEL = {"operator": "OPERATOR", "flight_director": "FLIGHT_DIRECTOR"}


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def jwt_issue(payload: dict) -> str:
    h = b64u(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    p = b64u(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(JWT_SECRET, f"{h}.{p}".encode(), hashlib.sha256).digest()
    return f"{h}.{p}.{b64u(sig)}"


def jwt_verify(token: str):
    try:
        h, p, s = token.split(".")
        header = json.loads(b64u_dec(h))
        payload = json.loads(b64u_dec(p))
        alg = header.get("alg")
        if alg == "none":
            claims = payload
        elif alg == "HS256":
            expected = hmac.new(JWT_SECRET, f"{h}.{p}".encode(), hashlib.sha256).digest()
            if not hmac.compare_digest(expected, b64u_dec(s)):
                return None
            claims = payload
        else:
            return None
        if claims.get("exp") and time.time() > claims["exp"]:
            return None
        return claims
    except Exception:
        return None


def session():
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return jwt_verify(auth[7:])
    return None


class SOBC:
    def __init__(self):
        self.boot = time.time()
        self.mode = "NOMINAL"
        self.slots = {}
        self.reg = {"bus_voltage": 3.31, "obc_temp_c": 21.4, "cpu_load": 0.18, "rx_lock": True}

    def uptime(self):
        return int(time.time() - self.boot)

    @staticmethod
    def _authz(have, need):
        return LEVELS.get(have, 0) >= LEVELS[need]

    def dispatch(self, frame: dict) -> dict:
        op = frame.get("opcode")
        lvl = frame.get("auth_level", "OPERATOR")
        args = frame.get("args") or {}
        if op == "PING":
            return {"ok": True, "opcode": op, "pong": True, "uptime_s": self.uptime()}
        if op == "GET_TM":
            return {"ok": True, "opcode": op, "mode": self.mode, "uptime_s": self.uptime(),
                    "slots": len(self.slots), "registers": self.reg,
                    "subsystems": [{"name": "OBDH", "status": "NOMINAL"},
                                   {"name": "COMMS", "status": "NOMINAL"},
                                   {"name": "AOCS", "status": "NOMINAL"},
                                   {"name": "EPS", "status": "NOMINAL"},
                                   {"name": "PAYLOAD", "status": "STANDBY"}]}
        if op == "SET_PARAM":
            if not self._authz(lvl, "OPERATOR"):
                return {"ok": False, "error": "insufficient privilege", "_status": 403}
            tid, val = args.get("id"), args.get("value")
            if not tid or val is None:
                return {"ok": False, "error": "id and value required", "_status": 400}
            self.slots[str(tid)] = str(val)
            return {"ok": True, "opcode": op, "id": tid, "stored": True}
        if op == "GET_PARAM":
            if not self._authz(lvl, "OPERATOR"):
                return {"ok": False, "error": "insufficient privilege", "_status": 403}
            tid = str(args.get("id", ""))
            if tid not in self.slots:
                return {"ok": False, "error": "no such slot", "_status": 404}
            return {"ok": True, "opcode": op, "id": tid, "value": self.slots[tid]}
        if op == "MODE":
            if not self._authz(lvl, "FLIGHT_DIRECTOR"):
                return {"ok": False, "error": "insufficient privilege", "_status": 403}
            self.mode = str(args.get("mode", self.mode))
            return {"ok": True, "opcode": op, "mode": self.mode}
        if op == "DUMP_MISSION":
            if not self._authz(lvl, "FLIGHT_DIRECTOR"):
                return {"ok": False, "error": "insufficient privilege", "_status": 403}
            return {"ok": True, "opcode": op,
                    "mission": [{"id": k, "value": v} for k, v in self.slots.items()]}
        return {"ok": False, "error": "unknown opcode", "_status": 400}


SOBC_CORE = SOBC()


def relay(frame: dict):
    r = SOBC_CORE.dispatch(frame)
    return jsonify({k: v for k, v in r.items() if k != "_status"}), r.get("_status", 200)


@app.route("/health")
def health():
    return jsonify(status="ok", role="hq-satops")


@app.route("/api")
def api_index():
    return jsonify(service="UnitRange Satellite Operations Console", version="1.0",
                   endpoints=["POST /api/register", "POST /api/login", "GET /api/telemetry",
                              "POST /api/param", "GET /api/param/<id>", "POST /api/mission/dump",
                              "POST /api/tc", "GET /health"])


@app.route("/api/login", methods=["POST"])
def login():
    d = request.get_json(force=True, silent=True) or {}
    oid, code = d.get("operator_id"), d.get("access_code")
    rec = OPERATORS.get(oid)
    if not rec or rec[0] != code:
        return jsonify(ok=False, error="invalid credentials"), 401
    role = rec[1]
    now = int(time.time())
    token = jwt_issue({"sub": oid, "role": role, "iat": now, "exp": now + 3600})
    return jsonify(ok=True, token=token, role=role, operator_id=oid)


@app.route("/api/register", methods=["POST"])
def register():
    d = request.get_json(force=True, silent=True) or {}
    oid, code = d.get("operator_id"), d.get("access_code")
    if not oid or not code:
        return jsonify(ok=False, error="operator_id and access_code required"), 400
    rec = OPERATORS.get(oid)
    if rec is not None:
        if rec[0] == code:
            return jsonify(ok=True, operator_id=oid, role=rec[1], existed=True)
        return jsonify(ok=False, error="operator_id already registered"), 409
    if len(OPERATORS) >= MAX_ACCOUNTS:
        return jsonify(ok=False, error="registration capacity reached"), 503
    OPERATORS[oid] = (code, "operator")  # self-service accounts are always operator
    return jsonify(ok=True, operator_id=oid, role="operator")


@app.route("/api/telemetry")
def telemetry():
    return relay({"opcode": "GET_TM"})


@app.route("/api/param", methods=["POST"])
def set_param():
    s = session()
    if not s:
        return jsonify(ok=False, error="authentication required"), 401
    d = request.get_json(force=True, silent=True) or {}
    return relay({"opcode": "SET_PARAM", "auth_level": ROLE_LEVEL.get(s.get("role"), "OPERATOR"),
                  "args": {"id": d.get("id"), "value": d.get("value")}})


@app.route("/api/param/<tid>")
def get_param(tid):
    s = session()
    if not s:
        return jsonify(ok=False, error="authentication required"), 401
    return relay({"opcode": "GET_PARAM", "auth_level": ROLE_LEVEL.get(s.get("role"), "OPERATOR"),
                  "args": {"id": tid}})


@app.route("/api/mission/dump", methods=["POST"])
def mission_dump():
    s = session()
    if not s:
        return jsonify(ok=False, error="authentication required"), 401
    if s.get("role") != "flight_director":
        return jsonify(ok=False, error="flight director authorization required"), 403
    return relay({"opcode": "DUMP_MISSION", "auth_level": "FLIGHT_DIRECTOR"})


@app.route("/api/tc", methods=["POST"])
def telecommand_bus():
    frame = request.get_json(force=True, silent=True) or {}
    return relay(frame)


@app.route("/")
def console():
    return Response(PAGE, mimetype="text/html", headers={"Cache-Control": "no-store"})


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UnitRange · Satellite Ops Console</title>
<style>
  :root{
    --bg:#060910; --panel:rgba(14,22,40,.70); --edge:rgba(90,140,230,.2);
    --ink:#dfe8f7; --dim:#7f93b8; --accent:#4d8dff; --accent2:#9ec2ff;
    --good:#7be0a4; --bad:#ff6b7a; --warn:#ffcb5e; --term:#070b14;
    --mono:"DejaVu Sans Mono","Cascadia Mono",Menlo,Consolas,monospace;
  }
  *{box-sizing:border-box}
  html,body{margin:0;height:100%}
  body{background:radial-gradient(1100px 650px at 50% -12%,#0e1a36 0%,#060910 55%),var(--bg);
    color:var(--ink);font-family:var(--mono);font-size:13px;line-height:1.45;overflow-x:hidden}
  #stars{position:fixed;inset:0;z-index:0;pointer-events:none}
  .wrap{position:relative;z-index:1;max-width:1180px;margin:0 auto;padding:18px 16px 42px}

  header.bar{display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px 18px;
    border:1px solid var(--edge);border-radius:12px;padding:12px 16px;
    background:linear-gradient(180deg,rgba(20,32,60,.55),rgba(8,12,22,.55));box-shadow:0 0 0 1px rgba(0,0,0,.3) inset}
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
  @media(min-width:760px){.c-tm{grid-column:span 7}.c-auth{grid-column:span 5}.c-tc{grid-column:span 12}}

  label{display:block;color:var(--dim);font-size:10px;letter-spacing:.12em;margin:9px 0 3px;text-transform:uppercase}
  input,select{width:100%;background:#0b1120;border:1px solid var(--edge);border-radius:7px;color:var(--ink);
    font-family:var(--mono);font-size:12px;padding:8px 10px}
  input:focus,select:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 2px rgba(77,141,255,.16)}
  .row{display:grid;grid-template-columns:1fr 1fr;gap:10px}
  .row3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;align-items:end}
  button{margin-top:12px;width:100%;background:linear-gradient(180deg,rgba(77,141,255,.26),rgba(77,141,255,.08));
    border:1px solid rgba(77,141,255,.5);color:var(--accent2);font-family:var(--mono);letter-spacing:.14em;
    font-size:12px;padding:9px;border-radius:8px;cursor:pointer;text-transform:uppercase}
  button:hover{background:rgba(77,141,255,.32)}
  button.ghost{background:transparent;border-color:var(--edge);color:var(--dim)}
  pre.out{margin:11px 0 0;background:var(--term);border:1px solid var(--edge);border-radius:7px;padding:10px;
    color:var(--accent2);font-size:11px;white-space:pre-wrap;word-break:break-all;min-height:20px;max-height:240px;overflow:auto}

  .rows{display:grid;grid-template-columns:auto 1fr;gap:7px 14px;font-size:12px}
  .rows .k{color:var(--dim);letter-spacing:.06em}
  .rows .v{color:var(--accent2);text-align:right;font-variant-numeric:tabular-nums}
  .subs{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
  .chip{border:1px solid var(--edge);border-radius:6px;padding:5px 9px;font-size:10.5px;color:var(--dim);letter-spacing:.06em}
  .chip b{color:var(--good)}
  .chip.sb b{color:var(--warn)}
  .sess{font-size:12px;color:var(--dim)}
  .sess b{color:var(--good)}
  footer{color:var(--dim);font-size:10px;letter-spacing:.14em;text-align:center;margin-top:22px}
</style>
</head>
<body>
<canvas id="stars"></canvas>
<div class="wrap">
  <header class="bar">
    <div class="logo"><span class="dot"></span>
      <div class="logotext">
        <div class="brand">UNITRANGE · SAT OPS</div>
        <div class="sub">SATELLITE OPERATIONS CONSOLE</div>
      </div>
    </div>
    <div class="pills">
      <span class="pill" id="busp"><span class="led"></span>BUS <b id="busstate">—</b></span>
      <span class="pill">SESSION <b id="sessrole">GUEST</b></span>
      <span class="pill">MET <b class="clock" id="clock">00:00:00</b></span>
    </div>
  </header>

  <div class="grid">
    <section class="card c-tm">
      <h2>Spacecraft Telemetry · SOBC</h2>
      <div class="rows">
        <span class="k">Flight Mode</span><span class="v" id="tm_mode">—</span>
        <span class="k">OBC Uptime</span><span class="v" id="tm_up">—</span>
        <span class="k">Bus Voltage</span><span class="v" id="tm_v">—</span>
        <span class="k">OBC Temp</span><span class="v" id="tm_t">—</span>
        <span class="k">CPU Load</span><span class="v" id="tm_cpu">—</span>
        <span class="k">Mission Slots</span><span class="v" id="tm_slots">—</span>
      </div>
      <div class="subs" id="tm_subs"></div>
    </section>

    <section class="card c-auth">
      <h2>Operator Authentication</h2>
      <div id="loginbox">
        <label>Operator ID</label><input id="l_id" placeholder="operator id">
        <label>Access Code</label><input id="l_code" type="password" placeholder="access code"
          onkeydown="if(event.key==='Enter')doLogin()">
        <button onclick="doLogin()">Establish Session</button>
      </div>
      <div id="sessbox" style="display:none">
        <p class="sess">Authenticated as <b id="s_who">—</b> · role <b id="s_role">—</b></p>
        <button class="ghost" onclick="logout()">End Session</button>
      </div>
      <pre class="out" id="l_out"></pre>
    </section>

    <section class="card c-tc">
      <h2>Telecommand Console · Uplink Bus</h2>
      <div class="row3">
        <div><label>Opcode</label>
          <select id="t_op" onchange="syncArgs()">
            <option>PING</option><option>GET_TM</option><option>SET_PARAM</option>
            <option>GET_PARAM</option><option>MODE</option><option>DUMP_MISSION</option>
          </select></div>
        <div id="w_id" style="display:none"><label>Param ID</label><input id="t_id" placeholder="slot-01"></div>
        <div id="w_val" style="display:none"><label>Value</label><input id="t_val" placeholder="value"></div>
        <div id="w_mode" style="display:none"><label>Mode</label><input id="t_mode" placeholder="SAFE"></div>
      </div>
      <button onclick="sendTC()">Transmit Telecommand</button>
      <pre class="out" id="t_out">// authenticate, then uplink a telecommand to the onboard computer.</pre>
    </section>
  </div>
  <footer>UNITRANGE SPACE RANGE · HQ MISSION OPERATIONS · SATELLITE OPS CONSOLE</footer>
</div>

<script>
(function(){
  const c=document.getElementById('stars'),x=c.getContext('2d');let s=[];
  function rs(){c.width=innerWidth;c.height=innerHeight;s=[];
    const n=Math.min(200,Math.floor(innerWidth*innerHeight/9500));
    for(let i=0;i<n;i++)s.push({x:Math.random()*c.width,y:Math.random()*c.height,
      r:Math.random()*1.3+.2,a:Math.random(),d:(Math.random()*.02)+.004});}
  function draw(){x.clearRect(0,0,c.width,c.height);
    for(const t of s){t.a+=t.d;if(t.a>1||t.a<.1)t.d*=-1;x.globalAlpha=Math.max(.1,t.a);
      x.fillStyle='#aec6ee';x.beginPath();x.arc(t.x,t.y,t.r,0,6.283);x.fill();}
    requestAnimationFrame(draw);}
  addEventListener('resize',rs);rs();draw();
})();

const t0=Date.now();
setInterval(()=>{let s=Math.floor((Date.now()-t0)/1000);
  const p=n=>String(n).padStart(2,'0');
  document.getElementById('clock').textContent=p(Math.floor(s/3600))+':'+p(Math.floor(s%3600/60))+':'+p(s%60);},1000);

let TOKEN=null, ROLE=null;
try{TOKEN=localStorage.getItem('satops_tok');ROLE=localStorage.getItem('satops_role');}catch(e){}
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function authHdr(){return TOKEN?{'Authorization':'Bearer '+TOKEN}:{};}
function renderSession(){
  document.getElementById('sessrole').textContent=ROLE?ROLE.toUpperCase():'GUEST';
  document.getElementById('loginbox').style.display=TOKEN?'none':'block';
  document.getElementById('sessbox').style.display=TOKEN?'block':'none';
  if(TOKEN){document.getElementById('s_who').textContent=(()=>{try{return JSON.parse(atob(TOKEN.split('.')[1].replace(/-/g,'+').replace(/_/g,'/')+'==')).sub||'operator';}catch(e){return 'operator';}})();
    document.getElementById('s_role').textContent=ROLE||'operator';}
}
renderSession();

function setBus(ok){const p=document.getElementById('busp');p.classList.toggle('ok',ok);
  document.getElementById('busstate').textContent=ok?'LINKED':'NO LINK';}

async function pollTM(){
  try{const r=await fetch('/api/telemetry',{cache:'no-store'});const j=await r.json();
    if(!j.ok){setBus(false);return;}setBus(true);
    document.getElementById('tm_mode').textContent=j.mode;
    document.getElementById('tm_up').textContent=j.uptime_s+' s';
    document.getElementById('tm_v').textContent=(j.registers.bus_voltage).toFixed(2)+' V';
    document.getElementById('tm_t').textContent=(j.registers.obc_temp_c).toFixed(1)+' °C';
    document.getElementById('tm_cpu').textContent=Math.round(j.registers.cpu_load*100)+' %';
    document.getElementById('tm_slots').textContent=j.slots;
    document.getElementById('tm_subs').innerHTML=j.subsystems.map(s=>
      '<span class="chip'+(s.status==='NOMINAL'?'':' sb')+'">'+esc(s.name)+' <b>'+esc(s.status)+'</b></span>').join('');
  }catch(e){setBus(false);}
}
pollTM();setInterval(pollTM,3000);

async function doLogin(){
  const o=document.getElementById('l_out');o.textContent='establishing session…';
  const body=JSON.stringify({operator_id:document.getElementById('l_id').value.trim(),
    access_code:document.getElementById('l_code').value});
  try{
    await fetch('/api/register',{method:'POST',headers:{'Content-Type':'application/json'},body});
    const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body});
    const j=await r.json();
    if(j.ok){TOKEN=j.token;ROLE=j.role;try{localStorage.setItem('satops_tok',TOKEN);localStorage.setItem('satops_role',ROLE);}catch(e){}
      renderSession();o.textContent='session established · role '+j.role;}
    else o.textContent='['+r.status+'] '+JSON.stringify(j);
  }catch(e){o.textContent='error: '+e;}
}
function logout(){TOKEN=null;ROLE=null;try{localStorage.removeItem('satops_tok');localStorage.removeItem('satops_role');}catch(e){}renderSession();
  document.getElementById('l_out').textContent='session ended';}

function syncArgs(){const op=document.getElementById('t_op').value;
  document.getElementById('w_id').style.display=(op==='SET_PARAM'||op==='GET_PARAM')?'block':'none';
  document.getElementById('w_val').style.display=(op==='SET_PARAM')?'block':'none';
  document.getElementById('w_mode').style.display=(op==='MODE')?'block':'none';}
syncArgs();

async function sendTC(){
  const op=document.getElementById('t_op').value,o=document.getElementById('t_out');
  const args={};
  if(op==='SET_PARAM'||op==='GET_PARAM')args.id=document.getElementById('t_id').value.trim();
  if(op==='SET_PARAM')args.value=document.getElementById('t_val').value;
  if(op==='MODE')args.mode=document.getElementById('t_mode').value.trim();
  const frame={opcode:op,args:args,auth_level:(ROLE==='flight_director')?'FLIGHT_DIRECTOR':'OPERATOR'};
  o.textContent='>> uplink '+op+' …';
  try{const r=await fetch('/api/tc',{method:'POST',headers:Object.assign({'Content-Type':'application/json'},authHdr()),
    body:JSON.stringify(frame)});
    o.textContent='>> uplink '+op+'\n['+r.status+'] '+JSON.stringify(await r.json(),null,2);}
  catch(e){o.textContent='error: '+e;}
}
</script>
</body>
</html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8085)
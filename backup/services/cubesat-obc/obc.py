import json
import os
import socketserver
import struct
import threading

import requests

HOST, PORT = "0.0.0.0", 1234
MEM_SIZE = 4096
HISTORIAN_URL = os.getenv("HISTORIAN_URL")   # optional downlink relay; off unless set (no hardcoded host)
GROUND_KEY = "GS-OVERRIDE-5A3C9F"

_lock = threading.Lock()
MEM = bytearray(MEM_SIZE)
NEXT_OFF = [0x100]
MISSIONS = {}
MID = [0]


def _emit_telemetry(metric, value):
    if not HISTORIAN_URL:
        return
    try:
        requests.post(f"{HISTORIAN_URL}/telemetry",
                      json={"satellite_id": "CUBESAT-OBC", "metric": metric,
                            "value": value}, timeout=1)
    except Exception:
        pass


def create_mission(name, params):
    data = params.encode()
    with _lock:
        off = NEXT_OFF[0]
        if off + len(data) + 4 > MEM_SIZE:
            off = 0x100
        MEM[off:off + len(data)] = data
        MEM[off + len(data)] = 0x00
        MID[0] += 1
        mid = MID[0]
        auth = os.urandom(8).hex()
        MISSIONS[mid] = {"off": off, "len": len(data), "auth": auth, "name": name}
        NEXT_OFF[0] = off + len(data) + 8
    _emit_telemetry(f"mission.{mid}.created", name)
    return mid, auth


def read_params(mid, auth, offset=None, length=None):
    if mid is None:
        return None, "mission_id required"
    m = MISSIONS.get(int(mid))
    if not m:
        return None, "no such mission"
    if auth != m["auth"]:
        return None, "auth failed"
    if offset is not None or length is not None:
        a = max(0, int(offset or 0))
        n = max(0, min(int(length if length is not None else m["len"]), MEM_SIZE))
        return MEM[a:a + n].decode(errors="replace"), None
    return MEM[m["off"]:m["off"] + m["len"]].decode(errors="replace"), None


def diag_all(code):
    if code != GROUND_KEY:
        return None, "denied"
    with _lock:
        out = {str(mid): MEM[m["off"]:m["off"] + m["len"]].decode(errors="replace")
               for mid, m in MISSIONS.items()}
    return out, None


def handle_tc(obj):
    tc = obj.get("tc")
    if tc == "HK":
        return {"ok": True, "service": "cubesat-obc", "apid": 42,
                "mem_size": MEM_SIZE, "missions": len(MISSIONS)}
    if tc == "CREATE_MISSION":
        name = str(obj.get("name", "MISSION"))
        params = obj.get("params")
        if params is None:
            return {"ok": False, "error": "params required"}
        mid, auth = create_mission(name, str(params))
        return {"ok": True, "mission_id": mid, "auth_code": auth}
    if tc == "READ_PARAMS":
        params, err = read_params(obj.get("mission_id"), obj.get("auth_code"),
                                  obj.get("offset"), obj.get("length"))
        if err:
            return {"ok": False, "error": err}
        return {"ok": True, "params": params}
    if tc == "FSW_DIAG":
        out, err = diag_all(obj.get("code"))
        if err:
            return {"ok": False, "error": err}
        return {"ok": True, "missions": out}
    if tc == "UPLINK_SCHEDULE":
        _emit_telemetry(f"schedule.pass.{obj.get('pass_id')}", str(obj.get("satellite")))
        return {"ok": True, "scheduled": obj.get("pass_id")}
    return {"ok": False, "error": "unknown telecommand"}


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        for raw in self.rfile:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                resp = handle_tc(obj)
            except Exception as e:
                resp = {"ok": False, "error": f"malformed telecommand: {e}"}
            self.wfile.write((json.dumps(resp) + "\n").encode())
            self.wfile.flush()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    MEM[0:16] = struct.pack(">4sI4sI", b"cFS0", 0x0001, b"PUS8", MEM_SIZE)
    print(f"[*] CubeSat OBC telecommand server on {HOST}:{PORT}", flush=True)
    Server((HOST, PORT), Handler).serve_forever()
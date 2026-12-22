import json
import os
import socketserver
import threading
import zlib

HOST, PORT = "0.0.0.0", 2100
MEM = bytearray(4096)
BANNER = b"CSP1 node=OBC route=EPS,PL,ADCS mtu=256 crc=on "
MEM[0:len(BANNER)] = BANNER
BANNER_SIZE = 64
FRAME_HEADER = 8
NEXT = [BANNER_SIZE]
NODES = {}
_lock = threading.Lock()


def set_param(node, value):
    data = value.encode()
    with _lock:
        off = NEXT[0]
        if off + len(data) + 4 > len(MEM):
            off = BANNER_SIZE
        MEM[off:off + len(data)] = data
        key = os.urandom(8).hex()
        NODES[node] = {"off": off, "len": len(data), "key": key}
        NEXT[0] = off + len(data) + 8
    return key


def handle(obj):
    cmd = obj.get("cmd")
    if cmd == "PING":
        return {"ok": True, "service": "cubesat-csp", "nodes": len(NODES)}
    if cmd == "IDENT":
        return {"ok": True, "nodes": list(NODES.keys())}
    if cmd == "SET_PARAM":
        node, value = obj.get("node"), obj.get("value")
        if not node or value is None:
            return {"ok": False, "error": "node and value required"}
        return {"ok": True, "node": node, "node_key": set_param(str(node), str(value))}
    if cmd == "GET_PARAM":
        node = obj.get("node")
        n = NODES.get(node)
        if not n:
            return {"ok": False, "error": "no such node"}
        authed = (obj.get("node_key") == n["key"]) or (
            obj.get("crc") is not None
            and int(obj.get("crc")) == (zlib.crc32(str(node).encode()) & 0xFFFFFFFF))
        if not authed:
            return {"ok": False, "error": "auth failed"}
        return {"ok": True, "value": MEM[n["off"]:n["off"] + n["len"]].decode(errors="replace")}
    if cmd == "READ":
        slot = obj.get("slot", "banner")
        total_len = int(obj.get("total_len", FRAME_HEADER + BANNER_SIZE))
        payload_len = (total_len - FRAME_HEADER) & 0xFFFFFFFF
        return {"ok": True, "slot": slot, "data": MEM[0:payload_len].hex()}
    return {"ok": False, "error": "unknown command"}


class H(socketserver.StreamRequestHandler):
    def handle(self):
        for raw in self.rfile:
            raw = raw.strip()
            if not raw:
                continue
            try:
                resp = handle(json.loads(raw))
            except Exception as e:
                resp = {"ok": False, "error": f"malformed frame: {e}"}
            self.wfile.write((json.dumps(resp) + "\n").encode())
            self.wfile.flush()


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    print(f"[*] CubeSat CSP node on {HOST}:{PORT}", flush=True)
    S((HOST, PORT), H).serve_forever()
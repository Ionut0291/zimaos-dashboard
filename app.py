"""ZimaOS Dashboard - a read-only, graphite & ember dashboard for ZimaOS.

Serves a single page plus /api/stats. Reads host stats from read-only mounts:
/host/proc, /host/sys, /host/DATA and /host/apps (ZimaOS app compose files).
"""
import os, re, json, time, glob, threading, socket
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

PORT = int(os.environ.get("PORT", "8890"))
P = "/host/proc"; S = "/host/sys"
state = {"cpu": [], "rx": [], "tx": [], "cpu_now": 0.0, "rx_now": 0.0, "tx_now": 0.0}
lock = threading.Lock()

def rd(p, d=""):
    try:
        with open(p) as f: return f.read()
    except Exception: return d

def cpu_times():
    l = rd(P + "/stat").split("\n")[0].split()[1:]
    v = [int(x) for x in l[:8]] if l else [0] * 8
    idle = v[3] + v[4]
    return sum(v), idle

def net_bytes():
    rx = tx = 0
    for line in rd("/proc/net/dev").split("\n")[2:]:
        if ":" not in line: continue
        name, data = line.split(":", 1)
        name = name.strip()
        if name == "lo" or name.startswith(("docker", "veth", "br-", "virbr", "tun", "tailscale", "zt")): continue
        f = data.split()
        rx += int(f[0]); tx += int(f[8])
    return rx, tx

def sampler():
    t0, i0 = cpu_times(); r0, x0 = net_bytes(); ts = time.time()
    while True:
        time.sleep(2)
        t1, i1 = cpu_times(); r1, x1 = net_bytes(); now = time.time(); dt = max(now - ts, 0.1)
        dtot = t1 - t0
        cpu = 100.0 * (1 - (i1 - i0) / dtot) if dtot > 0 else 0.0
        rx = max(r1 - r0, 0) / dt; tx = max(x1 - x0, 0) / dt
        with lock:
            state["cpu_now"], state["rx_now"], state["tx_now"] = cpu, rx, tx
            for k, v in (("cpu", cpu), ("rx", rx), ("tx", tx)):
                state[k].append(round(v, 2)); state[k] = state[k][-60:]
        t0, i0, r0, x0, ts = t1, i1, r1, x1, now

def meminfo():
    m = {}
    for line in rd(P + "/meminfo").split("\n"):
        p = line.split()
        if len(p) >= 2: m[p[0].rstrip(":")] = int(p[1]) * 1024
    total = m.get("MemTotal", 0); avail = m.get("MemAvailable", 0)
    return {"total": total, "used": total - avail, "cached": m.get("Cached", 0) + m.get("Buffers", 0)}

def temp():
    best = None
    for f in glob.glob(S + "/class/thermal/thermal_zone*/temp") + glob.glob(S + "/class/hwmon/hwmon*/temp*_input"):
        try:
            v = int(rd(f).strip()) / 1000.0
            if 5 < v < 120: best = v if best is None else max(best, v)
        except Exception: pass
    return best

def disk(path):
    try:
        s = os.statvfs(path)
        total = s.f_blocks * s.f_frsize; free = s.f_bavail * s.f_frsize
        return {"total": total, "used": total - free}
    except Exception: return None

def cpu_model():
    m = re.search(r"model name\s*:\s*(.+)", rd(P + "/cpuinfo"))
    return m.group(1).strip() if m else ""

def grab(text, key):
    m = re.search(r"^" + (key if key.startswith(" ") else r"\s*" + key) + r":\s*['\"]?([^'\"\n]+)['\"]?\s*$", text, re.M)
    return m.group(1).strip() if m else ""

def grab2(xc, key):
    return grab(xc, "  " + key) or grab(xc, key)

def title_of(xc, name):
    for pat in (r"^  title:\s*\n(?:\s{4,}[^\n]*\n)*?\s{4,}en_US:\s*['\"]?([^'\"\n]+)",
                r"^\s*title:\s*\n(?:\s+[^\n]*\n)*?\s+en_US:\s*['\"]?([^'\"\n]+)",
                r"^\s*title:\s*['\"]?([^'\"\n]+)$"):
        m = re.search(pat, xc, re.M)
        if m and m.group(1).strip(): return m.group(1).strip()
    return name

PORTS = {}
def port_open(p):
    try:
        with socket.create_connection(("127.0.0.1", int(p)), timeout=0.4): return True
    except Exception: return False

def app_list():
    out = []
    for comp in sorted(glob.glob("/host/apps/*/docker-compose.yml")):
        name = os.path.basename(os.path.dirname(comp))
        if name == "zima-dashboard": continue
        t = rd(comp)
        xc = "\n" + t.split("x-casaos:", 1)[1] if "x-casaos:" in t else ""
        port = grab2(xc, "port_map")
        if not port.isdigit(): port = ""
        out.append({"name": name, "title": title_of(xc, name), "icon": grab2(xc, "icon"),
                    "port": port, "scheme": grab2(xc, "scheme") or "http", "index": grab2(xc, "index") or "/"})
    return out

def port_checker():
    while True:
        try:
            for a in app_list():
                if a["port"]: PORTS[a["port"]] = port_open(a["port"])
        except Exception: pass
        time.sleep(10)

def apps():
    out = app_list()
    for a in out: a["running"] = PORTS.get(a["port"]) if a["port"] else None
    out.sort(key=lambda a: (a["running"] is not True, a["title"].lower()))
    return out

def stats():
    with lock: s = dict(state); s = {k: (list(v) if isinstance(v, list) else v) for k, v in s.items()}
    up = float((rd(P + "/uptime") or "0").split()[0])
    la = (rd(P + "/loadavg") or "0 0 0").split()[:3]
    return {
        "host": (rd(P + "/sys/kernel/hostname") or socket.gethostname()).strip(),
        "uptime": up, "load": la, "cpu_model": cpu_model(),
        "cores": os.cpu_count(), "temp": temp(), "mem": meminfo(),
        "data": disk("/host/DATA"), "apps": apps(), **s,
    }

HERE = os.path.dirname(os.path.abspath(__file__))
ICON = open(os.path.join(HERE, "icon.svg")).read()

PAGE = open(os.path.join(HERE, "page.html")).read()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/api/stats": self.send(200, json.dumps(stats()), "application/json")
        elif p == "/icon.svg": self.send(200, ICON, "image/svg+xml")
        elif p in ("/", "/index.html"): self.send(200, PAGE, "text/html; charset=utf-8")
        else: self.send(404, "not found", "text/plain")
    def do_POST(self): self.send(405, "read-only", "text/plain")

threading.Thread(target=sampler, daemon=True).start()
threading.Thread(target=port_checker, daemon=True).start()
ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()

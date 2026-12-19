"""MIRASURF manual check (not a unittest): headless Edge over CDP, live sheet tracking in the preview window.
Use a scratch bin only. argv: BASE BIN  (BASE = http://127.0.0.1:43177/rom/mira.ide (Surface relay) or http://127.0.0.1:43187)"""
import json, subprocess, sys, tempfile, time, urllib.request, shutil, itertools
import websocket
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
BASE, BIN = sys.argv[1].rstrip("/"), int(sys.argv[2])
PORT = 9334
prof = tempfile.mkdtemp(prefix="mirasurf-edge-")
proc = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}",
                         "--no-first-run", "--remote-allow-origins=*", "about:blank"])
def j(path, method="GET"):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method)
    return json.loads(urllib.request.urlopen(req, timeout=5).read())
for _ in range(50):
    try: j("/json/version"); break
    except Exception: time.sleep(0.2)
class Tab:
    def __init__(self, url):
        t = j("/json/new?" + url, "PUT")
        self.ws = websocket.create_connection(t["webSocketDebuggerUrl"], timeout=30); self.n = itertools.count(1)
    def call(self, m, **p):
        i = next(self.n); self.ws.send(json.dumps({"id": i, "method": m, "params": p}))
        while True:
            r = json.loads(self.ws.recv())
            if r.get("id") == i: return r
    def ev(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        res = r.get("result", {})
        if "exceptionDetails" in res: return "EXC " + json.dumps(res["exceptionDetails"])[:300]
        return res.get("result", {}).get("value")
    def until(self, expr, t=15):
        end = time.time() + t
        while time.time() < end:
            if self.ev(expr): return True
            time.sleep(0.25)
        raise SystemExit("timeout: " + expr)
try:
    m = Tab(BASE + "/")
    m.until(f"!!document.querySelector('#bins [data-bin=\"{BIN}\"]')")
    m.ev(f"document.querySelector('#bins [data-bin=\"{BIN}\"]').click()")
    m.until("!!document.querySelector('#tree .it[data-rel=\"home.sky\"]')")
    m.ev("document.querySelector('#tree .it[data-rel=\"home.sky\"]').click()"); time.sleep(0.8)
    m.ev("document.getElementById('pvBtn').click()"); time.sleep(1.2)
    pv = Tab(BASE + "/preview"); time.sleep(2.5)
    BG = "(function(){var d=document.getElementById('pvFrame').contentDocument,g=d&&d.querySelector('.go-shell');return (g?getComputedStyle(g).backgroundColor:'no .go-shell')+'  ['+[].map.call(d.querySelectorAll('link[href*=\"/site/\"]'),function(l){return l.getAttribute('href')}).join(' ')+']';})()"
    print("preview window:", pv.ev("location.pathname"), "build", pv.ev("window.__miraPvBuild||'none'"))
    print("start      :", pv.ev(BG))
    m.ev("document.querySelector('#tree .it[data-rel=\"style.viz\"]').click()"); time.sleep(0.8)
    CM = "document.querySelector('[data-face-body=css] .CodeMirror').CodeMirror"
    m.ev(CM + ".setValue('.go-shell { background: #ff0000; }\\n')"); time.sleep(2)
    print("typing red :", pv.ev(BG))
    m.ev("document.getElementById('keepBtn').click()"); time.sleep(2)
    print("KEEP       :", m.ev("document.getElementById('status').textContent"), "|", pv.ev(BG))
    m.ev(CM + ".setValue('.go-shell { background: #00ff00; }\\n')"); time.sleep(2)
    print("typing grn :", pv.ev(BG))
    m.ev(CM + ".setValue('.go-shell { background: #0000ff; }\\n')"); time.sleep(0.6)
    m.ev("document.getElementById('keepBtn').click()"); time.sleep(2)
    print("KEEP blue  :", m.ev("document.getElementById('status').textContent"), "|", pv.ev(BG))
finally:
    proc.kill(); time.sleep(1); shutil.rmtree(prof, ignore_errors=True)

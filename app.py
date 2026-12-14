import json, threading, webbrowser, mimetypes, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import scraper

BASE = Path(__file__).parent
STATE = {"running": False, "log": [], "results": []}

def log(msg):
    print(msg); STATE["log"].append(msg)

def worker(params):
    try:
        scraper.run_job(params, log, STATE["results"].append)
    except Exception as e:
        log(f"FATAL: {e}")
    STATE["running"] = False

class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, str): body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        p = urllib.parse.unquote(self.path.split("?")[0])
        if p == "/":
            return self._send(200, (BASE / "static/index.html").read_bytes(), "text/html; charset=utf-8")
        if p == "/api/status":
            return self._send(200, json.dumps(STATE))
        if p.startswith("/files/"):
            f = (scraper.DOWNLOADS / p[7:]).resolve()
            if scraper.DOWNLOADS.resolve() in f.parents and f.is_file():
                return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path == "/api/run":
            if STATE["running"]:
                return self._send(409, json.dumps({"error": "already running"}))
            n = int(self.headers.get("Content-Length", 0))
            d = json.loads(self.rfile.read(n))
            params = {"cls": str(d["cls"]), "board": d["board"], "session": d["session"],
                      "year_from": int(d["year_from"]), "year_to": int(d["year_to"]),
                      "subjects": [s for s in d["subjects"] if s.strip()]}
            STATE.update(running=True, log=[], results=[])
            threading.Thread(target=worker, args=(params,), daemon=True).start()
            return self._send(200, json.dumps({"ok": True}))
        self._send(404, "not found", "text/plain")

    def log_message(self, *a): pass

if __name__ == "__main__":
    scraper.DOWNLOADS.mkdir(exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 8000), H)
    webbrowser.open("http://localhost:8000")
    print("Running at http://localhost:8000")
    srv.serve_forever()

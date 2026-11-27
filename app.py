#!/usr/bin/env python3
"""
OsloSchools one-button updater - local web UI.

Serves a single HTML page at http://127.0.0.1:8765 with one big button that
runs the full pipeline (bronze -> silver -> gold) and shows live progress in
an integrated terminal. Uses only the Python standard library.

Run:
  python app.py [--port 8765] [--no-browser]

API:
  POST /api/run            start the pipeline (once)
  GET  /api/state          {running, steps, done, success, elapsed, log_len}
  GET  /api/log?since=N    new log lines since index N
"""

import json
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
import pipeline  # noqa: E402

HOST = "127.0.0.1"

STATE = {"running": False, "done": False, "success": False,
         "started_at": None, "finished_at": None, "steps": [], "log_len": 0}
LOCK = threading.Lock()
LOG = []


def append_log(line):
    with LOCK:
        LOG.append(line)
        STATE["log_len"] = len(LOG)


def set_step(idx, status):
    with LOCK:
        if 0 <= idx < len(STATE["steps"]):
            STATE["steps"][idx] = {"name": STATE["steps"][idx]["name"],
                                   "status": status}


def worker():
    def on_step(idx, status):
        set_step(idx, status)

    def log(line):
        append_log(line)

    ok = pipeline.run_pipeline(log, on_step)
    with LOCK:
        STATE["running"] = False
        STATE["done"] = True
        STATE["success"] = ok
        STATE["finished_at"] = time.time()
        elapsed = STATE["finished_at"] - (STATE["started_at"] or STATE["finished_at"])
    append_log(f"\n[app] Pipeline {'finished OK' if ok else 'FAILED'} - "
               f"{elapsed:.0f}s")


def start_pipeline():
    with LOCK:
        if STATE["running"]:
            return False
        LOG.clear()
        STATE["running"] = True
        STATE["done"] = False
        STATE["success"] = False
        STATE["started_at"] = time.time()
        STATE["finished_at"] = None
        STATE["log_len"] = 0
        STATE["steps"] = [{"name": n, "status": "pending"}
                          for n, _ in pipeline.STEPS]
    threading.Thread(target=worker, daemon=True).start()
    return True


PAGE = """<!doctype html>
<html lang="no">
<head>
<meta charset="utf-8">
<title>OsloSchools - dataoppdatering</title>
<style>
  :root { --bg:#0f1115; --panel:#161a22; --line:#262c38; --text:#e6e9ef;
          --muted:#8b93a5; --green:#3ddc84; --red:#ff5f57; --amber:#ffc857;
          --blue:#5aa9ff; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:Segoe UI,Roboto,Arial,sans-serif; background:var(--bg);
         color:var(--text); }
  header { padding:20px 28px; border-bottom:1px solid var(--line);
           display:flex; align-items:center; gap:16px; }
  header h1 { font-size:20px; margin:0; }
  header .sub { color:var(--muted); font-size:13px; }
  .wrap { max-width:1000px; margin:0 auto; padding:24px 28px; }
  .banner { display:flex; align-items:center; gap:14px; padding:14px 18px;
            border-radius:10px; margin-bottom:20px; border:1px solid var(--line);
            background:var(--panel); }
  #statusDot { width:12px; height:12px; border-radius:50%; background:var(--muted); }
  #statusText { font-size:15px; font-weight:600; }
  #elapsed { color:var(--muted); font-size:13px; margin-left:auto; }
  button#run { background:var(--green); color:#052e16; border:none; font-size:17px;
               font-weight:700; padding:14px 34px; border-radius:10px; cursor:pointer; }
  button#run:disabled { background:var(--line); color:var(--muted); cursor:not-allowed; }
  ol#steps { list-style:none; padding:0; margin:0 0 20px; display:grid; gap:8px; }
  ol#steps li { display:flex; align-items:center; gap:12px; padding:10px 14px;
                border-radius:8px; background:var(--panel); border:1px solid var(--line);
                font-size:14px; }
  ol#steps li .ico { width:22px; text-align:center; font-size:15px; }
  ol#steps li.pending { opacity:.55; }
  ol#steps li.running { border-color:var(--blue); }
  ol#steps li.done { border-color:var(--green); }
  ol#steps li.failed { border-color:var(--red); }
  #term { background:#0a0c10; border:1px solid var(--line); border-radius:10px;
          padding:14px 16px; font-family:Consolas,Monaco,monospace; font-size:12.5px;
          line-height:1.5; height:340px; overflow-y:auto; white-space:pre-wrap;
          word-break:break-word; }
  #term .ok { color:var(--green); } #term .err { color:var(--red); }
  .note { color:var(--muted); font-size:12.5px; margin-top:14px; }
</style>
</head>
<body>
<header>
  <h1>🏫 OsloSchools</h1>
  <span class="sub">Dataoppdatering for Power BI — Oslo / Akershus</span>
</header>
<div class="wrap">
  <div class="banner">
    <span id="statusDot"></span>
    <span id="statusText">Klar</span>
    <span id="elapsed"></span>
    <button id="run" onclick="startRun()">▶ Kjør oppdatering</button>
  </div>
  <ol id="steps"></ol>
  <div id="term"></div>
  <p class="note">Steg 1–8 henter og validerer rådata (bronze), steg 9–10 bygger
  silver/gold (parquet), og steg 11–12 eksporterer CSV og oppdaterer
  <b>PowerBI/Report.pbip</b>. Når det er ferdig: åpne <b>PowerBI/Report.pbip</b>
  i Power BI Desktop og klikk <b>Oppdater</b>.</p>
</div>
<script>
let since = 0, running = false, pollTimer = null;
const $ = id => document.getElementById(id);
function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function renderSteps(steps){
  const icons = {pending:'⏳', running:'▶', done:'✅', failed:'❌'};
  $('steps').innerHTML = steps.map(s =>
    `<li class="${s.status}"><span class="ico">${icons[s.status]||'·'}</span><span>${esc(s.name)}</span></li>`
  ).join('');
}
function appendTerm(lines){
  const el = $('term');
  const html = lines.map(l => {
    const isErr = l.startsWith('✗') || l.startsWith('ERROR') || l.includes('FAILED');
    const isOk = l.startsWith('✓') || l.startsWith('✅');
    if (isErr) return '<span class="err">' + esc(l) + '</span>';
    if (isOk) return '<span class="ok">' + esc(l) + '</span>';
    return esc(l);
  }).join('\n');
  if (el.innerHTML) el.innerHTML += '\n';
  el.innerHTML += html;
  el.scrollTop = el.scrollHeight;
}
async function poll(){
  try {
    const st = await (await fetch('/api/state')).json();
    renderSteps(st.steps);
    const term = await (await fetch('/api/log?since='+since)).json();
    if (term.lines.length){ since = term.since; appendTerm(term.lines); }
    if (st.running){
      running = true;
      $('statusText').textContent = 'Kjører…';
      $('statusDot').style.background = 'var(--amber)';
      $('run').disabled = true;
      if (!pollTimer) pollTimer = setInterval(poll, 1200);
    } else if (st.done){
      running = false; $('run').disabled = false;
      $('statusText').textContent = st.success ? '✅ Ferdig – data er oppdatert' : '❌ Noe gikk galt';
      $('statusDot').style.background = st.success ? 'var(--green)' : 'var(--red)';
      clearInterval(pollTimer); pollTimer = null;
    }
    if (st.started_at){
      const endTs = st.finished_at || (Date.now()/1000);
      $('elapsed').textContent = Math.max(0, Math.round(endTs - st.started_at))+' s';
    }
  } catch(e){ /* server briefly busy */ }
}
async function startRun(){
  if (running) return;
  running = true; since = 0; $('term').innerHTML = '';
  await fetch('/api/run', {method:'POST'});
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(poll, 1200);
  poll();
}
poll();
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._send(200, PAGE.encode("utf-8"), "text/html")
        if self.path == "/favicon.ico":
            return self._send(204, b"")
        if self.path == "/api/state":
            with LOCK:
                body = json.dumps({k: STATE[k] for k in
                                   ("running", "done", "success",
                                    "started_at", "finished_at", "steps", "log_len")})
            return self._send(200, body.encode("utf-8"))
        if self.path.startswith("/api/log"):
            try:
                since = int(self.path.split("since=")[1].split("&")[0])
            except Exception:
                since = 0
            with LOCK:
                lines = list(LOG[since:])
            body = json.dumps({"since": since + len(lines), "lines": lines})
            return self._send(200, body.encode("utf-8"))
        return self._send(404, b'{"error":"not found"}')

    def do_POST(self):
        if self.path == "/api/run":
            if start_pipeline():
                return self._send(200, b'{"ok":true}')
            return self._send(409, b'{"ok":false,"error":"already running"}')
        return self._send(404, b'{"error":"not found"}')


def main():
    import argparse
    parser = argparse.ArgumentParser(description="OsloSchools updater UI")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    port = args.port
    for _ in range(10):  # pick first free port
        try:
            server = ThreadingHTTPServer((HOST, port), Handler)
            break
        except OSError:
            port += 1
    print(f"OsloSchools updater running at http://{HOST}:{port}")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()

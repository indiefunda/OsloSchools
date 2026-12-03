#!/usr/bin/env python3
"""
OsloSchools one-button updater — local web UI + live console progress.

Serves a local web dashboard at http://127.0.0.1:8785 that runs the full
data refresh (bronze -> silver -> gold -> Power BI CSV -> quality gate)
while streaming real-time progress simultaneously to BOTH the browser UI and
the console window. Uses only the Python standard library.

Run:
  python app.py [--port 8785] [--no-browser] [--autorun] [--local]

API:
  POST /api/run[?mode=local]   start the pipeline (full or local rebuild)
  GET  /api/state              {running, done, success, mode, progress_pct, ...}
  GET  /api/log?since=N        new log lines since index N
  GET  /api/summary            dataset health & freshness snapshot
"""

import argparse
import csv
import datetime
import json
import os
import socket
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import pipeline  # noqa: E402

HOST = "127.0.0.1"
DEFAULT_PORT = 8785
CSV_DIR = REPO_ROOT / "PowerBI" / "data"
PBI_DIR = REPO_ROOT / "PowerBI"

STATE = {
    "running": False,
    "done": False,
    "success": False,
    "mode": "full",
    "started_at": None,
    "finished_at": None,
    "steps": [
        {"name": n, "script": s, "status": "pending", "started_at": None, "duration": None}
        for n, s in pipeline.STEPS
    ],
    "log_len": 0,
}
LOCK = threading.Lock()
LOG = []


def _configure_console_utf8() -> None:
    """Prevent UnicodeEncodeError on Windows legacy cp1252 consoles."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_PRINT_LOCK = threading.Lock()


def _console_print(text: str) -> None:
    """Always flush progress to the terminal window, safely on any codepage."""
    with _PRINT_LOCK:
        try:
            print(text, flush=True)
        except UnicodeEncodeError:
            enc = getattr(sys.stdout, "encoding", None) or "ascii"
            safe = text.encode(enc, errors="replace").decode(enc, errors="replace")
            print(safe, flush=True)


def append_log(line: str, echo: bool = True) -> None:
    with LOCK:
        LOG.append(line)
        STATE["log_len"] = len(LOG)
    if echo:
        _console_print(line)


def set_step(idx: int, status: str) -> None:
    now = time.time()
    with LOCK:
        if 0 <= idx < len(STATE["steps"]):
            st = STATE["steps"][idx]
            started = st.get("started_at")
            duration = st.get("duration")
            if status == "running":
                started = now
                duration = None
            elif status in ("done", "failed") and started is not None:
                duration = round(now - started, 1)
            elif status == "skipped":
                started = None
                duration = 0.0
            STATE["steps"][idx] = {
                "name": st["name"],
                "script": st["script"],
                "status": status,
                "started_at": started,
                "duration": duration,
            }


def _compute_progress(steps: list) -> dict:
    total = len(steps) or 1
    completed = sum(1 for s in steps if s["status"] in ("done", "skipped"))
    active_idx = next((i for i, s in enumerate(steps) if s["status"] == "running"), None)
    active_name = steps[active_idx]["name"] if active_idx is not None else None
    pct = round((completed / total) * 100)
    return {
        "completed_steps": completed,
        "total_steps": total,
        "active_step_index": active_idx,
        "active_step_name": active_name,
        "progress_pct": pct,
    }


def _csv_row_count(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8", errors="replace") as f:
        return max(0, sum(1 for _ in f) - 1)


def get_dataset_summary() -> dict:
    """Fast, stdlib-only health & freshness summary of PowerBI/data & Report.pbip."""
    summary = {
        "schools": 0,
        "oslo_schools": 0,
        "akershus_schools": 0,
        "municipalities": 0,
        "latest_year": "—",
        "csv_files": 0,
        "total_rows": 0,
        "report_pages": 0,
        "has_pbix": (PBI_DIR / "Report.pbix").exists(),
        "last_updated": "—",
    }
    try:
        skoler_path = CSV_DIR / "Skoler.csv"
        if skoler_path.exists():
            with skoler_path.open("r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            summary["schools"] = len(rows)
            summary["oslo_schools"] = sum(1 for r in rows if r.get("fylkesnavn") == "Oslo")
            summary["akershus_schools"] = sum(1 for r in rows if r.get("fylkesnavn") == "Akershus")
            mtime = datetime.datetime.fromtimestamp(skoler_path.stat().st_mtime)
            summary["last_updated"] = mtime.strftime("%Y-%m-%d %H:%M")

        summary["municipalities"] = _csv_row_count(CSV_DIR / "Kommuner.csv")

        dato_path = CSV_DIR / "Dato.csv"
        if dato_path.exists():
            with dato_path.open("r", encoding="utf-8") as f:
                dato_rows = list(csv.DictReader(f))
            if dato_rows:
                latest = max(dato_rows, key=lambda r: int(r.get("year_key", 0)))
                summary["latest_year"] = latest.get("skoleaar", "—")

        csvs = list(CSV_DIR.glob("*.csv")) if CSV_DIR.exists() else []
        summary["csv_files"] = len(csvs)
        summary["total_rows"] = sum(_csv_row_count(p) for p in csvs)

        pages_json = PBI_DIR / "Report.Report" / "definition" / "pages" / "pages.json"
        if pages_json.exists():
            pmeta = json.loads(pages_json.read_text(encoding="utf-8"))
            # Exclude tooltip page from user-facing executive page count
            order = pmeta.get("pageOrder", [])
            summary["report_pages"] = sum(1 for p in order if p != "indeks_hjelp")
    except Exception:
        pass
    return summary


def worker(skip_ingest: bool = False) -> None:
    def on_step(idx, status):
        set_step(idx, status)

    def log(line):
        append_log(line, echo=True)

    ok = False
    try:
        ok = bool(pipeline.run_pipeline(log, on_step, skip_ingest=skip_ingest))
    except Exception as exc:
        append_log(f"\n[app] Uventet feil i pipeline: {exc!r}", echo=True)
    finally:
        with LOCK:
            STATE["running"] = False
            STATE["done"] = True
            STATE["success"] = ok
            STATE["finished_at"] = time.time()
            elapsed = STATE["finished_at"] - (STATE["started_at"] or STATE["finished_at"])
        append_log(
            f"\n[app] Pipeline {'ferdig OK' if ok else 'FEILET'} på {elapsed:.1f}s.",
            echo=True,
        )


def start_pipeline(skip_ingest: bool = False) -> bool:
    with LOCK:
        if STATE["running"]:
            return False
        LOG.clear()
        STATE["running"] = True
        STATE["done"] = False
        STATE["success"] = False
        STATE["mode"] = "local" if skip_ingest else "full"
        STATE["started_at"] = time.time()
        STATE["finished_at"] = None
        STATE["log_len"] = 0
        STATE["steps"] = [
            {"name": n, "script": s, "status": "pending", "started_at": None, "duration": None}
            for n, s in pipeline.STEPS
        ]
    threading.Thread(target=worker, args=(skip_ingest,), daemon=True).start()
    return True


PAGE = r"""<!doctype html>
<html lang="no">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OsloSchools — Dataoppdatering</title>
<style>
  :root {
    --bg:#0b1120; --panel:#111827; --panel2:#162033; --line:#243044;
    --text:#f1f5f9; --muted:#94a3b8; --green:#22c55e; --green-bg:rgba(34,197,94,.12);
    --red:#ef4444; --amber:#f59e0b; --blue:#38bdf8; --navy:#1b365d;
  }
  * { box-sizing:border-box; }
  body { margin:0; font-family:'Segoe UI',Roboto,system-ui,sans-serif; background:var(--bg);
         color:var(--text); }
  header { padding:18px 28px; border-bottom:1px solid var(--line);
           background:linear-gradient(90deg,#0f223d 0%,#111827 70%);
           display:flex; align-items:center; gap:14px; flex-wrap:wrap; }
  header h1 { font-size:20px; margin:0; letter-spacing:-.2px; }
  header .sub { color:var(--muted); font-size:13px; }
  .wrap { max-width:1060px; margin:0 auto; padding:22px 24px 36px; }
  .stats { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr));
           gap:10px; margin-bottom:18px; }
  .stat { background:var(--panel); border:1px solid var(--line); border-radius:10px;
          padding:12px 14px; }
  .stat .k { font-size:11.5px; color:var(--muted); text-transform:uppercase; letter-spacing:.4px; }
  .stat .v { font-size:20px; font-weight:700; margin-top:4px; color:var(--text); }
  .stat .s { font-size:11.5px; color:var(--muted); margin-top:2px; }
  .banner { display:flex; align-items:center; gap:12px; padding:16px 18px; flex-wrap:wrap;
            border-radius:12px; margin-bottom:14px; border:1px solid var(--line);
            background:var(--panel); }
  #statusDot { width:12px; height:12px; border-radius:50%; background:var(--muted); flex:none; }
  #statusText { font-size:15px; font-weight:600; }
  #elapsed { color:var(--muted); font-size:13px; margin-left:auto; font-variant-numeric:tabular-nums; }
  .actions { display:flex; gap:10px; flex-wrap:wrap; }
  button { border:none; font-size:14px; font-weight:700; padding:11px 20px;
           border-radius:9px; cursor:pointer; transition:opacity .15s,transform .1s; }
  button:active:not(:disabled) { transform:scale(.98); }
  button#runFull { background:var(--green); color:#052e16; }
  button#runLocal { background:var(--panel2); color:var(--text); border:1px solid var(--line); }
  button#copyLog { background:transparent; color:var(--muted); border:1px solid var(--line);
                   font-size:12px; padding:6px 12px; font-weight:600; }
  button:disabled { opacity:.45; cursor:not-allowed; }
  .prog-wrap { background:var(--panel); border:1px solid var(--line); border-radius:10px;
               padding:12px 16px; margin-bottom:16px; }
  .prog-head { display:flex; justify-content:space-between; font-size:13px; margin-bottom:8px; }
  #progLabel { color:var(--text); font-weight:600; }
  #progPct { color:var(--blue); font-weight:700; font-variant-numeric:tabular-nums; }
  .prog-track { height:10px; background:#0a0f1d; border-radius:999px; overflow:hidden;
                border:1px solid var(--line); }
  #progBar { height:100%; width:0%; background:linear-gradient(90deg,#0e7c7b,#22c55e);
             transition:width .35s ease; }
  #progBar.err { background:var(--red); }
  .next-card { display:none; background:var(--green-bg); border:1px solid var(--green);
               border-radius:10px; padding:14px 18px; margin-bottom:16px; font-size:13.5px;
               line-height:1.6; }
  .next-card strong { color:#86efac; }
  ol#steps { list-style:none; padding:0; margin:0 0 18px; display:grid;
             grid-template-columns:repeat(auto-fit,minmax(310px,1fr)); gap:8px; }
  ol#steps li { display:flex; align-items:center; gap:10px; padding:9px 12px;
                border-radius:8px; background:var(--panel); border:1px solid var(--line);
                font-size:13px; }
  ol#steps li .num { color:var(--muted); font-size:11.5px; min-width:34px;
                     font-variant-numeric:tabular-nums; }
  ol#steps li .ico { width:20px; text-align:center; font-size:14px; }
  ol#steps li .dur { margin-left:auto; color:var(--muted); font-size:11.5px;
                     font-variant-numeric:tabular-nums; }
  ol#steps li.pending { opacity:.58; }
  ol#steps li.skipped { opacity:.5; }
  ol#steps li.running { border-color:var(--blue); background:var(--panel2); opacity:1; }
  ol#steps li.done { border-color:rgba(34,197,94,.55); opacity:1; }
  ol#steps li.failed { border-color:var(--red); opacity:1; }
  .term-head { display:flex; align-items:center; justify-content:space-between; margin-bottom:8px; }
  .term-head span { font-size:12.5px; color:var(--muted); font-weight:600; }
  #term { background:#070b14; border:1px solid var(--line); border-radius:10px;
          padding:14px 16px; font-family:Consolas,Monaco,'Cascadia Mono',monospace;
          font-size:12.5px; line-height:1.5; height:360px; overflow-y:auto;
          white-space:pre-wrap; word-break:break-word; }
  #term .ok { color:var(--green); }
  #term .err { color:var(--red); }
  #term .hdr { color:var(--blue); font-weight:600; }
  #term .warn { color:var(--amber); }
  .note { color:var(--muted); font-size:12.5px; margin-top:14px; line-height:1.55; }
</style>
</head>
<body>
<header>
  <h1>🏫 OsloSchools</h1>
  <span class="sub">Dataoppdatering &amp; kvalitetssjekk for Power BI — Oslo og Akershus</span>
</header>
<div class="wrap">
  <div class="stats" id="stats">
    <div class="stat"><div class="k">Grunnskoler</div><div class="v" id="stSchools">—</div><div class="s" id="stSplit">Oslo / Akershus</div></div>
    <div class="stat"><div class="k">Kommuner</div><div class="v" id="stMunis">—</div><div class="s">Oslo + Akershus</div></div>
    <div class="stat"><div class="k">Siste skoleår</div><div class="v" id="stYear">—</div><div class="s" id="stRows">CSV-rader</div></div>
    <div class="stat"><div class="k">Power BI-sider</div><div class="v" id="stPages">—</div><div class="s" id="stPbix">Report.pbip</div></div>
    <div class="stat"><div class="k">Sist oppdatert</div><div class="v" id="stUpdated" style="font-size:15px;margin-top:8px;">—</div><div class="s">PowerBI/data/</div></div>
  </div>

  <div class="banner">
    <span id="statusDot"></span>
    <span id="statusText">Klar — klikk for å starte oppdatering</span>
    <span id="elapsed"></span>
    <div class="actions">
      <button id="runFull" onclick="startRun('full')">▶ Kjør full oppdatering</button>
      <button id="runLocal" onclick="startRun('local')" title="Hopp over API-nedlasting; bygg Silver, Gold, CSV og kjør kvalitetstester på ~25 sek">⚡ Kun lokal rebuild</button>
    </div>
  </div>

  <div class="prog-wrap">
    <div class="prog-head">
      <span id="progLabel">Venter på start (0 av 12 steg)</span>
      <span id="progPct">0 %</span>
    </div>
    <div class="prog-track"><div id="progBar"></div></div>
  </div>

  <div class="next-card" id="nextCard">
    <strong>✅ Alle steg og automatiske kvalitetstester bestått!</strong><br>
    Neste steg: <b>1.</b> Åpne <code>PowerBI/Report.pbip</code> i Power BI Desktop →
    <b>2.</b> Klikk <b>Oppdater</b> (Refresh) →
    <b>3.</b> Lagre som <code>PowerBI/Report.pbix</code> →
    <b>4.</b> Commit og push til Git.
  </div>

  <ol id="steps"></ol>

  <div class="term-head">
    <span>Live logg (speiles også direkte til konsollvinduet)</span>
    <button id="copyLog" onclick="copyLog()">📋 Kopier logg</button>
  </div>
  <div id="term"></div>

  <p class="note">
    <b>Full oppdatering</b> kjører steg 1–7 (API-innhenting fra Udir/NSR/SSB), steg 8–10 (validering, silver &amp; gold parquet),
    steg 11 (<code>PowerBI/data/*.csv</code>) og steg 12 (automatisk kvalitetssjekk). Selve Power BI-rapporten (<code>Report.pbip</code>) røres ikke.
    <b>Kun lokal rebuild</b> hopper over steg 1–7 og bygger alt lokalt på sekunder.
  </p>
</div>
<script>
let since = 0, running = false, pollTimer = null;
const $ = id => document.getElementById(id);
function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function fmtTime(sec){
  sec = Math.max(0, Math.round(sec));
  const m = Math.floor(sec / 60), s = sec % 60;
  return m > 0 ? `${m}m ${String(s).padStart(2,'0')}s` : `${s} s`;
}
async function loadSummary(){
  try {
    const s = await (await fetch('/api/summary')).json();
    $('stSchools').textContent = s.schools.toLocaleString('nb-NO');
    $('stSplit').textContent = `Oslo ${s.oslo_schools} · Akershus ${s.akershus_schools}`;
    $('stMunis').textContent = s.municipalities;
    $('stYear').textContent = s.latest_year;
    $('stRows').textContent = `${s.total_rows.toLocaleString('nb-NO')} rader (${s.csv_files} CSV)`;
    $('stPages').textContent = s.report_pages;
    $('stPbix').textContent = s.has_pbix ? 'Report.pbip + Report.pbix' : 'Report.pbip';
    $('stUpdated').textContent = s.last_updated;
  } catch(e){}
}
function renderSteps(steps){
  const icons = {pending:'⏳', running:'▶', done:'✅', failed:'❌', skipped:'↷'};
  const total = steps.length;
  $('steps').innerHTML = steps.map((s, i) => {
    let dur = '';
    if (s.status === 'skipped') dur = 'hoppet over';
    else if (s.duration !== null && s.duration !== undefined) dur = s.duration.toFixed(1) + ' s';
    else if (s.status === 'running' && s.started_at) dur = fmtTime(Date.now()/1000 - s.started_at);
    return `<li class="${s.status}"><span class="num">${i+1}/${total}</span>` +
           `<span class="ico">${icons[s.status]||'·'}</span>` +
           `<span>${esc(s.name)}</span><span class="dur">${esc(dur)}</span></li>`;
  }).join('');
}
function appendTerm(lines){
  const el = $('term');
  const html = lines.map(l => {
    if (l.startsWith('✗') || l.startsWith('ERROR') || l.includes('FAILED') || l.includes('FEILET'))
      return '<span class="err">' + esc(l) + '</span>';
    if (l.startsWith('✓') || l.startsWith('✅'))
      return '<span class="ok">' + esc(l) + '</span>';
    if (l.startsWith('WARN') || l.includes('  WARN'))
      return '<span class="warn">' + esc(l) + '</span>';
    if (l.startsWith('===') || l.startsWith('[') && l.includes('▶'))
      return '<span class="hdr">' + esc(l) + '</span>';
    return esc(l);
  }).join('\n');
  if (el.innerHTML) el.innerHTML += '\n';
  el.innerHTML += html;
  el.scrollTop = el.scrollHeight;
}
function updateProgress(st){
  const pct = st.done && st.success ? 100 : (st.progress_pct || 0);
  $('progBar').style.width = pct + '%';
  $('progBar').className = (st.done && !st.success) ? 'err' : '';
  $('progPct').textContent = pct + ' %';
  if (st.running && st.active_step_name){
    $('progLabel').textContent = `Steg ${st.active_step_index + 1} av ${st.total_steps}: ${st.active_step_name}`;
  } else if (st.done && st.success){
    $('progLabel').textContent = `Fullført (${st.total_steps} av ${st.total_steps} steg)`;
  } else if (st.done && !st.success){
    $('progLabel').textContent = `Stoppet ved feil (${st.completed_steps} av ${st.total_steps} steg fullført)`;
  } else {
    $('progLabel').textContent = `Venter på start (0 av ${st.total_steps} steg)`;
  }
}
async function poll(){
  try {
    const st = await (await fetch('/api/state')).json();
    renderSteps(st.steps);
    updateProgress(st);
    const term = await (await fetch('/api/log?since='+since)).json();
    if (term.lines.length){ since = term.since; appendTerm(term.lines); }
    if (st.running){
      running = true;
      $('statusText').textContent = st.mode === 'local' ? 'Kjører lokal rebuild…' : 'Kjører full oppdatering…';
      $('statusDot').style.background = 'var(--amber)';
      $('runFull').disabled = true; $('runLocal').disabled = true;
      $('nextCard').style.display = 'none';
      if (!pollTimer) pollTimer = setInterval(poll, 500);
    } else if (st.done){
      running = false;
      $('runFull').disabled = false; $('runLocal').disabled = false;
      $('statusText').textContent = st.success ? '✅ Ferdig — alle data og tester er grønne' : '❌ Noe gikk galt — se loggen under';
      $('statusDot').style.background = st.success ? 'var(--green)' : 'var(--red)';
      $('nextCard').style.display = st.success ? 'block' : 'none';
      clearInterval(pollTimer); pollTimer = null;
      loadSummary();
    }
    if (st.started_at){
      const endTs = st.finished_at || (Date.now()/1000);
      $('elapsed').textContent = 'Tid: ' + fmtTime(endTs - st.started_at);
    }
  } catch(e){ /* server briefly busy */ }
}
async function startRun(mode){
  if (running) return;
  running = true; since = 0;
  $('term').innerHTML = '';
  $('nextCard').style.display = 'none';
  $('runFull').disabled = true; $('runLocal').disabled = true;
  $('statusDot').style.background = 'var(--amber)';
  $('statusText').textContent = mode === 'local' ? 'Starter lokal rebuild…' : 'Starter full oppdatering…';
  $('progLabel').textContent = 'Starter…';
  try {
    const res = await fetch('/api/run?mode=' + encodeURIComponent(mode), {method:'POST'});
    if (!res.ok) throw new Error('HTTP ' + res.status);
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(poll, 500);
    poll();
  } catch(e) {
    running = false;
    $('runFull').disabled = false; $('runLocal').disabled = false;
    $('statusDot').style.background = 'var(--red)';
    $('statusText').textContent = '❌ Kunne ikke starte oppdatering (' + e.message + ')';
  }
}
function copyLog(){
  const text = $('term').innerText;
  const done = () => {
    $('copyLog').textContent = '✓ Kopiert';
    setTimeout(() => $('copyLog').textContent = '📋 Kopier logg', 1500);
  };
  const fallback = () => {
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      done();
    } catch (_) {}
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(fallback);
  } else {
    fallback();
  }
}
loadSummary();
poll();
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            return self._send(200, PAGE.encode("utf-8"), "text/html")
        if parsed.path == "/favicon.ico":
            return self._send(204, b"")
        if parsed.path == "/api/summary":
            return self._send(200, json.dumps(get_dataset_summary()).encode("utf-8"))
        if parsed.path == "/api/state":
            with LOCK:
                payload = {
                    k: STATE[k]
                    for k in ("running", "done", "success", "mode",
                              "started_at", "finished_at", "steps", "log_len")
                }
                payload.update(_compute_progress(STATE["steps"]))
            return self._send(200, json.dumps(payload).encode("utf-8"))
        if parsed.path == "/api/log":
            qs = parse_qs(parsed.query)
            try:
                since = int(qs.get("since", ["0"])[0])
            except Exception:
                since = 0
            if since < 0:
                since = 0
            with LOCK:
                if since > len(LOG):
                    since = 0
                lines = list(LOG[since:])
            body = json.dumps({"since": since + len(lines), "lines": lines})
            return self._send(200, body.encode("utf-8"))
        return self._send(404, b'{"error":"not found"}')

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/run":
            qs = parse_qs(parsed.query)
            mode = qs.get("mode", ["full"])[0]
            if start_pipeline(skip_ingest=(mode == "local")):
                return self._send(200, json.dumps({"ok": True, "mode": mode}).encode("utf-8"))
            return self._send(409, b'{"ok":false,"error":"already running"}')
        return self._send(404, b'{"error":"not found"}')


class ExclusiveHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer that NEVER silently shares an occupied port on Windows.

    Python's default HTTPServer sets allow_reuse_address = True (SO_REUSEADDR).
    On Windows, SO_REUSEADDR lets a second process bind the exact same IP:port
    without raising OSError while the first process keeps receiving browser
    requests! Setting SO_EXCLUSIVEADDRUSE + disabling allow_reuse_address on
    Windows prevents that silent hijack completely.
    """
    allow_reuse_address = (os.name != "nt")

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _is_port_in_use(host: str, port: int) -> bool:
    """Active TCP probe — detects any app already listening on host:port."""
    try:
        with socket.create_connection((host, port), timeout=0.15):
            return True
    except OSError:
        return False


def bind_server(start_port: int = DEFAULT_PORT, host: str = HOST, max_tries: int = 50):
    """Bind ExclusiveHTTPServer to the first genuinely free port >= start_port."""
    for port in range(start_port, start_port + max_tries):
        if _is_port_in_use(host, port):
            continue
        try:
            srv = ExclusiveHTTPServer((host, port), Handler)
            return srv, srv.server_address[1]
        except OSError:
            continue
    return None, None


def main():
    _configure_console_utf8()
    parser = argparse.ArgumentParser(description="OsloSchools updater UI")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--autorun", action="store_true",
                        help="start the update immediately without waiting for a button click")
    parser.add_argument("--local", action="store_true",
                        help="with --autorun, run fast local rebuild (skip API downloads)")
    args = parser.parse_args()

    server, port = bind_server(args.port, HOST)
    if server is None:
        _console_print(f"ERROR: Could not bind any free port starting at {args.port}")
        sys.exit(1)

    if port != args.port:
        _console_print(f"[info] Port {args.port} var allerede i bruk av en annen app — bruker port {port}.")

    url = f"http://{HOST}:{port}"
    _console_print("=" * 68)
    _console_print(f"  OsloSchools Updater  —  {url}")
    _console_print("=" * 68)
    if args.autorun:
        _console_print("  Modus: --autorun (starter oppdatering umiddelbart)")
    else:
        _console_print("  1. Nettleseren åpnes automatisk på adressen over.")
        _console_print("  2. Klikk «Kjør full oppdatering» (eller «Kun lokal rebuild»).")
        _console_print("  3. All fremdrift vises løpende både i nettleseren og HER i konsollen.")
    _console_print("  Trykk Ctrl+C (eller lukk vinduet) for å avslutte.\n")
    if args.autorun:
        start_pipeline(skip_ingest=args.local)

    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _console_print("\nStopped.")


if __name__ == "__main__":
    main()

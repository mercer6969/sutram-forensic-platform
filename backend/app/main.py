"""FastAPI backend for the forensic reporting dashboard.

Run:  uvicorn app.main:app --reload --port 8000   (from the backend/ folder)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .phase2_timeline.timeline import to_timesketch_csv
from .phase5_reporting.report import render_html
from .pipeline import run_case
from .sample_data import generate_sample_evidence

DATA = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parents[2] / "data")).resolve()
(DATA / "cases").mkdir(parents=True, exist_ok=True)

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "100"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

_raw_origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173").strip()
CORS_ORIGINS = ["*"] if _raw_origins == "*" else [o.strip() for o in _raw_origins.split(",") if o.strip()]

app = FastAPI(title="SUTRAM Forensic Intelligence Platform", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

RESULTS: dict[str, dict] = {}


def _case_dir(case_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", case_id):
        raise HTTPException(400, "invalid case id")
    return DATA / "cases" / case_id


def _result_file(case_id: str) -> Path:
    return _case_dir(case_id) / "result.json"


def _save_result(case_id: str, result: dict) -> None:
    RESULTS[case_id] = result
    target = _result_file(case_id)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result), encoding="utf-8")
    tmp.replace(target)


def _result(case_id: str) -> dict:
    if case_id not in RESULTS:
        saved = _result_file(case_id)
        if saved.exists():
            RESULTS[case_id] = json.loads(saved.read_text(encoding="utf-8"))
        else:
            raise HTTPException(409, "case has not been processed yet: POST /api/cases/{id}/run")
    return RESULTS[case_id]


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "version": app.version,
        "llm": bool(os.environ.get("ANTHROPIC_API_KEY")),
    }


@app.post("/api/cases")
def create_case():
    cid = "CASE-" + uuid.uuid4().hex[:8].upper()
    (_case_dir(cid) / "evidence").mkdir(parents=True)
    return {"id": cid}


@app.post("/api/cases/sample")
def create_and_run_sample_case():
    """Generate a synthetic Android evidence case and run the 5-phase pipeline."""
    cid = "DEMO-" + uuid.uuid4().hex[:8].upper()
    ev = _case_dir(cid) / "evidence"
    generate_sample_evidence(ev)
    res = run_case(cid, ev, recover_deleted=True)
    _save_result(cid, res)
    return {
        "id": cid,
        "events": len(res["timeline"]),
        "leads": len(res["leads"]),
        "summary_mode": res["summary"]["mode"],
    }


@app.get("/api/cases")
def list_cases():
    cases_dir = DATA / "cases"
    if not cases_dir.exists():
        return []
    return [
        {
            "id": p.name,
            "processed": p.name in RESULTS or (p / "result.json").exists(),
        }
        for p in sorted(cases_dir.iterdir())
        if p.is_dir()
    ]


@app.delete("/api/cases/{case_id}")
def delete_case(case_id: str):
    cdir = _case_dir(case_id)
    if not cdir.exists():
        raise HTTPException(404, "unknown case")
    RESULTS.pop(case_id, None)
    shutil.rmtree(cdir, ignore_errors=True)
    return {"deleted": case_id}


@app.post("/api/cases/{case_id}/files")
async def upload_files(case_id: str, files: list[UploadFile] = File(...)):
    ev = _case_dir(case_id) / "evidence"
    if not ev.exists():
        raise HTTPException(404, "unknown case")
    saved = []
    for f in files:
        name = Path(f.filename or "file").name            # strip any path components
        dest = ev / name
        written = 0
        try:
            with open(dest, "wb") as out:
                while chunk := await f.read(1024 * 1024):
                    written += len(chunk)
                    if written > MAX_UPLOAD_BYTES:
                        raise HTTPException(413, f"file '{name}' exceeds {MAX_UPLOAD_MB} MB limit")
                    out.write(chunk)
        except HTTPException:
            dest.unlink(missing_ok=True)
            raise
        saved.append(name)
    return {"saved": saved}


@app.post("/api/cases/{case_id}/run")
def run(case_id: str, recover_deleted: bool = True):
    ev = _case_dir(case_id) / "evidence"
    if not ev.exists() or not any(ev.iterdir()):
        raise HTTPException(400, "no evidence uploaded")
    r = run_case(case_id, ev, recover_deleted)
    _save_result(case_id, r)
    return {"id": case_id, "events": len(r["timeline"]), "leads": len(r["leads"]), "summary_mode": r["summary"]["mode"]}


@app.get("/api/cases/{case_id}/timeline")
def timeline(case_id: str, min_priority: float = 0, deleted_only: bool = False, limit: int = 1000):
    res = _result(case_id)
    ev = [e for e in res["timeline"] if e["priority"] >= min_priority and (e["deleted"] or not deleted_only)]
    return {"count": len(ev), "events": ev[:limit], "sessions": res["sessions"]}


@app.get("/api/cases/{case_id}/timesketch.csv", response_class=PlainTextResponse)
def timesketch(case_id: str):
    from datetime import datetime
    from .common import Event
    rows = _result(case_id)["timeline"]
    evs = [Event(**{**r, "ts": datetime.fromisoformat(r["ts"])}) for r in rows]
    return to_timesketch_csv(evs)


@app.get("/api/cases/{case_id}/profile")
def profile(case_id: str):
    return _result(case_id)["profile"]


@app.get("/api/cases/{case_id}/graph")
def graph(case_id: str):
    r = _result(case_id)
    return {**r["graph"], "communities": r["communities"]}


@app.get("/api/cases/{case_id}/graph.cypher", response_class=PlainTextResponse)
def graph_cypher(case_id: str):
    return _result(case_id)["cypher"]


@app.get("/api/cases/{case_id}/leads")
def leads(case_id: str):
    return _result(case_id)["leads"]


@app.get("/api/cases/{case_id}/summary")
def summary(case_id: str):
    return _result(case_id)["summary"]


@app.get("/api/cases/{case_id}/report", response_class=HTMLResponse)
def report(case_id: str):
    return render_html(_result(case_id))


# LEAPP / LAVA output folders (if generated) are served read-only for the dashboard to link to.
LEAPP_DIR = DATA / "leapp"
LEAPP_DIR.mkdir(exist_ok=True)
app.mount("/leapp", StaticFiles(directory=LEAPP_DIR, html=True), name="leapp")

_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="ui")

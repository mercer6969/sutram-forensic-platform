"""Run the full pipeline from the command line and print a short report.

    python scripts/run_pipeline.py data/sample_case [--html report.html]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.phase5_reporting.report import render_html  # noqa: E402
from app.pipeline import run_case  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("case_dir")
ap.add_argument("--html")
ap.add_argument("--json")
a = ap.parse_args()
r = run_case(Path(a.case_dir).name, a.case_dir)
print(f"events={len(r['timeline'])} deleted={r['profile']['deleted_event_count']} leads={len(r['leads'])} summary={r['summary']['mode']}")
for l in r["leads"][:5]:
    print(f"  {l['id']} [{l['score']:>5}] {l['title']}")
if a.html:
    Path(a.html).write_text(render_html(r), encoding="utf-8")
if a.json:
    Path(a.json).write_text(json.dumps({k: v for k, v in r.items() if k != "cypher"}, indent=2, default=str))

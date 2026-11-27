"""Render the forensic report (HTML) from pipeline results."""
from __future__ import annotations

from html import escape


def render_html(case: dict) -> str:
    s, p = case["summary"], case["profile"]
    def li(items): return "".join(f"<li>{i}</li>" for i in items)
    findings = li(f"{escape(f['finding'])} <code>{escape(', '.join(f.get('evidence_ids', [])))}</code>" for f in s.get("key_findings", []))
    leads = "".join(f"<tr><td>{l['id']}</td><td>{escape(l['title'])}</td><td>{l['score']}</td><td>{escape(l['rationale'])}</td></tr>" for l in case["leads"])
    top = "".join(f"<tr><td>{e['id']}</td><td>{e['ts'][:19]}</td><td>{escape(e['summary'])}</td><td>{e['priority']}</td><td>{'yes' if e['deleted'] else ''}</td></tr>"
                  for e in sorted(case["timeline"], key=lambda x: -x["priority"])[:25])
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Forensic report {escape(case['id'])}</title>
<style>body{{font-family:Calibri,Arial,sans-serif;max-width:960px;margin:2rem auto;color:#0f172a}}h1,h2{{color:#16324b}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #c5d4e2;padding:6px;font-size:14px;text-align:left}}th{{background:#e8f2fa}}
code{{color:#1e6f9f}}</style></head><body>
<h1>Forensic Intelligence Report</h1><p>Case <b>{escape(case['id'])}</b> &middot; generated {escape(case['generated_at'])} &middot; summary mode: {escape(s['mode'])}</p>
<h2>Overview</h2><p>{escape(s['overview'])}</p><p><i>{escape(s['statistics'])}</i></p>
<h2>Key findings</h2><ul>{findings}</ul>
<h2>Investigative leads</h2><table><tr><th>ID</th><th>Lead</th><th>Score</th><th>Rationale</th></tr>{leads}</table>
<h2>Highest-priority events</h2><table><tr><th>ID</th><th>Time (UTC)</th><th>Summary</th><th>Priority</th><th>Deleted</th></tr>{top}</table>
<h2>Limitations</h2><ul>{li(escape(x) for x in s.get('limitations', []))}</ul></body></html>"""

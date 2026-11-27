"""Unified timeline: align timestamps across artefacts and group them into activity sessions."""
from __future__ import annotations

import csv
import io
from datetime import timedelta

from ..common import Event, ensure_utc


def build_timeline(events: list[Event], min_year: int = 2000, max_future_days: int = 2) -> list[Event]:
    """Normalise to UTC, drop implausible timestamps, de-duplicate and sort chronologically."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    seen, out = set(), []
    for e in events:
        e.ts = ensure_utc(e.ts)
        if e.ts.year < min_year or e.ts > now + timedelta(days=max_future_days):
            e.tags.append("suspect-timestamp")
        key = (e.ts, e.source, e.kind, e.counterparty, e.text, e.deleted)
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    out.sort(key=lambda e: (e.ts, e.source, e.id))
    return out


def sessions(events: list[Event], gap_minutes: int = 30) -> list[dict]:
    """Group a sorted timeline into bursts of activity separated by quiet gaps."""
    result: list[dict] = []
    cur: list[Event] = []
    for e in events:
        if cur and e.ts - cur[-1].ts > timedelta(minutes=gap_minutes):
            result.append(_session(cur))
            cur = []
        cur.append(e)
    if cur:
        result.append(_session(cur))
    return result


def _session(evs: list[Event]) -> dict:
    return {
        "start": evs[0].ts.isoformat(),
        "end": evs[-1].ts.isoformat(),
        "count": len(evs),
        "sources": sorted({e.source for e in evs}),
        "event_ids": [e.id for e in evs],
    }


def to_timesketch_csv(events: list[Event]) -> str:
    """CSV importable into Timesketch (needs message, datetime, timestamp_desc)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["message", "datetime", "timestamp_desc", "source", "counterparty", "deleted", "priority", "event_id"])
    for e in events:
        w.writerow([e.summary + (f": {e.text[:200]}" if e.text else ""), e.ts.isoformat(), e.kind, e.source,
                    e.counterparty or "", str(e.deleted).lower(), round(e.priority, 1), e.id])
    return buf.getvalue()

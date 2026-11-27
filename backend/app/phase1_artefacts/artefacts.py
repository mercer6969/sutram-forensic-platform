"""Turn database rows (live or recovered) into normalised `Event` objects.

Mappers are keyed by table name so the same code handles rows read with `sqlite3`
and rows carved out by `sqlite_recovery`. Add a mapper to support a new app database.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from ..common import Event
from .sqlite_recovery import SQLiteCarver

UTC = timezone.utc
_WEBKIT_EPOCH = datetime(1601, 1, 1, tzinfo=UTC)


def from_unix_ms(v: int) -> datetime:
    return datetime.fromtimestamp(v / 1000, tz=UTC)


def from_webkit(v: int) -> datetime:
    return _WEBKIT_EPOCH + timedelta(microseconds=v)


def _ts(v: Any, fn: Callable[[int], datetime]) -> datetime | None:
    try:
        return fn(int(v))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


# Each mapper: row(dict) -> dict(ts, source, kind, summary, counterparty, text, meta) | None
def _sms(r):
    ts = _ts(r.get("date"), from_unix_ms)
    if not ts or not r.get("body"):
        return None
    direction = {1: "received", 2: "sent"}.get(r.get("type"), "message")
    return dict(ts=ts, source="sms", kind="message", counterparty=r.get("address"), text=r["body"],
                summary=f"SMS {direction} {'from' if direction == 'received' else 'to'} {r.get('address')}",
                meta={"direction": direction})


def _calls(r):
    ts = _ts(r.get("date"), from_unix_ms)
    if not ts:
        return None
    direction = {1: "incoming", 2: "outgoing", 3: "missed"}.get(r.get("type"), "call")
    dur = r.get("duration") or 0
    return dict(ts=ts, source="calls", kind="call", counterparty=r.get("number"), text="",
                summary=f"{direction.capitalize()} call with {r.get('number')} ({dur}s)",
                meta={"direction": direction, "duration": dur})


def _urls(r):
    ts = _ts(r.get("last_visit_time"), from_webkit)
    if not ts or not r.get("url"):
        return None
    host = r["url"].split("/")[2] if "://" in r["url"] else r["url"]
    return dict(ts=ts, source="browser", kind="visit", counterparty=host, text=f"{r.get('title') or ''} {r['url']}".strip(),
                summary=f"Visited {host}", meta={"url": r["url"]})


def _whatsapp(r):
    ts = _ts(r.get("timestamp"), from_unix_ms)
    if not ts or not r.get("data"):
        return None
    sent = bool(r.get("key_from_me"))
    return dict(ts=ts, source="whatsapp", kind="message", counterparty=r.get("key_remote_jid"), text=r["data"],
                summary=f"WhatsApp {'sent to' if sent else 'received from'} {r.get('key_remote_jid')}",
                meta={"direction": "sent" if sent else "received"})


def _locations(r):
    ts = _ts(r.get("time"), from_unix_ms)
    if not ts or r.get("lat") is None:
        return None
    return dict(ts=ts, source="location", kind="location", counterparty=None, text="",
                summary=f"Location {r['lat']:.4f}, {r['lon']:.4f}", meta={"lat": r["lat"], "lon": r["lon"]})


MAPPERS: dict[str, Callable[[dict], dict | None]] = {
    "sms": _sms, "calls": _calls, "urls": _urls, "messages": _whatsapp, "locations": _locations,
}


def _make_event(idx: int, m: dict, deleted: bool, origin: str, db: str) -> Event:
    meta = dict(m.get("meta", {}))
    meta.update(origin=origin, database=db)
    return Event(id=f"EV-{idx:05d}", ts=m["ts"], source=m["source"], kind=m["kind"], summary=m["summary"],
                 counterparty=m.get("counterparty"), text=m.get("text", ""), deleted=deleted,
                 tags=["deleted"] if deleted else [], meta=meta)


def parse_database(db_path: str | Path, start_idx: int = 0, recover_deleted: bool = True) -> list[Event]:
    """Parse every supported table in one SQLite DB, plus deleted rows when requested."""
    db_path = Path(db_path)
    events: list[Event] = []
    idx = start_idx
    carver = SQLiteCarver(db_path)
    for rec in carver.recover():
        if rec.deleted and not recover_deleted:
            continue
        if not rec.table:
            continue
        mapper = MAPPERS.get(rec.table)
        if not mapper:
            continue
        m = mapper(rec.as_dict())
        if m:
            events.append(_make_event(idx, m, rec.deleted, rec.origin, db_path.name))
            idx += 1
    return events


def parse_case_directory(case_dir: str | Path, recover_deleted: bool = True) -> list[Event]:
    """Walk an extraction folder and parse all SQLite databases found."""
    events: list[Event] = []
    for p in sorted(Path(case_dir).rglob("*")):
        if not p.is_file() or p.name.endswith(("-wal", "-shm", "-journal")):
            continue
        try:
            with open(p, "rb") as fh:
                if fh.read(16) != b"SQLite format 3\x00":
                    continue
            events.extend(parse_database(p, start_idx=len(events), recover_deleted=recover_deleted))
        except Exception as exc:  # keep going; one bad DB must not abort the case
            print(f"[phase1] skipped {p}: {exc}")
    return events

"""Shared data model: every phase reads/writes `Event` objects."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class Event:
    id: str                      # stable id, e.g. "EV-0007"
    ts: datetime                 # always timezone-aware UTC
    source: str                  # sms | calls | browser | whatsapp | location | media | plaso ...
    kind: str                    # message | call | visit | location | file ...
    summary: str                 # one-line human description
    counterparty: str | None = None
    text: str = ""
    deleted: bool = False        # recovered from deleted/unallocated/WAL data
    priority: float = 0.0        # 0..100, set by Phase 3
    noise: bool = False          # set by Phase 3
    tags: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["ts"] = self.ts.astimezone(timezone.utc).isoformat()
        return d


def ensure_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)

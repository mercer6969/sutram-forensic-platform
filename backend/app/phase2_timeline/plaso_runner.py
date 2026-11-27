"""Wrappers around Plaso (log2timeline / psort) for file-system level timelines.

Install Plaso separately (https://github.com/log2timeline/plaso). The commands are
`log2timeline.py` (extract events into a .plaso storage file) and `psort.py` (sort/filter/export).
The CSV from psort can be uploaded to Timesketch, or parsed back into `Event` objects here.
"""
from __future__ import annotations

import csv
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from ..common import Event


def _need(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise RuntimeError(f"{tool} not found on PATH - install Plaso (pip install plaso or the official packages).")
    return path


def run_log2timeline(source: str | Path, storage_file: str | Path, timeout: int = 7200) -> Path:
    cmd = [_need("log2timeline.py"), "--status_view", "none", "--storage_file", str(storage_file), str(source)]
    subprocess.run(cmd, check=True, timeout=timeout, capture_output=True)
    return Path(storage_file)


def run_psort(storage_file: str | Path, csv_out: str | Path, timeout: int = 3600) -> Path:
    cmd = [_need("psort.py"), "--status_view", "none", "-o", "dynamic", "-w", str(csv_out), str(storage_file)]
    subprocess.run(cmd, check=True, timeout=timeout, capture_output=True)
    return Path(csv_out)


def load_psort_csv(csv_path: str | Path, start_idx: int = 0, limit: int | None = None) -> list[Event]:
    """Parse psort 'dynamic' CSV output (columns: datetime, timestamp_desc, source, source_long, message, parser, ...)."""
    events: list[Event] = []
    with open(csv_path, newline="", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            try:
                ts = datetime.fromisoformat(row["datetime"].replace("Z", "+00:00"))
            except (KeyError, ValueError):
                continue
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            events.append(Event(id=f"EV-{start_idx + len(events):05d}", ts=ts, source="plaso",
                                kind=row.get("timestamp_desc", "event"), summary=(row.get("message") or "")[:200],
                                meta={"parser": row.get("parser"), "path": row.get("display_name")}))
            if limit and len(events) >= limit:
                break
    return events

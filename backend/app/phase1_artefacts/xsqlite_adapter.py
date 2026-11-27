"""Optional adapter for the Netherlands Forensic Institute `xsqlite` library.

The built-in carver in `sqlite_recovery.py` works without extra dependencies. If you install
xsqlite (https://github.com/NetherlandsForensicInstitute/xsqlite) you can cross-check or
replace it with this adapter. xsqlite's API differs between releases, so this module only
imports it lazily and raises a clear error when missing - adjust `_iter_records` to the
version you install.
"""
from __future__ import annotations

from pathlib import Path


def xsqlite_available() -> bool:
    try:
        import xsqlite  # noqa: F401
        return True
    except ImportError:
        return False


def recover_with_xsqlite(db_path: str | Path):
    try:
        import xsqlite  # type: ignore
    except ImportError as exc:
        raise RuntimeError("xsqlite is not installed: pip install xsqlite (see its README)") from exc
    raise NotImplementedError(
        "Wire xsqlite's record iterator here for the installed version "
        f"({getattr(xsqlite, '__version__', 'unknown')}) and map rows through artefacts.MAPPERS."
    )

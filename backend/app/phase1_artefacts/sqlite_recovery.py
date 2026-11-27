"""Deleted-record recovery from SQLite databases and Write-Ahead Log (WAL) files.

A self-contained implementation (no third-party dependency) of the techniques the
platform needs:

* parse live table-leaf cells,
* carve records out of freeblocks, unallocated page gaps and freelist pages,
* replay WAL frames and report records that exist only in older WAL versions.

It is heuristic by nature: recovered rows are *candidates* and are always flagged
deleted with the place they were found in. For heavier-duty recovery the `xsqlite`
library (Netherlands Forensic Institute) can be used instead - see
`xsqlite_adapter.py`.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------- low level
def read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    """Return (value, new_pos). Raises IndexError on truncated data."""
    result = 0
    for i in range(8):
        b = buf[pos + i]
        result = (result << 7) | (b & 0x7F)
        if not b & 0x80:
            return result, pos + i + 1
    b = buf[pos + 8]
    return (result << 8) | b, pos + 9


def serial_len(t: int) -> int:
    if t in (0, 8, 9):
        return 0
    if 1 <= t <= 4:
        return t
    if t == 5:
        return 6
    if t in (6, 7):
        return 8
    if t >= 12:
        return (t - 12) // 2 if t % 2 == 0 else (t - 13) // 2
    raise ValueError("reserved serial type")


def decode_value(t: int, data: bytes) -> Any:
    if t == 0:
        return None
    if t == 8:
        return 0
    if t == 9:
        return 1
    if 1 <= t <= 6:
        return int.from_bytes(data, "big", signed=True)
    if t == 7:
        return struct.unpack(">d", data)[0]
    if t >= 12 and t % 2 == 0:
        return bytes(data)
    return data.decode("utf-8", errors="replace")


def decode_record_with_types(buf: bytes, body_pos: int, types: list[int]) -> tuple[list[Any], int]:
    vals, p = [], body_pos
    for t in types:
        n = serial_len(t)
        if p + n > len(buf):
            raise ValueError("body overruns buffer")
        vals.append(decode_value(t, buf[p:p + n]))
        p += n
    return vals, p


def decode_record(buf: bytes, pos: int, end: int | None = None) -> tuple[list[Any], int]:
    """Decode a record whose header starts at `pos`. Returns (values, end_pos)."""
    end = len(buf) if end is None else end
    hlen, p = read_varint(buf, pos)
    if hlen < 2 or hlen > 512 or pos + hlen > end:
        raise ValueError("bad header length")
    types = []
    hend = pos + hlen
    while p < hend:
        t, p = read_varint(buf, p)
        types.append(t)
    if p != hend or not types:
        raise ValueError("header mismatch")
    if any(t in (10, 11) for t in types):
        raise ValueError("reserved type")
    total = sum(serial_len(t) for t in types)
    if hend + total > end:
        raise ValueError("body overruns region")
    vals, endp = decode_record_with_types(buf, hend, types)
    return vals, endp


def _printable_text(vals: list[Any]) -> bool:
    for v in vals:
        if (
            isinstance(v, str)
            and len(v) >= 3
            and "\ufffd" not in v
            and sum(c.isprintable() or c in "\n\t" for c in v) / len(v) > 0.95
        ):
            return True
    return False


# ---------------------------------------------------------------- schema
@dataclass
class TableInfo:
    name: str
    root: int
    columns: list[str]
    rowid_alias: bool          # first column is INTEGER PRIMARY KEY (stored as NULL in the record)
    decl_types: list[str] = field(default_factory=list)   # INTEGER | TEXT | REAL | BLOB | '' per column

    def matches(self, vals: list[Any]) -> bool:
        """Do decoded values fit the declared column affinities? (filters misaligned carves)"""
        if len(vals) != len(self.columns):
            return False
        for v, d in zip(vals, self.decl_types):
            if v is None:
                continue
            if d == "INTEGER" and not isinstance(v, int):
                return False
            if d == "TEXT" and not isinstance(v, str):
                return False
            if d == "REAL" and not isinstance(v, (int, float)):
                return False
        return True


def _split_columns(create_sql: str) -> list[str]:
    m = re.search(r"\((.*)\)", create_sql, re.S)
    if not m:
        return []
    depth, cur, parts = 0, "", []
    for ch in m.group(1):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def parse_create_table(name: str, root: int, sql: str) -> TableInfo:
    cols, alias, decl = [], False, []
    for part in _split_columns(sql):
        words = part.split()
        first = words[0].strip("\"`[]'") if words else ""
        if first.upper() in ("PRIMARY", "UNIQUE", "FOREIGN", "CHECK", "CONSTRAINT"):
            continue
        if not cols and re.search(r"INTEGER\s+PRIMARY\s+KEY", part, re.I):
            alias = True
        cols.append(first)
        t = (words[1].upper() if len(words) > 1 else "")
        decl.append("INTEGER" if "INT" in t else "TEXT" if any(k in t for k in ("CHAR", "TEXT", "CLOB")) else
                    "REAL" if any(k in t for k in ("REAL", "FLOA", "DOUB")) else "BLOB" if "BLOB" in t else "")
    return TableInfo(name, root, cols, alias, decl)


# ---------------------------------------------------------------- results
@dataclass
class RecoveredRecord:
    table: str | None
    values: list[Any]
    columns: list[str]
    rowid: int | None
    deleted: bool
    origin: str                 # live | freeblock | unallocated | freelist | wal_history
    page: int
    candidates: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        cols = self.columns or [f"c{i}" for i in range(len(self.values))]
        d = dict(zip(cols, self.values))
        if self.rowid is not None and cols and self.values and self.values[0] is None:
            d[cols[0]] = self.rowid
        return d

    def key(self) -> tuple:
        vals = self.values[1:] if self.values and self.values[0] is None else self.values
        return tuple(v.hex() if isinstance(v, bytes) else v for v in vals)


# ---------------------------------------------------------------- the engine
class SQLiteCarver:
    def __init__(self, db_path: str | Path, wal_path: str | Path | None = None):
        self.db_path = Path(db_path)
        self.data = self.db_path.read_bytes()
        if self.data[:16] != b"SQLite format 3\x00":
            raise ValueError(f"{db_path} is not a SQLite 3 database")
        ps = struct.unpack(">H", self.data[16:18])[0]
        self.page_size = 65536 if ps == 1 else ps
        self.reserved = self.data[20]
        self.usable = self.page_size - self.reserved
        self.n_pages = len(self.data) // self.page_size
        self.pages: dict[int, bytes] = {
            i: self.data[(i - 1) * self.page_size: i * self.page_size] for i in range(1, self.n_pages + 1)
        }
        self.wal_frames: list[tuple[int, bytes]] = []
        wal = Path(wal_path) if wal_path else Path(str(db_path) + "-wal")
        if wal.exists():
            self._load_wal(wal.read_bytes())
        self.tables: list[TableInfo] = []
        self.leaf_table: dict[int, str] = {}

    # --- WAL -------------------------------------------------------
    def _load_wal(self, wal: bytes) -> None:
        if len(wal) < 32:
            return
        magic, _ver, wps, _seq, s1, s2 = struct.unpack(">IIIIII", wal[:24])
        if magic not in (0x377F0682, 0x377F0683) or wps != self.page_size:
            return
        frames, off, fsz = [], 32, 24 + wps
        while off + fsz <= len(wal):
            pgno, dbsize, fs1, fs2 = struct.unpack(">IIII", wal[off:off + 16])
            if fs1 != s1 or fs2 != s2 or pgno == 0:
                break
            frames.append((pgno, dbsize, wal[off + 24: off + fsz]))
            off += fsz
        last_commit = max((i for i, f in enumerate(frames) if f[1] != 0), default=-1)
        self.wal_frames = [(p, d) for p, _db, d in frames[: last_commit + 1]]

    # --- helpers ---------------------------------------------------
    def _freelist_pages(self) -> set[int]:
        first, count = struct.unpack(">II", self.data[32:40])
        seen: set[int] = set()
        trunk = first
        while trunk and trunk <= self.n_pages and trunk not in seen and len(seen) <= count + 1:
            seen.add(trunk)
            pg = self.pages[trunk]
            nxt, n = struct.unpack(">II", pg[:8])
            for i in range(min(n, (self.usable // 4) - 2)):
                leaf = struct.unpack(">I", pg[8 + 4 * i: 12 + 4 * i])[0]
                if 0 < leaf <= self.n_pages:
                    seen.add(leaf)
            trunk = nxt
        return seen

    def _effective_pages(self) -> dict[int, bytes]:
        """Main DB pages overlaid with the last committed version of each WAL page."""
        eff = dict(self.pages)
        for pgno, data in self.wal_frames:
            eff[pgno] = data
        return eff

    @staticmethod
    def _hdr_off(pgno: int) -> int:
        return 100 if pgno == 1 else 0

    def _leaf_cells(self, pg: bytes, pgno: int) -> list[tuple[int, int, list[Any]]]:
        """Live cells of a table-leaf page: (offset, rowid, values)."""
        h = self._hdr_off(pgno)
        if pg[h] != 0x0D:
            return []
        ncell = struct.unpack(">H", pg[h + 3:h + 5])[0]
        out = []
        for i in range(ncell):
            try:
                off = struct.unpack(">H", pg[h + 8 + 2 * i: h + 10 + 2 * i])[0]
                plen, p = read_varint(pg, off)
                rowid, p = read_varint(pg, p)
                if plen > self.usable - 35:       # overflow payload: skip
                    continue
                vals, _ = decode_record(pg, p, p + plen)
                out.append((off, rowid, vals))
            except (ValueError, IndexError, struct.error):
                continue
        return out

    def _load_schema(self, eff: dict[int, bytes]) -> None:
        self.tables = []
        for _off, _rid, v in self._leaf_cells(eff[1], 1):
            if (
                len(v) >= 5
                and v[0] == "table"
                and isinstance(v[4], str)
                and v[1]
                and not str(v[1]).startswith("sqlite_")
            ):
                self.tables.append(parse_create_table(v[1], int(v[3]), v[4]))
        self.leaf_table = {}
        for t in self.tables:
            self._map_leaves(eff, t.root, t.name, set())

    def _map_leaves(self, eff, pgno, name, seen):
        if pgno in seen or pgno not in eff:
            return
        seen.add(pgno)
        pg, h = eff[pgno], self._hdr_off(pgno)
        if pg[h] == 0x0D:
            self.leaf_table[pgno] = name
        elif pg[h] == 0x05:
            n = struct.unpack(">H", pg[h + 3:h + 5])[0]
            for i in range(n):
                cp = struct.unpack(">H", pg[h + 12 + 2 * i: h + 14 + 2 * i])[0]
                self._map_leaves(eff, struct.unpack(">I", pg[cp:cp + 4])[0], name, seen)
            self._map_leaves(eff, struct.unpack(">I", pg[h + 8:h + 12])[0], name, seen)

    # --- carving ---------------------------------------------------
    def _matching_tables(self, vals: list[Any]) -> list[TableInfo]:
        return [t for t in self.tables if t.matches(vals)]

    def _scan_region(self, buf: bytes, start: int, end: int) -> list[tuple[list[Any], int, int]]:
        """Generic scan for *intact* record headers inside [start, end).
        Returns (values, header_pos, end_pos); only records that fit some table's declared types."""
        out, pos = [], start
        while pos < end - 3:
            try:
                vals, endp = decode_record(buf, pos, end)
                if _printable_text(vals) and self._matching_tables(vals):
                    out.append((vals, pos, endp))
                    pos = endp
                    continue
            except (ValueError, IndexError, struct.error):
                pass
            pos += 1
        return out

    def _try_rebuilt_cell(self, buf: bytes, q: int, end: int, t: TableInfo) -> tuple[list[Any], int] | None:
        """Rebuild a cell whose first 4 bytes were overwritten (freeblock header, or a freeblock
        later absorbed into the unallocated gap).

        Original layout: [payload len][rowid][header len][type1][type2..typeN][body].
        Short cells: the 4 lost bytes are exactly the first four fields, the rest of the header is
        N-1 varints and type1 is NULL (rowid alias). Long cells: payload length takes 2 bytes, type1
        survives, the header is N varints starting with 0. Both variants are tried."""
        n = len(t.columns)
        for lost_type1 in (True, False):
            try:
                p = q + 4
                types = [0] if lost_type1 else []
                for _ in range(n - 1 if lost_type1 else n):
                    v, p = read_varint(buf, p)
                    types.append(v)
                if not lost_type1 and types[0] != 0:
                    continue
                if any(x in (10, 11) for x in types) or p > end:
                    continue
                if p + sum(serial_len(x) for x in types) > end:
                    continue
                vals, endp = decode_record_with_types(buf, p, types)
            except (ValueError, IndexError):
                continue
            if _printable_text(vals) and t.matches(vals) and all(
                (not isinstance(v, str)) or all(c.isprintable() or c in "\n\t" for c in v) for v in vals
            ):
                return vals, endp
        return None

    def _carve_region(self, buf: bytes, start: int, end: int, freeblock: bool) -> list[tuple[str | None, list[Any]]]:
        """Recover records from one unused region of a page.

        1. intact records (header untouched) via a generic scan;
        2. damaged-header cells rebuilt from the schema. A rebuilt cell is only accepted if it ends
           exactly at the region end or where the next record's cell begins - this removes almost
           all false positives from the brute-force offset search."""
        scan_from = start + 4 if freeblock else start
        intact = self._scan_region(buf, scan_from, end)
        cell_starts = [pos for _v, pos, _e in intact]
        allowed_ends = set(range(end - 3, end + 1))
        for s in cell_starts:
            allowed_ends.update(range(s - 5, s - 1))          # plen(1-2) + rowid(1-3) precede the header
        rebuilt: list[tuple[str | None, list[Any], int, int]] = []
        for t in self.tables:
            if not t.rowid_alias or len(t.columns) < 2:
                continue
            candidates = [start] if freeblock else range(start, end - 8)
            q_list = list(candidates)
            seen_q = 0
            while q_list and seen_q < 4096:
                q = q_list.pop(0)
                seen_q += 1
                hit = self._try_rebuilt_cell(buf, q, end, t)
                if not hit:
                    continue
                vals, endp = hit
                if freeblock and endp not in allowed_ends and endp + 3 < end:
                    allowed_ends.add(endp)                      # merged block: chain to the next cell
                    q_list.append(endp)                         # (next cell may start right here)
                    rebuilt.append((t.name, vals, q, endp))
                    continue
                if endp in allowed_ends or freeblock:
                    rebuilt.append((t.name, vals, q, endp))
                    if freeblock:
                        q_list.append(endp)
        # drop intact hits that overlap a rebuilt cell, and overlapping rebuilt duplicates
        spans = [(q, e) for _n, _v, q, e in rebuilt]
        out: list[tuple[str | None, list[Any]]] = []
        for vals, pos, endp in intact:
            if any(q < endp and pos < e for q, e in spans):
                continue
            cands = self._matching_tables(vals)
            out.append((cands[0].name if len(cands) == 1 else None, vals))
        used: list[tuple[int, int]] = []
        for name, vals, q, e in sorted(rebuilt, key=lambda r: r[2]):
            if any(q < ue and uq < e for uq, ue in used):
                continue
            used.append((q, e))
            out.append((name, vals))
        return out

    def _walk_freeblocks(self, pg: bytes, pgno: int):
        h = self._hdr_off(pgno)
        fb = struct.unpack(">H", pg[h + 1:h + 3])[0]
        seen = 0
        while fb and seen < 512 and fb + 4 <= len(pg):
            nxt, size = struct.unpack(">HH", pg[fb:fb + 4])
            yield fb, size
            if nxt and nxt <= fb:
                break
            fb, seen = nxt, seen + 1

    def recover(self) -> list[RecoveredRecord]:
        eff = self._effective_pages()
        self._load_schema(eff)
        by_cols: dict[int, list[TableInfo]] = {}
        for t in self.tables:
            by_cols.setdefault(len(t.columns), []).append(t)
        freelist = self._freelist_pages()
        wal_pages = {p for p, _ in self.wal_frames}

        results: list[RecoveredRecord] = []
        live_keys: set[tuple] = set()

        def mk(table, vals, rowid, deleted, origin, pgno):
            cands = [t.name for t in self._matching_tables(vals)]
            if table is None and len(cands) == 1:
                table = cands[0]
            tinfo = next((t for t in self.tables if t.name == table), None)
            return RecoveredRecord(table, vals, tinfo.columns if tinfo else [], rowid, deleted, origin, pgno, cands)

        # 1. live rows (main DB overlaid with committed WAL)
        for pgno, pg in eff.items():
            if pgno in freelist and pgno not in wal_pages:
                continue
            for _off, rid, vals in self._leaf_cells(pg, pgno):
                r = mk(self.leaf_table.get(pgno), vals, rid, False, "live", pgno)
                live_keys.add((r.table, r.key()))
                results.append(r)

        # 2. deleted: freeblocks + unallocated gaps + whole freelist pages
        for pgno, pg in eff.items():
            h = self._hdr_off(pgno)
            if pg[h] != 0x0D:
                continue
            ncell = struct.unpack(">H", pg[h + 3:h + 5])[0]
            cstart = struct.unpack(">H", pg[h + 5:h + 7])[0] or 65536
            arr_end = h + 8 + 2 * ncell
            found: list[tuple[str | None, list[Any], str]] = []
            if pgno in freelist and pgno not in wal_pages:
                for name, vals in self._carve_region(pg, h + 8, len(pg) - self.reserved, freeblock=False):
                    found.append((name, vals, "freelist"))
            else:
                for fb, size in self._walk_freeblocks(pg, pgno):
                    for name, vals in self._carve_region(pg, fb, min(fb + size, len(pg)), freeblock=True):
                        found.append((name, vals, "freeblock"))
                if cstart > arr_end:
                    for name, vals in self._carve_region(pg, arr_end, cstart, freeblock=False):
                        found.append((name, vals, "unallocated"))
            for name, vals, origin in found:
                results.append(mk(name or self.leaf_table.get(pgno), vals, None, True, origin, pgno))

        # 3. WAL history: older versions of a page holding rows that are no longer live
        last_version = {pgno: i for i, (pgno, _d) in enumerate(self.wal_frames)}
        for i, (pgno, data) in enumerate(self.wal_frames):
            if last_version[pgno] == i:
                continue
            for _off, rid, vals in self._leaf_cells(data, pgno):
                results.append(mk(self.leaf_table.get(pgno), vals, rid, True, "wal_history", pgno))

        # de-duplicate; drop "deleted" rows that are actually still live
        seen, final = set(), []
        for r in results:
            k = (r.table, r.key())
            if r.deleted and (k in live_keys or k in seen):
                continue
            seen.add(k)
            final.append(r)
        return final


def recover_deleted(db_path: str | Path, wal_path: str | Path | None = None) -> list[RecoveredRecord]:
    return [r for r in SQLiteCarver(db_path, wal_path).recover() if r.deleted]

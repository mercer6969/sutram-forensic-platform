import shutil
import sqlite3

from app.phase1_artefacts.artefacts import parse_case_directory
from app.phase1_artefacts.sqlite_recovery import SQLiteCarver


def _make(path, ids, n=40, pad=5):
    c = sqlite3.connect(path)
    c.execute("PRAGMA secure_delete=OFF")
    c.execute("create table sms(_id integer primary key, address text, date integer, body text, type integer)")
    for i in range(1, n):
        c.execute("insert into sms values(?,?,?,?,?)", (i, f"+9199{i:08d}", 1700000000000 + i, f"message number {i} hello friend " + "x" * (i * pad), 1))
    c.commit()
    c.execute(f"delete from sms where _id in ({','.join(map(str, ids))})")
    c.commit()
    c.close()


def _ids(path):
    return sorted(int(r.as_dict()["body"].split()[2]) for r in SQLiteCarver(path).recover()
                  if r.deleted and isinstance(r.as_dict().get("body"), str))


def test_recovers_scattered_and_adjacent_deletions(tmp_path):
    p = tmp_path / "a.db"
    _make(p, [5, 6, 12, 13, 14, 20, 39])
    assert _ids(p) == [5, 6, 12, 13, 14, 20, 39]


def test_no_false_positives_when_nothing_deleted(tmp_path):
    p = tmp_path / "b.db"
    _make(p, [])  # delete nothing
    assert not [r for r in SQLiteCarver(p).recover() if r.deleted]


def test_wal_history(tmp_path):
    p = tmp_path / "w.db"
    c = sqlite3.connect(p)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA wal_autocheckpoint=0")
    c.execute("create table sms(_id integer primary key, address text, date integer, body text, type integer)")
    for i in range(1, 10):
        c.execute("insert into sms values(?,?,?,?,?)", (i, f"+91{i}", i, f"wal message {i} secret", 1))
    c.commit()
    c.execute("delete from sms where _id in (3,4)")
    c.commit()
    shutil.copy(p, tmp_path / "copy.db")
    shutil.copy(str(p) + "-wal", tmp_path / "copy.db-wal")     # snapshot while WAL still holds history
    c.close()
    rec = [r for r in SQLiteCarver(tmp_path / "copy.db").recover() if r.deleted]
    assert {r.as_dict()["body"] for r in rec} == {"wal message 3 secret", "wal message 4 secret"}
    assert all(r.origin == "wal_history" for r in rec)


def test_sample_case_events(sample_case):
    events = parse_case_directory(sample_case)
    deleted = [e for e in events if e.deleted]
    assert len(deleted) == 6
    assert {e.source for e in events} == {"sms", "calls", "browser", "whatsapp"}
    assert all(e.ts.tzinfo is not None for e in events)

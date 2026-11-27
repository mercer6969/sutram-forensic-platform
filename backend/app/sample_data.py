"""Generate a synthetic Android-style evidence folder (SMS, calls, Chrome history, WhatsApp)
with deleted rows so the deployed dashboard can be demonstrated with one click.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

BASE = 1_731_000_000_000          # ms epoch, Nov 2024
MIN = 60_000


def _write_db(path: Path, ddl: str, rows: list[tuple], sql: str, delete_ids: list[int], table: str, idcol: str) -> None:
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA secure_delete=OFF")
        conn.execute(ddl)
        conn.executemany(sql, rows)
        conn.commit()
        if delete_ids:
            conn.execute(
                f"DELETE FROM {table} WHERE {idcol} IN ({','.join('?' * len(delete_ids))})",
                delete_ids,
            )
            conn.commit()
    finally:
        conn.close()


def generate_sample_evidence(out_dir: str | Path) -> Path:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    sms = [
        (i, "+919876500001", BASE + i * 17 * MIN, f"ok see you tomorrow {i}", 1 if i % 2 else 2)
        for i in range(1, 31)
    ]
    sms += [
        (31, "+919811122233", BASE + 200 * MIN + 23 * 60 * MIN, "send the otp now urgent paisa transfer to upi rahul@okaxis", 1),
        (32, "+919811122233", BASE + 200 * MIN + 23 * 60 * MIN + 5 * MIN, "bhej do jaldi account number 123456789012 bank", 1),
        (33, "+919811122233", BASE + 200 * MIN + 24 * 60 * MIN, "delete this chat, bitcoin wallet 1BoatSLRHtKNngkdXEeobR76b53LETtpyT", 1),
        (34, "+919811122233", BASE + 200 * MIN + 24 * 60 * MIN + 3 * MIN, "paise mil gaye, otp bhejo again", 1),
    ]
    _write_db(
        out_path / "mmssms.db",
        "CREATE TABLE sms(_id INTEGER PRIMARY KEY, address TEXT, date INTEGER, body TEXT, type INTEGER)",
        sms,
        "INSERT INTO sms VALUES(?,?,?,?,?)",
        [31, 33, 34],
        "sms",
        "_id",
    )

    calls = [(i, "+919876500001", BASE + i * 120 * MIN, 30 + i * 5, 1 + i % 2) for i in range(1, 12)]
    calls += [
        (12, "+919811122233", BASE + 200 * MIN + 23 * 60 * MIN + 10 * MIN, 840, 2),
        (13, "+919811122233", BASE + 200 * MIN + 24 * 60 * MIN + 20 * MIN, 95, 2),
    ]
    _write_db(
        out_path / "calllog.db",
        "CREATE TABLE calls(_id INTEGER PRIMARY KEY, number TEXT, date INTEGER, duration INTEGER, type INTEGER)",
        calls,
        "INSERT INTO calls VALUES(?,?,?,?,?)",
        [13],
        "calls",
        "_id",
    )

    def webkit(ms: int) -> int:
        return (ms + 11_644_473_600_000) * 1000

    urls = [
        (i, f"https://news.example.com/story/{i}", f"News story {i}", webkit(BASE + i * 90 * MIN))
        for i in range(1, 15)
    ]
    urls += [
        (15, "https://clients3.google.com/generate_204", "connectivitycheck", webkit(BASE + 5 * MIN)),
        (16, "https://fonts.gstatic.com/s/roboto", "", webkit(BASE + 9 * MIN)),
        (17, "https://crypto-mixer.example.net/wallet", "Mixer wallet bitcoin", webkit(BASE + 200 * MIN + 23 * 60 * MIN + 2 * MIN)),
        (18, "https://upi-refund-claim.example.org/otp", "Refund claim otp", webkit(BASE + 200 * MIN + 24 * 60 * MIN + 1 * MIN)),
    ]
    _write_db(
        out_path / "History",
        "CREATE TABLE urls(id INTEGER PRIMARY KEY, url TEXT, title TEXT, last_visit_time INTEGER)",
        urls,
        "INSERT INTO urls VALUES(?,?,?,?)",
        [18],
        "urls",
        "id",
    )

    wa = [
        (1, "919876500001@s.whatsapp.net", 0, BASE + 10 * MIN, "hi, are you free tonight?"),
        (2, "919811122233@s.whatsapp.net", 1, BASE + 200 * MIN + 23 * 60 * MIN + 7 * MIN, "done, sent 50000 to the wallet, otp is 4471"),
        (3, "919811122233@s.whatsapp.net", 0, BASE + 200 * MIN + 24 * 60 * MIN + 9 * MIN, "kyc refund ke liye password bhejo"),
    ]
    _write_db(
        out_path / "msgstore.db",
        "CREATE TABLE messages(_id INTEGER PRIMARY KEY, key_remote_jid TEXT, key_from_me INTEGER, timestamp INTEGER, data TEXT)",
        wa,
        "INSERT INTO messages VALUES(?,?,?,?,?)",
        [2],
        "messages",
        "_id",
    )
    return out_path

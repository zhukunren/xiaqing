import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import uuid
import wave
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("SOOCHOW_DATA_DIR", ROOT / "runtime"))
AUDIO = DATA / "audio"
DB = DATA / "workbench.sqlite3"
CN = timezone(timedelta(hours=8))


def now():
    return datetime.now(CN).isoformat(timespec="seconds")


@contextmanager
def connect():
    conn = sqlite3.connect(DB, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize():
    AUDIO.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS calls (
                id TEXT PRIMARY KEY, customer_key TEXT NOT NULL, name TEXT NOT NULL,
                phone TEXT NOT NULL, started TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
                duration_ms INTEGER NOT NULL DEFAULT 0, audio INTEGER NOT NULL DEFAULT 0,
                peaks TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE IF NOT EXISTS segments (
                id TEXT PRIMARY KEY, call_id TEXT NOT NULL REFERENCES calls(id), offset_ms INTEGER NOT NULL,
                role TEXT NOT NULL, text TEXT NOT NULL, origin TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS segments_call ON segments(call_id, offset_ms);
            CREATE INDEX IF NOT EXISTS customer_calls ON calls(customer_key, started);
            CREATE TABLE IF NOT EXISTS favorites (rule_id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS call_reviews (
                call_id TEXT PRIMARY KEY REFERENCES calls(id), note TEXT NOT NULL,
                followup TEXT NOT NULL, revision INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS knowledge_imports (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, source_url TEXT NOT NULL,
                original_name TEXT NOT NULL, filename TEXT NOT NULL DEFAULT '', sha256 TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'queued', phase TEXT NOT NULL DEFAULT '等待解析',
                error TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
        """)
        db.execute("INSERT OR IGNORE INTO settings VALUES ('phone_salt',?)", (secrets.token_hex(32),))
        for row in db.execute("SELECT id FROM calls WHERE status='recording'").fetchall():
            length = 0
            try:
                with wave.open(str(AUDIO / f"{row['id']}.wav")) as w:
                    length = round(w.getnframes() * 1000 / w.getframerate())
            except (OSError, EOFError, wave.Error):
                pass
            db.execute("UPDATE calls SET status='interrupted',audio=?,duration_ms=MAX(duration_ms,?) WHERE id=?",
                       (int(length > 0), length, row["id"]))
        if not db.execute("SELECT 1 FROM calls WHERE id='sample'").fetchone():
            sample = json.loads((ROOT / "sample/call.json").read_text("utf-8"))
            db.execute("INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?,?)",
                       ("sample", "sample", "陈女士", "138 **** 0618", "2026-12-01T10:26:00+08:00",
                        "sample", "complete", sample["duration_ms"], 1, json.dumps(sample["peaks"])))
            for s in sample["segments"]:
                db.execute("INSERT INTO segments VALUES (?,?,?,?,?,?)",
                           (s["id"], "sample", s["offset_ms"], s["role"], s["text"], "sample"))
        # These read-only example calls share the example customer's history.
        for record in sample_customer_data()["phone_records"]:
            inserted = db.execute("""INSERT OR IGNORE INTO calls
                (id,customer_key,name,phone,started,mode,status,duration_ms)
                VALUES(?,?,?,?,?,'sample','complete',?)""",
                (record["id"], "sample", "陈女士", "138 **** 0618", record["started"], record["duration_ms"])).rowcount
            if inserted:
                for i, segment in enumerate(record["segments"]):
                    db.execute("INSERT INTO segments VALUES (?,?,?,?,?,?)",
                               (f"{record['id']}-{i}", record["id"], segment["offset_ms"],
                                segment["role"], segment["text"], "sample"))
                db.execute("INSERT INTO call_reviews VALUES (?,?,?,1)",
                           (record["id"], record["note"], record["followup"]))


def sample_customer_data():
    return json.loads((ROOT / "sample/customer.json").read_text("utf-8"))


def customer_record(customer_key):
    """Example master data stays separate from facts extracted from conversations."""
    if customer_key != "sample":
        return None
    return {**{key: value for key, value in sample_customer_data().items() if key != "phone_records"},
            "is_demo": True}


def new_call(name, phone, mode, recording=None):
    call_id = uuid.uuid4().hex
    digits = re.sub(r"[\s()-]", "", phone).removeprefix("+86")
    if digits and not re.fullmatch(r"\d{7,15}", digits):
        raise ValueError("请输入 7 至 15 位来电号码，或留空")
    final_path = AUDIO / f"{call_id}.wav"
    try:
        with connect() as db:
            key = call_id
            if digits:
                salt = bytes.fromhex(db.execute("SELECT value FROM settings WHERE key='phone_salt'").fetchone()[0])
                key = hmac.new(salt, digits.encode(), hashlib.sha256).hexdigest()
            masked = f"{digits[:3]} **** {digits[-4:]}" if len(digits) >= 10 else f"**** {digits[-3:]}" if digits else ""
            db.execute("INSERT INTO calls(id,customer_key,name,phone,started,mode,status) VALUES(?,?,?,?,?,?,?)",
                       (call_id, key, name.strip() or "未命名客户", masked, now(), mode, "complete" if recording else "active"))
            if recording:
                path, duration_ms, peaks = recording
                db.execute("UPDATE calls SET audio=1,duration_ms=?,peaks=? WHERE id=?",
                           (duration_ms, json.dumps(peaks), call_id))
                path.replace(final_path)
    except Exception:
        if recording:
            final_path.unlink(missing_ok=True)
        raise
    return call_id


def call_row(call_id):
    with connect() as db:
        row = db.execute("""SELECT c.*,COALESCE(r.note,'') AS note,COALESCE(r.followup,'none') AS followup,
                            COALESCE(r.revision,0) AS revision FROM calls c
                            LEFT JOIN call_reviews r ON r.call_id=c.id WHERE c.id=?""", (call_id,)).fetchone()
    if not row:
        raise KeyError(call_id)
    call = dict(row)
    call["peaks"] = json.loads(call["peaks"])
    return call


def segments_for(call_id):
    with connect() as db:
        return [dict(s) for s in db.execute(
            "SELECT id,offset_ms,role,text,origin FROM segments WHERE call_id=? ORDER BY offset_ms,rowid", (call_id,))]


def append_segment(call_id, offset_ms, role, text, origin):
    segment_id = uuid.uuid4().hex
    with connect() as db:
        db.execute("INSERT INTO segments VALUES (?,?,?,?,?,?)",
                   (segment_id, call_id, offset_ms, role, text, origin))
        db.execute("UPDATE calls SET duration_ms=MAX(duration_ms,?) WHERE id=?", (offset_ms, call_id))
    return segment_id


def save_review(call_id, note, followup, revision):
    with connect() as db:
        if revision == 0:
            changed = db.execute("INSERT OR IGNORE INTO call_reviews VALUES (?,?,?,1)",
                                 (call_id, note, followup)).rowcount
        else:
            changed = db.execute("""UPDATE call_reviews SET note=?,followup=?,revision=revision+1
                                    WHERE call_id=? AND revision=?""", (note, followup, call_id, revision)).rowcount
    return bool(changed)


def summaries(customer_key=None):
    with connect() as db:
        return [dict(row) for row in db.execute("""
            SELECT c.id,c.customer_key,c.name,c.phone,c.started,c.mode,c.status,c.duration_ms,c.audio,
                   COALESCE(r.followup,'none') AS followup,COALESCE(r.note,'') AS note,COUNT(s.id) AS count FROM calls c
            LEFT JOIN call_reviews r ON r.call_id=c.id LEFT JOIN segments s ON s.call_id=c.id
            WHERE (? IS NULL OR c.customer_key=?)
            GROUP BY c.id ORDER BY c.mode='sample',c.started DESC,c.rowid DESC
        """, (customer_key, customer_key))]

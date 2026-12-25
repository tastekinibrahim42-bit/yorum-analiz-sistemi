"""Ortak yardımcılar: yol, slug, normalizasyon, SQLite şeması."""
import os
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("YOKLA_DB") or ROOT / "data_local" / "yokla.db")  # test/CI için değiştirilebilir
PBF_PATH = ROOT / ".cache" / "osm" / "turkey-latest.osm.pbf"
DATA_DIR = Path(os.environ.get("YOKLA_DATA_DIR") or ROOT / "data")

_TR = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def norm(s):
    """Türkçe uyumlu küçük harf (validate.py ve index.html ile aynı kural)."""
    return str(s).replace("İ", "i").replace("I", "ı").lower()


def fold(s):
    """Arama/eşleştirme için: küçük harf + ASCII + tek boşluk."""
    return re.sub(r"[^a-z0-9]+", " ", norm(s).translate(_TR)).strip()


def slug(s):
    return fold(s).replace(" ", "-")


SCHEMA = """
CREATE TABLE IF NOT EXISTS businesses(
 yokla_id TEXT PRIMARY KEY, source TEXT NOT NULL, source_id TEXT NOT NULL,
 name TEXT NOT NULL, name_norm TEXT NOT NULL, il TEXT, ilce TEXT, mahalle TEXT, address TEXT,
 lat REAL, lon REAL, category TEXT, osm_kind TEXT, brand TEXT, phone TEXT, website TEXT,
 opening_hours TEXT, status TEXT, rating REAL, review_count INTEGER,
 reviews_accessed INTEGER, reviews_analyzed INTEGER,
 updated_at TEXT, verified_at TEXT, reliability TEXT, row_hash TEXT,
 UNIQUE(source, source_id));
CREATE INDEX IF NOT EXISTS ix_b_il ON businesses(il, ilce);
CREATE INDEX IF NOT EXISTS ix_b_name ON businesses(name_norm);
CREATE TABLE IF NOT EXISTS runs(
 id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, started_at TEXT, finished_at TEXT,
 ok INTEGER DEFAULT 0, failed INTEGER DEFAULT 0, new_count INTEGER DEFAULT 0,
 updated_count INTEGER DEFAULT 0, duplicates INTEGER DEFAULT 0,
 reviews_accessed INTEGER DEFAULT 0, reviews_analyzed INTEGER DEFAULT 0,
 errors TEXT, remaining INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS review_queue(
 id INTEGER PRIMARY KEY AUTOINCREMENT, a_id TEXT, b_id TEXT, reason TEXT, score REAL,
 created_at TEXT, resolved INTEGER DEFAULT 0, UNIQUE(a_id, b_id));
CREATE TABLE IF NOT EXISTS progress(key TEXT PRIMARY KEY, value TEXT);
"""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;" + SCHEMA)
    return con


def job_status(con, stage, done=0, total=None, rate=None, ok=0, failed=0, pending=None, new=None, updated=None):
    """Data Center canlı ilerleme sözleşmesi: progress['job.status'] = JSON."""
    import json
    from datetime import datetime, timezone
    con.execute("INSERT OR REPLACE INTO progress VALUES('job.status', ?)", (json.dumps({
        "stage": stage, "done": done, "total": total, "rate": rate, "ok": ok, "failed": failed,
        "pending": pending, "new": new, "updated": updated, "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
        ensure_ascii=False),))
    con.commit()

#!/usr/bin/env python3
"""YOKLA ADMIN PANEL — yerel yönetim, veri hattı, kapsam denetimi ve yayın paneli.

Kullanım:  python3 admin/server.py [--port 8790] [--db YOL] [--data-dir YOL]
Ortam:     YOKLA_DB, YOKLA_DATA_DIR (argüman önceliklidir)

- Yalnız 127.0.0.1'e bağlanır. Yalnız Python standart kütüphanesi.
- Veritabanını salt-okunur açar (file:...?mode=ro). Tek DB yazması: `progress`
  tablosundaki `control.paused` ve `control.priority` anahtarları (kısa ömürlü bağlantı).
  İşletme düzeltmeleri veritabanına değil, pipeline/overrides.py aracılığıyla
  data/metadata/overrides.json dosyasına yazılır.
- Bütün değerler veritabanından/dosya sisteminden/süreçten okunur; veri yoksa null döner.
- İşler: sabit komut sözlüğünden (JOB_ARGS) alt süreç başlatır; aynı anda tek iş. İl/ilçe
  işlerinde komuta yalnız data/indexes/provinces.json içindeki slug değerleri eklenir. Çıktı
  <db klasörü>/logs/job_<UTC>_<iş>.log dosyasına, durum logs/jobs.json dosyasına yazılır.
- Yayın: validate.py geçerse `git add/commit/push`; yalnız açık onay metniyle çalışır.
"""
import argparse
import base64
import hashlib
import heapq
import http.client
import importlib
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import types
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ADMIN_DIR = Path(__file__).resolve().parent
ROOT = ADMIN_DIR.parent
DEFAULT_DB = ROOT / "data_local" / "yokla.db"
DEFAULT_DATA_DIR = ROOT / "data"
DEFAULT_PORT = 8790
BIND = "127.0.0.1"

STATIC_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}
MISSING_FIELDS = ("address", "phone", "website", "opening_hours", "ilce", "mahalle", "rating")
TEXT_FIELDS = {"address", "phone", "website", "opening_hours", "ilce", "mahalle"}
CONTROL_KEYS = ("control.paused", "control.priority")
_TR = str.maketrans("çğıöşüâîû", "cgiosuaiu")
MAX_BODY = 16 * 1024
MAX_PRIORITY = 81

# İş komutları SABİTTİR: istekten gelen hiçbir değer komut satırına eklenmez (yalnız anahtar seçilir).
JOB_ARGS = {
    "discover": ("-m", "pipeline.run", "discover"),
    "update": ("-m", "pipeline.run", "update"),
    "overture": ("-m", "pipeline.import_overture"),
    "dedupe": ("-m", "pipeline.dedupe"),
    "analyze": ("-m", "pipeline.analyze"),
    "export": ("-m", "pipeline.export"),
    "full": ("-m", "pipeline.run", "discover", "update"),
    "reviews": ("-m", "pipeline.reviews"),
    "reviews_full": ("-m", "pipeline.reviews", "--full"),
    "reviews_retry": ("-m", "pipeline.reviews", "--retry"),
    "backup": ("-m", "pipeline.backup"),
    "coverage": ("-m", "pipeline.coverage"),
    "coverage_fill": ("-m", "pipeline.coverage", "--fill"),
}
# Bölge işleri: temel işin komutuna YALNIZ beyaz listedeki (provinces.json) slug değerleri eklenir.
REGION_JOBS = {"discover_il": ("discover", ("il",)), "discover_ilce": ("discover", ("il", "ilce"))}
# Yorum Kontrol Merkezi işleri. Bu işlerde hattın yazdığı `rate` DAKİKADA işlenen yorumdur (diğerlerinde saniyede kayıt).
REVIEW_JOBS = ("reviews", "reviews_full", "reviews_retry", "analyze")
REVIEW_RESUME = {"reviews": "reviews", "reviews_full": "reviews_full", "reviews_retry": "reviews_full", "analyze": "analyze"}
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}\Z")
JOB_LABELS = {
    "discover": "Keşif: OpenStreetMap işletmeleri + yineleme ayıklama",
    "update": "Güncelleme: yorumlar + yerel analiz + dışa aktarma + doğrulama",
    "overture": "Overture Maps işletmelerini içe aktar",
    "dedupe": "Yinelenen kayıtları ayıkla",
    "analyze": "Yerel yapay zekâ ile yorum analizi",
    "export": "Yayın dosyalarını (data/) üret",
    "full": "Tam hat: keşif + güncelleme",
    "reviews": "Yorum toplama (izinli kaynaklar, artımlı)",
    "reviews_full": "Tüm yorumları tara (sayfalama)",
    "reviews_retry": "Yorum taramasını yeniden dene (baştan)",
    "backup": "Veri yedeği oluştur",
    "coverage": "Türkiye veri kapsamı denetimi",
    "coverage_fill": "Eksik verileri tamamla (kapsam denetimi kurallarıyla)",
    "discover_il": "Seçilen ili güncelle",
    "discover_ilce": "Seçilen ilçeyi güncelle",
}
JOB_LOG_RE = re.compile(r"^job_(\d{8}T\d{6}Z)_([a-z_]+)(?:-\d+)?\.log$")
LOG_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}\.log\Z")
MAX_JOB_RECORDS = 300
MAX_LOG_READ = 256 * 1024
STATUS_FRESH_S = 120  # job.status bu kadar saniyeden eskiyse "çalışan iş yok" sayılır
PUBLISH_CONFIRM = "YAYINLA"
PUBLISH_PATHS = ("data", "reviews_database.json")
BACKUP_NAME_RE = re.compile(r"^yokla_[A-Za-z0-9_-]{1,40}\.db\Z")
BIZ_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,120}\Z")
# İşletme düzeltmesinde izinli alanlar ve en çok karakter sayısı (pipeline/overrides.py ile uyumlu; daha sıkı).
EDIT_FIELDS = {"name": 150, "address": 300, "phone": 40, "website": 300, "opening_hours": 300, "category": 40}
EDIT_REQUIRED = ("name", "category")  # boş bırakılamaz; diğerlerinde boş değer "düzeltmede bu alanı boş yayınla" demektir
URL_RE = re.compile(r"^https?://[^\s<>\"'\\]+\Z")
PHONE_RE = re.compile(r"^[0-9+()./ -]{3,40}\Z")
OLLAMA_ADDR = ("127.0.0.1", 11434)
LAUNCH_AGENT = Path.home() / "Library" / "LaunchAgents" / "com.yokla.guncelle.plist"
MAP_PATH = ADMIN_DIR / "tr_provinces.json"
MAX_JSON_FILE = 32 * 1024 * 1024
LIVE_MANIFEST_URL = "https://tastekinibrahim42-bit.github.io/yorum-analiz-sistemi/data/metadata/manifest.json"


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class NoData(Exception):
    """Veritabanı ya da tablo yok: panel 'veri yok' gösterir."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------- veritabanı

def ro_connect(db_path):
    p = Path(db_path)
    if not p.is_file():
        raise NoData("db_yok")
    con = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def rw_connect(db_path):
    """Yalnız kontrol anahtarları için; var olmayan veritabanını OLUŞTURMAZ."""
    p = Path(db_path)
    if not p.is_file():
        raise ApiError(503, "db_yok", "Veritabanı bulunamadı; kontrol yazılamadı.")
    return sqlite3.connect(f"{p.resolve().as_uri()}?mode=rw", uri=True, timeout=5)


def _int(qs, key, default, lo, hi):
    try:
        v = int(qs.get(key, [default])[0])
    except (TypeError, ValueError):
        raise ApiError(400, "gecersiz_parametre", f"'{key}' tam sayı olmalı.")
    return max(lo, min(hi, v))


def _json_or_raw(text):
    """runs.note / errors: JSON ise ayrıştır, değilse ham metin (kısaltılmış)."""
    if text is None or text == "":
        return None
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return str(text)[:2000]


def _ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def api_summary(con, qs):
    r = con.execute(
        "SELECT COUNT(*) n, COUNT(DISTINCT il) iller, SUM(reviews_accessed) acc, SUM(reviews_analyzed) ana,"
        " SUM(reliability='supheli') sup, MAX(updated_at) son,"
        " SUM(CASE WHEN COALESCE(status,'') NOT IN ('yinelenen','kaynakta_yok') THEN 1 ELSE 0 END) pub"
        " FROM businesses").fetchone()
    ilce = con.execute("SELECT COUNT(*) FROM (SELECT DISTINCT il, ilce FROM businesses"
                       " WHERE ilce IS NOT NULL AND ilce<>'')").fetchone()[0]
    kuyruk = con.execute("SELECT COUNT(*) FROM review_queue WHERE COALESCE(resolved,0)=0").fetchone()[0]
    kat = con.execute("SELECT COUNT(DISTINCT category) FROM businesses"
                      " WHERE category IS NOT NULL AND category<>''").fetchone()[0]
    yorumlu = con.execute("SELECT COUNT(*) FROM businesses WHERE COALESCE(reviews_accessed,0)>0").fetchone()[0]

    def count(table):  # reviews / review_analysis tabloları eski veritabanlarında olmayabilir
        try:
            return con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        except sqlite3.OperationalError:
            return None
    return {"total_businesses": r["n"], "published_businesses": r["pub"] if r["n"] else 0, "provinces": r["iller"], "districts": ilce, "categories": kat,
            "reviews_accessed": r["acc"], "reviews_analyzed": r["ana"],
            "businesses_with_reviews": yorumlu, "businesses_without_reviews": r["n"] - yorumlu,
            "review_rows": count("reviews"), "analysis_rows": count("review_analysis"),
            "suspicious": r["sup"] or 0, "queue_open": kuyruk, "last_updated_at": r["son"]}


def api_provinces(con, qs):
    rows = con.execute("SELECT il, COUNT(*) n, COUNT(DISTINCT ilce) d, SUM(reviews_accessed) acc,"
                       " SUM(reviews_analyzed) ana FROM businesses GROUP BY il ORDER BY n DESC").fetchall()
    return {"items": [{"il": r["il"], "count": r["n"], "districts": r["d"],
                       "reviews_accessed": r["acc"], "reviews_analyzed": r["ana"]} for r in rows]}


def api_districts(con, qs):
    il = (qs.get("il", [""])[0]).strip()
    if not il or len(il) > 80:
        raise ApiError(400, "gecersiz_parametre", "'il' parametresi gerekli.")
    rows = con.execute("SELECT ilce, COUNT(*) n FROM businesses WHERE il=? GROUP BY ilce ORDER BY n DESC",
                       (il,)).fetchall()
    return {"il": il, "items": [{"ilce": r["ilce"], "count": r["n"]} for r in rows]}


def _dist(con, col):
    rows = con.execute(f"SELECT {col} k, COUNT(*) n FROM businesses GROUP BY {col} ORDER BY n DESC").fetchall()
    return {"items": [{"key": r["k"], "count": r["n"]} for r in rows]}


def api_categories(con, qs):
    return _dist(con, "category")


def api_sources(con, qs):
    return _dist(con, "source")


def api_missing(con, qs):
    parts = ["COUNT(*) n"]
    for f in MISSING_FIELDS:
        cond = f"{f} IS NULL OR TRIM({f})=''" if f in TEXT_FIELDS else f"{f} IS NULL"
        parts.append(f"SUM(CASE WHEN {cond} THEN 1 ELSE 0 END) {f}")
    r = con.execute("SELECT " + ", ".join(parts) + " FROM businesses").fetchone()
    n = r["n"]
    return {"total": n, "fields": [
        {"field": f, "missing": (r[f] or 0) if n else None,
         "ratio": round((r[f] or 0) / n, 6) if n else None} for f in MISSING_FIELDS]}


def _run_speed(row, note):
    """Yalnız kayıtlı (ölçülmüş) değerlerden hız/kalan süre; yoksa None."""
    note = note if isinstance(note, dict) else {}
    dur, dur_src = None, None
    for k in ("toplam_sn", "sn"):
        if _num(note.get(k)) and note[k] > 0:
            dur, dur_src = float(note[k]), f"note.{k}"
            break
    if dur is None:
        a, b = _ts(row["started_at"]), _ts(row["finished_at"])
        if a and b:
            try:
                d = (b - a).total_seconds()
            except TypeError:
                d = 0
            if d > 0:
                dur, dur_src = d, "bitis-baslangic"
    rate, rate_src = None, None
    if _num(note.get("isletme_sn")) and note["isletme_sn"] > 0:
        rate, rate_src = float(note["isletme_sn"]), "note.isletme_sn"
    elif dur and (row["ok"] or 0) > 0:
        rate, rate_src = row["ok"] / dur, f"ok/{dur_src}"
    rpm = None
    if dur and (row["reviews_accessed"] or 0) > 0:
        rpm = row["reviews_accessed"] / dur * 60
    eta = None
    if rate and (row["remaining"] or 0) > 0:
        eta = row["remaining"] / rate
    return {"duration_s": round(dur, 1) if dur else None, "duration_source": dur_src,
            "items_per_s": round(rate, 2) if rate else None, "rate_source": rate_src,
            "reviews_per_min": round(rpm, 1) if rpm else None,
            "eta_s": round(eta) if eta else None}


def _run_dict(r):
    note = _json_or_raw(r["note"])
    return {"id": r["id"], "kind": r["kind"], "started_at": r["started_at"], "finished_at": r["finished_at"],
            "ok": r["ok"], "failed": r["failed"], "new_count": r["new_count"],
            "updated_count": r["updated_count"], "duplicates": r["duplicates"],
            "reviews_accessed": r["reviews_accessed"], "reviews_analyzed": r["reviews_analyzed"],
            "remaining": r["remaining"], "errors": _json_or_raw(r["errors"]), "note": note,
            "speed": _run_speed(r, note)}


def api_runs(con, qs):
    limit = _int(qs, "limit", 30, 1, 200)
    total = con.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
    rows = con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return {"total": total, "items": [_run_dict(r) for r in rows]}


def api_speed(con, qs):
    """Her çalıştırma türünün son kaydından ölçülmüş hız; ölçüm yoksa alanlar null."""
    rows = con.execute("SELECT * FROM runs WHERE id IN (SELECT MAX(id) FROM runs GROUP BY kind)"
                       " ORDER BY id DESC").fetchall()
    items = []
    for r in rows:
        d = _run_dict(r)
        items.append({"run_id": d["id"], "kind": d["kind"], "started_at": d["started_at"],
                      "finished_at": d["finished_at"], "ok": d["ok"], "remaining": d["remaining"],
                      **d["speed"]})
    return {"items": items}


def api_queue(con, qs):
    page, size = _int(qs, "page", 1, 1, 10 ** 6), _int(qs, "size", 25, 1, 200)
    total = con.execute("SELECT COUNT(*) FROM review_queue WHERE COALESCE(resolved,0)=0").fetchone()[0]
    sup = con.execute("SELECT COUNT(*) FROM businesses WHERE reliability='supheli'").fetchone()[0]
    rows = con.execute(
        "SELECT q.id, q.a_id, q.b_id, q.reason, q.score, q.created_at,"
        " a.name a_name, a.il a_il, a.ilce a_ilce, b.name b_name, b.il b_il, b.ilce b_ilce"
        " FROM review_queue q LEFT JOIN businesses a ON a.yokla_id=q.a_id"
        " LEFT JOIN businesses b ON b.yokla_id=q.b_id"
        " WHERE COALESCE(q.resolved,0)=0 ORDER BY q.score DESC, q.id LIMIT ? OFFSET ?",
        (size, (page - 1) * size)).fetchall()
    return {"total": total, "page": page, "size": size, "pages": (total + size - 1) // size,
            "suspicious": sup, "items": [dict(r) for r in rows]}


def _read_control(con):
    rows = dict(con.execute("SELECT key, value FROM progress WHERE key IN (?,?)", CONTROL_KEYS).fetchall())
    pr = []
    try:
        v = json.loads(rows.get("control.priority") or "[]")
        if isinstance(v, list):
            pr = [x for x in v if isinstance(x, str)]
    except ValueError:
        pass
    raw = rows.get("control.paused")
    return {"paused": raw == "1", "paused_set": raw is not None, "priority": pr}


def api_control(con, qs):
    return _read_control(con)


def api_progress(con, qs):
    rows = con.execute("SELECT key, value FROM progress WHERE key NOT LIKE 'control.%' ORDER BY key"
                       " LIMIT 200").fetchall()
    return {"items": [{"key": r["key"], "value": (r["value"] or "")[:500]} for r in rows]}


def fold(s):
    """Arama için: Türkçe uyumlu küçük harf + ASCII + tek boşluk (pipeline.common.fold ile aynı kural)."""
    s = str(s).replace("İ", "i").replace("I", "ı").lower().translate(_TR)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def api_business_search(con, qs):
    q = qs.get("q", [""])[0].strip()
    il = qs.get("il", [""])[0].strip()
    if len(q) < 2 or len(q) > 80 or len(il) > 80:
        raise ApiError(400, "gecersiz_parametre", "'q' 2-80 karakter olmalı.")
    fq = fold(q)
    if len(fq) < 2 and not BIZ_ID_RE.match(q):
        raise ApiError(400, "gecersiz_parametre", "Arama metni en az iki harf ya da rakam içermeli.")
    where, args = "(name_norm LIKE ? OR yokla_id = ?)", ["%" + fq + "%" if len(fq) >= 2 else "\x00", q]
    if il:
        where += " AND il = ?"
        args.append(il)
    rows = con.execute(
        "SELECT yokla_id, name, il, ilce, category, address, status FROM businesses WHERE " + where
        + " ORDER BY (yokla_id = ?) DESC, length(name), name LIMIT 30", [*args, q]).fetchall()
    return {"q": q, "il": il or None, "limit": 30, "items": [dict(r) for r in rows]}


GET_API = {"/api/business/search": api_business_search, "/api/summary": api_summary, "/api/provinces": api_provinces, "/api/districts": api_districts,
           "/api/categories": api_categories, "/api/sources": api_sources, "/api/missing": api_missing,
           "/api/runs": api_runs, "/api/speed": api_speed, "/api/queue": api_queue,
           "/api/control": api_control, "/api/progress": api_progress}
CACHED = {"/api/summary", "/api/provinces", "/api/districts", "/api/categories", "/api/sources", "/api/missing"}


# ---------------------------------------------------------------- depolama

def _file_size(p):
    try:
        return p.stat().st_size
    except OSError:
        return None


def storage_info(db_path, data_dir):
    db = Path(db_path)
    out = {"db": {"path": str(db), "exists": db.is_file(), "size": _file_size(db) if db.is_file() else None,
                  "wal_size": _file_size(Path(str(db) + "-wal")), "shm_size": _file_size(Path(str(db) + "-shm"))}}
    d = Path(data_dir)
    info = {"path": str(d), "exists": d.is_dir(), "total_size": None, "file_count": None, "largest": []}
    if d.is_dir():
        total, count, files = 0, 0, []
        for base, _dirs, names in os.walk(d):
            for n in names:
                fp = os.path.join(base, n)
                try:
                    if os.path.islink(fp):
                        continue
                    s = os.path.getsize(fp)
                except OSError:
                    continue
                total += s
                count += 1
                files.append((s, fp))
        top = heapq.nlargest(5, files)
        info.update(total_size=total, file_count=count,
                    largest=[{"path": os.path.relpath(fp, d), "size": s} for s, fp in top])
    out["data"] = info
    return out


# ---------------------------------------------------------------- kontrol yazma

def _write_control(db_path, key, value):
    assert key in CONTROL_KEYS
    con = rw_connect(db_path)
    try:
        con.execute("INSERT INTO progress(key, value) VALUES(?, ?)"
                    " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        con.commit()
    except sqlite3.OperationalError as e:
        if "no such table" in str(e):
            raise ApiError(503, "tablo_yok", "progress tablosu yok; kontrol yazılamadı.")
        raise ApiError(503, "db_mesgul", "Veritabanı meşgul; yeniden deneyin.")
    finally:
        con.close()


def post_pause(app, body):
    if set(body) != {"paused"} or not isinstance(body["paused"], bool):
        raise ApiError(400, "gecersiz_girdi", "Gövde {\"paused\": true|false} olmalı.")
    _write_control(app.db_path, "control.paused", "1" if body["paused"] else "0")


def post_priority(app, body):
    pr = body.get("provinces")
    if set(body) != {"provinces"} or not isinstance(pr, list) or len(pr) > MAX_PRIORITY \
            or not all(isinstance(x, str) and 0 < len(x) <= 80 for x in pr):
        raise ApiError(400, "gecersiz_girdi", "Gövde {\"provinces\": [il adı, ...]} olmalı.")
    if len(set(pr)) != len(pr):
        raise ApiError(400, "gecersiz_girdi", "Aynı il birden fazla kez verilemez.")
    if pr:
        try:
            con = ro_connect(app.db_path)
        except NoData:
            raise ApiError(503, "db_yok", "Veritabanı bulunamadı; il adı doğrulanamadı.")
        try:
            ph = ",".join("?" * len(pr))
            known = {r[0] for r in con.execute(
                f"SELECT DISTINCT il FROM businesses WHERE il IN ({ph})", pr)}
        except sqlite3.OperationalError:
            raise ApiError(503, "tablo_yok", "businesses tablosu yok; il adı doğrulanamadı.")
        finally:
            con.close()
        bad = [x for x in pr if x not in known]
        if bad:
            raise ApiError(400, "bilinmeyen_il", "Veritabanında olmayan il: " + ", ".join(bad))
    _write_control(app.db_path, "control.priority", json.dumps(pr, ensure_ascii=False))


# ---------------------------------------------------------------- işler (alt süreç)

def _utcnow():
    return datetime.now(timezone.utc)


def _iso(dt=None):
    return (dt or _utcnow()).isoformat(timespec="seconds")


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def default_python(root):
    venv = Path(root) / ".venv" / "bin" / "python"
    return str(venv) if venv.is_file() else sys.executable


def default_job_commands(root):
    py = default_python(root)
    return {k: [py, *args] for k, args in JOB_ARGS.items()}


def run_cmd(argv, cwd, timeout=600):
    """Kabuksuz (shell=False) komut çalıştırır → (çıkış kodu, birleşik çıktı)."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}
    try:
        p = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout, env=env)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or b"").decode("utf-8", "replace") + f"\n[zaman aşımı: {timeout} sn]"
    except OSError as e:
        return 127, f"komut çalıştırılamadı: {e}"


class JobManager:
    """Aynı anda tek alt süreç. Komutlar sabit sözlükten gelir; durum logs/jobs.json'da tutulur."""

    def __init__(self, root, logs_dir, commands):
        self.root, self.logs_dir, self.commands = Path(root), Path(logs_dir), commands
        self.state_path = self.logs_dir / "jobs.json"
        self._lock = threading.RLock()
        self._proc, self._rec_id = None, None

    # -- kalıcı durum
    def _load(self):
        try:
            v = json.loads(self.state_path.read_text(encoding="utf-8"))
            return [x for x in v.get("jobs", []) if isinstance(x, dict) and isinstance(x.get("id"), str)]
        except (OSError, ValueError, AttributeError):
            return []

    def _save(self, jobs):
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"jobs": jobs[-MAX_JOB_RECORDS:]}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.state_path)

    def _update(self, rec_id, **fields):
        jobs = self._load()
        for j in jobs:
            if j["id"] == rec_id:
                j.update(fields)
                self._save(jobs)
                return j
        return None

    def _append_log(self, name, text):
        try:
            with open(self.logs_dir / name, "a", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            pass

    # -- süreç
    def _finalize(self):
        """Biten alt sürecin çıkış kodunu kaydeder (kilit altında, yinelenebilir)."""
        with self._lock:
            if self._proc is None:
                return
            code = self._proc.poll()
            if code is None:
                return
            rec_id, self._proc, self._rec_id = self._rec_id, None, None
            cur = next((j for j in self._load() if j["id"] == rec_id), {})
            state = "stopped" if cur.get("stop_requested") else "finished"
            now = _iso()
            rec = self._update(rec_id, finished_at=now, exit_code=code, state=state)
            if rec:
                self._append_log(rec["log"], f"# bitiş: {now} | çıkış kodu: {code} | durum: {state}\n")

    def _watch(self, proc):
        proc.wait()
        self._finalize()

    @staticmethod
    def _pid_matches(rec):
        """Panel yeniden başladıysa: kayıtlı pid hâlâ AYNI komutu mu çalıştırıyor?"""
        pid, args = rec.get("pid"), rec.get("args")
        if not isinstance(pid, int) or pid <= 1 or not args:
            return False
        try:
            os.kill(pid, 0)
            out = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True,
                                 timeout=5).stdout.decode("utf-8", "replace")
        except (OSError, subprocess.SubprocessError):
            return False
        return args in out

    def running(self):
        """Çalışan işin kaydı ya da None."""
        with self._lock:
            self._finalize()
            jobs = self._load()
            if self._proc is not None:
                rec = next((j for j in jobs if j["id"] == self._rec_id), None)
                return dict(rec, orphan=False) if rec else None
            found, dirty = None, False
            for j in jobs:
                if j.get("state") != "running":
                    continue
                if found is None and self._pid_matches(j):
                    found = dict(j, orphan=True)  # önceki panel oturumundan süren iş
                else:
                    j.update(state="lost", finished_at=None, exit_code=None)
                    dirty = True
            if dirty:
                self._save(jobs)
            return found

    def start(self, job, base=None, extra=(), params=None):
        """`base`/`extra`/`params` yalnız sunucunun kendi beyaz liste denetiminden gelir (bkz. post_job_start)."""
        argv = self.commands.get(base or job) if isinstance(job, str) else None
        if not argv:
            raise ApiError(400, "gecersiz_is", "Bilinmeyen iş. Geçerli işler: " + ", ".join(self.commands))
        argv = [*argv, *extra]
        with self._lock:
            cur = self.running()
            if cur:
                raise ApiError(409, "is_calisiyor", f"Zaten çalışan bir iş var: {cur['job']} (pid {cur['pid']}).")
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            now = _utcnow()
            stem = f"job_{now.strftime('%Y%m%dT%H%M%SZ')}_{job}"
            name, n = stem + ".log", 1
            while (self.logs_dir / name).exists():
                n += 1
                name = f"{stem}-{n}.log"
            argv = [str(a) for a in argv]
            try:
                with open(self.logs_dir / name, "ab") as f:
                    f.write(f"# YOKLA ADMIN PANEL işi: {job} | başlangıç: {_iso(now)}\n# komut: {' '.join(argv)}\n"
                            .encode("utf-8"))
                    f.flush()
                    proc = subprocess.Popen(argv, cwd=str(self.root), stdin=subprocess.DEVNULL, stdout=f,
                                            stderr=subprocess.STDOUT, start_new_session=True,
                                            env={**os.environ, "PYTHONUNBUFFERED": "1"})
            except OSError as e:
                raise ApiError(500, "baslatilamadi", f"İş başlatılamadı: {e}")
            rec = {"id": name[:-4], "job": job, "log": name, "pid": proc.pid, "args": " ".join(argv[1:]),
                   "started_at": _iso(now), "finished_at": None, "exit_code": None, "state": "running",
                   "stop_requested": False}
            if params:
                rec["params"] = dict(params)
            jobs = self._load()
            jobs.append(rec)
            self._save(jobs)
            self._proc, self._rec_id = proc, rec["id"]
            threading.Thread(target=self._watch, args=(proc,), daemon=True).start()
            return rec

    def stop(self):
        """Yalnız bu panelin başlattığı sürece (ve kendi süreç grubuna) SIGTERM gönderir."""
        with self._lock:
            cur = self.running()
            if not cur:
                raise ApiError(409, "calisan_is_yok", "Panelin başlattığı çalışan bir iş yok.")
            pid = cur["pid"]
            self._update(cur["id"], stop_requested=True)
            try:
                if os.getpgid(pid) == pid:  # start_new_session ile açtığımız grup
                    os.killpg(pid, signal.SIGTERM)
                else:
                    os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            except OSError as e:
                raise ApiError(500, "durdurulamadi", f"SIGTERM gönderilemedi: {e}")
            self._append_log(cur["log"], f"# {_iso()} panelden durdurma istendi (SIGTERM)\n")
            return cur

    def history(self, limit=50):
        with self._lock:
            self.running()  # biten/kaybolan kayıtları güncelle
            jobs = self._load()
        known = {j.get("log") for j in jobs}
        extra = []
        try:
            for p in self.logs_dir.iterdir():
                m = JOB_LOG_RE.match(p.name)
                if m and p.name not in known and p.is_file():
                    t = m.group(1)
                    extra.append({"id": p.name[:-4], "job": m.group(2), "log": p.name, "pid": None,
                                  "started_at": f"{t[:4]}-{t[4:6]}-{t[6:8]}T{t[9:11]}:{t[11:13]}:{t[13:15]}+00:00",
                                  "finished_at": None, "exit_code": None, "state": "unknown"})
        except OSError:
            pass
        # aynı saniyede başlayan işlerde kayıt sırası korunur (en son eklenen en üstte)
        ranked = sorted(enumerate(extra + jobs), key=lambda x: (str(x[1].get("started_at")), x[0]), reverse=True)
        out = [j for _i, j in ranked][:limit]
        for j in out:
            a, b = _ts(j.get("started_at")), _ts(j.get("finished_at"))
            j["duration_s"] = round((b - a).total_seconds(), 1) if a and b else None
            j.pop("args", None)
        return out


def read_job_status(db_path):
    """progress['job.status'] (hat yazar, panel yalnız okur). Yoksa/bozuksa None."""
    try:
        con = ro_connect(db_path)
    except NoData:
        return None
    try:
        row = con.execute("SELECT value FROM progress WHERE key='job.status'").fetchone()
    except sqlite3.Error:
        return None
    finally:
        con.close()
    try:
        v = json.loads(row[0]) if row and row[0] else None
    except ValueError:
        return None
    if not isinstance(v, dict):
        return None

    def whole(k):
        x = v.get(k)
        return int(x) if _num(x) is not None and x >= 0 else None
    return {"stage": str(v.get("stage"))[:200] if v.get("stage") is not None else None,
            "done": whole("done"), "total": whole("total"), "rate": _num(v.get("rate")),
            "ok": whole("ok"), "failed": whole("failed"), "pending": whole("pending"),
            "new": whole("new"), "updated": whole("updated"),
            "updated_at": str(v.get("updated_at"))[:40] if v.get("updated_at") else None}


def _module_exists(root, argv):
    """`-m paket.modül` biçimindeki komutta modül dosyası var mı? (bilinmiyorsa None)"""
    if "-m" not in argv or argv.index("-m") + 1 >= len(argv):
        return None
    rel = Path(*str(argv[argv.index("-m") + 1]).split("."))
    return (Path(root) / rel).with_suffix(".py").is_file() or (Path(root) / rel / "__main__.py").is_file()


def _module_file(root, argv):
    rel = Path(*str(argv[argv.index("-m") + 1]).split("."))
    f = (Path(root) / rel).with_suffix(".py")
    return f if f.is_file() else Path(root) / rel / "__main__.py"


def _job_ready(root, argv):
    """(hazır mı, neden). Modül dosyası yoksa ya da komuttaki `--seçenek` modül kaynağında geçmiyorsa hazır değildir.
    `-m` içermeyen komutlar (testlerdeki sahte komutlar) denetlenemez; hazır sayılır."""
    exists = _module_exists(root, argv)
    if exists is None:
        return True, None
    name = str(argv[argv.index("-m") + 1])
    if not exists:
        return False, f"Modül henüz yok: {name}"
    try:
        src = _module_file(root, argv).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False, f"Modül okunamadı: {name}"
    for flag in (str(a) for a in argv if str(a).startswith("--")):
        if not re.search(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", src):
            return False, f"{name} modülü {flag} seçeneğini henüz desteklemiyor"
    return True, None


def _require_ready(app, argv):
    ready, reason = _job_ready(app.root, argv)
    if not ready:
        raise ApiError(503, "modul_hazir_degil", reason + "; iş başlatılmadı.")


def _job_catalog(app):
    out = []
    for k, v in app.jobs.commands.items():
        ready, reason = _job_ready(app.root, v)
        out.append({"job": k, "label": JOB_LABELS.get(k, k), "command": " ".join(map(str, v[1:])),
                    "module_exists": _module_exists(app.root, v), "ready": ready, "reason": reason, "needs": []})
    for k, (base, keys) in REGION_JOBS.items():
        v = app.jobs.commands.get(base)
        if not v:
            continue
        sample = [*v, *[x for key in keys for x in ("--" + key, f"<{key}-slug>")]]
        ready, reason = _job_ready(app.root, sample)
        if ready and load_regions(app) is None:
            ready, reason = False, "İl/ilçe listesi (data/indexes/provinces.json) okunamadı"
        out.append({"job": k, "label": JOB_LABELS.get(k, k), "command": " ".join(map(str, sample[1:])),
                    "module_exists": _module_exists(app.root, v), "ready": ready, "reason": reason,
                    "needs": list(keys)})
    return out


def app_jobs(app, qs=None):
    run = app.jobs.running()
    now = _utcnow()
    st = read_job_status(app.db_path)
    status, stale, external = None, None, False
    history = app.jobs.history()
    last_end = max((_aware(_ts(j["finished_at"])) for j in history if _ts(j.get("finished_at"))), default=None)
    if st:
        upd = _aware(_ts(st["updated_at"]))
        age = (now - upd).total_seconds() if upd else None
        st["age_s"] = round(age, 1) if age is not None else None
        d, t = st["done"], st["total"]
        st["percent"] = round(min(100.0, d / t * 100), 1) if d is not None and t else None
        # Kalan süre yalnız hattın yazdığı toplam + hız varsa hesaplanır; yoksa null.
        # Hız birimi: yorum işlerinde dakikada yorum, diğerlerinde saniyede kayıt. Panel dışı işte iş adı
        # bilinmediğinden birim aşama adından ("yorum" / "analiz") anlaşılır.
        stage = (st["stage"] or "").lower()
        review = run["job"] in REVIEW_JOBS if run else ("yorum" in stage or "analiz" in stage)
        st["rate_unit"] = "min" if review else "s"
        rate = st["rate"]
        st["eta_s"] = (round((t - d) / rate * (60 if review else 1))
                       if t and d is not None and t >= d and rate and rate > 0 else None)
        if run:
            started = _aware(_ts(run["started_at"]))
            if upd and started and (upd - started).total_seconds() >= -1:
                status = st
            else:
                stale = st
        elif (age is not None and -5 <= age <= STATUS_FRESH_S and not (t and d is not None and d >= t)
              and not (last_end and (upd - last_end).total_seconds() <= 2)):
            # Taze, tamamlanmamış ve panelin son işinden SONRA yazılmış: panel dışından
            # (terminal/cron) başlatılmış bir iş çalışıyor.
            status, external = st, True
        else:
            stale = st
    running = None
    if run:
        started = _aware(_ts(run["started_at"]))
        running = {"id": run["id"], "job": run["job"], "label": JOB_LABELS.get(run["job"], run["job"]),
                   "pid": run["pid"], "log": run["log"], "started_at": run["started_at"],
                   "elapsed_s": round((now - started).total_seconds(), 1) if started else None,
                   "orphan": run.get("orphan", False), "stop_requested": bool(run.get("stop_requested")),
                   "params": run.get("params") if isinstance(run.get("params"), dict) else None}
    paused, run_counts = None, None
    try:
        con = ro_connect(app.db_path)
        try:
            paused = _read_control(con)["paused"]
            if run:  # bu iş sırasında açılmış son `runs` satırı (varsa): yeni / güncellenen sayıları
                r = con.execute("SELECT kind, started_at, new_count, updated_count FROM runs"
                                " ORDER BY id DESC LIMIT 1").fetchone()
                a, b = (_aware(_ts(r["started_at"])) if r else None), _aware(_ts(run["started_at"]))
                if a and b and (a - b).total_seconds() >= -1:
                    run_counts = {"kind": r["kind"], "new_count": _num(r["new_count"]),
                                  "updated_count": _num(r["updated_count"])}
        finally:
            con.close()
    except (NoData, sqlite3.Error):
        pass
    return {"running": running, "status": status, "status_external": external, "status_stale": stale,
            "status_fresh_s": STATUS_FRESH_S, "paused": paused, "now": _iso(now),
            "run_counts": run_counts, "available_jobs": _job_catalog(app),
            "history": history, "logs_dir": str(app.jobs.logs_dir)}


def app_job_log(app, qs):
    name = qs.get("name", [""])[0]
    if not LOG_NAME_RE.match(name) or ".." in name:
        raise ApiError(400, "gecersiz_ad", "Geçersiz log dosyası adı.")
    tail = _int(qs, "tail", 200, 1, 2000)
    base = app.jobs.logs_dir.resolve()
    target = (base / name).resolve()
    if target.parent != base:
        raise ApiError(400, "gecersiz_ad", "Log klasörü dışına erişim engellendi.")
    if not target.is_file():
        raise ApiError(404, "bulunamadi", "Log dosyası bulunamadı.")
    size = target.stat().st_size
    with open(target, "rb") as f:
        f.seek(max(0, size - MAX_LOG_READ))
        data = f.read(MAX_LOG_READ)
    lines = data.decode("utf-8", "replace").splitlines()
    return {"name": name, "size": size, "truncated": size > MAX_LOG_READ or len(lines) > tail,
            "lines": [ln[:2000] for ln in lines[-tail:]]}


def app_errors(app, qs=None):
    """runs tablosundaki hata/başarısız alanları + sıfırdan farklı çıkış kodlu panel işleri."""
    runs, runs_available = [], False
    try:
        con = ro_connect(app.db_path)
        try:
            rows = con.execute(
                "SELECT * FROM runs WHERE COALESCE(failed,0)>0 OR"
                " (errors IS NOT NULL AND TRIM(errors) NOT IN ('','[]','{}','null')) ORDER BY id DESC LIMIT 100"
            ).fetchall()
            runs_available = True
            for r in rows:
                d = _run_dict(r)
                runs.append({k: d[k] for k in ("id", "kind", "started_at", "finished_at", "ok", "failed", "errors")})
        finally:
            con.close()
    except (NoData, sqlite3.Error):
        pass
    jobs = [j for j in app.jobs.history(200)
            if j.get("state") in ("lost", "stopped") or j.get("exit_code") not in (0, None)]
    return {"runs_available": runs_available, "runs": runs, "jobs": jobs}


# ---------------------------------------------------------------- git / yayın / canlı site

def app_git(app, qs=None):
    """Yalnız yerel git bilgisi (ağ çağrısı yok). Uzak fark, son fetch/push anındaki origin/main'e göredir."""
    root = str(app.root)

    def git(*args):
        code, out = app.runner(["git", *args], root, 20)
        return code, out.strip()
    code, top = git("rev-parse", "--show-toplevel")
    if code != 0:
        return {"available": False, "reason": "git_deposu_degil"}
    _c, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    code, last = git("log", "-1", "--format=%H%x1f%h%x1f%s%x1f%cI")
    commit = None
    if code == 0 and last.count("\x1f") == 3:
        h, short, subject, date = last.split("\x1f")
        commit = {"hash": h, "short": short, "subject": subject[:300], "date": date}
    code, st_data = git("status", "--porcelain", "--untracked-files=all", "--", *PUBLISH_PATHS)
    data_changed = len([ln for ln in st_data.splitlines() if ln.strip()]) if code == 0 else None
    code, st_all = git("status", "--porcelain", "--untracked-files=all")
    all_changed = len([ln for ln in st_all.splitlines() if ln.strip()]) if code == 0 else None
    ahead = behind = None
    code, lr = git("rev-list", "--left-right", "--count", "origin/main...HEAD")
    if code == 0 and len(lr.split()) == 2 and all(x.isdigit() for x in lr.split()):
        behind, ahead = (int(x) for x in lr.split())
    code, remote = git("remote", "get-url", "origin")
    remote = re.sub(r"//[^/@]*@", "//", remote) if code == 0 else None  # olası kimlik bilgisini gösterme
    return {"available": True, "branch": branch or None, "commit": commit, "data_changed": data_changed,
            "all_changed": all_changed, "ahead": ahead, "behind": behind, "remote": remote,
            "publish_paths": list(PUBLISH_PATHS)}


def post_publish(app, body):
    if not set(body) <= {"confirm", "message"} or body.get("confirm") != PUBLISH_CONFIRM:
        raise ApiError(400, "onay_gerekli", f"Yayın için gövdede \"confirm\": \"{PUBLISH_CONFIRM}\" gerekli.")
    msg = body.get("message", "")
    if not isinstance(msg, str) or len(msg) > 200 or any(ord(c) < 32 or ord(c) == 127 for c in msg):
        raise ApiError(400, "gecersiz_girdi", "Commit iletisi tek satır ve en çok 200 karakter olmalı.")
    msg = msg.strip() or f"YOKLA veri güncellemesi {_iso()}"
    if msg.startswith("-"):
        raise ApiError(400, "gecersiz_girdi", "Commit iletisi '-' ile başlayamaz.")
    if app.jobs.running():
        raise ApiError(409, "is_calisiyor", "Çalışan bir iş varken yayın yapılamaz; işin bitmesini bekleyin.")
    if not app.publish_lock.acquire(blocking=False):
        raise ApiError(409, "yayin_suruyor", "Başka bir yayın işlemi sürüyor.")
    try:
        root, steps = str(app.root), []
        log_name = f"publish_{_utcnow().strftime('%Y%m%dT%H%M%SZ')}.log"
        app.jobs.logs_dir.mkdir(parents=True, exist_ok=True)
        app.jobs._append_log(log_name, f"# YOKLA ADMIN PANEL yayını | başlangıç: {_iso()}\n")

        def step(name, argv, timeout=900):
            code, out = app.runner(argv, root, timeout)
            steps.append({"name": name, "command": " ".join(argv), "code": code, "output": out[-4000:]})
            app.jobs._append_log(log_name, f"\n$ {' '.join(argv)}\n{out}\n# çıkış kodu: {code}\n")
            return code, out

        res = {"ok": False, "validated": False, "committed": False, "pushed": False, "stopped_at": None,
               "reason": None, "steps": steps, "log": log_name}

        def fail(name, reason):
            res.update(stopped_at=name, reason=reason)
            app.jobs._append_log(log_name, f"# DURDU: {name}: {reason}\n")
            return res

        code, out = step("dal", ["git", "rev-parse", "--abbrev-ref", "HEAD"])
        if code != 0 or out.strip() != "main":
            return fail("dal", "Geçerli dal 'main' değil; yayın yapılmadı.")
        code, _o = step("dogrulama", [sys.executable, "validate.py"])
        if code != 0:
            return fail("dogrulama", "Doğrulama başarısız; hiçbir şey commit edilmedi ve gönderilmedi.")
        res["validated"] = True
        code, _o = step("ekle", ["git", "add", "--", *PUBLISH_PATHS])
        if code != 0:
            return fail("ekle", "git add başarısız.")
        code, _o = step("fark", ["git", "diff", "--cached", "--quiet", "--", *PUBLISH_PATHS])
        if code == 1:
            code, _o = step("commit", ["git", "commit", "-m", msg, "--", *PUBLISH_PATHS])
            if code != 0:
                return fail("commit", "git commit başarısız.")
            res["committed"] = True
        elif code != 0:
            return fail("fark", "git diff başarısız.")
        code, _o = step("gonder", ["git", "push", "origin", "main"])
        if code != 0:
            return fail("gonder", "git push başarısız (ağ ya da kimlik doğrulama).")
        res.update(ok=True, pushed=True)
        app.jobs._append_log(log_name, f"# TAMAM: {_iso()}\n")
        return res
    finally:
        app.publish_lock.release()


def fetch_json(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "yokla-datacenter/4.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(8 * 1024 * 1024).decode("utf-8"))


def _manifest_brief(m):
    if not isinstance(m, dict):
        return None
    t = m.get("totals") if isinstance(m.get("totals"), dict) else {}
    cats, srcs = m.get("categories"), m.get("sources")
    return {"version": m.get("version") if isinstance(m.get("version"), str) else None,
            "generated_at": m.get("generated_at") if isinstance(m.get("generated_at"), str) else None,
            "totals": {k: _num(t.get(k)) for k in sorted(t) if isinstance(k, str)},
            "categories": len(cats) if isinstance(cats, list) else None,
            "sources": [{"key": str(s.get("key")), "count": _num(s.get("count"))}
                        for s in srcs if isinstance(s, dict)] if isinstance(srcs, list) else None}


def app_live(app, qs):
    local, local_error = None, None
    path = app.data_dir / "metadata" / "manifest.json"
    try:
        local = _manifest_brief(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        local_error = "manifest_yok"
    except (OSError, ValueError):
        local_error = "manifest_okunamadi"
    out = {"local": local, "local_error": local_error, "url": app.live_url, "checked": False,
           "live": None, "live_error": None, "match": None, "same_build": None, "diff": [], "checked_at": None}
    if qs.get("check", [""])[0] != "1":
        return out
    out.update(checked=True, checked_at=_iso())
    try:
        out["live"] = _manifest_brief(app.live_fetch(app.live_url, 10))
        if out["live"] is None:
            out["live_error"] = "Canlı manifest beklenen biçimde değil."
    except Exception as e:  # ağ, HTTP, JSON: hepsi kullanıcıya açıkça bildirilir
        out["live_error"] = f"{type(e).__name__}: {str(e)[:300]}"
        if getattr(e, "code", None) == 404:
            out["live_error"] = "Canlı sitede manifest dosyası yok (HTTP 404): bu veri sürümü henüz yayınlanmamış."
    if local and out["live"]:
        lt, vt = local["totals"], out["live"]["totals"]
        keys = sorted(set(lt) | set(vt))
        rows = [{"key": k, "local": lt.get(k), "live": vt.get(k)} for k in keys]
        if "categories" not in keys:  # manifestte toplam olarak yoksa: kategori listesinin uzunluğu
            rows.append({"key": "categories", "local": local["categories"], "live": out["live"]["categories"]})
        out["diff"] = rows
        out["match"] = all(r["local"] == r["live"] for r in rows)
        out["same_build"] = local["generated_at"] == out["live"]["generated_at"]
    return out


def post_job_start(app, body):
    job = body.get("job")
    if isinstance(job, str) and job in REGION_JOBS:
        base, keys = REGION_JOBS[job]
        if set(body) != {"job", *keys}:
            raise ApiError(400, "gecersiz_girdi", "Gövde {\"job\", " + ", ".join(f'"{k}"' for k in keys) + "} olmalı.")
        regions = load_regions(app)
        if regions is None:
            raise ApiError(503, "bolge_listesi_yok", "İl/ilçe listesi (data/indexes/provinces.json) okunamadı.")
        il = regions.get(body["il"]) if isinstance(body["il"], str) else None
        if il is None:
            raise ApiError(400, "bilinmeyen_il", "İl, yayınlanan il listesinde yok.")
        # Komuta istekteki metin değil, beyaz listedeki (dosyadan okunan) değer eklenir.
        extra, params = ["--il", il["slug"]], {"il": il["slug"]}
        if "ilce" in keys:
            ilce = next((k for k in il["districts"] if isinstance(body["ilce"], str) and k == body["ilce"]), None)
            if ilce is None:
                raise ApiError(400, "bilinmeyen_ilce", "İlçe, seçilen ilin ilçe listesinde yok.")
            extra += ["--ilce", ilce]
            params["ilce"] = ilce
        argv = app.jobs.commands.get(base)
        if argv:
            _require_ready(app, [*argv, *extra])
        app.jobs.start(job, base=base, extra=extra, params=params)
    else:
        if set(body) != {"job"}:
            raise ApiError(400, "gecersiz_girdi", "Gövde {\"job\": \"...\"} olmalı.")
        argv = app.jobs.commands.get(job) if isinstance(job, str) else None
        if argv:
            _require_ready(app, argv)
        app.jobs.start(job)
    return {"ok": True, **app_jobs(app)}


def post_job_stop(app, body):
    if body:
        raise ApiError(400, "gecersiz_girdi", "Gövde boş bir JSON nesnesi olmalı.")
    app.jobs.stop()
    return {"ok": True, **app_jobs(app)}


# ---------------------------------------------------------------- bölge listesi / yedekler / durum / kapsam / harita

def load_regions(app):
    """data/indexes/provinces.json → {il_slug: {slug, name, districts: {ilce_slug: ad}}}; okunamazsa None.
    Bölge işlerinin BEYAZ LİSTESİDİR: komut satırına yalnız buradaki slug değerleri girebilir."""
    doc, _err = app.json_file(app.data_dir / "indexes" / "provinces.json")
    items = doc.get("provinces") if isinstance(doc, dict) else doc
    if not isinstance(items, list):
        return None
    out = {}
    for p in items:
        if not isinstance(p, dict) or not isinstance(p.get("slug"), str) or not SLUG_RE.match(p["slug"]):
            continue
        ds = {}
        for d in p.get("districts") if isinstance(p.get("districts"), list) else []:
            if isinstance(d, dict) and isinstance(d.get("slug"), str) and SLUG_RE.match(d["slug"]):
                ds[d["slug"]] = str(d.get("name") or d["slug"])[:80]
        out[p["slug"]] = {"slug": p["slug"], "name": str(p.get("name") or p["slug"])[:80], "districts": ds}
    return out or None


def app_regions(app, qs=None):
    regions = load_regions(app)
    if regions is None:
        return {"available": False, "reason": "il_listesi_yok", "items": []}
    return {"available": True, "items": [
        {"slug": r["slug"], "name": r["name"],
         "districts": [{"slug": k, "name": v} for k, v in r["districts"].items()]} for r in regions.values()]}


def app_backups(app, qs=None):
    """Yedek klasöründeki `yokla_<UTC>.db` dosyaları (yalnız liste; panel yedek silmez)."""
    items = []
    try:
        for p in app.backups_dir.iterdir():
            if BACKUP_NAME_RE.match(p.name) and p.is_file() and not p.is_symlink():
                st = p.stat()
                items.append({"name": p.name, "size": st.st_size,
                              "modified_at": _iso(datetime.fromtimestamp(st.st_mtime, timezone.utc))})
    except OSError:
        return {"available": False, "dir": str(app.backups_dir), "items": [], "total_size": None}
    items.sort(key=lambda x: x["name"], reverse=True)
    return {"available": True, "dir": str(app.backups_dir), "items": items[:200], "count": len(items),
            "total_size": sum(i["size"] for i in items)}


def probe_ollama(timeout=2.0):
    """Yalnız 127.0.0.1:11434; en çok `timeout` saniye. Dış ağa çıkmaz."""
    c = http.client.HTTPConnection(OLLAMA_ADDR[0], OLLAMA_ADDR[1], timeout=timeout)
    try:
        c.request("GET", "/api/version")
        r = c.getresponse()
        raw = r.read(4096)
        version = None
        try:
            v = json.loads(raw.decode("utf-8")).get("version")
            version = v[:40] if isinstance(v, str) else None
        except (ValueError, AttributeError):
            pass
        return {"reachable": r.status == 200, "version": version}
    except (OSError, http.client.HTTPException):
        return {"reachable": False, "version": None}
    finally:
        c.close()


def _when(v):
    """Geçerli bir ISO zamanıysa metni, değilse None."""
    return v[:40] if isinstance(v, str) and _ts(v) else None


def _latest(pairs):
    """[(zaman metni, etiket)] içinden en yenisi → (metin, etiket) ya da None."""
    best = None
    for at, tag in pairs:
        t = _aware(_ts(at)) if at else None
        if t and (best is None or t > best[0]):
            best = (t, at, tag)
    return (best[1], best[2]) if best else None


def app_overview(app, qs=None):
    """Genel kontrol merkezi: son başarılı güncelleme, güncelleme geçmişi ve sistem durumu.
    Tarihler yalnız hattın yazdığı dosyalardan (manifest.json `updates`, status.json, history.json) okunur."""
    meta = app.data_dir / "metadata"
    manifest, _e = app.json_file(meta / "manifest.json")
    status, _e = app.json_file(meta / "status.json")
    hist, hist_err = app.json_file(meta / "history.json")
    manifest = manifest if isinstance(manifest, dict) else {}
    status = status if isinstance(status, dict) else {}
    upd_m = manifest.get("updates") if isinstance(manifest.get("updates"), dict) else {}
    upd_s = status.get("last_success") if isinstance(status.get("last_success"), dict) else {}
    updates = {k: _when(upd_m.get(k)) or _when(upd_s.get(k)) for k in ("businesses", "reviews", "analysis", "published")}
    history = []
    for h in hist if isinstance(hist, list) else []:
        if not isinstance(h, dict):
            continue
        note = h.get("note") if h.get("note") not in (None, "") else h.get("error")
        history.append({"at": _when(h.get("at")), "kind": str(h.get("kind"))[:40] if h.get("kind") is not None else None,
                        "ok": h.get("ok") if isinstance(h.get("ok"), bool) else None,
                        "new": _num(h.get("new")), "updated": _num(h.get("updated")), "failed": _num(h.get("failed")),
                        "note": (note if isinstance(note, str) else json.dumps(note, ensure_ascii=False))[:300]
                        if note not in (None, "") else None})
        if len(history) >= 100:
            break
    last = _latest([(v, k) for k, v in updates.items()]) or _latest(
        [(h["at"], h["kind"]) for h in history if h["ok"] is True])
    att = status.get("last_attempt") if isinstance(status.get("last_attempt"), dict) else None
    jobs = app_jobs(app)
    errors = [(h["at"], {"source": "history.json", "kind": h["kind"], "detail": h["note"]})
              for h in history if h["ok"] is False]
    for j in jobs["history"]:
        if j.get("state") == "lost" or (j.get("state") == "finished" and j.get("exit_code") not in (0, None)):
            errors.append((j.get("finished_at") or j.get("started_at"),
                           {"source": "panel işi", "kind": j.get("job"),
                            "detail": f"çıkış kodu {j.get('exit_code')}" if j.get("exit_code") is not None
                            else "sonuç bilinmiyor", "log": j.get("log")}))
    err = _latest(errors)
    state = ("running" if jobs["running"] else "external" if jobs["status_external"]
             else "paused" if jobs["paused"] else "idle")
    return {"updates": updates, "manifest_generated_at": _when(manifest.get("generated_at")),
            "last_success": {"at": last[0], "kind": last[1]} if last else None,
            "last_attempt": {"at": _when(att.get("at")), "kind": str(att.get("kind"))[:40],
                             "ok": att.get("ok") if isinstance(att.get("ok"), bool) else None,
                             "error": str(att["error"])[:300] if att.get("error") else None} if att else None,
            "history": history, "history_available": hist_err is None,
            "last_error": dict(err[1], at=err[0]) if err else None,
            "system": {"state": state, "running": jobs["running"], "paused": jobs["paused"],
                       "stage": jobs["status"]["stage"] if jobs["status"] else None,
                       "ollama": app.ollama(), "ollama_address": "%s:%d" % OLLAMA_ADDR,
                       "scheduler": {"installed": app.launch_agent.is_file(), "path": str(app.launch_agent)}},
            "now": jobs["now"]}


def app_reviews(app, qs=None):
    """Yorum Kontrol Merkezi: pipeline.reviews'un yazdığı özet (aynen aktarılır) + düğme durumları.
    Panel sayı üretmez; düğme durumları yalnız özet dosyası, iş geçmişi ve Ollama denetiminden türetilir."""
    doc, err = app.json_file(app.reviews_path)
    ok = not err and isinstance(doc, dict)
    last = next((j for j in app.jobs.history(200) if j.get("job") in REVIEW_JOBS), None)
    last_job = None
    if last:
        failed = last.get("state") == "lost" or (last.get("state") == "finished" and last.get("exit_code") not in (0, None))
        last_job = {"job": last["job"], "state": last.get("state"), "exit_code": last.get("exit_code"),
                    "started_at": last.get("started_at"), "finished_at": last.get("finished_at"), "failed": failed,
                    "resume_job": REVIEW_RESUME[last["job"]]}
    none = "Henüz yorum taraması yapılmadı" if (err == "dosya_yok") else "Yorum özeti okunamadı"

    def action(enabled, reason):
        return {"enabled": bool(enabled), "reason": None if enabled else reason}
    if not ok:
        actions = {k: action(False, none) for k in ("full", "resume", "retry", "analyze")}
    else:
        fq = doc.get("failed_queries")
        collect_failed = bool(last_job and last_job["failed"] and last_job["job"] != "analyze")
        pending = _num(doc.get("reviews_pending"))
        ollama = app.ollama()
        actions = {
            "full": action(True, None),
            "resume": action(last_job is not None, "Panelden başlatılmış bir yorum işi yok"),
            "retry": action((isinstance(fq, list) and len(fq) > 0) or collect_failed,
                            "Kayıtlı başarısız sorgu yok ve son yorum işi hatayla bitmedi"),
            "analyze": (action(False, "Analiz bekleyen yorum sayısı özet dosyasında yok") if pending is None
                        else action(False, "Analiz bekleyen yorum yok") if pending <= 0
                        else action(ollama.get("reachable") is True,
                                    "Ollama erişilemiyor (%s:%d); analiz yapılamaz" % OLLAMA_ADDR)),
        }
    return {"available": ok, "reason": None if ok else (err or "dosya_bozuk"), "path": str(app.reviews_path),
            "data": doc if ok else None, "last_job": last_job, "actions": actions}


def app_coverage(app, qs=None):
    """Kapsam denetimi çıktısı (pipeline.coverage üretir). Panel bu dosyayı yalnız OKUR:
    yüzde hesaplamaz, eksik alanı doldurmaz."""
    doc, err = app.json_file(app.coverage_path)
    if err or not isinstance(doc, dict):
        return {"available": False, "reason": err or "dosya_bozuk", "path": str(app.coverage_path), "data": None}
    return {"available": True, "reason": None, "path": str(app.coverage_path), "data": doc}


def app_map(app, qs=None):
    """İl sınırları (admin/build_map.py çıktısı). Kaynak: © OpenStreetMap katkıcıları (ODbL)."""
    doc, err = app.json_file(app.map_path)
    ok = isinstance(doc, dict) and isinstance(doc.get("viewBox"), str) and isinstance(doc.get("provinces"), list)
    if err or not ok:
        return {"available": False, "reason": err or "dosya_bozuk"}
    provs = [{"slug": p["slug"], "name": str(p.get("name") or p["slug"])[:80], "d": p["d"]} for p in doc["provinces"]
             if isinstance(p, dict) and isinstance(p.get("slug"), str) and SLUG_RE.match(p["slug"])
             and isinstance(p.get("d"), str) and re.fullmatch(r"[MLZ0-9.,\- ]+", p["d"])]
    vb = doc["viewBox"] if re.fullmatch(r"[0-9. ]{7,60}", doc["viewBox"]) else None
    if not provs or not vb:
        return {"available": False, "reason": "dosya_bozuk"}
    return {"available": True, "viewBox": vb, "provinces": provs,
            "attribution": "İl sınırları © OpenStreetMap katkıcıları (ODbL)"}


# ---------------------------------------------------------------- işletme düzeltmeleri (overrides)

def load_overrides(app):
    """pipeline/overrides.py modülünü proje kökünden yükler (yoksa 503). Modül kendi paket adı altında
    ayrı yüklenir; düzeltme dosyası panelin veri klasörüne (`--data-dir`) yazılır."""
    pkg_dir = app.root / "pipeline"
    path = pkg_dir / "overrides.py"
    if not path.is_file():
        raise ApiError(503, "modul_yok", "İşletme düzenleme modülü (pipeline/overrides.py) henüz yok; kayıt yapılmadı.")
    alias = "_yokla_panel_" + hashlib.sha1(str(pkg_dir.resolve()).encode("utf-8")).hexdigest()[:12]
    sig = path.stat().st_mtime_ns
    with app._lock:
        try:
            if getattr(sys.modules.get(alias), "_sig", None) != sig:
                for k in [k for k in sys.modules if k == alias or k.startswith(alias + ".")]:
                    del sys.modules[k]
                pkg = types.ModuleType(alias)
                pkg.__path__ = [str(pkg_dir)]
                pkg._sig = sig
                sys.modules[alias] = pkg
            mod = importlib.import_module(alias + ".overrides")
        except Exception as e:
            sys.modules.pop(alias, None)
            raise ApiError(503, "modul_yuklenemedi", f"pipeline/overrides.py yüklenemedi: {type(e).__name__}")
        if not callable(getattr(mod, "set_override", None)) or not callable(getattr(mod, "get_override", None)):
            raise ApiError(503, "modul_uyumsuz", "pipeline/overrides.py içinde set_override/get_override yok.")
        common = getattr(mod, "common", None)
        if common is not None and hasattr(common, "DATA_DIR"):
            common.DATA_DIR = app.data_dir
        return mod


def _categories(app):
    """Manifest'teki kategori listesi [{key,label}] ya da None."""
    m, _e = app.json_file(app.data_dir / "metadata" / "manifest.json")
    cats = m.get("categories") if isinstance(m, dict) else None
    if not isinstance(cats, list):
        return None
    out = [{"key": c["key"], "label": str(c.get("label") or c["key"])[:80]} for c in cats
           if isinstance(c, dict) and isinstance(c.get("key"), str) and 0 < len(c["key"]) <= 40]
    return out or None


BIZ_COLS = ("yokla_id", "source", "name", "il", "ilce", "mahalle", "address", "phone", "website",
            "opening_hours", "category", "status", "reliability", "updated_at")


def _business_row(app, yokla_id):
    try:
        con = ro_connect(app.db_path)
    except NoData:
        raise ApiError(503, "db_yok", "Veritabanı bulunamadı.")
    try:
        row = con.execute(f"SELECT {', '.join(BIZ_COLS)} FROM businesses WHERE yokla_id = ?", (yokla_id,)).fetchone()
    except sqlite3.OperationalError:
        raise ApiError(503, "tablo_yok", "businesses tablosu okunamadı.")
    finally:
        con.close()
    if row is None:
        raise ApiError(404, "bulunamadi", "Bu kimlikle bir işletme yok.")
    return dict(row)


def app_business(app, qs):
    yokla_id = qs.get("id", [""])[0]
    if not BIZ_ID_RE.match(yokla_id):
        raise ApiError(400, "gecersiz_parametre", "Geçersiz işletme kimliği.")
    biz = _business_row(app, yokla_id)
    override, editable, reason = None, True, None
    try:
        override = load_overrides(app).get_override(yokla_id)
    except ApiError as e:
        editable, reason = False, e.message
    except Exception as e:
        editable, reason = False, f"Kayıtlı düzeltmeler okunamadı: {type(e).__name__}"
    return {"business": biz, "override": override if isinstance(override, dict) else None, "editable": editable,
            "edit_reason": reason, "categories": _categories(app),
            "fields": [{"name": k, "max": v, "required": k in EDIT_REQUIRED} for k, v in EDIT_FIELDS.items()]}


def post_business_edit(app, body):
    """Düzeltmeyi doğrular ve pipeline.overrides.set_override ile kaydeder. Veritabanına YAZMAZ."""
    yokla_id, fields = body.get("id"), body.get("fields")
    if set(body) != {"id", "fields"} or not isinstance(yokla_id, str) or not BIZ_ID_RE.match(yokla_id):
        raise ApiError(400, "gecersiz_girdi", "Gövde {\"id\": \"...\", \"fields\": {...}} olmalı.")
    if not isinstance(fields, dict) or not fields or len(fields) > len(EDIT_FIELDS):
        raise ApiError(400, "gecersiz_girdi", "'fields' en az bir alan içermeli.")
    clean = {}
    for k, v in fields.items():
        if k not in EDIT_FIELDS:
            raise ApiError(400, "izinsiz_alan", f"Düzenlenemeyen alan: {str(k)[:40]}")
        if not isinstance(v, str):
            raise ApiError(400, "gecersiz_deger", f"{k}: değer metin olmalı.")
        if len(v) > 2000 or any(ord(c) < 32 or 127 <= ord(c) < 160 or c in "\u2028\u2029\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
                                for c in v):
            raise ApiError(400, "gecersiz_deger", f"{k}: kontrol karakteri ya da satır sonu içeremez.")
        v = v.strip()
        if len(v) > EDIT_FIELDS[k]:
            raise ApiError(400, "gecersiz_deger", f"{k}: en çok {EDIT_FIELDS[k]} karakter olabilir.")
        if not v:
            if k in EDIT_REQUIRED:
                raise ApiError(400, "gecersiz_deger", f"{k}: boş bırakılamaz.")
        elif k == "website" and not (URL_RE.match(v) and urlsplit(v).hostname):
            raise ApiError(400, "gecersiz_deger", "website: http:// ya da https:// ile başlayan geçerli bir adres olmalı.")
        elif k == "phone" and not PHONE_RE.match(v):
            raise ApiError(400, "gecersiz_deger", "phone: yalnız rakam, boşluk ve + ( ) - . / içerebilir.")
        elif k == "category":
            cats = _categories(app)
            if cats is None:
                raise ApiError(503, "kategori_listesi_yok", "Kategori listesi (manifest.json) okunamadı; kategori doğrulanamadı.")
            if v not in {c["key"] for c in cats}:
                raise ApiError(400, "gecersiz_deger", "category: yayınlanan kategori anahtarlarından biri olmalı.")
        clean[k] = v
    _business_row(app, yokla_id)  # kayıt yoksa 404
    mod = load_overrides(app)
    try:
        rec = mod.set_override(yokla_id, clean)
    except ValueError as e:
        raise ApiError(400, "gecersiz_deger", f"Düzeltme reddedildi: {str(e)[:200]}")
    except OSError as e:
        raise ApiError(500, "yazilamadi", f"Düzeltme dosyası yazılamadı: {type(e).__name__}")
    return {"ok": True, "id": yokla_id, "override": rec if isinstance(rec, dict) else None,
            "note": "Düzeltme kaydedildi. Siteye yansıması için \"Web sitesini güncelle\" işini çalıştırıp yayınlayın."}


APP_GET = {"/api/jobs": app_jobs, "/api/jobs/log": app_job_log, "/api/errors": app_errors,
           "/api/git": app_git, "/api/live": app_live, "/api/regions": app_regions, "/api/backups": app_backups,
           "/api/overview": app_overview, "/api/coverage": app_coverage, "/api/reviews": app_reviews, "/api/map": app_map,
           "/api/business": app_business}

POST_API = {"/api/control/pause": post_pause, "/api/control/priority": post_priority,
            "/api/jobs/start": post_job_start, "/api/jobs/stop": post_job_stop, "/api/publish": post_publish,
            "/api/business/edit": post_business_edit}


# ---------------------------------------------------------------- HTTP

class App:
    def __init__(self, db_path, data_dir, cache_ttl=30.0, root=None, logs_dir=None, job_commands=None,
                 runner=None, live_fetch=None, ollama_probe=None, launch_agent=None, map_path=None):
        self.db_path, self.data_dir, self.cache_ttl = Path(db_path), Path(data_dir), cache_ttl
        self._cache, self._lock = {}, threading.Lock()
        self.root = Path(root or ROOT)
        # Loglar veritabanının yanında tutulur (varsayılan: data_local/logs; git'e girmez).
        self.jobs = JobManager(self.root, logs_dir or self.db_path.parent / "logs",
                               job_commands or default_job_commands(self.root))
        self.runner = runner or run_cmd
        self.live_fetch = live_fetch or fetch_json
        self.live_url = LIVE_MANIFEST_URL
        self.publish_lock = threading.Lock()
        self.ollama_probe = ollama_probe or probe_ollama
        self.launch_agent = Path(launch_agent or LAUNCH_AGENT)
        self.map_path = Path(map_path or MAP_PATH)
        self.coverage_path = self.db_path.parent / "coverage" / "coverage.json"
        self.backups_dir = self.db_path.parent / "backups"
        self.reviews_path = self.db_path.parent / "reviews" / "summary.json"
        self._files, self._ollama = {}, None

    def json_file(self, path):
        """JSON dosyasını okur (değişmediyse bellekten). → (veri, hata kodu)."""
        path = Path(path)
        try:
            st = path.stat()
        except OSError:
            return None, "dosya_yok"
        key, sig = str(path), (st.st_mtime_ns, st.st_size)
        with self._lock:
            hit = self._files.get(key)
        if hit and hit[0] == sig:
            return hit[1], None
        if st.st_size > MAX_JSON_FILE:
            return None, "dosya_cok_buyuk"
        try:
            val = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None, "dosya_bozuk"
        with self._lock:
            self._files[key] = (sig, val)
        return val, None

    def ollama(self):
        now = time.monotonic()
        if self._ollama and now - self._ollama[0] < 10:
            return self._ollama[1]
        val = self.ollama_probe()
        self._ollama = (now, val)
        return val

    def cached(self, key, fn):
        if self.cache_ttl <= 0:
            return fn()
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(key)
            if hit and now - hit[0] < self.cache_ttl:
                return hit[1]
        val = fn()
        with self._lock:
            if len(self._cache) > 500:
                self._cache.clear()
            self._cache[key] = (time.monotonic(), val)
        return val

    def invalidate(self):
        with self._lock:
            self._cache.clear()


def _csp(html):
    """Satır içi <script>/<style> bloklarına yalnız özet (hash) ile izin ver."""
    def hashes(tag):
        return " ".join("'sha256-" + base64.b64encode(hashlib.sha256(m.encode()).digest()).decode() + "'"
                        for m in re.findall(rf"<{tag}>(.*?)</{tag}>", html, re.S))
    return ("default-src 'none'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; "
            f"frame-ancestors 'none'; script-src {hashes('script') or chr(39) + 'none' + chr(39)}; "
            f"style-src {hashes('style') or chr(39) + 'none' + chr(39)}")


class Handler(BaseHTTPRequestHandler):
    server_version = "YoklaDataCenter/4"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if not getattr(self.server, "quiet", False):
            super().log_message(fmt, *args)

    # -- yardımcılar
    def _allowed_hosts(self):
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _send(self, status, body, ctype, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _error(self, status, code, message):
        self._json(status, {"error": code, "message": message})

    def _host_ok(self):
        # DNS rebinding'e karşı: Host yalnız 127.0.0.1/localhost + kendi portumuz olabilir.
        if self.headers.get("Host", "") in self._allowed_hosts():
            return True
        self.close_connection = True
        self._error(403, "host_reddedildi", "Yalnız 127.0.0.1/localhost üzerinden erişilebilir.")
        return False

    # -- GET
    def do_GET(self):
        if not self._host_ok():
            return
        u = urlsplit(self.path)
        if u.path.startswith("/api/"):
            return self._api_get(u.path, parse_qs(u.query, keep_blank_values=True))
        self._static(u.path)

    do_HEAD = do_GET

    def _api_get(self, path, qs):
        app = self.server.app
        try:
            if path == "/api/storage":
                return self._json(200, app.cached("storage", lambda: storage_info(app.db_path, app.data_dir)))
            if path in APP_GET:
                return self._json(200, APP_GET[path](app, qs))
            fn = GET_API.get(path)
            if not fn:
                return self._error(404, "bulunamadi", "Böyle bir uç yok.")

            def run():
                try:
                    con = ro_connect(app.db_path)
                except NoData as e:
                    return {"available": False, "reason": e.reason}
                try:
                    return {"available": True, **fn(con, qs)}
                except sqlite3.OperationalError as e:
                    if "no such table" in str(e) or "no such column" in str(e):
                        return {"available": False, "reason": "tablo_yok"}
                    raise
                finally:
                    con.close()

            key = path + "?" + json.dumps(sorted(qs.items()))
            self._json(200, app.cached(key, run) if path in CACHED else run())
        except ApiError as e:
            self._error(e.status, e.code, e.message)
        except sqlite3.Error:
            self._error(503, "db_hatasi", "Veritabanı okunamadı (meşgul ya da bozuk); yeniden deneyin.")
        except Exception as e:  # beklenmeyen hata: bağlantıyı düşürmek yerine açıkça bildir
            self._error(500, "sunucu_hatasi", f"Beklenmeyen hata: {type(e).__name__}")

    def _static(self, raw_path):
        path = unquote(raw_path)
        if path in ("", "/"):
            path = "/index.html"
        if "\x00" in path or "\\" in path:
            return self._error(403, "yasak", "Geçersiz yol.")
        if path == "/favicon.ico":  # tarayıcının kendiliğinden istediği simge: içerik yok (konsol hatası üretmesin)
            return self._send(204, b"", "image/x-icon")
        base = ADMIN_DIR.resolve()
        try:
            target = (base / path.lstrip("/")).resolve()
            target.relative_to(base)
        except (ValueError, OSError):
            return self._error(403, "yasak", "Dizin dışına erişim engellendi.")
        ctype = STATIC_TYPES.get(target.suffix.lower())
        if not ctype or not target.is_file():
            return self._error(404, "bulunamadi", "Dosya bulunamadı.")
        data = target.read_bytes()
        extra = {"Content-Security-Policy": _csp(data.decode("utf-8", "replace"))} \
            if target.suffix.lower() == ".html" else {"Content-Security-Policy": "default-src 'none'"}
        self._send(200, data, ctype, extra)

    # -- POST (kontrol, iş başlat/durdur, yayın)
    def do_POST(self):
        self.close_connection = True  # gövde okunmadan reddedilen isteklerde bağlantı kirlenmesin
        if not self._host_ok():
            return
        port = self.server.server_address[1]
        if self.headers.get("Origin") not in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}:
            return self._error(403, "origin_reddedildi", "Origin başlığı bu panele ait değil.")
        path = urlsplit(self.path).path
        fn = POST_API.get(path)
        if not fn:
            return self._error(404, "bulunamadi", "Böyle bir uç yok.")
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            return self._error(415, "icerik_turu", "Content-Type application/json olmalı.")
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._error(411, "uzunluk_gerekli", "Content-Length gerekli.")
        if length < 0 or length > MAX_BODY:
            return self._error(413, "cok_buyuk", "Gövde çok büyük.")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            return self._error(400, "gecersiz_json", "Gövde bir JSON nesnesi olmalı.")
        app = self.server.app
        try:
            result = fn(app, body)
            if result is not None:
                app.invalidate()
                return self._json(200, result)
            con = ro_connect(app.db_path)
            try:
                state = _read_control(con)
            finally:
                con.close()
            self._json(200, {"ok": True, **state})
        except ApiError as e:
            self._error(e.status, e.code, e.message)
        except (sqlite3.Error, NoData):
            self._error(503, "db_hatasi", "Veritabanına yazılamadı; yeniden deneyin.")
        except Exception as e:
            self._error(500, "sunucu_hatasi", f"Beklenmeyen hata: {type(e).__name__}")

    def _method_not_allowed(self):
        self.close_connection = True
        self._send(405, b'{"error":"yontem_yok"}', "application/json; charset=utf-8", {"Allow": "GET, HEAD, POST"})

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _method_not_allowed


def make_server(port=DEFAULT_PORT, db_path=None, data_dir=None, cache_ttl=30.0, quiet=False, root=None,
                logs_dir=None, job_commands=None, runner=None, live_fetch=None, **app_kw):
    """Sunucuyu oluşturur (başlatmaz). port=0 → boş port. Her zaman 127.0.0.1."""
    db_path = db_path or os.environ.get("YOKLA_DB") or DEFAULT_DB
    data_dir = data_dir or os.environ.get("YOKLA_DATA_DIR") or DEFAULT_DATA_DIR
    srv = ThreadingHTTPServer((BIND, port), Handler)
    srv.daemon_threads = True
    srv.app = App(db_path, data_dir, cache_ttl, root=root, logs_dir=logs_dir, job_commands=job_commands,
                  runner=runner, live_fetch=live_fetch, **app_kw)
    srv.quiet = quiet
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description="YOKLA ADMIN PANEL (yalnız 127.0.0.1)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--db", default=None, help="SQLite yolu (varsayılan: YOKLA_DB ya da data_local/yokla.db)")
    ap.add_argument("--data-dir", default=None, help="Yayın verisi klasörü (varsayılan: YOKLA_DATA_DIR ya da data/)")
    a = ap.parse_args(argv)
    if a.port == 8765:
        ap.error("8765 portu başka bir uygulamaya ait; farklı bir port seçin.")
    srv = make_server(a.port, a.db, a.data_dir)
    print(f"YOKLA ADMIN PANEL: http://{BIND}:{srv.server_address[1]}/  (DB: {srv.app.db_path})", flush=True)
    print("Yalnız bu bilgisayardan erişilir. Durdurmak için Ctrl+C (çalışan iş varsa arka planda sürer).", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()

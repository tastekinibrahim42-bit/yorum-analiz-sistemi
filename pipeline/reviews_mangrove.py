"""Mangrove Reviews (CC BY 4.0, açık API) adaptörü: Türkiye kutusundaki yorumları çeker, yalnız YOKLA'daki
gerçek bir işletmeyle güvenle eşleşenleri kaydeder (≤100 m ve ad benzerliği ≥0.85). Eşleşmeyen yorum atılmaz,
'eslesmedi' olarak sayılır ama işletmeye bağlanmaz. Tek toplu istek; işletme başına istek yok.
Kullanım: .venv/bin/python -m pipeline.reviews_mangrove
"""
import gzip
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from difflib import SequenceMatcher

from .common import connect, fold
from .dedupe import meters

URL = "https://api.mangrove.reviews/geo?xmin=25.6&ymin=35.8&xmax=44.9&ymax=42.2"
SCHEMA = """CREATE TABLE IF NOT EXISTS reviews(
 review_id TEXT PRIMARY KEY, source TEXT, yokla_id TEXT, rating INTEGER, text TEXT, text_hash TEXT,
 author TEXT, created_at TEXT, url TEXT, license TEXT, fetched_at TEXT, match_m REAL, match_score REAL);
CREATE INDEX IF NOT EXISTS ix_r_biz ON reviews(yokla_id);"""
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "yokla-pipeline/4.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
        return json.loads(gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body)


def parse_sub(sub):
    m = re.match(r"geo:(-?[\d.]+),(-?[\d.]+)\?(.*)$", sub or "")
    if not m:
        return None
    q = urllib.parse.parse_qs(m.group(3)).get("q", [""])[0]
    return float(m.group(1)), float(m.group(2)), q


def match(con, lat, lon, name):
    d = 0.0015
    best = None
    for yid, nn, blat, blon in con.execute(
            "SELECT yokla_id,name_norm,lat,lon FROM businesses WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ? "
            "AND COALESCE(status,'') NOT IN ('yinelenen','kaynakta_yok')", (lat - d, lat + d, lon - d, lon + d)):
        dist = meters(lat, lon, blat, blon)
        score = SequenceMatcher(None, fold(name), nn).ratio()
        if dist <= 100 and score >= 0.85 and (best is None or (score, -dist) > (best[2], -best[1])):
            best = (yid, dist, score)
    return best


def run():
    t0, con = time.time(), connect()
    con.executescript(SCHEMA)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        data = fetch()
    except OSError as e:
        con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,failed,errors,note) VALUES('reviews',?,?,0,1,?,?)",
                    (now, now, json.dumps([f"mangrove: {type(e).__name__}"]), "kaynak hatası; veri güncellenmedi"))
        con.commit()
        raise SystemExit(f"Mangrove erişim hatası: {type(e).__name__} (veri güncellenmedi)")
    seen = {r[0] for r in con.execute("SELECT review_id FROM reviews")}
    stats = {"gelen": 0, "konumsuz": 0, "eslesmedi": 0, "eslesen": 0, "yeni": 0, "metinli": 0}
    for rv in data.get("reviews", []):
        p = rv.get("payload") or {}
        stats["gelen"] += 1
        geo = parse_sub(p.get("sub"))
        if not geo or not geo[2]:
            stats["konumsuz"] += 1
            continue
        m = match(con, *geo)
        if not m:
            stats["eslesmedi"] += 1
            continue
        stats["eslesen"] += 1
        text = CTRL.sub("", (p.get("opinion") or "").strip())[:2000] or None
        stats["metinli"] += bool(text)
        rid = rv["signature"]
        if rid in seen:
            continue
        rating = p.get("rating")
        con.execute("INSERT INTO reviews VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            rid, "mangrove", m[0], rating if isinstance(rating, int) and 0 <= rating <= 100 else None, text,
            hashlib.sha1(text.encode()).hexdigest() if text else None,
            ((p.get("metadata") or {}).get("nickname") or None),
            datetime.fromtimestamp(p["iat"], timezone.utc).date().isoformat() if isinstance(p.get("iat"), int) else None,
            "https://mangrove.reviews/list?signature=" + urllib.parse.quote(rid), "CC BY 4.0", now,
            round(m[1], 1), round(m[2], 3)))
        stats["yeni"] += 1
    con.execute("UPDATE businesses SET reviews_accessed=(SELECT COUNT(*) FROM reviews r WHERE r.yokla_id=businesses.yokla_id)"
                " WHERE yokla_id IN (SELECT yokla_id FROM reviews)")
    stats["sn"] = round(time.time() - t0, 1)
    con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,new_count,reviews_accessed,note) VALUES('reviews',?,?,?,?,?,?)",
                (now, datetime.now(timezone.utc).isoformat(timespec="seconds"), stats["eslesen"], stats["yeni"],
                 stats["eslesen"], json.dumps(stats)))
    con.commit()
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    run()

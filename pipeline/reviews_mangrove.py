"""Mangrove Reviews (CC BY 4.0, açık API) adaptörü.

İki kip:
  bbox (varsayılan): Türkiye sınır kutusundaki bütün konumlu yorumlar tek istekle gelir (günlük artımlı denetim).
  full             : dünya genelindeki bütün yorumlar sayfalama ile çekilir (limit=1000 + offset, istekler arası 1 sn);
                     web sitesi adresine yazılmış yorumlar ve kötüye kullanım bildirimleri de değerlendirilir.
                     Kesilirse kaldığı sayfadan sürer (`.cache/mangrove/harvest.jsonl` + progress 'mangrove.harvest').

Eşleştirme (şubeler karışmasın diye en katıdan gevşeğe, yalnız biri):
  1. osm_id      : yorumun taşıdığı OpenStreetMap kimliği YOKLA'daki kaydın kimliğiyle aynı.
  2. konum+ad    : ≤100 m ve ad benzerliği ≥0,85; birden çok aday varsa en benzer, eşitse en yakın olan.
Web sitesi adresine yazılmış yorumlar BAĞLANMAZ: 25.12.2026 ölçümünde alan adı eşleşen 8 yorumun 8'i de yanlıştı
(küresel marka ya da platform sitesi hakkındaki yorum, o adresi yazmış yerel işletmeye düşüyordu).
Eşleşmeyen yorum işletmeye bağlanmaz; nedeni sayılır. Kişisel alanlardan yalnız yazarın kendi seçtiği takma ad
(CC BY atfı için) saklanır; yaş, cinsiyet, ad-soyad ve açık anahtar SAKLANMAZ (anahtarın yalnız kısa özeti, yineleme denetimi için).
Kullanım: .venv/bin/python -m pipeline.reviews_mangrove [--full]
"""
import gzip
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from difflib import SequenceMatcher

from . import common
from .common import connect, fold, job_status
from .dedupe import meters

API = "https://api.mangrove.reviews"
BBOX = (35.8, 25.6, 42.2, 44.9)  # güney, batı, kuzey, doğu
URL = f"{API}/geo?xmin={BBOX[1]}&ymin={BBOX[0]}&xmax={BBOX[3]}&ymax={BBOX[2]}"
PAGE, PAUSE_S, UA = 1000, 1.0, "yokla-pipeline/4.1 (+https://github.com/tastekinibrahim42-bit/yorum-analiz-sistemi)"
SCHEMA = """CREATE TABLE IF NOT EXISTS reviews(
 review_id TEXT PRIMARY KEY, source TEXT, yokla_id TEXT, rating INTEGER, text TEXT, text_hash TEXT,
 author TEXT, created_at TEXT, url TEXT, license TEXT, fetched_at TEXT, match_m REAL, match_score REAL);
CREATE INDEX IF NOT EXISTS ix_r_biz ON reviews(yokla_id);
CREATE TABLE IF NOT EXISTS review_scan(
 yokla_id TEXT, source TEXT, scanned_at TEXT, found INTEGER, PRIMARY KEY(yokla_id, source)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS review_unmatched(
 review_id TEXT PRIMARY KEY, source TEXT, reason TEXT, name TEXT, lat REAL, lon REAL, seen_at TEXT);"""
EXTRA_COLS = {"lang": "TEXT", "issuer_hash": "TEXT", "match_rule": "TEXT", "hidden": "INTEGER DEFAULT 0"}
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
PUBLISHABLE = "COALESCE(status,'') NOT IN ('yinelenen','kaynakta_yok')"


def ensure_schema(con):
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(reviews)")}
    for c, t in EXTRA_COLS.items():
        if c not in have:
            con.execute(f"ALTER TABLE reviews ADD COLUMN {c} {t}")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=120) as r:
        body = r.read()
        return json.loads(gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body)


def fetch():
    return get(URL)


def harvest_all(con):
    """Bütün yorumları sayfa sayfa çeker; kesilirse kaldığı sayfadan sürer. Dönen: (yorum listesi, istek sayısı)."""
    d = common.ROOT / ".cache" / "mangrove"
    d.mkdir(parents=True, exist_ok=True)
    part = d / "harvest.jsonl"
    st = con.execute("SELECT value FROM progress WHERE key='mangrove.harvest'").fetchone()
    st = json.loads(st[0]) if st else None
    if not st or not part.exists() or time.time() - st["t"] > 6 * 3600:
        st = {"t": time.time(), "offset": 0}
        part.write_text("")
    reqs, t0 = 0, time.time()
    while True:
        rv = get(f"{API}/reviews?limit={PAGE}&offset={st['offset']}")["reviews"]
        reqs += 1
        with part.open("a", encoding="utf-8") as f:
            for x in rv:
                f.write(json.dumps(x) + "\n")
        st["offset"] += len(rv)
        con.execute("INSERT OR REPLACE INTO progress VALUES('mangrove.harvest', ?)", (json.dumps(st),))
        job_status(con, "Mangrove: yorumlar çekiliyor (sayfalama)", st["offset"], None,
                   round(st["offset"] / max(time.time() - t0, 0.1) * 60))
        if len(rv) < PAGE:
            break
        time.sleep(PAUSE_S)
    seen, out = set(), []
    for line in part.read_text(encoding="utf-8").split("\n"):  # splitlines() yorum içindeki U+2028 vb.'de de böler
        if not line:
            continue
        x = json.loads(line)
        if x["signature"] not in seen:
            seen.add(x["signature"])
            out.append(x)
    part.replace(d / "all.jsonl")
    con.execute("DELETE FROM progress WHERE key='mangrove.harvest'")
    con.commit()
    return out, reqs


def parse_sub(sub):
    m = re.match(r"geo:(-?[\d.]+),(-?[\d.]+)\?(.*)$", sub or "")
    if not m:
        return None
    q = urllib.parse.parse_qs(m.group(3)).get("q", [""])[0]
    return float(m.group(1)), float(m.group(2)), q


def host_of(url):
    h = re.sub(r"^https?://", "", (url or "").strip().lower()).split("/")[0].split("?")[0].split("#")[0].split(":")[0]
    return h[4:] if h.startswith("www.") else h


def osm_key(v):
    """Mangrove 'node/123' ya da 'way/456/7' → YOKLA kimliği 'osm-n123' / 'osm-w456'."""
    m = re.match(r"^(node|way|relation)/(\d+)", v or "")
    return f"osm-{m.group(1)[0]}{m.group(2)}" if m else None


def match(con, lat, lon, name):
    d = 0.0015
    best = None
    for yid, nn, blat, blon in con.execute(
            "SELECT yokla_id,name_norm,lat,lon FROM businesses WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ? "
            f"AND {PUBLISHABLE}", (lat - d, lat + d, lon - d, lon + d)):
        dist = meters(lat, lon, blat, blon)
        score = SequenceMatcher(None, fold(name), nn).ratio()
        if dist <= 100 and score >= 0.85 and (best is None or (score, -dist) > (best[2], -best[1])):
            best = (yid, dist, score)
    return best


def run(full=False):
    t0, con = time.time(), connect()
    ensure_schema(con)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    job_status(con, "Mangrove: yorumlar isteniyor")
    try:
        data, reqs = harvest_all(con) if full else (fetch().get("reviews", []), 1)
    except (OSError, ValueError, KeyError) as e:  # ağ, HTTP ya da bozuk yanıt: mevcut veri korunur, tarih değişmez
        con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,failed,errors,note) VALUES('reviews',?,?,0,1,?,?)",
                    (now, datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     json.dumps([f"mangrove: {type(e).__name__}: {str(e)[:120]}"]), "kaynak hatası; veri güncellenmedi"))
        job_status(con, "Mangrove: kaynak hatası, veri korundu", failed=1)
        con.commit()
        raise SystemExit(f"Mangrove erişim hatası: {type(e).__name__} (veri güncellenmedi)")
    seen = {r[0] for r in con.execute("SELECT review_id FROM reviews")}
    known = {r[0] for r in con.execute(f"SELECT yokla_id FROM businesses WHERE source='osm' AND {PUBLISHABLE}")}
    reported = {p["sub"].rsplit(":", 1)[-1] for x in data for p in [x.get("payload") or {}]
                if p.get("action") == "report_abuse" and str(p.get("sub", "")).startswith("urn:maresi:")}
    stats = {"kip": "full" if full else "bbox", "istek": reqs, "gelen": 0, "kapsam_disi": 0, "konumsuz": 0, "eslesmedi": 0,
             "eslesen": 0, "yeni": 0, "metinli": 0, "kural": {"osm_id": 0, "konum_ad": 0}, "bildirilen": 0, "web_baglanmadi": 0}
    con.execute("DELETE FROM review_unmatched WHERE source='mangrove'")
    for rv in sorted(data, key=lambda x: (x.get("payload") or {}).get("iat") or 0):
        p = rv.get("payload") or {}
        if p.get("action") == "report_abuse":
            continue
        stats["gelen"] += 1
        rid, sub, md = rv["signature"], p.get("sub") or "", p.get("metadata") or {}
        geo, m, rule = parse_sub(sub), None, None
        if geo:
            if not (BBOX[0] <= geo[0] <= BBOX[2] and BBOX[1] <= geo[1] <= BBOX[3]):
                stats["kapsam_disi"] += 1
                continue
            ok = osm_key(md.get("osm_id"))
            if ok in known:
                m, rule = (ok, 0.0, 1.0), "osm_id"
            elif geo[2]:
                m, rule = match(con, *geo), "konum_ad"
        elif sub.startswith(("http://", "https://")):
            stats["kapsam_disi"] += 1  # site adresine yazılmış yorum belirli bir şubeye güvenle bağlanamaz
            stats["web_baglanmadi"] += 1
            continue
        else:
            stats["konumsuz"] += 1
            continue
        if not m:
            stats["eslesmedi"] += 1
            con.execute("INSERT OR REPLACE INTO review_unmatched VALUES(?,?,?,?,?,?,?)",
                        (rid, "mangrove", "yakında aynı adlı işletme yok" if geo and geo[2] else "ad bilgisi yok",
                         (geo[2] if geo else "")[:120], geo[0] if geo else None, geo[1] if geo else None, now))
            continue
        if rid in reported:
            stats["bildirilen"] += 1
            con.execute("UPDATE reviews SET hidden=1 WHERE review_id=?", (rid,))
            continue
        stats["eslesen"] += 1
        stats["kural"][rule] += 1
        text = CTRL.sub("", (p.get("opinion") or "").strip())[:2000] or None
        stats["metinli"] += bool(text)
        if rid in seen:
            continue
        issuer = hashlib.sha1((rv.get("kid") or "").encode()).hexdigest()[:16] if rv.get("kid") else None
        if p.get("action") == "edit" and issuer:  # aynı yazarın aynı işletmedeki önceki sürümü gizlenir
            con.execute("UPDATE reviews SET hidden=1 WHERE issuer_hash=? AND yokla_id=?", (issuer, m[0]))
        rating = p.get("rating")
        th = hashlib.sha1(text.encode()).hexdigest() if text else None
        if th and con.execute("SELECT 1 FROM reviews WHERE yokla_id=? AND text_hash=? AND hidden=0", (m[0], th)).fetchone():
            continue  # aynı işletmede aynı metin: mükerrer
        lang = md.get("language") if isinstance(md.get("language"), str) and len(md["language"]) <= 8 else None
        con.execute(
            "INSERT INTO reviews(review_id,source,yokla_id,rating,text,text_hash,author,created_at,url,license,fetched_at,"
            "match_m,match_score,lang,issuer_hash,match_rule,hidden) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)", (
                rid, "mangrove", m[0], rating if isinstance(rating, int) and 0 <= rating <= 100 else None, text, th,
                (md.get("nickname") or None) if isinstance(md.get("nickname"), str) else None,
                datetime.fromtimestamp(p["iat"], timezone.utc).date().isoformat() if isinstance(p.get("iat"), int) else None,
                "https://mangrove.reviews/list?signature=" + urllib.parse.quote(rid), "CC BY 4.0", now,
                round(m[1], 1) if m[1] is not None else None, round(m[2], 3) if m[2] is not None else None,
                lang, issuer, rule))
        stats["yeni"] += 1
    con.execute("UPDATE businesses SET reviews_accessed=(SELECT COUNT(*) FROM reviews r WHERE r.yokla_id=businesses.yokla_id "
                "AND r.hidden=0) WHERE yokla_id IN (SELECT yokla_id FROM reviews)")
    # Tarama durumu: konumu olan her yayınlanabilir işletme bu geçişte Mangrove'da arandı
    job_status(con, "Mangrove: tarama durumu yazılıyor")
    con.execute("INSERT OR REPLACE INTO review_scan SELECT yokla_id,'mangrove',?,COALESCE(reviews_accessed,0) FROM businesses "
                f"WHERE lat IS NOT NULL AND {PUBLISHABLE}", (now,))
    stats["taranan_isletme"] = con.execute("SELECT COUNT(*) FROM review_scan WHERE source='mangrove' AND scanned_at=?",
                                           (now,)).fetchone()[0]
    stats["sn"] = round(time.time() - t0, 1)
    stats["yorum_dk"] = round(stats["gelen"] / max(stats["sn"], 0.1) * 60)
    con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,new_count,reviews_accessed,note) VALUES('reviews',?,?,?,?,?,?)",
                (now, datetime.now(timezone.utc).isoformat(timespec="seconds"), stats["eslesen"], stats["yeni"],
                 stats["eslesen"], json.dumps(stats, ensure_ascii=False)))
    con.commit()
    job_status(con, "Mangrove: tamamlandı", stats["taranan_isletme"], stats["taranan_isletme"], stats["yorum_dk"],
               stats["eslesen"], 0, 0, stats["yeni"], 0)
    print(json.dumps(stats, ensure_ascii=False))
    return stats


if __name__ == "__main__":
    run(full="--full" in sys.argv)

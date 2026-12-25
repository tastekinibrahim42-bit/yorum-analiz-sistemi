"""Yayınlanmış `data/` ağacından çalışma veritabanı kurar (GitHub Actions'ta yerel SQLite yoktur).
Böylece bulutta yalnız değişen kaynak (OSM) yeniden okunur; Overture ve elle doğrulanmış kayıtlar korunur.
Yorumlar analiz dosyalarından geri yüklenir ki aynı yorum yeniden 'yeni' sayılmasın.
Kullanım: python -m pipeline.hydrate   (veritabanı zaten varsa DOKUNMAZ)
"""
import hashlib
import json
import time
import urllib.parse

from . import common
from .reviews_mangrove import SCHEMA as REVIEWS_SCHEMA

COLS = ["id", "name", "cat", "lat", "lon", "addr", "mahalle", "phone", "web", "hours", "status", "rating",
        "reviews", "accessed", "analyzed", "src", "src_id", "updated", "verified", "rel"]


def run():
    if common.DB_PATH.exists():
        print("Veritabanı mevcut; yeniden kurulmadı.")
        return 0
    t0 = time.time()
    con = common.connect()
    con.executescript(REVIEWS_SCHEMA)
    n = 0
    for f in sorted((common.DATA_DIR / "provinces").glob("*/*.json")):
        if f.name == "_search.json":
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["cols"] != COLS:
            raise SystemExit(f"Beklenmeyen sütun düzeni: {f}")
        ilce = None if d["ilce"] == "Bilinmeyen İlçe" else d["ilce"]
        rows = []
        for r in d["rows"]:
            rows.append((r[0], r[15], r[16], r[1], common.fold(r[1]), d["il"], ilce, r[6], r[5], r[3], r[4], r[2],
                         r[7], r[8], r[9], r[10], r[11], r[12], r[13], r[14], r[17], r[18], r[19]))
        con.executemany(
            "INSERT INTO businesses(yokla_id,source,source_id,name,name_norm,il,ilce,mahalle,address,lat,lon,category,"
            "phone,website,opening_hours,status,rating,review_count,reviews_accessed,reviews_analyzed,updated_at,"
            "verified_at,reliability) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        n += len(rows)
    nr = 0
    for f in (common.DATA_DIR / "analysis").glob("*/*.json"):
        a = json.loads(f.read_text(encoding="utf-8"))
        for rv in a.get("reviews", []):
            sig = urllib.parse.unquote(rv["url"].split("signature=", 1)[1]) if "signature=" in (rv.get("url") or "") else None
            if not sig:
                continue
            text = rv.get("text")
            con.execute("INSERT OR IGNORE INTO reviews(review_id,source,yokla_id,rating,text,text_hash,author,created_at,url,"
                        "license,fetched_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (sig, rv.get("source") or "mangrove", a["id"], rv.get("rating"), text,
                         hashlib.sha1(text.encode()).hexdigest() if text else None, rv.get("author"), rv.get("date"),
                         rv["url"], rv.get("license") or a.get("license"),
                         rv.get("collected") or a.get("reviews_updated") or a.get("generated_at")))
            nr += 1
    m = json.loads((common.DATA_DIR / "metadata" / "manifest.json").read_text(encoding="utf-8"))
    for s in m.get("sources", []):
        if s.get("snapshot") and s["key"] in ("osm", "overture"):
            con.execute("INSERT OR REPLACE INTO progress VALUES(?,?)", (s["key"] + ".snapshot", s["snapshot"]))
    con.execute("INSERT OR REPLACE INTO progress VALUES('hydrated','1')")
    con.commit()
    if n != m["totals"]["businesses"]:
        raise SystemExit(f"Yeniden kurulan kayıt sayısı ({n}) manifest ile ({m['totals']['businesses']}) uyuşmuyor")
    print(json.dumps({"isletme": n, "yorum": nr, "sn": round(time.time() - t0, 1)}, ensure_ascii=False))
    return n


if __name__ == "__main__":
    run()

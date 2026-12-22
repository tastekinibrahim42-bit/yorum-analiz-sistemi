"""SQLite → data/ altında il/ilçe bölümlü statik JSON (docs/DATA_CONTRACT.md). Yalnız değişen dosya yazılır.
Kullanım: .venv/bin/python -m pipeline.export
"""
import json
import time
from datetime import datetime, timezone

from .categories import LABELS
from .common import DATA_DIR, connect, slug

COLS = ["id", "name", "cat", "lat", "lon", "addr", "mahalle", "phone", "web", "hours", "status", "rating",
        "reviews", "accessed", "analyzed", "src", "src_id", "updated", "verified", "rel"]
SQL = ("SELECT yokla_id,name,category,lat,lon,address,mahalle,phone,website,opening_hours,status,rating,"
       "review_count,reviews_accessed,reviews_analyzed,source,source_id,updated_at,verified_at,reliability,ilce "
       "FROM businesses WHERE il=? AND COALESCE(status,'') NOT IN ('yinelenen','kaynakta_yok') ORDER BY name_norm")
PLATES = None


def write(path, obj):
    """İçerik aynıysa dokunma (git farkı ve gereksiz yazma olmasın). generated_at karşılaştırmaya girmez."""
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if {k: v for k, v in old.items() if k != "generated_at"} == {k: v for k, v in obj.items() if k != "generated_at"}:
            return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return 1


def run():
    t0, con = time.time(), connect()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cats = list(LABELS)
    provinces, total, written, files, size = [], 0, 0, 0, 0
    counts = {}
    for f in (DATA_DIR / "analysis").glob("*/*.json") if (DATA_DIR / "analysis").exists() else []:
        a = json.loads(f.read_text(encoding="utf-8"))
        counts[a["id"]] = (a["accessed"], a["analyzed"])
    for (il,) in con.execute("SELECT DISTINCT il FROM businesses WHERE il IS NOT NULL ORDER BY il").fetchall():
        by_ilce, search = {}, []
        for row in con.execute(SQL, (il,)):
            r = list(row[:-1])
            if r[0] in counts:
                r[13], r[14] = counts[r[0]]
            by_ilce.setdefault(row[-1] or "Bilinmeyen İlçe", []).append(r)
        if not by_ilce:
            continue
        il_slug, names = slug(il), sorted(by_ilce, key=slug)
        for i, ilce in enumerate(names):
            rows = by_ilce[ilce]
            p = DATA_DIR / "provinces" / il_slug / f"{slug(ilce)}.json"
            written += write(p, {"il": il, "ilce": ilce, "generated_at": now, "cols": COLS, "rows": rows})
            files, size = files + 1, size + p.stat().st_size
            search += [[r[0], r[1], i, cats.index(r[2]) if r[2] in cats else -1] for r in rows]
        p = DATA_DIR / "provinces" / il_slug / "_search.json"
        written += write(p, {"il": il, "generated_at": now, "ilceler": [slug(n) for n in names], "ilce_adlari": names,
                             "cats": cats, "cols": ["id", "name", "ilce_i", "cat_i"], "rows": search})
        files, size = files + 1, size + p.stat().st_size
        n = len(search)
        total += n
        provinces.append({"slug": il_slug, "name": il, "count": n,
                          "districts": [{"slug": slug(d), "name": d, "count": len(by_ilce[d])} for d in names]})
    write(DATA_DIR / "indexes" / "provinces.json", {"generated_at": now, "provinces": provinces})
    snap = con.execute("SELECT value FROM progress WHERE key='osm.snapshot'").fetchone()
    src = [dict(key=k, count=c) for k, c in con.execute(
        "SELECT source,COUNT(*) FROM businesses WHERE COALESCE(status,'') NOT IN ('yinelenen','kaynakta_yok') GROUP BY 1")]
    info = {"osm": {"name": "OpenStreetMap (Geofabrik Türkiye özeti)", "license": "ODbL 1.0",
                    "attribution": "© OpenStreetMap katkıcıları", "url": "https://www.openstreetmap.org/copyright",
                    "snapshot": snap and snap[0]},
            "overture": {"name": "Overture Maps Places (güven puanı ≥ 0,9; doğrulama süzgecinden geçenler)",
                         "license": "CDLA-Permissive-2.0 / Apache-2.0 / CC0-1.0 (kaynağa göre)",
                         "attribution": "© Overture Maps Foundation (overturemaps.org); Meta, Foursquare, "
                                        "Microsoft, AllThePlaces ve diğer katkıcılar",
                         "url": "https://docs.overturemaps.org/attribution/",
                         "snapshot": (con.execute("SELECT value FROM progress WHERE key='overture.snapshot'")
                                      .fetchone() or [None])[0]},
            "google-manuel": {"name": "Elle doğrulanmış kayıtlar (yalnız ad, adres ve Google Haritalar bağlantısı)", "license": None,
                              "attribution": None, "url": "https://www.google.com/maps", "snapshot": "2026-12-16"}}
    write(DATA_DIR / "metadata" / "manifest.json", {
        "version": "4.0", "generated_at": now,
        "totals": {"businesses": total, "provinces": len(provinces),
                   "districts": sum(len(p["districts"]) for p in provinces),
                   "categories": len({c for (c,) in con.execute(
                       "SELECT DISTINCT category FROM businesses WHERE COALESCE(status,'') NOT IN "
                       "('yinelenen','kaynakta_yok')")}),
                   "businesses_with_reviews": len(counts),
                   "reviews_accessed": sum(a for a, _ in counts.values()),
                   "reviews_analyzed": sum(b for _, b in counts.values())},
        "data_license": "ODbL 1.0 (birleştirilmiş veri tabanı); her satırın kaynağı 'src' alanındadır",
        "sources": [{**s, **info.get(s["key"], {})} for s in src],
        "categories": [{"key": k, "label": v} for k, v in LABELS.items()]})
    stats = {"isletme": total, "il": len(provinces), "dosya": files, "yazilan": written,
             "toplam_mb": round(size / 1e6, 1), "sn": round(time.time() - t0, 1)}
    con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,note) VALUES('export',?,?,?,?)",
                (now, now, total, json.dumps(stats)))
    con.commit()
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    run()

"""reviews_database.json içindeki elle doğrulanmış kayıtları ana veritabanına aktarır (kimlikler korunur).
Kullanım: .venv/bin/python -m pipeline.import_legacy
"""
import json

from .common import ROOT, connect, fold

CAT = {"restoran": "restoran", "kafe": "kafe", "otel": "otel", "hastane": "hastane", "kasap": "kasap",
       "fırın": "firin", "eczane": "eczane"}


def run():
    con = connect()
    db = json.loads((ROOT / "reviews_database.json").read_text(encoding="utf-8"))
    n = 0
    for il, rows in db.items():
        for r in rows:
            cat = CAT.get(r.get("category")) or ("ekspertiz" if "Ekspertiz" in (r.get("categoryName") or "") else "isletme")
            con.execute(
                "INSERT INTO businesses(yokla_id,source,source_id,name,name_norm,il,ilce,address,lat,lon,category,"
                "osm_kind,rating,review_count,reviews_accessed,reviews_analyzed,updated_at,verified_at,reliability)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'dogrulandi') ON CONFLICT(yokla_id) DO UPDATE SET "
                "rating=excluded.rating,review_count=excluded.review_count,updated_at=excluded.updated_at,"
                "verified_at=excluded.verified_at",
                (r["id"], "google-manuel", r.get("place_id") or r["maps_url"], r["name"], fold(r["name"]), il,
                 r["district"], r["address"], r.get("lat"), r.get("lon", r.get("lng")), cat, r.get("categoryName"),
                 r.get("rating"), r.get("reviews"), 0, r.get("analyzed_reviews", 0), r["last_updated"], r.get("verifiedAt")))
            n += 1
    con.commit()
    print("aktarılan eski kayıt:", n)


if __name__ == "__main__":
    run()

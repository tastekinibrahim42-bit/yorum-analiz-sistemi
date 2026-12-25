"""Geofabrik Türkiye PBF dosyasını akış halinde okuyup işletmeleri yerel SQLite'a yazar.

Tek geçiş: POI (düğüm/yol) + idari sınırlar (il=4, ilçe=6, mahalle=8). Sonra nokta-poligon ile il/ilçe atanır.
Yalnız değişen kayıt güncellenir (row_hash). Hiçbir alan tahmin edilmez; olmayan alan NULL.
Kullanım: .venv/bin/python -m pipeline.extract_osm [pbf_yolu]
"""
import hashlib
import json
import re
import resource
import sys
import time
from datetime import date, datetime, timezone

import osmium
import shapely
from shapely.geometry import Polygon
from shapely.strtree import STRtree

from . import admin_areas
from .categories import classify
from .common import PBF_PATH, connect, fold, job_status, slug

KEYS = ("amenity", "shop", "tourism", "leisure", "healthcare", "craft", "office")
COLS = ("yokla_id", "source", "source_id", "name", "name_norm", "il", "ilce", "mahalle", "address", "lat", "lon",
        "category", "osm_kind", "brand", "phone", "website", "opening_hours", "status", "updated_at",
        "reliability", "row_hash")


def first(tags, *keys):
    for k in keys:
        v = tags.get(k)
        if v and v.strip():
            return v.strip()[:300]
    return None


URL_OK = re.compile(r"^https?://[^\s<>\"']+$")
DOMAIN = re.compile(r"^[A-Za-z0-9çğıöşüÇĞİÖŞÜ.-]+\.[A-Za-z]{2,}(/[^\s<>\"']*)?$")


def website(tags):
    """Geçerli http(s) adresi; şeması eksik alan adına http:// eklenir, geçersiz değer NULL olur."""
    v = first(tags, "website", "contact:website", "url")
    if v and not v.lower().startswith(("http://", "https://")) and DOMAIN.match(v):
        v = "http://" + v
    return v if v and URL_OK.match(v) else None


def address(tags):
    street, no = first(tags, "addr:street", "addr:place"), first(tags, "addr:housenumber")
    parts = [first(tags, "addr:neighbourhood", "addr:suburb", "addr:quarter"),
             (street + (" No:" + no if no else "")) if street else None, first(tags, "addr:postcode")]
    parts = [p for p in parts if p]
    return ", ".join(parts) if street or len(parts) > 1 else None


def poi_row(kind, obj, lat, lon):
    tags = obj.tags
    name = first(tags, "name", "name:tr")
    if not name:
        return None
    cls = classify(tags)
    if not cls:
        return None
    return [f"osm-{kind}{obj.id}", "osm", f"{kind}{obj.id}", name, fold(name), None, None,
            first(tags, "addr:neighbourhood", "addr:suburb", "addr:quarter"), address(tags), round(lat, 6), round(lon, 6),
            cls[0], cls[1], first(tags, "brand"), first(tags, "phone", "contact:phone", "contact:mobile"),
            website(tags), first(tags, "opening_hours"), None,
            obj.timestamp.date().isoformat(), "kaynak"]


def snapshot(pbf):
    """Veri tarihi: indirilen dosyanın kaynak sunucudaki son değişiklik zamanı (curl -R ile korunur)."""
    return datetime.fromtimestamp(pbf.stat().st_mtime, timezone.utc).date().isoformat()


def run(pbf, only_il=None, only_ilce=None):
    """only_il / only_ilce (slug): yalnız o il ya da ilçedeki kayıtlar yazılır; kapsam dışı kayıtlara dokunulmaz."""
    t0 = time.time()
    con = connect()
    scope = "Türkiye" if not only_il else only_il + ("/" + only_ilce if only_ilce else "")
    job_status(con, f"OSM okunuyor ({scope})")
    total_hint = con.execute("SELECT COUNT(*) FROM businesses WHERE source='osm'").fetchone()[0] or None
    seen_obj = 0
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    idx = f"sparse_file_array,{pbf.parent / 'nodes.idx'}"
    fp = (osmium.FileProcessor(str(pbf)).with_locations(idx)
          .with_areas(osmium.filter.TagFilter(("boundary", "administrative")))
          .with_filter(osmium.filter.KeyFilter(*KEYS, "boundary")))
    rows, admin, bad = [], {4: [], 6: [], 8: []}, 0
    for o in fp:
        seen_obj += 1
        if seen_obj % 250000 == 0:  # canlı ilerleme: toplam, önceki çalıştırmadaki OSM kayıt sayısıdır (yoksa bilinmez)
            job_status(con, f"OSM okunuyor ({scope})", len(rows), total_hint and max(total_hint, len(rows)),
                       round(len(rows) / max(time.time() - t0, 0.1)))
        if o.is_node():
            if o.location.valid():
                r = poi_row("n", o, o.location.lat, o.location.lon)
                if r:
                    rows.append(r)
        elif o.is_way():
            pts = [(n.location.lat, n.location.lon) for n in o.nodes if n.location.valid()]
            if pts:
                r = poi_row("w", o, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
                if r:
                    rows.append(r)
        elif o.is_area():
            tags = o.tags
            lvl = tags.get("admin_level")
            if tags.get("boundary") != "administrative" or lvl not in ("4", "6", "8") or not tags.get("name"):
                continue
            for outer in o.outer_rings():
                shell = [(n.lon, n.lat) for n in outer]
                holes = [[(n.lon, n.lat) for n in inner] for inner in o.inner_rings(outer)]
                try:
                    admin[int(lvl)].append((tags.get("name"), tags.get("ISO3166-2"), Polygon(shell, holes)))
                except Exception:
                    bad += 1
    t_read = time.time() - t0
    admin_areas.save(admin)  # Overture vb. kaynaklar PBF'i yeniden okumasın

    def locate(level):
        polys = [p if p.is_valid else p.buffer(0) for _, _, p in admin[level]]
        tree = STRtree(polys)
        pts = shapely.points([r[10] for r in rows], [r[9] for r in rows])
        pi, gi = tree.query(pts, predicate="within")
        out = {}
        for p, g in zip(pi.tolist(), gi.tolist()):
            out.setdefault(p, admin[level][g][0])
        return out

    il, ilce, mah = locate(4), locate(6), locate(8)
    keep = []
    for i, r in enumerate(rows):
        if i not in il:
            continue  # Türkiye il sınırları dışında (komşu ülke taşması)
        r[5], r[6] = il[i], ilce.get(i)
        r[7] = r[7] or mah.get(i)
        r.append(hashlib.sha1(json.dumps(r, ensure_ascii=False).encode()).hexdigest()[:16])
        keep.append(r)
    t_loc = time.time() - t0 - t_read
    # İlişki (çokgen alan, osm-r…) kayıtlarını pipeline.coverage --fill ekler; bu hat ilişki okumadığından
    # onları "kaynakta_yok" diye işaretlememesi için kapsam dışında tutulur.
    where, args = "source='osm' AND source_id NOT LIKE 'r%'", []
    if only_il:
        keep = [r for r in keep if slug(r[5]) == only_il and (not only_ilce or slug(r[6] or "") == only_ilce)]
        names = {r[0]: r[0] for r in con.execute("SELECT DISTINCT il FROM businesses WHERE il IS NOT NULL")}
        il_name = next((n for n in names if slug(n) == only_il), None)
        if il_name is None and not keep:
            raise SystemExit(f"Bilinmeyen il: {only_il}")
        where += " AND il=?"
        args.append(il_name or keep[0][5])
        if only_ilce:
            ilce_name = next((r[0] for r in con.execute("SELECT DISTINCT ilce FROM businesses WHERE il=? AND ilce IS NOT NULL",
                                                        (args[0],)) if slug(r[0]) == only_ilce), None)
            if ilce_name is None and not keep:
                raise SystemExit(f"Bilinmeyen ilçe: {only_il}/{only_ilce}")
            where += " AND ilce=?"
            args.append(ilce_name or keep[0][6])
    job_status(con, f"OSM yazılıyor ({scope})", len(keep), len(keep))

    old = dict(con.execute(f"SELECT yokla_id, row_hash FROM businesses WHERE {where}", args))
    if only_il:  # başka il/ilçeye taşınmış kayıt kapsam dışında zaten varsa yeni sanılmasın
        elsewhere = {r[0] for r in con.execute("SELECT yokla_id FROM businesses WHERE source='osm'")} - set(old)
        keep = [r for r in keep if r[0] not in elsewhere]
    new = [r for r in keep if r[0] not in old]
    upd = [r for r in keep if r[0] in old and old[r[0]] != r[-1]]
    gone = set(old) - {r[0] for r in keep}
    ph = ",".join("?" * len(COLS))
    con.executemany(f"INSERT INTO businesses({','.join(COLS)}) VALUES({ph})", new)
    con.executemany("UPDATE businesses SET " + ",".join(f"{c}=?" for c in COLS[1:]) + " WHERE yokla_id=?",
                    [r[1:] + [r[0]] for r in upd])
    # OSM'den kalkan kayıt silinmez; durum işaretlenir (silme onay gerektirir)
    # Kaynağa geri dönen kayıt yeniden yayınlanabilir olur
    con.executemany("UPDATE businesses SET status=NULL, reliability='kaynak' WHERE yokla_id=? AND status='kaynakta_yok'",
                    [(r[0],) for r in keep if r[0] in old])
    con.executemany("UPDATE businesses SET status='kaynakta_yok', reliability='supheli' WHERE yokla_id=?",
                    [(g,) for g in gone])
    if not only_il:  # kısmi güncelleme tüm veri setinin tarihini değiştirmez
        con.execute("INSERT OR REPLACE INTO progress VALUES('osm.snapshot', ?)", (snapshot(pbf),))
    con.execute("INSERT OR REPLACE INTO progress VALUES('osm.admin', ?)",
                (json.dumps({"il": len({a[0] for a in admin[4]}), "ilce_poligon": len(admin[6]),
                             "mahalle_poligon": len(admin[8]), "bozuk": bad}),))
    stats = {"okunan_poi": len(rows), "turkiye_ici": len(keep), "yeni": len(new), "guncellenen": len(upd),
             "kaynakta_yok": len(gone), "kapsam": scope, "ilcesiz": sum(1 for r in keep if not r[6]),
             "il_poligon": len(admin[4]), "ilce_poligon": len(admin[6]), "mahalle_poligon": len(admin[8]),
             "okuma_sn": round(t_read, 1), "konum_sn": round(t_loc, 1), "toplam_sn": round(time.time() - t0, 1),
             "isletme_sn": round(len(keep) / (time.time() - t0)),
             "tepe_ram_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576)}
    con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,failed,new_count,updated_count,remaining,note)"
                " VALUES('discover',?,?,?,?,?,?,0,?)",
                (started, datetime.now(timezone.utc).isoformat(timespec="seconds"), len(keep), bad, len(new),
                 len(upd), json.dumps(stats, ensure_ascii=False)))
    con.commit()
    job_status(con, f"OSM tamamlandı ({scope})", len(keep), len(keep), stats["isletme_sn"], len(keep), bad, 0,
               len(new), len(upd))
    (pbf.parent / 'nodes.idx').unlink(missing_ok=True)  # 1,7 GB geçici dizin
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    return stats


if __name__ == "__main__":
    from pathlib import Path
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else PBF_PATH)

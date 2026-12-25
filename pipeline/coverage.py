"""Türkiye veri kapsamı denetimi: kaynaklardaki (OSM PBF + Overture Parquet) TÜM kayıtları veritabanıyla karşılaştırır.

Her kaynak kaydı tek bir sonuca düşer: DB'de var / aktarılmamış (uygun) / dışlandı (neden). Hiçbir sayı tahmin
edilmez; "kaynak kapsamı" (kaynaklardaki uygun kayıtların ne kadarı YOKLA'da) ile "Türkiye'nin gerçek işletme
kapsamı" ayrı raporlanır ve ikincisi için güvenilir payda yoksa null yazılır.

Kullanım:
  .venv/bin/python -m pipeline.coverage            denetim → data_local/coverage/coverage.json
  .venv/bin/python -m pipeline.coverage --fill     eksik uygun kayıtları YOKLA_DB'ye ekler + dedupe + yeniden denetim
  --readonly   veritabanına hiçbir şey yazmaz (canlı ilerleme de yazılmaz)
"""
import hashlib
import json
import os
import pickle
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from statistics import median

import shapely
from shapely import STRtree
from shapely.geometry import Polygon

from . import admin_areas, categories, common
from .common import fold, slug
from .dedupe import meters
from .extract_osm import COLS, KEYS, address, first, website
from . import import_overture as ovt

COVER_DIR = common.ROOT / "data_local" / "coverage"
OUT = COVER_DIR / "coverage.json"
REF = COVER_DIR / "reference_stats.json"
SCAN_DIR = common.ROOT / ".cache" / "coverage"
SCAN_VERSION = 1  # scan_osm çıktı biçimi değişirse artırılır (önbelleği geçersiz kılar)
CELL = 0.002  # ~222 m ızgara (import_overture ile aynı)
MIN_CONF = ovt.MIN_CONF
LIFE = ("disused", "abandoned", "was", "closed", "removed", "demolished")
LIFE_KEYS = tuple(f"{p}:{k}" for p in LIFE for k in KEYS)
CLOSED_OH = {"closed", "off", "24/7 closed", "24/7 off"}
HIDDEN = ("yinelenen", "kaynakta_yok")  # yayına girmeyen durumlar (export.py ile aynı)
LOW_PCT = 95.0   # kaynak kapsamı bu oranın altındaysa "düşük"
LOW_DISTRICT_MIN = 10  # ilçede bundan az yayınlanabilir kayıt varsa "düşük"
BUCKETS = ("<0.5", "0.5-0.6", "0.6-0.7", "0.7-0.8", "0.8-0.9", "0.9-1.0")

# Güven eşiği (0,9) altındaki Overture kayıtları için ÖLÇÜYLE savunulan ek kabul kuralları.
# Her kural: (ad, açıklama, koşul(conf, dataset, phone, web, brand)). Ölçüm: sources.overture.threshold_evidence.
EXTRA_RULES = []


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def bucket(c):
    return BUCKETS[0] if c < 0.5 else BUCKETS[min(5, int(c * 10) - 4)]


def similar(a, b):
    """import_overture.similar ile aynı sonuç; pahalı oran hesabından önce üst sınır elemesi yapar."""
    if a == b:
        return True
    if min(len(a), len(b)) >= 5 and (a in b or b in a):
        return True
    if len(a) <= 4:
        return False
    m = SequenceMatcher(None, a, b)
    return m.real_quick_ratio() >= 0.85 and m.quick_ratio() >= 0.85 and m.ratio() >= 0.85


def hashed(row):
    row = list(row)
    row.append(hashlib.sha1(json.dumps(row, ensure_ascii=False).encode()).hexdigest()[:16])
    return row


# ---------------------------------------------------------------- idari sınırlar
def load_areas():
    """{seviye: (adlar, iso, STRtree)} — admin_areas önbelleğinden (yoksa PBF'ten üretilir)."""
    if not admin_areas.CACHE.exists():
        admin_areas.build()
    raw = pickle.loads(admin_areas.CACHE.read_bytes())  # yalnız bu hattın kendi yazdığı dosya
    return {lvl: ([n for n, _, _ in it], [i for _, i, _ in it], STRtree(shapely.from_wkb([w for _, _, w in it])))
            for lvl, it in raw.items()}


def locate(areas, level, lons, lats):
    names, _, tree = areas[level]
    out = {}
    if not len(lons):
        return out
    pi, gi = tree.query(shapely.points(lons, lats), predicate="within")
    for p, g in zip(pi.tolist(), gi.tolist()):
        out.setdefault(p, names[g])
    return out


# ---------------------------------------------------------------- OSM taraması
def osm_closed(tags):
    if tags.get("disused") == "yes" or tags.get("abandoned") == "yes" or tags.get("closed") == "yes":
        return True
    return (tags.get("opening_hours") or "").strip().lower() in CLOSED_OH


def primary(tags):
    for k in KEYS:
        v = tags.get(k)
        if v:
            return f"{k}={v}"
    return None


def osm_row(kind, oid, tags, name, cls, lat, lon, ts):
    return [f"osm-{kind}{oid}", "osm", f"{kind}{oid}", name, fold(name), None, None,
            first(tags, "addr:neighbourhood", "addr:suburb", "addr:quarter"), address(tags), round(lat, 6),
            round(lon, 6), cls[0], cls[1], first(tags, "brand"),
            first(tags, "phone", "contact:phone", "contact:mobile"), website(tags), first(tags, "opening_hours"),
            None, ts.date().isoformat(), "kaynak"]


def _lock(pbf):
    lock = pbf.parent / "pbf.lock"
    while True:
        try:
            lock.mkdir()
            return lock
        except FileExistsError:
            print("PBF kilidi başka süreçte, 30 sn bekleniyor…", flush=True)
            time.sleep(30)


def scan_osm(pbf, idx):
    """PBF'i tek başına okur (extract_osm.run çağrılmaz). Düğüm, yol VE ilişki (çokgen alan) POI'leri sayılır."""
    import osmium
    st = {"raw": Counter(), "adsiz": 0, "kategori_disi": Counter(), "kategori_disi_adsiz": 0, "konumsuz": 0,
          "yasam_dongusu": [], "iliski_geometrisiz": 0}
    cands, rel_ok, rel_rows = [], set(), {}
    lock = _lock(pbf)
    try:
        fp = (osmium.FileProcessor(str(pbf)).with_locations(f"sparse_file_array,{idx}")
              .with_areas(osmium.filter.KeyFilter(*KEYS))
              .with_filter(osmium.filter.KeyFilter(*KEYS, *LIFE_KEYS)))
        for o in fp:
            tags = o.tags
            if o.is_area():
                if o.from_way():
                    continue  # kapalı yol zaten "w" olarak sayılır
                name, cls = first(tags, "name", "name:tr"), categories.classify(tags)
                if not name or not cls:
                    continue
                best = None
                for outer in o.outer_rings():
                    try:
                        p = Polygon([(n.lon, n.lat) for n in outer])
                        p = p if p.is_valid else p.buffer(0)
                    except Exception:
                        continue
                    if not p.is_empty and (best is None or p.area > best.area):
                        best = p
                if best is not None:
                    c = best.representative_point()
                    rel_rows[o.orig_id()] = (osm_row("r", o.orig_id(), tags, name, cls, c.y, c.x, o.timestamp),
                                             osm_closed(tags))
                continue
            kind = "n" if o.is_node() else "w" if o.is_way() else "r"
            if not primary(tags):
                st["yasam_dongusu"].append(f"osm-{kind}{o.id}")  # yalnız disused:/abandoned:/was: önekli
                continue
            st["raw"][kind] += 1
            name, cls = first(tags, "name", "name:tr"), categories.classify(tags)
            if not cls:
                if name:
                    st["kategori_disi"][primary(tags)] += 1
                else:
                    st["kategori_disi_adsiz"] += 1
                continue
            if not name:
                st["adsiz"] += 1
                continue
            if kind == "n":
                if not o.location.valid():
                    st["konumsuz"] += 1
                    continue
                lat, lon = o.location.lat, o.location.lon
            elif kind == "w":
                pts = [(n.location.lat, n.location.lon) for n in o.nodes if n.location.valid()]
                if not pts:
                    st["konumsuz"] += 1
                    continue
                lat, lon = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            else:
                rel_ok.add(o.id)
                continue
            cands.append((osm_row(kind, o.id, tags, name, cls, lat, lon, o.timestamp), osm_closed(tags)))
    finally:
        Path(idx).unlink(missing_ok=True)
        lock.rmdir()
    for rid in rel_ok:
        if rid in rel_rows:
            cands.append(rel_rows[rid])
        else:
            st["iliski_geometrisiz"] += 1
    st["cands"] = cands
    return st


def scan_osm_cached(pbf, scan_dir=SCAN_DIR):
    """Tarama sonucu PBF (boyut+tarih) ve kategori eşlemesi değişmedikçe yeniden kullanılır."""
    s = pbf.stat()
    key = hashlib.sha1(f"{SCAN_VERSION}:{s.st_size}:{int(s.st_mtime)}:".encode()
                       + Path(categories.__file__).read_bytes()).hexdigest()[:16]
    scan_dir.mkdir(parents=True, exist_ok=True)
    f = scan_dir / f"osm_scan_{key}.pkl"
    if f.exists():
        return pickle.loads(f.read_bytes())  # yalnız bu modülün yazdığı dosya
    st = scan_osm(pbf, scan_dir / "nodes_coverage.idx")
    for old in scan_dir.glob("osm_scan_*.pkl"):
        old.unlink()
    f.write_bytes(pickle.dumps(st, protocol=pickle.HIGHEST_PROTOCOL))
    return st


# ---------------------------------------------------------------- yardımcılar
class Grid:
    """Yakınlık dizini. own=1: Overture kaydı (aynı ad ≤150 m = kopya); own=0: diğer kaynak (benzer ad ≤100 m)."""

    def __init__(self):
        self.g = defaultdict(list)

    def add(self, f, lat, lon, own):
        self.g[(int(lat / CELL), int(lon / CELL))].append((f, lat, lon, own))

    def near(self, f, lat, lon, any_source=False):
        """(diğer kaynakta var mı, Overture içinde aynı adlı var mı). any_source: Overture kayıtları da benzerlikle."""
        gx, gy, other, own = int(lat / CELL), int(lon / CELL), False, False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for n2, la2, lo2, o in self.g.get((gx + dx, gy + dy), ()):
                    if o and not any_source:
                        if not own and n2 == f and meters(lat, lon, la2, lo2) <= 150:
                            own = True
                    elif not other and meters(lat, lon, la2, lo2) <= 100 and similar(f, n2):
                        other = True
                if other:
                    return other, own
        return other, own


def status_writer(con):
    if con is None:
        return lambda *a, **k: None

    def w(stage, done=0, total=None, rate=None, ok=0, failed=0, pending=None):
        try:
            common.job_status(con, stage, done, total, rate, ok, failed, pending)
        except sqlite3.Error:
            pass
    return w


def load_reference(path=REF):
    """(reference_stats listesi, {il_slug: nüfus}, nüfus kaynağı). Dosya yoksa ([], {}, None). Nüfus uydurulmaz."""
    if not Path(path).exists():
        return [], {}, None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    pop = None
    if isinstance(data, dict):
        pop = data.get("province_population")
        stats = data.get("reference_stats", data.get("stats"))
        if stats is None:
            stats = [data]
    else:
        stats = data
        for it in data:
            if isinstance(it, dict) and it.get("province_population"):
                pop = it["province_population"]
    out, meta = {}, None
    if isinstance(pop, dict) and isinstance(pop.get("values"), (dict, list)):
        meta = {k: v for k, v in pop.items() if k != "values"}
        pop = pop["values"]
    if isinstance(pop, dict):
        pop = [{"name": k, "population": v} for k, v in pop.items()]
    for it in pop or []:
        if not isinstance(it, dict):
            continue
        n = it.get("slug") or it.get("il_slug") or it.get("name") or it.get("il") or it.get("province")
        v = it.get("population", it.get("nufus", it.get("value")))
        if isinstance(v, dict):
            v = v.get("population", v.get("value"))
        if n and isinstance(v, (int, float)) and v > 0:
            out[slug(n)] = int(v)
    return stats, out, meta


# ---------------------------------------------------------------- denetim
def audit(pbf=None, parquet=None, out=OUT, readonly=False, ref=REF, scan_dir=SCAN_DIR, collect=False):
    """Denetimi çalıştırır, coverage.json yazar. collect=True ise eksik satırları da döndürür (--fill için)."""
    t0 = time.time()
    pbf = Path(pbf or common.PBF_PATH)
    parquet = Path(parquet) if parquet else ovt.latest()
    db = common.DB_PATH
    wcon = None if readonly else common.connect()
    say = status_writer(wcon)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    say("Kapsam denetimi: veritabanı okunuyor")

    dbrows, grid, n_src = {}, Grid(), Counter()
    for yid, src, il, ilce, cat, stt, lat, lon, nn in con.execute(
            "SELECT yokla_id,source,il,ilce,category,COALESCE(status,''),lat,lon,name_norm FROM businesses"):
        dbrows[yid] = (src, il, ilce, cat, stt)
        n_src[src] += 1
        if lat is not None:
            grid.add(nn, lat, lon, 1 if src == "overture" else 0)
    db_total = len(dbrows)
    published = sum(1 for v in dbrows.values() if v[4] not in HIDDEN)
    prog = dict(con.execute("SELECT key,value FROM progress"))
    areas = load_areas()

    e_reg, m_reg, e_cat, m_cat = Counter(), Counter(), Counter(), Counter()  # uygun / aktarılmamış sayaçları
    missing, closed_ids, samples = [], [], defaultdict(list)

    def tally(il, ilce, cat, in_db):
        e_reg[(il, ilce)] += 1
        e_cat[cat] += 1
        if not in_db:
            m_reg[(il, ilce)] += 1
            m_cat[cat] += 1

    # ---- OSM
    say("Kapsam denetimi: OSM dosyası taranıyor (birkaç dakika)")
    st = scan_osm_cached(pbf, scan_dir)
    cands = st["cands"]
    lons, lats = [r[10] for r, _ in cands], [r[9] for r, _ in cands]
    il, ilce, mah = (locate(areas, lv, lons, lats) for lv in (4, 6, 8))
    ex = Counter({"adsiz": st["adsiz"] + st["kategori_disi_adsiz"], "kategori_disi": sum(st["kategori_disi"].values()),
                  "konumsuz": st["konumsuz"], "iliski_geometrisiz": st["iliski_geometrisiz"]})
    o = {"eligible": 0, "in_db": 0, "not_imported": 0, "ilcesiz": 0, "by_type": Counter(), "missing_by_type": Counter()}
    seen = set()
    for i, (r, closed) in enumerate(cands):
        yid = r[0]
        seen.add(yid)
        d = dbrows.get(yid)
        if i not in il:
            ex["il_disi"] += 1
            continue
        if closed:
            ex["kapali_isaretli"] += 1
            if d and d[4] not in HIDDEN:
                closed_ids.append(yid)
                samples["closed_suspect"].append({"id": yid, "name": r[3], "il": d[1], "neden": "OSM kapalı işareti"})
            continue
        if d:
            if d[4] == "yinelenen":
                ex["kaynak_ici_kopya"] += 1
                continue
            o["eligible"] += 1
            o["in_db"] += 1
            o["by_type"][yid[4]] += 1
            o["ilcesiz"] += 0 if d[2] else 1
            tally(d[1], d[2], d[3], True)
            continue
        if grid.near(r[4], r[9], r[10], any_source=True)[0]:
            ex["mevcut_kayitta_var"] += 1
            continue
        r[5], r[6], r[7] = il[i], ilce.get(i), r[7] or mah.get(i)
        grid.add(r[4], r[9], r[10], 0)
        o["eligible"] += 1
        o["not_imported"] += 1
        o["by_type"][yid[4]] += 1
        o["missing_by_type"][yid[4]] += 1
        o["ilcesiz"] += 0 if r[6] else 1
        tally(r[5], r[6], r[11], False)
        missing.append(("osm", "osm_uygun_eksik:" + {"n": "dugum", "w": "yol", "r": "iliski"}[yid[4]], None, hashed(r)))
    for yid in st["yasam_dongusu"]:
        d = dbrows.get(yid)
        if d and d[4] not in HIDDEN:
            closed_ids.append(yid)
            samples["closed_suspect"].append({"id": yid, "il": d[1], "neden": "OSM'de yalnız disused:/abandoned:/was: etiketi"})
    osm_db_absent = sum(1 for k, v in dbrows.items() if v[0] == "osm" and k not in seen)
    osm = {"snapshot": prog.get("osm.snapshot") or datetime.fromtimestamp(pbf.stat().st_mtime).date().isoformat(),
           "raw": sum(st["raw"].values()), "eligible": o["eligible"], "in_db": o["in_db"],
           "not_imported": o["not_imported"], "excluded": dict(ex),
           "raw_by_type": {"dugum": st["raw"]["n"], "yol": st["raw"]["w"], "iliski": st["raw"]["r"]},
           "eligible_by_type": {"dugum": o["by_type"]["n"], "yol": o["by_type"]["w"], "iliski": o["by_type"]["r"]},
           "not_imported_by_type": {"dugum": o["missing_by_type"]["n"], "yol": o["missing_by_type"]["w"],
                                    "iliski": o["missing_by_type"]["r"]},
           "ilcesiz": o["ilcesiz"], "lifecycle_only_objects": len(st["yasam_dongusu"]),
           "db_rows_absent_in_source": osm_db_absent,
           "unmatched_top": [{"tag": k, "count": v} for k, v in st["kategori_disi"].most_common(40)]}
    del cands, lons, lats, il, ilce, mah, st

    # ---- Overture
    import duckdb
    say("Kapsam denetimi: Overture dosyası okunuyor")
    dk = duckdb.connect()
    dk.execute(f"SET memory_limit='1200MB'; SET threads=2; SET temp_directory='{scan_dir}/duck_tmp'")
    scan_dir.mkdir(parents=True, exist_ok=True)
    raw_total = dk.execute(f"SELECT COUNT(*) FROM '{parquet}'").fetchone()[0]
    cur = dk.execute(
        f"SELECT id,name,COALESCE(confidence,0),basic_category,tax,lon,lat,addr,locality,phone,web,brand,"
        f"operating_status,update_time,dataset,postcode FROM '{parquet}' ORDER BY 3 DESC, id")
    ex = Counter()
    v = {"eligible": 0, "in_db": 0, "not_imported": 0, "conf": Counter(), "unmatched": Counter(), "rule": Counter()}
    ev = defaultdict(lambda: [0, 0])  # (kova, veri seti, telefon, web) → [kayıt, OSM'de bulunan]
    seen, ovt_new, post, done, t1 = set(), [], {}, 0, time.time()
    while True:
        chunk = cur.fetchmany(100_000)
        if not chunk:
            break
        keep = []
        for r in chunk:
            conf = r[2]
            v["conf"][bucket(conf)] += 1
            d = dbrows.get("ovt-" + r[0])
            if d:
                seen.add("ovt-" + r[0])
                if r[15]:
                    post["ovt-" + r[0]] = r[15]
            if not r[1] or r[5] is None or r[6] is None:
                ex["adsiz_veya_konumsuz"] += 1
                continue
            if r[12] in ("permanently_closed", "temporarily_closed"):
                ex["kapali"] += 1
                if d and d[4] not in HIDDEN:
                    closed_ids.append("ovt-" + r[0])
                    samples["closed_suspect"].append({"id": "ovt-" + r[0], "name": r[1], "il": d[1],
                                                      "neden": "Overture " + r[12]})
                continue
            name = " ".join(r[1].split())[:300]
            f = fold(name)
            cat = ovt.classify(r[3], r[4], f)
            if not cat or len(f) < 2:
                ex["kategori_disi"] += 1
                v["unmatched"][r[3] or "(kategori yok)"] += 1
                continue
            keep.append((r, cat, name, f, d))
        il = locate(areas, 4, [k[0][5] for k in keep], [k[0][6] for k in keep])
        for i, (r, cat, name, f, d) in enumerate(keep):
            if i not in il:
                ex["il_disi"] += 1
                continue
            conf, lat, lon = r[2], round(r[6], 6), round(r[5], 6)
            other, own = grid.near(f, lat, lon)
            e = ev[(bucket(conf), r[14] or "?", bool(r[9]), bool(r[10]))]
            e[0] += 1
            e[1] += other
            if d:
                if d[4] == "yinelenen":
                    ex["kaynak_ici_kopya"] += 1
                    continue
                v["eligible"] += 1
                v["in_db"] += 1
                tally(d[1], d[2], d[3], True)
                continue
            rule = "guven>=%.1f" % MIN_CONF if conf >= MIN_CONF else next(
                (n for n, _, fn in EXTRA_RULES if fn(conf, r[14], r[9], r[10], r[11])), None)
            if not rule:
                ex["kalite_esigi_alti"] += 1
                continue
            if other:
                ex["osm_ile_cakisan"] += 1
                continue
            if own:
                ex["overture_ici_kopya"] += 1
                continue
            grid.add(f, lat, lon, 1)
            addr = ", ".join(x.strip() for x in (r[7], r[8]) if x and x.strip())[:300] or None
            ovt_new.append((rule, conf, [f"ovt-{r[0]}", "overture", r[0], name, f, il[i], None, None, addr, lat, lon,
                                         cat, f"overture:{r[4] or r[3]}", (r[11] or None) and r[11][:300],
                                         (r[9] or None) and r[9][:60], ovt.clean_web(r[10]), None, None,
                                         (r[13] or "")[:10] or None, "kaynak"]))
        done += len(chunk)
        say("Kapsam denetimi: Overture karşılaştırması", done, raw_total, round(done / max(time.time() - t1, 1)),
            v["in_db"], 0, raw_total - done)
    lons, lats = [x[2][10] for x in ovt_new], [x[2][9] for x in ovt_new]
    ilce, mah = locate(areas, 6, lons, lats), locate(areas, 8, lons, lats)
    for i, (rule, conf, r) in enumerate(ovt_new):
        r[6], r[7] = ilce.get(i), mah.get(i)
        v["eligible"] += 1
        v["not_imported"] += 1
        v["rule"][rule] += 1
        tally(r[5], r[6], r[11], False)
        missing.append(("overture", "overture:" + rule, round(conf, 3), hashed(r)))
    evb = defaultdict(lambda: [0, 0])
    evd = defaultdict(lambda: [0, 0])
    evc = defaultdict(lambda: [0, 0])
    for (b, ds, ph, wb), (n, h) in ev.items():
        for tgt, k in ((evb, b), (evd, (b, ds)), (evc, (b, ph, wb))):
            tgt[k][0] += n
            tgt[k][1] += h

    def rate(n, h):
        return round(100 * h / n, 2) if n else None
    overture = {
        "snapshot": prog.get("overture.snapshot") or parquet.stem.replace("tr_places_", ""),
        "raw": raw_total, "eligible": v["eligible"], "in_db": v["in_db"], "not_imported": v["not_imported"],
        "excluded": dict(ex), "min_confidence": MIN_CONF, "not_imported_by_rule": dict(v["rule"]),
        "confidence_buckets": {b: v["conf"][b] for b in BUCKETS},
        "db_rows_absent_in_source": sum(1 for k, x in dbrows.items() if x[0] == "overture" and k not in seen),
        "unmatched_top": [{"category": k, "count": n} for k, n in v["unmatched"].most_common(40)],
        "threshold_evidence": {
            "aciklama": "Adlı, açık, işletme kategorili, il sınırı içindeki Overture kayıtlarından kaçının ≤100 m içinde "
                        "benzer adlı bir OSM/elle doğrulanmış kaydı var (bağımsız kaynak teyidi).",
            "by_bucket": [{"bucket": b, "n": evb[b][0], "osm_match": evb[b][1], "pct": rate(*evb[b])} for b in BUCKETS],
            "by_bucket_dataset": [{"bucket": b, "dataset": ds, "n": n, "osm_match": h, "pct": rate(n, h)}
                                  for (b, ds), (n, h) in sorted(evd.items())],
            "by_bucket_contact": [{"bucket": b, "phone": ph, "web": wb, "n": n, "osm_match": h, "pct": rate(n, h)}
                                  for (b, ph, wb), (n, h) in sorted(evc.items())]},
        "extra_rules": [{"name": n, "desc": dsc} for n, dsc, _ in EXTRA_RULES]}
    del ovt_new, cur

    # ---- kalite denetimleri (yayınlanabilir kayıtlar)
    say("Kapsam denetimi: kalite ve bölge denetimleri")
    names4, iso4, _ = areas[4]
    plate = {n: int(i.split("-")[1]) for n, i in zip(names4, iso4) if i and i.split("-")[-1].isdigit()}
    il_fold = {fold(n): n for n in names4}
    pub = con.execute("SELECT yokla_id,name,il,ilce,address,lat,lon,source FROM businesses "
                      "WHERE COALESCE(status,'') NOT IN ('yinelenen','kaynakta_yok')").fetchall()
    pts = [p for p in pub if p[5] is not None]
    loc4 = locate(areas, 4, [p[6] for p in pts], [p[5] for p in pts])
    outside = 0
    for i, p in enumerate(pts):
        if loc4.get(i) != p[2]:
            outside += 1
            samples["outside_province"].append({"id": p[0], "name": p[1], "il": p[2], "konum_il": loc4.get(i)})
    pc_rx = re.compile(r"(?:^|\D)(\d{5})$")
    conflict = Counter()
    mah_of = dict(con.execute("SELECT yokla_id,mahalle FROM businesses WHERE source='overture' AND mahalle IS NOT NULL"))
    for yid, name, il_, ilce_, addr, _, _, src in pub:
        pc = post.get(yid)
        if not pc and addr and src == "osm":
            m = pc_rx.search(addr)
            pc = m.group(1) if m else None
        why = None
        if pc and re.fullmatch(r"\d{5}", pc.strip()) and plate.get(il_) and 1 <= int(pc[:2]) <= 81 \
                and int(pc[:2]) != plate[il_]:
            why = "posta_kodu"
        elif addr and src == "overture" and "," in addr:
            # Overture adresinin son parçası yerleşim adıdır (OSM'de ilk parça mahalle olduğundan bakılmaz:
            # "Aksaray", "Osmaniye" gibi mahalle adları il adıyla karışır)
            t = fold(addr.rsplit(",", 1)[1])
            if t in il_fold and il_fold[t] != il_ and t not in (fold(ilce_ or ""), fold(mah_of.get(yid) or "")):
                why = "il_adi"
        if why:
            conflict[why] += 1
            samples["address_conflict_" + why].append({"id": yid, "name": name, "il": il_, "ilce": ilce_,
                                                       "adres": addr, "posta_kodu": pc})
    _, _, tree8 = areas[8]
    gi = tree8.query(shapely.points([p[6] for p in pts], [p[5] for p in pts]), predicate="within")[1]
    mah_total, mah_with = len(areas[8][0]), len(set(gi.tolist()))
    # ilçe poligonlarının ili (temsil noktası üzerinden)
    names6, _, tree6 = areas[6]
    reps = shapely.point_on_surface(tree6.geometries)
    d_il = locate(areas, 4, shapely.get_x(reps), shapely.get_y(reps))
    poly_districts = {(d_il[i], n) for i, n in enumerate(names6) if i in d_il}

    queue_open = con.execute("SELECT COUNT(*) FROM review_queue WHERE resolved=0").fetchone()[0]
    queue_by = dict(con.execute("SELECT reason,COUNT(*) FROM review_queue WHERE resolved=0 GROUP BY 1"))
    dup_marked = sum(1 for x in dbrows.values() if x[4] == "yinelenen")
    rev_ids = {r[0] for r in con.execute("SELECT DISTINCT yokla_id FROM reviews WHERE yokla_id IS NOT NULL")} \
        if con.execute("SELECT 1 FROM sqlite_master WHERE name='reviews'").fetchone() else set()
    rev_ids |= {r[0] for r in con.execute("SELECT yokla_id FROM businesses WHERE COALESCE(reviews_accessed,0)>0")}

    # ---- il / ilçe / kategori tabloları
    stats, pop, pop_meta = load_reference(ref)
    d_reg, d_cat, rv_il = Counter(), Counter(), Counter()
    for yid, (src, il_, ilce_, cat, stt) in dbrows.items():
        if stt in HIDDEN:
            continue
        d_reg[(il_, ilce_)] += 1
        d_cat[cat] += 1
        if yid in rev_ids:
            rv_il[il_] += 1
    with_rev = sum(rv_il.values())

    def pct(e, m):
        return round(100 * (e - m) / e, 2) if e else None
    provinces = []
    for n in sorted({k[0] for k in list(d_reg) + list(e_reg) if k[0]} | set(names4), key=fold):
        dbn = sum(c for k, c in d_reg.items() if k[0] == n)
        e = sum(c for k, c in e_reg.items() if k[0] == n)
        m = sum(c for k, c in m_reg.items() if k[0] == n)
        p = pop.get(slug(n))
        provinces.append({"slug": slug(n), "name": n, "db": dbn, "eligible": e, "not_imported": m, "pct": pct(e, m),
                          "with_reviews": rv_il[n], "without_reviews": dbn - rv_il[n], "population": p,
                          "per_1000": round(1000 * dbn / p, 2) if p else None, "low": False})
    dens = [p["per_1000"] for p in provinces if p["per_1000"] is not None]
    med = median(dens) if dens else None
    for p in provinces:
        p["low"] = bool((p["pct"] is not None and p["pct"] < LOW_PCT) or p["db"] == 0
                        or (med is not None and p["per_1000"] is not None and p["per_1000"] < med / 2))
    districts, missing_regions = [], []
    for il_, n in sorted({k for k in list(d_reg) + list(e_reg) if k[0] and k[1]} | poly_districts,
                         key=lambda k: (fold(k[0]), fold(k[1]))):
        dbn, e, m = d_reg[(il_, n)], e_reg[(il_, n)], m_reg[(il_, n)]
        pc_ = pct(e, m)
        low = dbn < LOW_DISTRICT_MIN or (pc_ is not None and pc_ < LOW_PCT)
        districts.append({"il_slug": slug(il_), "slug": slug(n), "name": n, "db": dbn, "eligible": e,
                          "not_imported": m, "pct": pc_, "low": low})
        if dbn == 0:
            missing_regions.append({"il": il_, "ilce": n, "reason": "İlçe sınırı var, kaynaklarda uygun kayıt yok"
                                    if e == 0 else f"Kaynaklarda {e} uygun kayıt var, hiçbiri aktarılmamış"})
        elif low:
            missing_regions.append({"il": il_, "ilce": n, "reason": (
                f"Yalnız {dbn} kayıt (eşik {LOW_DISTRICT_MIN})" if dbn < LOW_DISTRICT_MIN
                else f"Kaynak kapsamı %{pc_} (eşik %{LOW_PCT:g}); {m} uygun kayıt aktarılmamış")})
    no_ilce = sum(c for k, c in d_reg.items() if k[0] and not k[1])
    cats, missing_cats = [], []
    for k, label in categories.LABELS.items():
        e, m = e_cat[k], m_cat[k]
        cats.append({"key": k, "label": label, "db": d_cat[k], "eligible": e, "not_imported": m, "pct": pct(e, m)})
        if d_cat[k] == 0:
            missing_cats.append({"key": k, "label": label, "reason": "Veritabanında bu kategoride kayıt yok"
                                 + ("; kaynak eşlemesi de yok" if e == 0 else "")})
        elif m:
            missing_cats.append({"key": k, "label": label, "reason": f"{m} uygun kaynak kaydı aktarılmamış"})

    e_all, in_all = osm["eligible"] + overture["eligible"], osm["in_db"] + overture["in_db"]
    try:
        fill_info = json.loads(prog.get("coverage.fill") or "null")
    except ValueError:
        fill_info = None
    res = {
        "generated_at": utcnow(), "db_path": str(db), "db_total": db_total, "published_total": published,
        "db_by_source": dict(n_src),
        "sources": {"osm": osm, "overture": overture},
        "source_coverage_pct": round(100 * in_all / e_all, 2) if e_all else None,
        "source_coverage_note": (
            "Kaynak kapsamı = (OSM + Overture'da YOKLA kurallarına uygun tekil kayıtlardan veritabanında olanlar) / "
            "(uygun tekil kayıtlar). Uygun: adlı, işletme kategorisine eşlenen, il sınırı içinde, kapalı işaretli "
            f"olmayan, Overture için güven ≥ {MIN_CONF:g}"
            + ("".join(f" veya ek kural «{n}»" for n, _, _ in EXTRA_RULES))
            + ", başka kayıtla çakışmayan. Bu oran Türkiye'deki tüm işletmelerin değil, yalnız bu iki açık kaynağın "
            f"kapsamıdır. 'Düşük' kuralı — il: kaynak kapsamı < %{LOW_PCT:g} veya kayıt yok"
            + (" veya 1.000 kişi başına kayıt il medyanının yarısından az" if med is not None
               else " (nüfus verisi yok: kişi başı yoğunluk hesaplanmadı)")
            + f"; ilçe: yayınlanabilir kayıt < {LOW_DISTRICT_MIN} veya kaynak kapsamı < %{LOW_PCT:g}."),
        "real_coverage_pct": None,
        "real_coverage_note": (
            "Hesaplanmadı. Türkiye'deki müşteriye açık işyerlerinin (şube/işyeri düzeyinde, YOKLA'nın 29 kategorisiyle "
            "aynı tanımda) güvenilir ve güncel bir toplamı elimizde yok; resmî istatistikler (girişim/üye sayıları) "
            "tanım, sektör ve tarih bakımından doğrudan payda olarak kullanılamaz. Karşılaştırma için reference_stats "
            "alanına bakın."),
        "reference_stats": stats, "population_source": pop_meta,
        "provinces": provinces, "districts": districts,
        "districts_without_ilce": no_ilce,
        "neighbourhoods": {"total_polygons": mah_total, "with_business": mah_with,
                           "without_business": mah_total - mah_with},
        "categories": cats, "missing_regions": missing_regions, "missing_categories": missing_cats,
        "quality": {"closed_suspect": len(set(closed_ids)), "outside_province": outside,
                    "address_conflict": sum(conflict.values()), "review_queue_open": queue_open,
                    "duplicates_marked": dup_marked},
        "quality_detail": {"address_conflict_by": dict(conflict), "review_queue_by_reason": queue_by,
                           "samples": {k: s[:25] for k, s in samples.items()}},
        "reviews": {"with": with_rev, "without": published - with_rev},
        "fill": fill_info or {"last_run": None, "added": 0, "by_source": {}, "rules": []},
        "low_rule": {"province_pct_below": LOW_PCT, "district_min_records": LOW_DISTRICT_MIN,
                     "per_1000_median": round(med, 2) if med is not None else None},
        "duration_s": round(time.time() - t0, 1),
    }
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(out) + ".tmp")
    tmp.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, out)
    say("Kapsam denetimi: tamamlandı", raw_total, raw_total, None, in_all, 0, e_all - in_all)
    con.close()
    if wcon is not None:
        wcon.close()
    return (res, missing) if collect else res


# ---------------------------------------------------------------- eksikleri tamamlama
def fill(**kw):
    """Uygun olup aktarılmamış kayıtları YOKLA_DB'ye ekler, dedupe çalıştırır, yeniden denetler."""
    from . import dedupe
    started = utcnow()
    res, missing = audit(collect=True, **kw)
    if missing:  # ekleme öncesi durum karşılaştırma için saklanır
        out = Path(kw.get("out") or OUT)
        out.with_name("coverage_before_fill.json").write_bytes(out.read_bytes())
    con = common.connect()
    before = con.execute("SELECT COUNT(*) FROM businesses").fetchone()[0]
    ph = ",".join("?" * len(COLS))
    con.executemany(f"INSERT OR IGNORE INTO businesses({','.join(COLS)}) VALUES({ph})", [m[3] for m in missing])
    con.commit()
    added = con.execute("SELECT COUNT(*) FROM businesses").fetchone()[0] - before
    by_source, by_rule = Counter(m[0] for m in missing), Counter(m[1] for m in missing)
    con.close()
    dedupe.run()
    con = common.connect()
    marked = con.execute("SELECT COUNT(*) FROM businesses WHERE status='yinelenen' AND yokla_id IN (%s)" % ",".join(
        "?" * len(missing)), [m[3][0] for m in missing]).fetchone()[0] if 0 < len(missing) < 30000 else None
    if marked is None and missing:
        ids = {m[3][0] for m in missing}
        marked = sum(1 for (y,) in con.execute("SELECT yokla_id FROM businesses WHERE status='yinelenen'") if y in ids)
    info = {"last_run": utcnow(), "added": added, "by_source": dict(by_source), "by_rule": dict(by_rule),
            "marked_duplicate_after": marked or 0,
            "rules": ["OSM: adlı + işletme kategorili + il sınırı içinde + kapalı işaretli değil + ≤100 m içinde "
                      "benzer adlı kayıt yok (düğüm, yol ve ilişki/çokgen alan)",
                      f"Overture: güven ≥ {MIN_CONF:g} + açık + işletme kategorili + il sınırı içinde + OSM ile "
                      "çakışmıyor + Overture içi kopya değil"]
            + [f"Overture ek kural «{n}»: {d}" for n, d, _ in EXTRA_RULES]}
    prev = con.execute("SELECT value FROM progress WHERE key='coverage.fill'").fetchone()
    if added == 0 and prev:  # boş geçen tekrar çalıştırma önceki ekleme kaydını silmez
        info = dict(json.loads(prev[0]), last_check=info["last_run"])
    con.execute("INSERT OR REPLACE INTO progress VALUES('coverage.fill', ?)", (json.dumps(info, ensure_ascii=False),))
    con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,new_count,duplicates,remaining,note) "
                "VALUES('coverage',?,?,?,?,?,0,?)",
                (started, utcnow(), res["db_total"] + added, added, marked or 0,
                 json.dumps({"eklenen": added, "kaynak": dict(by_source), "kural": dict(by_rule),
                             "onceki_kaynak_kapsami": res["source_coverage_pct"]}, ensure_ascii=False)))
    con.commit()
    con.close()
    after = audit(**kw)
    after["_added"] = added
    return after


if __name__ == "__main__":
    a = sys.argv[1:]
    r = fill() if "--fill" in a else audit(readonly="--readonly" in a)
    print(json.dumps({k: r[k] for k in ("db_total", "published_total", "source_coverage_pct", "quality", "reviews",
                                        "fill", "duration_s")}
                     | {s: {k: r["sources"][s][k] for k in ("raw", "eligible", "in_db", "not_imported", "excluded")}
                        for s in r["sources"]}, ensure_ascii=False, indent=1))

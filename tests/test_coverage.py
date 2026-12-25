"""Kapsam denetimi birim testleri. Yalnız geçici klasörde küçük sentetik veri; ağ ve gerçek veritabanı kullanılmaz."""
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import duckdb
from shapely.geometry import box

from pipeline import admin_areas, common, coverage

T = "v1 dV c1 t2026-01-01T00:00:00Z i1 uu"
OPL = f"""n1 {T} Tamenity=cafe,name=Kafe%20%Bir x0.1 y0.1
n2 {T} Tamenity=pharmacy,name=Eczane%20%İki x0.2 y0.2
n3 {T} Tamenity=bench,name=Bank x0.21 y0.21
n4 {T} Tshop=bakery x0.22 y0.22
n5 {T} Tamenity=restaurant,name=Dış%20%Lokanta x5 y5
n6 {T} Tamenity=restaurant,name=Kapalı%20%Lokanta,disused=yes x0.3 y0.3
n7 {T} Tdisused:shop=clothes,name=Eski%20%Dükkan x0.31 y0.31
n8 {T} Tamenity=restaurant,name=Köfteci%20%Ali x0.4 y0.4
n10 {T} T x0.8 y0.8
n11 {T} T x0.81 y0.8
n12 {T} T x0.81 y0.81
n13 {T} T x0.8 y0.81
n20 {T} T x0.3 y0.6
n21 {T} T x0.31 y0.6
n22 {T} T x0.31 y0.61
n23 {T} T x0.3 y0.61
w1 {T} Tshop=supermarket,name=Market%20%Yol Nn10,n11,n12,n13,n10
w2 {T} T Nn20,n21,n22,n23,n20
r1 {T} Ttype=multipolygon,amenity=hospital,name=Hastane%20%Alan Mw2@outer
"""
PQ_COLS = ("id,name,confidence,basic_category,tax,lon,lat,addr,locality,postcode,region,phone,web,brand,"
           "operating_status,dataset,update_time,license")
PQ = [  # id, ad, güven, kategori, lon, lat, durum
    ("A", "Berber Can", 0.95, "personal_or_beauty_service", "barber", 0.15, 0.15, None),
    ("B", "Yeni Restoran", 0.95, "restaurant", "restaurant", 0.65, 0.65, None),
    ("C", "Düşük Güven", 0.60, "restaurant", "restaurant", 0.66, 0.66, None),
    ("D", "Kafe Bir", 0.95, "cafe", "cafe", 0.1, 0.1, None),
    ("E", "Yeni Restoran", 0.92, "restaurant", "restaurant", 0.6501, 0.6501, None),
    ("F", "Bir Parti", 0.99, "political_organization", "political_party_office", 0.5, 0.5, None),
    ("G", "Kapanmış Yer", 0.99, "restaurant", "restaurant", 0.55, 0.55, "permanently_closed"),
    ("H", "Uzak Lokanta", 0.99, "restaurant", "restaurant", 10.0, 10.0, None),
    ("I", None, 0.99, "restaurant", "restaurant", 0.5, 0.5, None),
]
DB = [  # yokla_id, source, source_id, ad, il, ilçe, adres, lat, lon, kategori
    ("osm-n1", "osm", "n1", "Kafe Bir", "Testil", "Merkez", "Cadde No:1, 02000", 0.1, 0.1, "kafe"),
    ("osm-n6", "osm", "n6", "Kapalı Lokanta", "Testil", "Merkez", None, 0.3, 0.3, "restoran"),
    ("ovt-A", "overture", "A", "Berber Can", "Öteki", "Merkez", None, 0.15, 0.15, "berber"),
    ("ovt-X", "overture", "X", "Köfteci Ali", "Testil", "Merkez", None, 0.4, 0.4, "restoran"),
]


class Kapsam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.old = (common.DB_PATH, admin_areas.CACHE)
        common.DB_PATH, admin_areas.CACHE = cls.tmp / "t.db", cls.tmp / "admin.pkl"
        admin_areas.save({4: [("Testil", "TR-01", box(0, 0, 1, 1)), ("Öteki", "TR-02", box(2, 0, 3, 1))],
                          6: [("Merkez", None, box(0, 0, 0.5, 1)), ("Boşilçe", None, box(0.5, 0, 1, 1)),
                              ("Issız", None, box(2, 0, 3, 1))],
                          8: [("Mah1", None, box(0, 0, 0.25, 0.25)), ("Mah2", None, box(0.6, 0.6, 0.7, 0.7)),
                              ("Mah3", None, box(2, 0, 2.1, 0.1))]})
        cls.pbf = cls.tmp / "t.opl"
        cls.pbf.write_text(OPL, encoding="utf-8")
        cls.pq = cls.tmp / "tr_places_test.parquet"
        d = duckdb.connect()
        d.execute("CREATE TABLE t(id VARCHAR,name VARCHAR,confidence DOUBLE,basic_category VARCHAR,tax VARCHAR,"
                  "lon DOUBLE,lat DOUBLE,addr VARCHAR,locality VARCHAR,postcode VARCHAR,region VARCHAR,phone VARCHAR,"
                  "web VARCHAR,brand VARCHAR,operating_status VARCHAR,dataset VARCHAR,update_time VARCHAR,"
                  "license VARCHAR)")
        d.executemany("INSERT INTO t VALUES(?,?,?,?,?,?,?,NULL,NULL,NULL,NULL,NULL,NULL,NULL,?,'meta','2026-01-01',NULL)",
                      PQ)
        d.execute(f"COPY t TO '{cls.pq}' (FORMAT parquet)")
        con = common.connect()
        con.executemany("INSERT INTO businesses(yokla_id,source,source_id,name,name_norm,il,ilce,address,lat,lon,"
                        "category,reliability) VALUES(?,?,?,?,?,?,?,?,?,?,?,'kaynak')",
                        [r[:4] + (common.fold(r[3]),) + r[4:] for r in DB])
        con.commit()
        con.close()
        (cls.tmp / "ref.json").write_text(json.dumps({
            "reference_stats": [{"source": "test"}], "province_population": {"year": 2025, "source": "test", "values": {"Testil": 1000, "Öteki": 5000}}}))
        cls.kw = dict(pbf=cls.pbf, parquet=cls.pq, out=cls.tmp / "coverage.json", ref=cls.tmp / "ref.json",
                      scan_dir=cls.tmp / "scan")
        cls.r = coverage.audit(readonly=True, **cls.kw)

    @classmethod
    def tearDownClass(cls):
        common.DB_PATH, admin_areas.CACHE = cls.old
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_1_osm_hunisi(self):
        o = self.r["sources"]["osm"]
        self.assertEqual(o["raw"], 9)
        self.assertEqual(o["raw_by_type"], {"dugum": 7, "yol": 1, "iliski": 1})
        self.assertEqual((o["eligible"], o["in_db"], o["not_imported"]), (4, 1, 3))
        self.assertEqual(o["not_imported_by_type"], {"dugum": 1, "yol": 1, "iliski": 1})
        for k in ("adsiz", "kategori_disi", "il_disi", "kapali_isaretli", "mevcut_kayitta_var"):
            self.assertEqual(o["excluded"].get(k), 1, k)
        self.assertEqual(o["unmatched_top"], [{"tag": "amenity=bench", "count": 1}])
        self.assertEqual(o["lifecycle_only_objects"], 1)
        # her ham kayıt tek bir sonuca düşer
        self.assertEqual(o["raw"], o["eligible"] + sum(o["excluded"].values()))

    def test_2_overture_hunisi(self):
        v = self.r["sources"]["overture"]
        self.assertEqual((v["raw"], v["eligible"], v["in_db"], v["not_imported"]), (9, 2, 1, 1))
        for k in ("adsiz_veya_konumsuz", "kapali", "kategori_disi", "il_disi", "kalite_esigi_alti", "osm_ile_cakisan",
                  "overture_ici_kopya"):
            self.assertEqual(v["excluded"].get(k), 1, k)
        self.assertEqual(v["raw"], v["eligible"] + sum(v["excluded"].values()))
        self.assertEqual(v["db_rows_absent_in_source"], 1)
        self.assertEqual(v["confidence_buckets"]["0.9-1.0"], 8)
        self.assertEqual(v["confidence_buckets"]["0.6-0.7"], 1)
        ev = {b["bucket"]: b for b in v["threshold_evidence"]["by_bucket"]}
        self.assertEqual((ev["0.9-1.0"]["n"], ev["0.9-1.0"]["osm_match"]), (4, 1))

    def test_3_ozet_ve_bicim(self):
        r = self.r
        self.assertEqual((r["db_total"], r["published_total"]), (4, 4))
        self.assertEqual(r["source_coverage_pct"], 33.33)
        self.assertIsNone(r["real_coverage_pct"])
        self.assertTrue(r["real_coverage_note"])
        self.assertEqual(r["reference_stats"], [{"source": "test"}])
        for k in ("generated_at", "sources", "source_coverage_note", "provinces", "districts", "neighbourhoods",
                  "categories", "missing_regions", "missing_categories", "quality", "reviews", "fill"):
            self.assertIn(k, r)
        self.assertEqual(json.loads(self.kw["out"].read_text(encoding="utf-8"))["db_total"], 4)
        p = {x["slug"]: x for x in r["provinces"]}
        self.assertEqual(set(p), {"testil", "oteki"})
        self.assertEqual((p["testil"]["db"], p["testil"]["eligible"], p["testil"]["not_imported"]), (3, 5, 4))
        self.assertEqual((p["testil"]["population"], p["testil"]["per_1000"]), (1000, 3.0))
        self.assertEqual(r["population_source"]["year"], 2025)
        self.assertTrue(p["oteki"]["low"])   # 0,2/1.000 kişi < medyanın (1,6) yarısı
        self.assertTrue(p["testil"]["low"])  # kaynak kapsamı < %95
        d = {(x["il_slug"], x["slug"]): x for x in r["districts"]}
        self.assertEqual(d[("testil", "bosilce")]["not_imported"], 2)
        self.assertIn({"il": "Öteki", "ilce": "Issız", "reason": "İlçe sınırı var, kaynaklarda uygun kayıt yok"},
                      r["missing_regions"])
        self.assertEqual(r["neighbourhoods"], {"total_polygons": 3, "with_business": 1, "without_business": 2})
        self.assertEqual(len(r["categories"]), len(coverage.categories.LABELS))
        c = {x["key"]: x for x in r["categories"]}
        self.assertEqual((c["eczane"]["eligible"], c["eczane"]["not_imported"], c["eczane"]["pct"]), (1, 1, 0.0))
        self.assertEqual(r["reviews"], {"with": 0, "without": 4})

    def test_4_kalite(self):
        q = self.r["quality"]
        self.assertEqual(q["closed_suspect"], 1)       # osm-n6 disused=yes
        self.assertEqual(q["outside_province"], 1)     # ovt-A: il 'Öteki' yazılı, konum Testil
        self.assertEqual(q["address_conflict"], 1)     # osm-n1: posta kodu 02… , il plakası 01
        self.assertEqual(self.r["quality_detail"]["address_conflict_by"], {"posta_kodu": 1})

    def test_5_saltokunur_yazmaz(self):
        con = sqlite3.connect(common.DB_PATH)
        self.assertIsNone(con.execute("SELECT 1 FROM progress WHERE key='job.status'").fetchone())
        self.assertEqual(con.execute("SELECT COUNT(*) FROM businesses").fetchone()[0], 4)
        con.close()

    def test_6_nufus_yoksa_null(self):
        r = coverage.audit(readonly=True, **dict(self.kw, ref=self.tmp / "yok.json", out=self.tmp / "c2.json"))
        self.assertEqual(r["reference_stats"], [])
        self.assertTrue(all(p["population"] is None and p["per_1000"] is None for p in r["provinces"]))

    def test_7_fill(self):
        r = coverage.fill(**self.kw)
        self.assertEqual(r["_added"], 4)
        before = json.loads((self.tmp / "coverage_before_fill.json").read_text(encoding="utf-8"))
        self.assertEqual(before["source_coverage_pct"], 33.33)
        self.assertEqual((r["db_total"], r["published_total"]), (8, 8))
        self.assertEqual(r["source_coverage_pct"], 100.0)
        self.assertEqual(r["fill"]["added"], 4)
        self.assertEqual(r["fill"]["by_source"], {"osm": 3, "overture": 1})
        self.assertEqual(r["sources"]["osm"]["not_imported"] + r["sources"]["overture"]["not_imported"], 0)
        con = sqlite3.connect(common.DB_PATH)
        row = con.execute("SELECT il,ilce,category,lat,lon FROM businesses WHERE yokla_id='osm-r1'").fetchone()
        self.assertEqual(row[:3], ("Testil", "Merkez", "hastane"))
        self.assertTrue(0.3 <= row[4] <= 0.31 and 0.6 <= row[3] <= 0.61)
        self.assertEqual(con.execute("SELECT mahalle FROM businesses WHERE yokla_id='ovt-B'").fetchone()[0], "Mah2")
        self.assertEqual(con.execute("SELECT new_count FROM runs WHERE kind='coverage'").fetchone()[0], 4)
        self.assertIsNotNone(con.execute("SELECT 1 FROM progress WHERE key='job.status'").fetchone())
        con.close()
        again = coverage.fill(**self.kw)  # ikinci çalıştırma hiçbir şey eklemez, ilk kaydı korur
        self.assertEqual((again["_added"], again["fill"]["added"], again["db_total"]), (0, 4, 8))

    def test_8_yardimcilar(self):
        self.assertEqual([coverage.bucket(c) for c in (0.1, 0.5, 0.69, 0.9, 1.0)],
                         ["<0.5", "0.5-0.6", "0.6-0.7", "0.9-1.0", "0.9-1.0"])
        from pipeline.import_overture import similar
        for a, b in (("kafe bir", "kafe bir"), ("kofteci ali", "kofteci ali usta"), ("abc", "abd"),
                     ("migros jet", "migros market"), ("eczane ayse", "eczane ayso")):
            self.assertEqual(coverage.similar(a, b), similar(a, b), (a, b))
        from pipeline.categories import classify
        self.assertEqual(classify({"amenity": "public_bath"})[0], "guzellik")
        self.assertEqual(classify({"leisure": "marina"})[0], "turistik")
        for t in ({"shop": "vacant"}, {"shop": "yes"}, {"office": "yes"}, {"amenity": "taxi"}, {"amenity": "place_of_worship"}):
            self.assertIsNone(classify(t), t)
        self.assertTrue(coverage.osm_closed({"opening_hours": "closed"}))
        self.assertFalse(coverage.osm_closed({"opening_hours": "Mo-Fr 09:00-18:00"}))


if __name__ == "__main__":
    unittest.main()

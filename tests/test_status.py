"""Güncelleme durumu, elle düzeltme, dışa aktarma farkı ve bulut (hydrate) kipi testleri.
Yalnız geçici klasör kullanır; ağa çıkmaz, gerçek veritabanına ve data/ klasörüne dokunmaz."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pipeline import common, export, hydrate, overrides, status
from pipeline.reviews_mangrove import SCHEMA as REVIEWS_SCHEMA

ROW = ("INSERT INTO businesses(yokla_id,source,source_id,name,name_norm,il,ilce,lat,lon,category,phone,updated_at,"
       "reliability,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)")


class Temel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = (common.DB_PATH, common.DATA_DIR, export.DATA_DIR)
        common.DB_PATH, common.DATA_DIR = self.tmp / "db" / "t.db", self.tmp / "data"
        export.DATA_DIR = common.DATA_DIR
        self.con = common.connect()
        self.con.executescript(REVIEWS_SCHEMA)
        rows = [("osm-n1", "osm", "n1", "Çınar Kafe", "cinar kafe", "Aydın", "Efeler", 37.84, 27.84, "kafe", None, "2026-01-02", "kaynak", None),
                ("osm-n2", "osm", "n2", "Şifa Eczanesi", "sifa eczanesi", "Aydın", "Efeler", 37.85, 27.85, "eczane", "+90 256 000 00 00", "2026-02-03", "kaynak", None),
                ("ovt-1", "overture", "1", "Deniz Otel", "deniz otel", "İzmir", "Konak", 38.42, 27.14, "otel", None, "2026-03-04", "kaynak", None),
                ("osm-n3", "osm", "n3", "Kopya", "kopya", "İzmir", "Konak", 38.42, 27.14, "otel", None, "2026-03-04", "kaynak", "yinelenen")]
        self.con.executemany(ROW, rows)
        self.con.commit()

    def tearDown(self):
        self.con.close()
        common.DB_PATH, common.DATA_DIR, export.DATA_DIR = self.old
        shutil.rmtree(self.tmp)

    def run_row(self, kind, finished, ok=1, failed=0, errors=None, new=0, upd=0):
        self.con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,failed,new_count,updated_count,errors) "
                         "VALUES(?,?,?,?,?,?,?,?)", (kind, finished, finished, ok, failed, new, upd, errors))
        self.con.commit()

    def manifest(self):
        return json.loads((common.DATA_DIR / "metadata" / "manifest.json").read_text(encoding="utf-8"))


class Durum(Temel):
    def test_basarili_islem_tarihi_olusturur(self):
        self.run_row("discover", "2026-12-22T10:00:00+00:00", ok=3, new=3)
        self.run_row("reviews", "2026-12-22T11:00:00+00:00")
        st = status.sync(self.con)
        self.assertEqual(st["last_success"], {"businesses": "2026-12-22T10:00:00+00:00",
                                              "reviews": "2026-12-22T11:00:00+00:00", "analysis": None})

    def test_basarisiz_islem_son_basarili_tarihi_degistirmez(self):
        self.run_row("reviews", "2026-12-22T11:00:00+00:00")
        status.sync(self.con)
        self.run_row("reviews", "2026-12-23T11:00:00+00:00", ok=0, failed=1, errors='["mangrove: URLError"]')
        self.run_row("discover", "2026-12-23T12:00:00+00:00", ok=0)
        self.run_row("analyze", "2026-12-23T13:00:00+00:00", ok=1, failed=2)
        st = status.sync(self.con)
        self.assertEqual(st["last_success"]["reviews"], "2026-12-22T11:00:00+00:00")
        self.assertIsNone(st["last_success"]["businesses"])
        self.assertIsNone(st["last_success"]["analysis"])
        self.assertFalse(st["last_attempt"]["ok"])
        hist = json.loads((common.DATA_DIR / "metadata" / "history.json").read_text(encoding="utf-8"))
        self.assertEqual([h["ok"] for h in hist], [False, False, False, True])

    def test_ayni_satir_iki_kez_islenmez(self):
        self.run_row("discover", "2026-12-22T10:00:00+00:00", ok=3)
        status.sync(self.con)
        status.sync(self.con)
        self.assertEqual(len(status.load()[1]), 1)

    def test_hat_hatasi_tarihleri_korur(self):
        self.run_row("discover", "2026-12-22T10:00:00+00:00", ok=3)
        status.sync(self.con)
        status.note_failure("pipeline", "doğrulama kaldı", "2026-12-24T00:00:00+00:00")
        st, hist = status.load()
        self.assertEqual(st["last_success"]["businesses"], "2026-12-22T10:00:00+00:00")
        self.assertEqual(st["last_attempt"]["ok"], False)
        self.assertEqual(hist[0]["error"], "doğrulama kaldı")


class DisaAktarma(Temel):
    def test_manifest_guncelleme_tarihleri_ve_fark(self):
        self.run_row("discover", "2026-12-22T10:00:00+00:00", ok=3, new=3)
        s1 = export.run()
        self.assertEqual((s1["isletme"], s1["yeni"]), (3, 3))  # yinelenen kayıt yayınlanmaz
        self.assertEqual(self.manifest()["updates"]["businesses"], "2026-12-22T10:00:00+00:00")
        s2 = export.run()
        self.assertEqual((s2["yazilan"], s2["yeni"], s2["degisen"], s2["silinen"]), (0, 0, 0, 0))
        self.con.execute("UPDATE businesses SET phone='+90 1' WHERE yokla_id='osm-n1'")
        self.con.execute("UPDATE businesses SET status='kaynakta_yok' WHERE yokla_id='osm-n2'")
        self.con.commit()
        s3 = export.run()
        self.assertEqual((s3["degisen"], s3["silinen"], s3["yeni"]), (1, 1, 0))

    def test_bosalan_ilce_dosyasi_kaldirilir(self):
        export.run()
        f = common.DATA_DIR / "provinces" / "izmir" / "konak.json"
        self.assertTrue(f.exists())
        self.con.execute("UPDATE businesses SET ilce='Bornova' WHERE yokla_id='ovt-1'")
        self.con.commit()
        export.run()
        self.assertFalse(f.exists())
        self.assertTrue((common.DATA_DIR / "provinces" / "izmir" / "bornova.json").exists())

    def test_elle_duzeltme_kaynagin_onune_gecer(self):
        overrides.set_override("osm-n1", {"phone": "+90 256 111 11 11", "name": "Çınar Kafe & Pasta"})
        export.run()
        d = json.loads((common.DATA_DIR / "provinces" / "aydin" / "efeler.json").read_text(encoding="utf-8"))
        row = dict(zip(d["cols"], next(r for r in d["rows"] if r[0] == "osm-n1")))
        self.assertEqual((row["name"], row["phone"], row["rel"]), ("Çınar Kafe & Pasta", "+90 256 111 11 11", "dogrulandi"))

    def test_duzeltme_dogrulamasi(self):
        for bad in ({"website": "javascript:alert(1)"}, {"category": "yok"}, {"name": ""}, {"rating": "5"},
                    {"phone": "x\x00y"}, {}):
            with self.assertRaises(ValueError, msg=bad):
                overrides.set_override("osm-n1", bad)
        with self.assertRaises(ValueError):
            overrides.set_override("../etc", {"phone": "1"})
        self.assertIsNone(overrides.get_override("osm-n1"))


class Bulut(Temel):
    def test_yayin_verisinden_veritabani_kurulur(self):
        self.run_row("discover", "2026-12-22T10:00:00+00:00", ok=3)
        export.run()
        before = sorted((common.DATA_DIR / "provinces").glob("*/*.json"))
        snap = {f: f.read_text(encoding="utf-8") for f in before}
        self.con.close()
        common.DB_PATH = self.tmp / "db2" / "t.db"
        self.assertEqual(hydrate.run(), 3)
        self.con = common.connect()
        self.assertEqual(self.con.execute("SELECT COUNT(*), SUM(source='overture') FROM businesses").fetchone(), (3, 1))
        s = export.run()  # aynı veri yeniden üretilir: hiçbir kayıt değişmez, tarihler korunur
        self.assertEqual((s["isletme"], s["yeni"], s["degisen"], s["silinen"], s["yazilan"]), (3, 0, 0, 0, 0))
        self.assertEqual({f: f.read_text(encoding="utf-8") for f in before}, snap)
        self.assertEqual(self.manifest()["updates"]["businesses"], "2026-12-22T10:00:00+00:00")
        self.assertEqual(hydrate.run(), 0)  # veritabanı varken dokunmaz


if __name__ == "__main__":
    unittest.main()

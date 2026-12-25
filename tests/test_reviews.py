"""V4.1 yorum toplama testleri: eşleştirme kuralları, şube ayrımı, mükerrer/gizleme, sayfalama ve devam,
hata durumunda veri koruma, türe göre analiz konuları, özet. Ağa çıkmaz; yalnız geçici klasör kullanır."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pipeline import analyze, common, reviews, reviews_mangrove as rm

ROW = ("INSERT INTO businesses(yokla_id,source,source_id,name,name_norm,il,ilce,lat,lon,category,updated_at,reliability,status) "
       "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)")


def rev(sig, sub, opinion="Güzel bir yer", rating=80, iat=1760000000, kid="k1", action=None, **md):
    p = {"iat": iat, "sub": sub, "rating": rating, "opinion": opinion, "metadata": md}
    if action:
        p["action"] = action
    return {"signature": sig, "kid": kid, "jwt": "x", "payload": p}


class Temel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = (common.DB_PATH, common.DATA_DIR, common.ROOT, rm.fetch, rm.get, rm.PAGE, rm.PAUSE_S)
        common.DB_PATH, common.DATA_DIR, common.ROOT = self.tmp / "db" / "t.db", self.tmp / "data", self.tmp
        self.con = common.connect()
        rm.ensure_schema(self.con)
        self.con.executemany(ROW, [
            ("osm-n1", "osm", "n1", "Çınar Kafe", "cinar kafe", "Aydın", "Efeler", 37.8400, 27.8400, "kafe", "2026-01-02", "kaynak", None),
            # aynı zincirin 2 km ötedeki ŞUBESİ: yorumlar karışmamalı
            ("osm-n2", "osm", "n2", "Çınar Kafe", "cinar kafe", "Aydın", "Efeler", 37.8580, 27.8400, "kafe", "2026-01-02", "kaynak", None),
            ("ovt-1", "overture", "1", "Deniz Otel", "deniz otel", "İzmir", "Konak", 38.4200, 27.1400, "otel", "2026-03-04", "kaynak", None),
            ("osm-n3", "osm", "n3", "Kopya", "kopya", "İzmir", "Konak", 38.42, 27.14, "otel", "2026-03-04", "kaynak", "yinelenen")])
        self.con.commit()

    def tearDown(self):
        self.con.close()
        (common.DB_PATH, common.DATA_DIR, common.ROOT, rm.fetch, rm.get, rm.PAGE, rm.PAUSE_S) = self.old
        shutil.rmtree(self.tmp)

    def feed(self, items):
        rm.fetch = lambda: {"reviews": items}
        return rm.run()

    def rows(self, q="SELECT review_id,yokla_id,hidden,match_rule FROM reviews ORDER BY review_id"):
        self.con.commit()
        return self.con.execute(q).fetchall()


class Eslestirme(Temel):
    def test_osm_kimligi_ve_konum_ad(self):
        st = self.feed([
            rev("a", "geo:37.9,27.9?q=Bambaska&u=30", osm_id="node/1"),          # ad/konum tutmasa da OSM kimliği kesin
            rev("b", "geo:38.4201,27.1401?q=Deniz Otel&u=20", opinion="Temiz", kid="k2")])
        self.assertEqual(st["kural"], {"osm_id": 1, "konum_ad": 1})
        self.assertEqual(self.rows(), [("a", "osm-n1", 0, "osm_id"), ("b", "ovt-1", 0, "konum_ad")])

    def test_subeler_karismaz(self):
        # 2. şubenin konumuna yazılan yorum yalnız o şubeye bağlanır
        self.feed([rev("s2", "geo:37.8581,27.8401?q=Çınar Kafe&u=20")])
        self.assertEqual(self.rows()[0][1], "osm-n2")
        # iki şubenin ortasında (her ikisine > 100 m) aynı adlı yorum hiçbirine bağlanmaz
        st = self.feed([rev("mid", "geo:37.8490,27.8400?q=Çınar Kafe&u=20", opinion="Orta", kid="k9")])
        self.assertEqual(st["eslesmedi"], 1)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.con.execute("SELECT reason FROM review_unmatched").fetchone()[0], "yakında aynı adlı işletme yok")

    def test_ad_tutmuyorsa_ya_da_site_adresiyse_baglanmaz(self):
        st = self.feed([
            rev("x", "geo:37.8400,27.8400?q=Bambaşka Lokanta&u=20"),
            rev("w", "https://cinarkafe.example/", opinion="Web yorumu", kid="k3"),
            rev("y", "geo:48.85,2.35?q=Çınar Kafe&u=20", opinion="Paris", kid="k4"),
            rev("z", "urn:maresi:abc", opinion="alt yorum", kid="k5"),
            rev("d", "geo:38.42,27.14?q=Kopya&u=20", opinion="mükerrer kayıt", kid="k6")])   # yayınlanmayan kayıt
        self.assertEqual(self.rows(), [])
        self.assertEqual((st["web_baglanmadi"], st["kapsam_disi"], st["konumsuz"], st["eslesmedi"]), (1, 2, 1, 2))

    def test_gereksiz_kisisel_veri_saklanmaz(self):
        self.feed([rev("a", "geo:37.84,27.84?q=Çınar Kafe&u=20", nickname="gezgin", given_name="Ayşe", family_name="Yılmaz",
                       age=31, gender="female", osm_id="node/1")])
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(reviews)")}
        self.assertFalse(cols & {"given_name", "family_name", "age", "gender", "kid", "jwt"})
        row = dict(zip([d[0] for d in self.con.execute("SELECT * FROM reviews").description], self.rows("SELECT * FROM reviews")[0]))
        blob = json.dumps(row, ensure_ascii=False)
        for secret in ("Ayşe", "Yılmaz", "female", "k1"):
            self.assertNotIn(secret, blob)
        self.assertEqual((row["author"], row["source"], row["license"]), ("gezgin", "mangrove", "CC BY 4.0"))
        self.assertTrue(row["fetched_at"] and row["created_at"] and row["url"].startswith("https://mangrove.reviews/"))


class MukerrerVeGizleme(Temel):
    G = "geo:37.84,27.84?q=Çınar Kafe&u=20"

    def test_ayni_yorum_ve_ayni_metin_tekrar_eklenmez(self):
        a = rev("a", self.G, opinion="Kahvesi iyi")
        self.assertEqual(self.feed([a])["yeni"], 1)
        self.assertEqual(self.feed([a])["yeni"], 0)                      # aynı kaynak kimliği
        self.assertEqual(self.feed([a, rev("a2", self.G, opinion="Kahvesi iyi", kid="k2")])["yeni"], 0)   # aynı metin
        self.assertEqual(len(self.rows()), 1)

    def test_bildirilen_ve_duzenlenen_yorum(self):
        self.feed([rev("a", self.G, opinion="İlk hâli", iat=100), rev("b", self.G, opinion="Başka yorum", kid="k2", iat=110)])
        self.feed([rev("a", self.G, opinion="İlk hâli", iat=100), rev("b", self.G, opinion="Başka yorum", kid="k2", iat=110),
                   rev("a-yeni", self.G, opinion="Düzeltilmiş hâli", iat=200, action="edit"),
                   rev("r", "urn:maresi:b", opinion=None, rating=None, kid="k7", iat=210, action="report_abuse")])
        self.assertEqual({r[0]: r[2] for r in self.rows()}, {"a": 1, "a-yeni": 0, "b": 1})
        self.assertEqual(self.con.execute("SELECT reviews_accessed FROM businesses WHERE yokla_id='osm-n1'").fetchone()[0], 1)

    def test_tarama_durumu_ve_ozet(self):
        self.feed([rev("a", self.G)])
        s = reviews.summary(write=False)
        self.assertEqual((s["total_businesses"], s["scanned"], s["with_reviews"], s["without_reviews"]), (3, 3, 1, 2))
        self.assertEqual((s["reviews_total"], s["reviews_pending"], s["reviews_analyzed"]), (1, 1, 0))
        self.assertEqual([x["key"] for x in s["sources"] if x["collect"]], ["mangrove"])
        self.assertTrue(s["last_success"])


class HataVeSayfalama(Temel):
    def test_kaynak_hatasinda_veri_ve_tarih_korunur(self):
        self.feed([rev("a", "geo:37.84,27.84?q=Çınar Kafe&u=20")])
        ok = reviews.summary(write=False)["last_success"]

        def boom():
            raise OSError("ağ yok")
        rm.fetch = boom
        with self.assertRaises(SystemExit):
            rm.run()
        s = reviews.summary(write=False)
        self.assertEqual((s["last_success"], s["reviews_total"], len(s["failed_queries"])), (ok, 1, 1))

    def test_sayfalama_ve_kaldigi_yerden_devam(self):
        rm.PAGE, rm.PAUSE_S = 2, 0
        data = [rev(f"s{i}", "geo:48.85,2.35?q=X&u=1", opinion=f"metin\u2028{i}", kid=f"k{i}") for i in range(5)]
        calls, state = [], {"fail_at": 2}

        def get(url):
            off = int(url.rsplit("offset=", 1)[1])
            calls.append(off)
            if off == state["fail_at"]:
                state["fail_at"] = None
                raise OSError("kesinti")
            return {"reviews": data[off:off + 2]}
        rm.get = get
        with self.assertRaises(SystemExit):
            rm.run(full=True)
        st = rm.run(full=True)                       # ikinci çalıştırma 0'dan değil, kaldığı sayfadan sürer
        self.assertEqual(calls, [0, 2, 2, 4])
        self.assertEqual((st["gelen"], st["kip"]), (5, "full"))
        lines = [x for x in (self.tmp / ".cache" / "mangrove" / "all.jsonl").read_text(encoding="utf-8").split("\n") if x]
        self.assertEqual(len(lines), 5)              # U+2028 içeren metin satırı bölmez


class Analiz(Temel):
    def test_konular_isletme_turune_gore(self):
        kafe, otel, eczane = (set(analyze.aspects_for(c)) for c in ("kafe", "otel", "eczane"))
        self.assertTrue(set(analyze.COMMON) <= kafe & otel & eczane)
        self.assertNotEqual(kafe, otel)
        self.assertNotEqual(otel, eczane)
        self.assertEqual(analyze.group_of("bilinmeyen-tur"), "genel")

    def test_degismeyen_yorum_yeniden_analiz_edilmez(self):
        self.feed([rev("a", "geo:37.84,27.84?q=Çınar Kafe&u=20", opinion="Kahvesi iyi")])
        self.con.executescript(analyze.TABLE)
        analyze.ensure_schema(self.con)
        self.assertEqual(len(analyze.pending(self.con, "m")), 1)
        th = self.con.execute("SELECT text_hash FROM reviews").fetchone()[0]
        self.con.execute("INSERT INTO review_analysis(text_hash,model,review_id,result,rejected,flagged,ms,created_at,aspects) "
                         "VALUES(?,?,?,?,0,0,1,'2026-01-01',?)", (th, "m", "a", "[]", f"{analyze.ASPECT_V}:{analyze.group_of('kafe')}"))
        self.assertEqual(analyze.pending(self.con, "m"), [])
        self.con.execute("UPDATE review_analysis SET aspects='v1:genel'")      # eski konu kümesi: yeniden analiz gerekir
        self.assertEqual(len(analyze.pending(self.con, "m")), 1)
        self.con.execute("UPDATE review_analysis SET aspects=?", (f"{analyze.ASPECT_V}:{analyze.group_of('kafe')}",))
        self.con.execute("UPDATE reviews SET hidden=1")                          # gizlenen yorum analiz edilmez
        self.assertEqual(analyze.pending(self.con, "m"), [])

    def test_ayni_metin_farkli_turde_surekli_yeniden_analiz_edilmez(self):
        self.feed([rev("a", "geo:37.84,27.84?q=Çınar Kafe&u=20", opinion="."),
                   rev("b", "geo:38.42,27.14?q=Deniz Otel&u=20", opinion=".", kid="k2")])
        self.con.executescript(analyze.TABLE)
        analyze.ensure_schema(self.con)
        self.assertEqual(len(analyze.pending(self.con, "m")), 2)
        th = self.con.execute("SELECT text_hash FROM reviews").fetchone()[0]
        self.con.execute("INSERT INTO review_analysis(text_hash,model,review_id,result,rejected,flagged,ms,created_at,aspects) "
                         "VALUES(?,?,?,?,0,0,1,'2026-01-01',?)", (th, "m", "a", "[]", f"{analyze.ASPECT_V}:{analyze.group_of('kafe')}"))
        self.assertEqual(analyze.pending(self.con, "m"), [])

    def test_yeterlilik_esikleri(self):
        self.assertEqual((analyze.MIN_LIMITED, analyze.MIN_FIRM), (3, 10))


if __name__ == "__main__":
    unittest.main()

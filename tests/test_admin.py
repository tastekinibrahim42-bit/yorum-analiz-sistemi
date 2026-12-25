"""admin/server.py testleri. Yalnız geçici dosyalarda çalışır; data_local'a yazmaz.

Çalıştırma:  cd ~/yorum-analiz-sistemi && python3 -m unittest tests.test_admin -v
"""
import http.client
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from admin import server as admin_server  # noqa: E402
from pipeline.common import SCHEMA, fold  # noqa: E402

# (yokla_id, source, source_id, name, il, ilce, mahalle, address, category, phone, website,
#  opening_hours, rating, reviews_accessed, reviews_analyzed, reliability)  -- TEST VERİSİ, gerçek değil
BIZ = [
    ("t1", "osm", "n1", "Test Kafe A", "Ankara", "Çankaya", "Kızılay", "Test Sk. 1", "kafe", "0312", "http://a.test", "Mo-Su", None, 10, 4, "kaynak"),
    ("t2", "osm", "n2", "Test Kafe B", "Ankara", "Çankaya", None, None, "kafe", None, None, None, None, None, None, "kaynak"),
    ("t3", "osm", "n3", "Test Lokanta", "Ankara", "Keçiören", None, "", "restoran", None, None, None, None, 5, 0, "supheli"),
    ("t4", "osm", "n4", "Test Berber", "İzmir", "Konak", "Alsancak", "Test Cd. 2", "berber", "0232", None, None, None, None, None, "kaynak"),
    ("t5", "google-manuel", "g1", "Test Otel", "İzmir", None, None, None, "otel", None, None, None, 4.5, 20, 20, "dogrulandi"),
    ("t6", "osm", "n6", "Test İlsiz", None, None, None, None, None, None, None, None, None, None, None, "supheli"),
]


def make_db(path, fill=True):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    if fill:
        con.executemany(
            "INSERT INTO businesses(yokla_id,source,source_id,name,name_norm,il,ilce,mahalle,address,category,"
            "phone,website,opening_hours,rating,reviews_accessed,reviews_analyzed,reliability,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'2026-12-22T10:00:00+00:00')",
            [(b[0], b[1], b[2], b[3], fold(b[3])) + b[4:] for b in BIZ])
        con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,failed,new_count,updated_count,remaining,note)"
                    " VALUES('discover','2026-12-22T10:00:00+00:00','2026-12-22T10:00:10+00:00',6,1,6,0,0,?)",
                    (json.dumps({"toplam_sn": 10.0, "isletme_sn": 3, "tepe_ram_mb": 50}),))
        con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,reviews_accessed,remaining,note)"
                    " VALUES('reviews','2026-12-22T11:00:00+00:00','2026-12-22T11:01:40+00:00',50,300,200,'duz metin not')")
        con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,note) VALUES('export','x','x',6,NULL)")
        con.executemany("INSERT INTO review_queue(a_id,b_id,reason,score,created_at,resolved) VALUES(?,?,?,?,?,?)",
                        [("t1", "t2", "ad benzer", 0.9, "2026-12-22T10:05:00+00:00", 0),
                         ("t3", "t4", "konum yakın", 0.7, "2026-12-22T10:05:00+00:00", 0),
                         ("t4", "yok-id", "<script>alert(1)</script>", 0.5, "2026-12-22T10:05:00+00:00", 0),
                         ("t5", "t6", "çözülmüş", 0.99, "2026-12-22T10:05:00+00:00", 1)])
        con.execute("INSERT INTO progress VALUES('osm.snapshot','2026-12-22')")
    con.commit()
    con.close()


# Zararsız sahte iş komutları: testler gerçek veri hattını ASLA başlatmaz.
FAKE_JOBS = {
    "discover": [sys.executable, "-c", "import time; print('basladi', flush=True); time.sleep(60)"],
    "export": [sys.executable, "-c", "print('tamam')"],
    "dedupe": [sys.executable, "-c", "import sys; print('hata'); sys.exit(7)"],
}


def _no_network(url, timeout=10):
    raise AssertionError("testte ağ çağrısı yapılmamalı")


class ServerCase(unittest.TestCase):
    fill = True
    create_db = True

    @classmethod
    def extras(cls):
        return {}

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="yokla_admin_test_"))
        cls.db = cls.tmp / "test.db"
        cls.data = cls.tmp / "data"
        if cls.create_db:
            make_db(cls.db, cls.fill)
        cls.root = cls.tmp  # proje kökü yerine geçici klasör: gerçek depoya/git'e dokunulmaz
        cls.prepare()
        kw = {"root": cls.root, "logs_dir": cls.tmp / "logs", "job_commands": FAKE_JOBS, "live_fetch": _no_network}
        kw.update(cls.extras())
        cls.srv = admin_server.make_server(port=0, db_path=cls.db, data_dir=cls.data, cache_ttl=0, quiet=True, **kw)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def prepare(cls):
        pass

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.thread.join(5)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def request(self, method, path, body=None, headers=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.putrequest(method, path, skip_host=True)
            c.putheader("Host", host or f"127.0.0.1:{self.port}")
            data = None
            if body is not None:
                data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
                c.putheader("Content-Length", str(len(data)))
            for k, v in (headers or {}).items():
                c.putheader(k, v)
            c.endheaders(data)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def get(self, path):
        st, _h, raw = self.request("GET", path)
        return st, json.loads(raw)

    def post(self, path, body, origin="self", ctype="application/json"):
        h = {}
        if origin == "self":
            origin = f"http://127.0.0.1:{self.port}"
        if origin:
            h["Origin"] = origin
        if ctype:
            h["Content-Type"] = ctype
        st, _h, raw = self.request("POST", path, body, h)
        return st, json.loads(raw)

    def progress(self):
        con = sqlite3.connect(self.db)
        try:
            return dict(con.execute("SELECT key, value FROM progress"))
        finally:
            con.close()


class TestFilled(ServerCase):
    @classmethod
    def prepare(cls):
        (cls.data / "provinces" / "ankara").mkdir(parents=True)
        for i, n in enumerate([10, 700, 300, 50, 600, 20, 500]):
            (cls.data / "provinces" / "ankara" / f"f{i}.json").write_bytes(b"x" * n)

    def test_binds_loopback_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")
        self.assertNotEqual(admin_server.DEFAULT_PORT, 8765)
        self.assertEqual(admin_server.DEFAULT_PORT, 8790)

    def test_summary(self):
        st, d = self.get("/api/summary")
        self.assertEqual(st, 200)
        self.assertTrue(d["available"])
        self.assertEqual(d["total_businesses"], 6)
        self.assertEqual(d["provinces"], 2)
        self.assertEqual(d["districts"], 3)
        self.assertEqual(d["categories"], 4)
        self.assertEqual((d["businesses_with_reviews"], d["businesses_without_reviews"]), (3, 3))
        self.assertEqual(d["reviews_accessed"], 35)
        self.assertEqual(d["reviews_analyzed"], 24)
        self.assertEqual(d["suspicious"], 2)
        self.assertEqual(d["queue_open"], 3)
        self.assertEqual(d["last_updated_at"], "2026-12-22T10:00:00+00:00")

    def test_provinces(self):
        st, d = self.get("/api/provinces")
        self.assertEqual(st, 200)
        by = {i["il"]: i for i in d["items"]}
        self.assertEqual(by["Ankara"]["count"], 3)
        self.assertEqual(by["İzmir"]["count"], 2)
        self.assertEqual(by[None]["count"], 1)
        self.assertEqual(by["Ankara"]["districts"], 2)
        self.assertEqual(d["items"][0]["il"], "Ankara")
        self.assertEqual(sum(i["count"] for i in d["items"]), 6)

    def test_districts(self):
        st, d = self.get("/api/districts?il=Ankara")
        self.assertEqual(st, 200)
        self.assertEqual({i["ilce"]: i["count"] for i in d["items"]}, {"Çankaya": 2, "Keçiören": 1})
        st, d = self.get("/api/districts?il=%C4%B0zmir")
        self.assertEqual({i["ilce"]: i["count"] for i in d["items"]}, {"Konak": 1, None: 1})
        st, d = self.get("/api/districts?il=Yok")
        self.assertEqual((st, d["items"]), (200, []))
        st, d = self.get("/api/districts")
        self.assertEqual(st, 400)

    def test_districts_sql_injection_is_inert(self):
        st, d = self.get("/api/districts?il=Ankara%27%20OR%20%271%27%3D%271")
        self.assertEqual((st, d["items"]), (200, []))

    def test_categories_and_sources(self):
        st, d = self.get("/api/categories")
        self.assertEqual(st, 200)
        self.assertEqual({i["key"]: i["count"] for i in d["items"]},
                         {"kafe": 2, "restoran": 1, "berber": 1, "otel": 1, None: 1})
        st, d = self.get("/api/sources")
        self.assertEqual({i["key"]: i["count"] for i in d["items"]}, {"osm": 5, "google-manuel": 1})

    def test_missing(self):
        st, d = self.get("/api/missing")
        self.assertEqual(st, 200)
        self.assertEqual(d["total"], 6)
        by = {f["field"]: f for f in d["fields"]}
        self.assertEqual(list(by), ["address", "phone", "website", "opening_hours", "ilce", "mahalle", "rating"])
        self.assertEqual(by["address"]["missing"], 4)  # 3 NULL + 1 boş metin
        self.assertEqual(by["phone"]["missing"], 4)
        self.assertEqual(by["website"]["missing"], 5)
        self.assertEqual(by["opening_hours"]["missing"], 5)
        self.assertEqual(by["ilce"]["missing"], 2)
        self.assertEqual(by["mahalle"]["missing"], 4)
        self.assertEqual(by["rating"]["missing"], 5)
        self.assertAlmostEqual(by["rating"]["ratio"], 5 / 6, places=5)

    def test_runs(self):
        st, d = self.get("/api/runs")
        self.assertEqual(st, 200)
        self.assertEqual(d["total"], 3)
        self.assertEqual([r["kind"] for r in d["items"]], ["export", "reviews", "discover"])
        disc = d["items"][2]
        self.assertEqual((disc["ok"], disc["failed"], disc["new_count"], disc["updated_count"],
                          disc["duplicates"], disc["remaining"]), (6, 1, 6, 0, 0, 0))
        self.assertEqual(disc["note"]["isletme_sn"], 3)
        self.assertEqual(disc["speed"]["items_per_s"], 3)
        self.assertEqual(disc["speed"]["rate_source"], "note.isletme_sn")
        self.assertEqual(disc["speed"]["duration_s"], 10.0)
        self.assertIsNone(disc["speed"]["eta_s"])  # kalan 0 → tahmin yok
        self.assertEqual(d["items"][1]["note"], "duz metin not")
        st, d = self.get("/api/runs?limit=1")
        self.assertEqual(len(d["items"]), 1)
        st, d = self.get("/api/runs?limit=abc")
        self.assertEqual(st, 400)

    def test_speed_only_from_measured_values(self):
        st, d = self.get("/api/speed")
        self.assertEqual(st, 200)
        by = {i["kind"]: i for i in d["items"]}
        rev = by["reviews"]  # 50 kayıt / 100 sn (zaman damgası farkı), 300 yorum, 200 kalan
        self.assertEqual(rev["duration_s"], 100.0)
        self.assertEqual(rev["items_per_s"], 0.5)
        self.assertEqual(rev["reviews_per_min"], 180.0)
        self.assertEqual(rev["eta_s"], 400)
        exp = by["export"]  # süre ölçümü yok → hiçbir hız değeri üretilmez
        for k in ("duration_s", "items_per_s", "reviews_per_min", "eta_s"):
            self.assertIsNone(exp[k], k)

    def test_queue_paging(self):
        st, d = self.get("/api/queue?size=2&page=1")
        self.assertEqual(st, 200)
        self.assertEqual((d["total"], d["pages"], d["suspicious"]), (3, 2, 2))
        self.assertEqual([q["score"] for q in d["items"]], [0.9, 0.7])
        self.assertEqual(d["items"][0]["a_name"], "Test Kafe A")
        st, d = self.get("/api/queue?size=2&page=2")
        self.assertEqual(len(d["items"]), 1)
        self.assertIsNone(d["items"][0]["b_name"])
        self.assertEqual(d["items"][0]["reason"], "<script>alert(1)</script>")  # ham döner; sayfa textContent ile yazar
        st, d = self.get("/api/queue?size=2&page=9")
        self.assertEqual((st, d["items"]), (200, []))

    def test_progress_excludes_control_keys(self):
        st, d = self.get("/api/progress")
        self.assertEqual(st, 200)
        self.assertIn({"key": "osm.snapshot", "value": "2026-12-22"}, d["items"])
        self.assertFalse([i for i in d["items"] if i["key"].startswith("control.")])

    def test_storage(self):
        st, d = self.get("/api/storage")
        self.assertEqual(st, 200)
        self.assertTrue(d["db"]["exists"])
        self.assertEqual(d["db"]["size"], os.path.getsize(self.db))
        self.assertEqual(d["data"]["file_count"], 7)
        self.assertEqual(d["data"]["total_size"], 2180)
        self.assertEqual([f["size"] for f in d["data"]["largest"]], [700, 600, 500, 300, 50])
        self.assertEqual(d["data"]["largest"][0]["path"], os.path.join("provinces", "ankara", "f1.json"))

    def test_unknown_api_404(self):
        st, _ = self.get("/api/nope")
        self.assertEqual(st, 404)

    # ---- kontroller
    def test_control_pause_and_resume(self):
        st, d = self.post("/api/control/pause", {"paused": True})
        self.assertEqual((st, d["paused"]), (200, True))
        self.assertEqual(self.progress()["control.paused"], "1")
        st, d = self.get("/api/control")
        self.assertTrue(d["paused"])
        st, d = self.post("/api/control/pause", {"paused": False})
        self.assertEqual((st, d["paused"]), (200, False))
        self.assertEqual(self.progress()["control.paused"], "0")

    def test_control_pause_invalid(self):
        before = self.progress()
        for body in ({"paused": "1"}, {"paused": 1}, {}, {"paused": True, "key": "osm.snapshot"}, [True]):
            st, d = self.post("/api/control/pause", body)
            self.assertEqual(st, 400, body)
        st, _h, _raw = self.request("POST", "/api/control/pause", b"{bozuk", {
            "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"})
        self.assertEqual(st, 400)
        self.assertEqual(self.progress(), before)

    def test_control_priority_valid(self):
        st, d = self.post("/api/control/priority", {"provinces": ["İzmir", "Ankara"]})
        self.assertEqual((st, d["priority"]), (200, ["İzmir", "Ankara"]))
        self.assertEqual(json.loads(self.progress()["control.priority"]), ["İzmir", "Ankara"])
        st, d = self.get("/api/control")
        self.assertEqual(d["priority"], ["İzmir", "Ankara"])
        st, d = self.post("/api/control/priority", {"provinces": []})
        self.assertEqual((st, d["priority"]), (200, []))
        self.assertEqual(self.progress()["control.priority"], "[]")

    def test_control_priority_invalid(self):
        self.post("/api/control/priority", {"provinces": ["Ankara"]})
        before = self.progress()
        bad = [{"provinces": ["Atlantis"]}, {"provinces": ["Ankara", "Atlantis"]}, {"provinces": "Ankara"},
               {"provinces": [1]}, {"provinces": ["Ankara", "Ankara"]}, {"provinces": [""]},
               {"provinces": ["ankara"]}, {"provinces": ["Ankara'; DROP TABLE progress;--"]},
               {"provinces": ["Ankara"], "x": 1}, {}]
        for body in bad:
            st, d = self.post("/api/control/priority", body)
            self.assertEqual(st, 400, body)
            self.assertIn("error", d)
        self.assertEqual(self.progress(), before)

    def test_post_origin_and_host_rejected(self):
        before = self.progress()
        for origin in ("http://evil.example", f"http://evil.example:{self.port}", "null",
                       f"https://127.0.0.1:{self.port}", "http://127.0.0.1:1", None):
            st, d = self.post("/api/control/pause", {"paused": True}, origin=origin)
            self.assertEqual(st, 403, origin)
        st, _h, _raw = self.request("POST", "/api/control/pause", {"paused": True}, {
            "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}, host="evil.example")
        self.assertEqual(st, 403)
        st, _h, _raw = self.request("GET", "/api/summary", host=f"evil.example:{self.port}")
        self.assertEqual(st, 403)
        self.assertEqual(self.progress(), before)

    def test_post_localhost_origin_accepted(self):
        st, d = self.post("/api/control/pause", {"paused": False}, origin=f"http://localhost:{self.port}")
        self.assertEqual(st, 200)

    def test_post_content_type_and_unknown_path(self):
        st, _ = self.post("/api/control/pause", {"paused": True}, ctype="text/plain")
        self.assertEqual(st, 415)
        st, _ = self.post("/api/control/other", {"key": "osm.snapshot", "value": "x"})
        self.assertEqual(st, 404)
        st, _ = self.post("/api/summary", {})
        self.assertEqual(st, 404)
        self.assertEqual(self.progress()["osm.snapshot"], "2026-12-22")

    def test_write_methods_other_than_post_rejected(self):
        for m in ("PUT", "DELETE", "PATCH"):
            st, _h, _raw = self.request(m, "/api/control/pause", {"paused": True}, {
                "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"})
            self.assertEqual(st, 405, m)
        st, _h, _raw = self.request("GET", "/api/control/pause")
        self.assertEqual(st, 404)

    # ---- statik
    def test_index_served_with_csp(self):
        for p in ("/", "/index.html"):
            st, h, raw = self.request("GET", p)
            self.assertEqual(st, 200)
            self.assertIn("text/html", h["Content-Type"])
            page = raw.decode("utf-8")
            self.assertIn("YOKLA ADMIN PANEL", page)
            self.assertIn("Yalnız bu bilgisayar", page)
            self.assertIn("script-src 'sha256-", h["Content-Security-Policy"])
            self.assertNotIn("unsafe-inline", h["Content-Security-Policy"])
            self.assertEqual(h["X-Content-Type-Options"], "nosniff")

    def test_page_has_no_external_requests_or_innerhtml(self):
        html = (ROOT / "admin" / "index.html").read_text(encoding="utf-8")
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(",
                    "http://", "https://", "//cdn", "@import", ' style="', " onclick="):
            self.assertFalse(bad in html, bad)

    def test_path_traversal_rejected(self):
        paths = ["/../pipeline/common.py", "/../../etc/passwd", "/%2e%2e/pipeline/common.py",
                 "/..%2fCLAUDE.md", "/%2e%2e%2f%2e%2e%2fetc%2fpasswd", "/..%5cpipeline%5ccommon.py",
                 "/static/../../CLAUDE.md", "//etc/passwd", "/..", "/%00"]
        for p in paths:
            st, _h, raw = self.request("GET", p)
            self.assertIn(st, (403, 404), p)
            self.assertNotIn(b"SCHEMA", raw, p)
            self.assertNotIn(b"root:", raw, p)

    def test_server_source_not_served(self):
        st, _h, raw = self.request("GET", "/server.py")
        self.assertEqual(st, 404)
        self.assertNotIn(b"ThreadingHTTPServer", raw)


class TestEmptyTables(ServerCase):
    fill = False

    def test_all_endpoints_ok_with_empty_tables(self):
        st, d = self.get("/api/summary")
        self.assertEqual((st, d["available"], d["total_businesses"]), (200, True, 0))
        self.assertIsNone(d["reviews_accessed"])
        self.assertIsNone(d["reviews_analyzed"])
        self.assertIsNone(d["last_updated_at"])
        for p in ("/api/provinces", "/api/categories", "/api/sources", "/api/districts?il=Ankara",
                  "/api/runs", "/api/speed", "/api/queue", "/api/progress"):
            st, d = self.get(p)
            self.assertEqual((st, d["available"], d["items"]), (200, True, []), p)
        st, d = self.get("/api/missing")
        self.assertEqual(d["total"], 0)
        self.assertTrue(all(f["ratio"] is None and f["missing"] is None for f in d["fields"]))
        st, d = self.get("/api/control")
        self.assertEqual((d["paused"], d["paused_set"], d["priority"]), (False, False, []))
        st, d = self.get("/api/storage")
        self.assertEqual((st, d["data"]["exists"], d["data"]["total_size"], d["data"]["largest"]),
                         (200, False, None, []))

    def test_priority_rejected_when_no_provinces(self):
        st, d = self.post("/api/control/priority", {"provinces": ["Ankara"]})
        self.assertEqual((st, d["error"]), (400, "bilinmeyen_il"))


class TestNoDb(ServerCase):
    create_db = False

    def test_endpoints_report_no_data_without_crashing(self):
        for p in ("/api/summary", "/api/provinces", "/api/districts?il=Ankara", "/api/categories", "/api/sources",
                  "/api/missing", "/api/runs", "/api/speed", "/api/queue", "/api/control", "/api/progress"):
            st, d = self.get(p)
            self.assertEqual((st, d), (200, {"available": False, "reason": "db_yok"}), p)
        st, d = self.get("/api/storage")
        self.assertEqual((st, d["db"]["exists"], d["db"]["size"]), (200, False, None))
        st, _h, _raw = self.request("GET", "/")
        self.assertEqual(st, 200)
        st, d = self.get("/api/jobs")
        self.assertEqual((st, d["running"], d["status"], d["history"], d["paused"]), (200, None, None, [], None))
        st, d = self.get("/api/errors")
        self.assertEqual((st, d), (200, {"runs_available": False, "runs": [], "jobs": []}))
        st, d = self.get("/api/live")
        self.assertEqual((st, d["local"], d["local_error"], d["checked"]), (200, None, "manifest_yok", False))
        self.assertFalse((self.tmp / "logs").exists())  # okuma uçları dosya/klasör oluşturmaz

    def test_post_does_not_create_db(self):
        st, d = self.post("/api/control/pause", {"paused": True})
        self.assertEqual((st, d["error"]), (503, "db_yok"))
        st, d = self.post("/api/control/priority", {"provinces": ["Ankara"]})
        self.assertEqual(st, 503)
        self.assertFalse(self.db.exists())


class TestZeroByteDb(ServerCase):
    create_db = False

    @classmethod
    def prepare(cls):
        cls.db.write_bytes(b"")

    def test_missing_tables_reported_as_no_data(self):
        for p in ("/api/summary", "/api/provinces", "/api/runs", "/api/queue", "/api/control", "/api/missing"):
            st, d = self.get(p)
            self.assertEqual((st, d), (200, {"available": False, "reason": "tablo_yok"}), p)
        st, d = self.post("/api/control/pause", {"paused": True})
        self.assertEqual((st, d["error"]), (503, "tablo_yok"))


class TestJobs(ServerCase):
    def wait_idle(self, timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            st, d = self.get("/api/jobs")
            if d["running"] is None:
                return d
            time.sleep(0.1)
        self.fail("iş zamanında bitmedi")

    def tearDown(self):
        st, d = self.get("/api/jobs")
        if d["running"]:
            self.post("/api/jobs/stop", {})
            self.wait_idle()

    def test_start_conflict_log_and_stop(self):
        st, d = self.post("/api/jobs/start", {"job": "discover"})
        self.assertEqual(st, 200, d)
        run = d["running"]
        self.assertEqual(run["job"], "discover")
        self.assertRegex(run["log"], r"^job_\d{8}T\d{6}Z_discover(-\d+)?\.log$")
        self.assertTrue((self.tmp / "logs" / run["log"]).is_file())
        self.assertTrue((self.tmp / "logs" / "jobs.json").is_file())
        st, d2 = self.post("/api/jobs/start", {"job": "export"})  # aynı anda tek iş
        self.assertEqual((st, d2["error"]), (409, "is_calisiyor"))
        st, d2 = self.get("/api/jobs")
        self.assertEqual(d2["running"]["pid"], run["pid"])
        self.assertIsInstance(d2["running"]["elapsed_s"], float)
        end = time.time() + 10
        while time.time() < end:
            st, lg = self.get("/api/jobs/log?name=" + run["log"])
            if "basladi" in lg["lines"]:
                break
            time.sleep(0.1)
        self.assertIn("basladi", lg["lines"])
        st, d3 = self.post("/api/jobs/stop", {})
        self.assertEqual(st, 200, d3)
        d4 = self.wait_idle()
        rec = next(j for j in d4["history"] if j["log"] == run["log"])
        self.assertEqual((rec["state"], rec["exit_code"]), ("stopped", -signal.SIGTERM))
        self.assertIsNotNone(rec["finished_at"])
        with self.assertRaises(ProcessLookupError):
            os.kill(run["pid"], 0)
        st, d5 = self.post("/api/jobs/stop", {})
        self.assertEqual((st, d5["error"]), (409, "calisan_is_yok"))
        st, e = self.get("/api/errors")
        self.assertIn(run["log"], [j["log"] for j in e["jobs"]])

    def test_finished_and_failed_exit_codes(self):
        st, d = self.post("/api/jobs/start", {"job": "export"})
        self.assertEqual(st, 200, d)
        ok_log = d["running"]["log"]
        self.wait_idle()
        st, d = self.post("/api/jobs/start", {"job": "dedupe"})
        self.assertEqual(st, 200, d)
        bad_log = d["running"]["log"]
        d = self.wait_idle()
        by = {j["log"]: j for j in d["history"]}
        self.assertEqual((by[ok_log]["state"], by[ok_log]["exit_code"]), ("finished", 0))
        self.assertEqual((by[bad_log]["state"], by[bad_log]["exit_code"]), ("finished", 7))
        st, lg = self.get("/api/jobs/log?name=" + ok_log + "&tail=50")
        self.assertIn("tamam", lg["lines"])
        self.assertTrue(any("çıkış kodu: 0" in ln for ln in lg["lines"]))
        st, e = self.get("/api/errors")
        self.assertEqual(st, 200)
        logs = [j["log"] for j in e["jobs"]]
        self.assertIn(bad_log, logs)
        self.assertNotIn(ok_log, logs)
        self.assertTrue(e["runs_available"])
        self.assertEqual([(r["kind"], r["failed"]) for r in e["runs"]], [("discover", 1)])

    def test_invalid_job_rejected_and_input_never_in_command(self):
        before = sorted(p.name for p in (self.tmp / "logs").glob("*")) if (self.tmp / "logs").is_dir() else []
        for body in ({"job": "rm -rf /"}, {"job": "discover; id"}, {"job": ["discover"]}, {"job": None}, {},
                     {"job": "discover", "args": ["--x"]}, {"job": "export", "cmd": "id"}, {"job": "__class__"}):
            st, d = self.post("/api/jobs/start", body)
            self.assertEqual(st, 400, body)
        st, d = self.post("/api/jobs/stop", {"pid": 1})
        self.assertEqual(st, 400)
        st, d = self.get("/api/jobs")
        self.assertIsNone(d["running"])
        after = sorted(p.name for p in (self.tmp / "logs").glob("*")) if (self.tmp / "logs").is_dir() else []
        self.assertEqual(before, after)
        # varsayılan komut haritası sabittir ve yalnız python -m pipeline.* içerir
        cmds = admin_server.default_job_commands(ROOT)
        self.assertEqual(set(cmds), {"discover", "update", "overture", "export", "dedupe", "analyze", "full",
                                     "reviews", "reviews_full", "reviews_retry", "backup", "coverage", "coverage_fill"})
        for argv in cmds.values():
            self.assertEqual(argv[1], "-m")
            self.assertTrue(argv[2].startswith("pipeline."))
        self.assertEqual(cmds["full"][2:], ["pipeline.run", "discover", "update"])
        self.assertEqual(cmds["overture"][2:], ["pipeline.import_overture"])
        self.assertEqual(cmds["reviews"][2:], ["pipeline.reviews"])
        self.assertEqual(cmds["backup"][2:], ["pipeline.backup"])
        self.assertEqual(cmds["coverage"][2:], ["pipeline.coverage"])
        self.assertEqual(cmds["coverage_fill"][2:], ["pipeline.coverage", "--fill"])

    def test_log_path_traversal_rejected(self):
        (self.tmp / "logs").mkdir(exist_ok=True)
        (self.tmp / "logs" / "ornek.log").write_text("a\nb\nc\n", encoding="utf-8")
        (self.tmp / "gizli.log").write_text("SIR", encoding="utf-8")
        for name in ("../gizli.log", "..%2Fgizli.log", "%2e%2e%2fgizli.log", "/etc/passwd", "..%2Ftest.db",
                     "jobs.json", "alt/ornek.log", "ornek.log%00", "..log", "", "ornek.txt",
                     str(self.tmp / "gizli.log").replace("/", "%2F")):
            st, _h, raw = self.request("GET", "/api/jobs/log?name=" + name)
            self.assertEqual(st, 400, name)
            self.assertNotIn(b"SIR", raw)
        st, d = self.get("/api/jobs/log?name=yok.log")
        self.assertEqual(st, 404)
        st, d = self.get("/api/jobs/log?name=ornek.log&tail=2")
        self.assertEqual((st, d["lines"], d["truncated"]), (200, ["b", "c"], True))
        st, d = self.get("/api/jobs/log?name=ornek.log&tail=abc")
        self.assertEqual(st, 400)
        os.symlink(self.tmp / "gizli.log", self.tmp / "logs" / "bag.log")  # klasör dışını gösteren bağ
        st, _h, raw = self.request("GET", "/api/jobs/log?name=bag.log")
        self.assertEqual(st, 400)
        self.assertNotIn(b"SIR", raw)

    def set_status(self, value):
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO progress(key,value) VALUES('job.status',?)"
                    " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (value,))
        con.commit()
        con.close()

    def test_job_status_contract(self):
        # +3 sn: sınıftaki önceki testlerin az önce biten işlerinden ayırt edilsin
        now = datetime.now(timezone.utc) + timedelta(seconds=3)
        base = {"stage": "yorum toplama", "done": 50, "total": 200, "rate": 12.5, "ok": 48, "failed": 2, "pending": 150}
        self.set_status(json.dumps({**base, "updated_at": now.isoformat()}))
        st, d = self.get("/api/jobs")
        self.assertIsNone(d["running"])
        self.assertTrue(d["status_external"])  # panel başlatmadı ama kayıt taze
        s = d["status"]
        self.assertEqual((s["stage"], s["done"], s["total"], s["percent"], s["rate"], s["ok"], s["failed"], s["pending"]),
                         ("yorum toplama", 50, 200, 25.0, 12.5, 48, 2, 150))
        self.set_status(json.dumps({**base, "total": None, "updated_at": now.isoformat()}))
        st, d = self.get("/api/jobs")
        self.assertIsNone(d["status"]["percent"])  # toplam bilinmiyorsa yüzde uydurulmaz
        self.set_status(json.dumps({**base, "done": 200, "updated_at": now.isoformat()}))
        st, d = self.get("/api/jobs")
        self.assertIsNone(d["status"])  # tamamlanmış (done = total) kayıt "çalışıyor" sayılmaz
        self.assertEqual(d["status_stale"]["percent"], 100.0)
        # panel işi bittikten sonra, o işin son durumu "panel dışı çalışan iş" sanılmaz
        self.post("/api/jobs/start", {"job": "export"})
        self.wait_idle()
        self.set_status(json.dumps({**base, "updated_at": datetime.now(timezone.utc).isoformat()}))
        st, d = self.get("/api/jobs")
        self.assertIsNone(d["status"])
        self.assertFalse(d["status_external"])
        self.set_status(json.dumps({**base, "updated_at": (now - timedelta(hours=2)).isoformat()}))
        st, d = self.get("/api/jobs")
        self.assertIsNone(d["status"])  # eski kayıt: çalışan iş yok
        self.assertEqual(d["status_stale"]["done"], 50)
        for junk in ("bozuk{", "[1,2]", json.dumps({"done": "x", "updated_at": "dün"})):
            self.set_status(junk)
            st, d = self.get("/api/jobs")
            self.assertEqual(st, 200)
            self.assertIsNone(d["status"])
        st, p = self.get("/api/progress")
        self.assertEqual(st, 200)

    def test_new_endpoints_reject_foreign_origin_and_host(self):
        for path, body in (("/api/jobs/start", {"job": "export"}), ("/api/jobs/stop", {}),
                           ("/api/publish", {"confirm": "YAYINLA"})):
            for origin in ("http://evil.example", "null", None, f"http://127.0.0.1:{self.port + 1}"):
                st, d = self.post(path, body, origin=origin)
                self.assertEqual((st, d["error"]), (403, "origin_reddedildi"), (path, origin))
            st, _h, _raw = self.request("POST", path, body, {
                "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}, host="evil.example")
            self.assertEqual(st, 403, path)
        for path in ("/api/jobs", "/api/jobs/log?name=x.log", "/api/errors", "/api/git", "/api/live"):
            st, _h, _raw = self.request("GET", path, host=f"evil.example:{self.port}")
            self.assertEqual(st, 403, path)
        st, d = self.get("/api/jobs")
        self.assertIsNone(d["running"])
        for m in ("PUT", "DELETE"):
            st, _h, _raw = self.request(m, "/api/jobs/start", {"job": "export"}, {
                "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"})
            self.assertEqual(st, 405)
        st, _h, _raw = self.request("GET", "/api/jobs/start")
        self.assertEqual(st, 404)
        st, _h, _raw = self.request("GET", "/api/publish")
        self.assertEqual(st, 404)


class TestJobManagerRestart(unittest.TestCase):
    """Panel yeniden başlasa da iş kaydı jobs.json'dan sürer."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="yokla_admin_job_"))
        self.cmds = FAKE_JOBS

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_second_manager_sees_and_stops_running_job(self):
        m1 = admin_server.JobManager(self.tmp, self.tmp / "logs", self.cmds)
        rec = m1.start("discover")
        try:
            m2 = admin_server.JobManager(self.tmp, self.tmp / "logs", self.cmds)  # "yeniden başlamış panel"
            cur = m2.running()
            self.assertEqual((cur["pid"], cur["orphan"]), (rec["pid"], True))
            with self.assertRaises(admin_server.ApiError) as cm:
                m2.start("export")
            self.assertEqual(cm.exception.status, 409)
            m2.stop()
        finally:
            end = time.time() + 10
            while m1.running() and time.time() < end:
                time.sleep(0.1)
        self.assertIsNone(m1.running())
        self.assertIsNone(m2.running())
        self.assertEqual(m2.history()[0]["state"], "stopped")

    def test_dead_or_foreign_pid_is_never_signalled(self):
        logs = self.tmp / "logs"
        logs.mkdir()
        # Kayıtlı pid artık BAŞKA bir sürece ait (bu test süreci): komut eşleşmez → dokunulmaz.
        (logs / "jobs.json").write_text(json.dumps({"jobs": [{
            "id": "job_20261222T100000Z_discover", "job": "discover", "log": "job_20261222T100000Z_discover.log",
            "pid": os.getpid(), "args": "-m pipeline.run discover", "started_at": "2026-12-22T10:00:00+00:00",
            "finished_at": None, "exit_code": None, "state": "running"}]}), encoding="utf-8")
        m = admin_server.JobManager(self.tmp, logs, self.cmds)
        self.assertIsNone(m.running())
        with self.assertRaises(admin_server.ApiError):
            m.stop()
        h = m.history()
        self.assertEqual((h[0]["state"], h[0]["exit_code"]), ("lost", None))
        (logs / "jobs.json").write_text("bozuk{", encoding="utf-8")  # bozuk durum dosyası çökertmez
        self.assertEqual(m.history(), [])
        (logs / "job_20261222T110000Z_export.log").write_text("x\n", encoding="utf-8")
        h = m.history()
        self.assertEqual((h[0]["job"], h[0]["state"], h[0]["started_at"]),
                         ("export", "unknown", "2026-12-22T11:00:00+00:00"))


class TestPublishFakeRunner(ServerCase):
    calls = []
    branch = "main"
    validate_code = 0
    diff_code = 1

    @classmethod
    def extras(cls):
        def runner(argv, cwd, timeout=600):
            cls.calls.append(list(argv))
            if argv[:2] == ["git", "rev-parse"]:
                return 0, cls.branch + "\n"
            if argv[-1] == "validate.py":
                return cls.validate_code, "doğrulama çıktısı"
            if argv[:2] == ["git", "diff"]:
                return cls.diff_code, ""
            return 0, "ok"
        return {"runner": runner}

    def setUp(self):
        cls = type(self)
        cls.calls.clear()
        cls.branch, cls.validate_code, cls.diff_code = "main", 0, 1

    def verbs(self):
        return [c[1] for c in self.calls if c[0] == "git"]

    def test_confirmation_required(self):
        for body in ({}, {"confirm": "yayinla"}, {"confirm": "YAYINLA "}, {"confirm": True}, {"message": "x"},
                     {"confirm": "EVET", "message": "x"}, {"confirm": "YAYINLA", "force": True}):
            st, d = self.post("/api/publish", body)
            self.assertEqual((st, d.get("error")), (400, "onay_gerekli"), body)
        for msg in ("a\nb", "x" * 201, 5, "--amend", "\x00"):
            st, d = self.post("/api/publish", {"confirm": "YAYINLA", "message": msg})
            self.assertEqual((st, d.get("error")), (400, "gecersiz_girdi"), msg)
        self.assertEqual(self.calls, [])

    def test_validation_failure_blocks_commit_and_push(self):
        type(self).validate_code = 1
        st, d = self.post("/api/publish", {"confirm": "YAYINLA", "message": "deneme"})
        self.assertEqual(st, 200)
        self.assertEqual((d["ok"], d["validated"], d["committed"], d["pushed"], d["stopped_at"]),
                         (False, False, False, False, "dogrulama"))
        self.assertEqual(self.verbs(), ["rev-parse"])  # add / commit / push hiç çağrılmadı
        self.assertEqual(d["steps"][-1]["output"], "doğrulama çıktısı")
        self.assertIn("DURDU", (self.tmp / "logs" / d["log"]).read_text(encoding="utf-8"))

    def test_wrong_branch_blocks_everything(self):
        type(self).branch = "deneme-dali"
        st, d = self.post("/api/publish", {"confirm": "YAYINLA"})
        self.assertEqual((st, d["ok"], d["stopped_at"]), (200, False, "dal"))
        self.assertEqual(len(self.calls), 1)

    def test_success_with_changes(self):
        st, d = self.post("/api/publish", {"confirm": "YAYINLA", "message": "  veri: $(id) `x` ; rm  "})
        self.assertEqual((st, d["ok"], d["validated"], d["committed"], d["pushed"]), (200, True, True, True, True))
        self.assertEqual(self.verbs(), ["rev-parse", "add", "diff", "commit", "push"])
        commit = next(c for c in self.calls if c[:2] == ["git", "commit"])
        # ileti tek bir argv öğesidir (kabuk yok); yalnız yayın yolları commit edilir
        self.assertEqual(commit, ["git", "commit", "-m", "veri: $(id) `x` ; rm", "--", "data", "reviews_database.json"])
        self.assertEqual(self.calls[-1], ["git", "push", "origin", "main"])
        self.assertEqual(next(c for c in self.calls if c[:2] == ["git", "add"]),
                         ["git", "add", "--", "data", "reviews_database.json"])

    def test_success_without_changes_skips_commit(self):
        type(self).diff_code = 0
        st, d = self.post("/api/publish", {"confirm": "YAYINLA"})
        self.assertEqual((st, d["ok"], d["committed"], d["pushed"]), (200, True, False, True))
        self.assertEqual(self.verbs(), ["rev-parse", "add", "diff", "push"])

    def test_publish_refused_while_job_running(self):
        st, d = self.post("/api/jobs/start", {"job": "discover"})
        self.assertEqual(st, 200)
        try:
            st, d = self.post("/api/publish", {"confirm": "YAYINLA"})
            self.assertEqual((st, d["error"]), (409, "is_calisiyor"))
            self.assertEqual(self.calls, [])
        finally:
            self.post("/api/jobs/stop", {})
            end = time.time() + 10
            while self.get("/api/jobs")[1]["running"] and time.time() < end:
                time.sleep(0.1)


@unittest.skipUnless(shutil.which("git"), "git yok")
class TestGitAndPublishRealRepo(ServerCase):
    """Gerçek git, ama yalnız geçici depo ve YEREL çıplak 'uzak' depo ile (ağ yok, GitHub'a push yok)."""

    @classmethod
    def git(cls, *args, cwd=None):
        r = subprocess.run(["git", *args], cwd=cwd or cls.root, capture_output=True, text=True)
        assert r.returncode == 0, (args, r.stdout, r.stderr)
        return r.stdout.strip()

    @classmethod
    def prepare(cls):
        cls.root = cls.tmp / "repo"
        cls.remote = cls.tmp / "uzak.git"
        cls.root.mkdir()
        cls.data = cls.root / "data"
        cls.git("init", "--bare", "-b", "main", str(cls.remote), cwd=cls.tmp)
        cls.git("init", "-b", "main")
        for k, v in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("commit.gpgsign", "false")):
            cls.git("config", k, v)
        (cls.root / "data").mkdir()
        (cls.root / "data" / "x.json").write_text("{}", encoding="utf-8")
        (cls.root / "reviews_database.json").write_text("[]", encoding="utf-8")
        (cls.root / "validate.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
        cls.git("add", "-A")
        cls.git("commit", "-m", "ilk")
        cls.git("remote", "add", "origin", str(cls.remote))
        cls.git("push", "-u", "origin", "main")

    def test_git_status_publish_and_blocked_publish(self):
        st, g = self.get("/api/git")
        self.assertEqual((st, g["available"], g["branch"], g["data_changed"], g["ahead"], g["behind"]),
                         (200, True, "main", 0, 0, 0))
        self.assertEqual(g["commit"]["subject"], "ilk")
        (self.root / "data" / "x.json").write_text('{"a": 1}', encoding="utf-8")
        (self.root / "data" / "yeni.json").write_text("{}", encoding="utf-8")
        (self.root / "baska.txt").write_text("yayın dışı", encoding="utf-8")
        self.git("add", "baska.txt")  # önceden sahnelenmiş, yayın dışı dosya commit'e GİRMEMELİ
        st, g = self.get("/api/git")
        self.assertEqual((g["data_changed"], g["all_changed"]), (2, 3))
        st, d = self.post("/api/publish", {"confirm": "YAYINLA", "message": "test yayını"})
        self.assertEqual((st, d["ok"], d["committed"], d["pushed"]), (200, True, True, True), d)
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.git("rev-parse", "main", cwd=self.remote), head)  # yerel "uzak" depoya ulaştı
        self.assertEqual(self.git("log", "-1", "--format=%s"), "test yayını")
        self.assertEqual(sorted(self.git("show", "--name-only", "--format=", "HEAD").split()),
                         ["data/x.json", "data/yeni.json"])
        self.assertIn("baska.txt", self.git("status", "--porcelain"))
        st, g = self.get("/api/git")
        self.assertEqual((g["data_changed"], g["ahead"], g["commit"]["hash"]), (0, 0, head))
        # doğrulama başarısız → commit yok, push yok
        (self.root / "validate.py").write_text("import sys\nprint('HATA: bozuk veri')\nsys.exit(1)\n", encoding="utf-8")
        (self.root / "data" / "x.json").write_text('{"a": 2}', encoding="utf-8")
        st, d = self.post("/api/publish", {"confirm": "YAYINLA"})
        self.assertEqual((st, d["ok"], d["stopped_at"], d["pushed"]), (200, False, "dogrulama", False))
        self.assertIn("HATA: bozuk veri", d["steps"][-1]["output"])
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("rev-parse", "main", cwd=self.remote), head)
        self.assertIn(" M data/x.json", self.git("status", "--porcelain").replace("\n", "\n "), )
        st, lg = self.get("/api/jobs/log?name=" + d["log"])
        self.assertEqual(st, 200)


class TestGitNotARepo(ServerCase):
    def test_reports_unavailable(self):
        if not shutil.which("git"):
            self.skipTest("git yok")
        st, g = self.get("/api/git")
        self.assertEqual((st, g["available"]), (200, False))


class TestLive(ServerCase):
    live = {"version": "4.0", "generated_at": "2026-12-22T13:00:00+00:00",
            "totals": {"businesses": 6, "provinces": 2, "districts": 3}, "categories": [{"key": "kafe"}], "sources": []}
    fetched = []

    @classmethod
    def prepare(cls):
        (cls.data / "metadata").mkdir(parents=True)
        (cls.data / "metadata" / "manifest.json").write_text(json.dumps(cls.live), encoding="utf-8")

    @classmethod
    def extras(cls):
        def fetch(url, timeout=10):
            cls.fetched.append((url, timeout))
            if isinstance(cls.live, Exception):
                raise cls.live
            return cls.live
        return {"live_fetch": fetch}

    def test_local_only_never_touches_network(self):
        n = len(self.fetched)
        st, d = self.get("/api/live")
        self.assertEqual((st, d["checked"], d["live"], d["match"]), (200, False, None, None))
        self.assertEqual(d["local"]["totals"], {"businesses": 6, "districts": 3, "provinces": 2})
        self.assertEqual(d["local"]["categories"], 1)
        st, d = self.get("/api/live?check=0")
        self.assertFalse(d["checked"])
        self.assertEqual(len(self.fetched), n)

    def test_check_compares_and_reports_errors(self):
        cls = type(self)
        old = cls.live
        try:
            st, d = self.get("/api/live?check=1")
            self.assertEqual((st, d["checked"], d["match"], d["same_build"], d["live_error"]), (200, True, True, True, None))
            self.assertEqual(self.fetched[-1], (admin_server.LIVE_MANIFEST_URL, 10))
            self.assertTrue(admin_server.LIVE_MANIFEST_URL.startswith("https://tastekinibrahim42-bit.github.io/"))
            cls.live = {**old, "generated_at": "eski", "totals": {"businesses": 5, "provinces": 2, "districts": 3}}
            st, d = self.get("/api/live?check=1")
            self.assertEqual((d["match"], d["same_build"]), (False, False))
            self.assertIn({"key": "businesses", "local": 6, "live": 5}, d["diff"])
            cls.live = OSError("ağ yok")
            st, d = self.get("/api/live?check=1")
            self.assertEqual((st, d["live"], d["match"]), (200, None, None))
            self.assertIn("ağ yok", d["live_error"])
            cls.live = ["liste"]
            st, d = self.get("/api/live?check=1")
            self.assertIsNotNone(d["live_error"])
        finally:
            cls.live = old


# ---------------------------------------------------------------- YOKLA ADMIN PANEL: yeni uçlar

PROVINCES_INDEX = {"generated_at": "2026-12-22T13:33:02+00:00", "provinces": [
    {"slug": "ankara", "name": "Ankara", "count": 3, "districts": [
        {"slug": "cankaya", "name": "Çankaya", "count": 2}, {"slug": "kecioren", "name": "Keçiören", "count": 1}]},
    {"slug": "izmir", "name": "İzmir", "count": 2, "districts": [{"slug": "konak", "name": "Konak", "count": 1}]},
    # bozuk/kötü niyetli girdiler: beyaz listeye ALINMAMALI
    {"slug": "--no-download", "name": "Kötü", "districts": []},
    {"slug": "a b", "name": "Boşluklu", "districts": []},
    {"slug": "van", "name": "Van", "districts": [{"slug": "-x", "name": "Kötü ilçe"}, {"slug": "ipekyolu", "name": "İpekyolu"}]},
]}
MANIFEST = {"version": "4.0", "generated_at": "2026-12-22T13:33:02+00:00",
            "totals": {"businesses": 6, "provinces": 2, "districts": 3},
            "categories": [{"key": "kafe", "label": "Kafe & Kahve"}, {"key": "restoran", "label": "Restoran & Lezzet"},
                           {"key": "berber", "label": "Berber"}]}
ARGV_JOB = [sys.executable, "-c", "import sys; print('ARGV', sys.argv[1:])"]


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def _fake_ollama():
    return {"reachable": False, "version": None}


class NewCase(ServerCase):
    @classmethod
    def extras(cls):
        return {"ollama_probe": _fake_ollama, "launch_agent": cls.tmp / "yok.plist", "map_path": cls.tmp / "map.json"}

    def wait_idle(self, timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            st, d = self.get("/api/jobs")
            if d["running"] is None:
                return d
            time.sleep(0.1)
        self.fail("iş zamanında bitmedi")

    def logs(self):
        return sorted(p.name for p in (self.tmp / "logs").glob("*.log")) if (self.tmp / "logs").is_dir() else []

    def log_text(self, name):
        return (self.tmp / "logs" / name).read_text(encoding="utf-8")


class TestRegionJobs(NewCase):
    @classmethod
    def prepare(cls):
        write_json(cls.data / "indexes" / "provinces.json", PROVINCES_INDEX)

    @classmethod
    def extras(cls):
        return {**super().extras(), "job_commands": {"discover": ARGV_JOB, "export": ARGV_JOB}}

    def test_regions_list_is_the_validated_whitelist(self):
        st, d = self.get("/api/regions")
        self.assertEqual(st, 200)
        self.assertTrue(d["available"])
        self.assertEqual([r["slug"] for r in d["items"]], ["ankara", "izmir", "van"])
        self.assertEqual(d["items"][0]["districts"], [{"slug": "cankaya", "name": "Çankaya"},
                                                      {"slug": "kecioren", "name": "Keçiören"}])
        self.assertEqual(d["items"][2]["districts"], [{"slug": "ipekyolu", "name": "İpekyolu"}])

    def test_catalog_lists_region_jobs(self):
        st, d = self.get("/api/jobs")
        cat = {j["job"]: j for j in d["available_jobs"]}
        self.assertEqual(cat["discover_il"]["needs"], ["il"])
        self.assertEqual(cat["discover_ilce"]["needs"], ["il", "ilce"])
        self.assertTrue(cat["discover_il"]["ready"])
        self.assertEqual(cat["discover"]["needs"], [])

    def test_values_outside_whitelist_rejected_and_nothing_started(self):
        before = self.logs()
        bad = [{"job": "discover_il"}, {"job": "discover_il", "il": "Ankara"}, {"job": "discover_il", "il": "ankara "},
               {"job": "discover_il", "il": "ankara; id"}, {"job": "discover_il", "il": "--no-download"},
               {"job": "discover_il", "il": "a b"}, {"job": "discover_il", "il": "../etc"}, {"job": "discover_il", "il": 6},
               {"job": "discover_il", "il": None}, {"job": "discover_il", "il": ["ankara"]},
               {"job": "discover_il", "il": "ankara", "ilce": "cankaya"},
               {"job": "discover_il", "il": "ankara", "args": ["--x"]},
               {"job": "discover_ilce", "il": "ankara"}, {"job": "discover_ilce", "il": "ankara", "ilce": "konak"},
               {"job": "discover_ilce", "il": "ankara", "ilce": "Çankaya"},
               {"job": "discover_ilce", "il": "ankara", "ilce": "cankaya --x"},
               {"job": "discover_ilce", "il": "van", "ilce": "-x"}, {"job": "discover_ilce", "il": "yok", "ilce": "cankaya"},
               {"job": "discover_ilce", "il": "ankara", "ilce": None},
               {"job": "discover_ilce", "il": "ankara", "ilce": "cankaya", "extra": 1},
               {"job": "discover", "il": "ankara"}, {"job": "export", "il": "ankara"}]
        for body in bad:
            st, d = self.post("/api/jobs/start", body)
            self.assertEqual(st, 400, body)
        st, d = self.get("/api/jobs")
        self.assertIsNone(d["running"])
        self.assertEqual(before, self.logs())

    def test_only_whitelisted_slugs_reach_the_command_line(self):
        st, d = self.post("/api/jobs/start", {"job": "discover_il", "il": "ankara"})
        self.assertEqual(st, 200, d)
        d = self.wait_idle()
        h = d["history"][0]
        self.assertEqual((h["job"], h["params"], h["exit_code"]), ("discover_il", {"il": "ankara"}, 0))
        self.assertRegex(h["log"], r"^job_\d{8}T\d{6}Z_discover_il(-\d+)?\.log$")
        self.assertIn("ARGV ['--il', 'ankara']", self.log_text(h["log"]))
        st, d = self.post("/api/jobs/start", {"job": "discover_ilce", "il": "ankara", "ilce": "cankaya"})
        self.assertEqual(st, 200, d)
        d = self.wait_idle()
        h = d["history"][0]
        self.assertEqual((h["job"], h["params"]), ("discover_ilce", {"il": "ankara", "ilce": "cankaya"}))
        self.assertIn("ARGV ['--il', 'ankara', '--ilce', 'cankaya']", self.log_text(h["log"]))
        st, d = self.post("/api/jobs/start", {"job": "discover"})  # bölgesiz iş: ek argüman yok
        self.assertEqual(st, 200)
        d = self.wait_idle()
        self.assertIn("ARGV []", self.log_text(d["history"][0]["log"]))
        st, lg = self.get("/api/jobs/log?name=" + h["log"])
        self.assertEqual(st, 200)

    def test_region_start_rejects_foreign_origin_and_host(self):
        body = {"job": "discover_il", "il": "ankara"}
        st, d = self.post("/api/jobs/start", body, origin="http://evil.example")
        self.assertEqual((st, d["error"]), (403, "origin_reddedildi"))
        st, _h, _raw = self.request("POST", "/api/jobs/start", body, {
            "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}, host="evil.example")
        self.assertEqual(st, 403)
        st, _h, _raw = self.request("GET", "/api/regions", host=f"evil.example:{self.port}")
        self.assertEqual(st, 403)


class TestRegionJobsWithoutIndex(NewCase):
    @classmethod
    def extras(cls):
        return {**super().extras(), "job_commands": {"discover": ARGV_JOB}}

    def test_no_index_means_disabled_and_refused(self):
        st, d = self.get("/api/regions")
        self.assertEqual((st, d["available"], d["items"]), (200, False, []))
        st, d = self.get("/api/jobs")
        cat = {j["job"]: j for j in d["available_jobs"]}
        self.assertFalse(cat["discover_il"]["ready"])
        self.assertIn("provinces.json", cat["discover_il"]["reason"])
        st, d = self.post("/api/jobs/start", {"job": "discover_il", "il": "ankara"})
        self.assertEqual((st, d["error"]), (503, "bolge_listesi_yok"))
        self.assertEqual(self.logs(), [])


class TestModuleReadiness(NewCase):
    """Modülü ya da seçeneği olmayan iş: düğme devre dışı (ready=false + neden) ve sunucu başlatmayı reddeder."""

    @classmethod
    def prepare(cls):
        write_json(cls.data / "indexes" / "provinces.json", PROVINCES_INDEX)
        (cls.tmp / "pipeline").mkdir()
        (cls.tmp / "pipeline" / "run.py").write_text("print('sahte hat: bolge secenegi yok')\n", encoding="utf-8")

    @classmethod
    def extras(cls):
        py = sys.executable
        return {**super().extras(), "job_commands": {
            "discover": [py, "-m", "pipeline.run", "discover"], "coverage": [py, "-m", "pipeline.coverage"],
            "coverage_fill": [py, "-m", "pipeline.coverage", "--fill"]}}

    def catalog(self):
        st, d = self.get("/api/jobs")
        return {j["job"]: j for j in d["available_jobs"]}

    def test_missing_module_or_flag_disables_job(self):
        cat = self.catalog()
        self.assertTrue(cat["discover"]["ready"])
        self.assertIsNone(cat["discover"]["reason"])
        self.assertFalse(cat["coverage"]["ready"])
        self.assertFalse(cat["coverage"]["module_exists"])
        self.assertIn("pipeline.coverage", cat["coverage"]["reason"])
        self.assertFalse(cat["coverage_fill"]["ready"])
        self.assertFalse(cat["discover_il"]["ready"])
        self.assertIn("--il", cat["discover_il"]["reason"])
        for body in ({"job": "coverage"}, {"job": "coverage_fill"}, {"job": "discover_il", "il": "ankara"},
                     {"job": "discover_ilce", "il": "ankara", "ilce": "cankaya"}):
            st, d = self.post("/api/jobs/start", body)
            self.assertEqual((st, d["error"]), (503, "modul_hazir_degil"), body)
        self.assertEqual(self.logs(), [])
        # modül geldi ama --fill seçeneği yok: yalnız düz denetim hazır
        cov = self.tmp / "pipeline" / "coverage.py"
        cov.write_text("print('sahte kapsam')\n", encoding="utf-8")
        cat = self.catalog()
        self.assertTrue(cat["coverage"]["ready"])
        self.assertFalse(cat["coverage_fill"]["ready"])
        self.assertIn("--fill", cat["coverage_fill"]["reason"])
        cov.write_text("import sys\nFILL = '--fill' in sys.argv\n", encoding="utf-8")
        (self.tmp / "pipeline" / "run.py").write_text("# secenekler: --il <slug> --ilce <slug>\n", encoding="utf-8")
        cat = self.catalog()
        self.assertTrue(cat["coverage_fill"]["ready"])
        self.assertTrue(cat["discover_il"]["ready"])
        self.assertTrue(cat["discover_ilce"]["ready"])
        cov.unlink()

    def test_page_wires_every_job_button_to_a_real_job(self):
        import re
        html = (ROOT / "admin" / "index.html").read_text(encoding="utf-8")
        wired = set(re.findall(r'data-job="([a-z_]+)"', html))
        self.assertEqual(wired, {"discover", "discover_il", "discover_ilce", "reviews", "reviews_full", "reviews_retry", "analyze", "dedupe", "backup",
                                 "export", "coverage", "coverage_fill"})
        known = set(admin_server.JOB_ARGS) | set(admin_server.REGION_JOBS)
        self.assertTrue(wired <= known)
        buttons = re.findall(r"<button\b[^>]*>", html)
        self.assertGreater(len(buttons), 25)
        for b in buttons:  # işlevsiz düğme yok: her düğmenin bir kimliği ya da bağlandığı iş/ölçü vardır
            self.assertRegex(b, r'\b(id|data-job|data-metric)="', b)
        js = html.split("<script>")[1]
        for bid in re.findall(r'<button\b[^>]*\bid="([A-Za-z0-9_]+)"', html):
            self.assertIn(f'$("{bid}").addEventListener("click"', js, bid)


class TestBusinessEdit(NewCase):
    """Gerçek pipeline/overrides.py geçici köke kopyalanır; düzeltme yalnız geçici veri klasörüne yazılır."""

    @classmethod
    def prepare(cls):
        (cls.tmp / "pipeline").mkdir()
        for n in ("__init__.py", "overrides.py", "common.py", "categories.py"):
            shutil.copy(ROOT / "pipeline" / n, cls.tmp / "pipeline" / n)
        write_json(cls.data / "metadata" / "manifest.json", MANIFEST)
        cls.real_overrides = ROOT / "data" / "metadata" / "overrides.json"
        cls.real_before = cls.real_overrides.read_bytes() if cls.real_overrides.exists() else None

    def overrides_file(self):
        return self.data / "metadata" / "overrides.json"

    def test_1_search(self):
        st, d = self.get("/api/business/search?q=kafe")
        self.assertEqual(st, 200)
        self.assertEqual(sorted(x["yokla_id"] for x in d["items"]), ["t1", "t2"])
        st, d = self.get("/api/business/search?q=TEST&il=" + "%C4%B0zmir")
        self.assertEqual(sorted(x["yokla_id"] for x in d["items"]), ["t4", "t5"])
        st, d = self.get("/api/business/search?q=t4")
        self.assertEqual(d["items"][0]["yokla_id"], "t4")
        st, d = self.get("/api/business/search?q=" + "%C4%B0LS%C4%B0Z")  # Türkçe büyük/küçük harf
        self.assertEqual([x["yokla_id"] for x in d["items"]], ["t6"])
        for q in ("", "a", "x" * 81, "%25%25"):
            st, d = self.get("/api/business/search?q=" + q)
            self.assertEqual(st, 400, q)
        st, d = self.get("/api/business/search?q=" + "kafe'%20OR%20'1'%3D'1")
        self.assertEqual((st, d["items"]), (200, []))
        st, d = self.get("/api/business/search?q=test")
        self.assertLessEqual(len(d["items"]), 30)

    def test_2_get_business(self):
        st, d = self.get("/api/business?id=t1")
        self.assertEqual(st, 200)
        self.assertEqual((d["business"]["name"], d["business"]["category"], d["override"], d["editable"]),
                         ("Test Kafe A", "kafe", None, True))
        self.assertEqual([c["key"] for c in d["categories"]], ["kafe", "restoran", "berber"])
        self.assertEqual({f["name"] for f in d["fields"]}, {"name", "address", "phone", "website", "opening_hours", "category"})
        for bad in ("", "t1'%20OR%201", "../x", "a" * 121):
            st, _d = self.get("/api/business?id=" + bad)
            self.assertEqual(st, 400, bad)
        st, _d = self.get("/api/business?id=yok-kayit")
        self.assertEqual(st, 404)

    def test_3_invalid_edits_rejected_and_nothing_written(self):
        bad = [{"id": "t1"}, {"fields": {"name": "x"}}, {"id": "t1", "fields": {}}, {"id": "t1", "fields": []},
               {"id": "t1", "fields": {"name": "x"}, "extra": 1}, {"id": "t1; rm", "fields": {"name": "x"}},
               {"id": 5, "fields": {"name": "x"}},
               {"id": "t1", "fields": {"lat": "1"}}, {"id": "t1", "fields": {"yokla_id": "t9"}},
               {"id": "t1", "fields": {"rating": "5"}}, {"id": "t1", "fields": {"__class__": "x"}},
               {"id": "t1", "fields": {"name": 5}}, {"id": "t1", "fields": {"name": None}},
               {"id": "t1", "fields": {"name": ""}}, {"id": "t1", "fields": {"name": "   "}},
               {"id": "t1", "fields": {"name": "x" * 151}}, {"id": "t1", "fields": {"address": "x" * 301}},
               {"id": "t1", "fields": {"name": "a\nb"}}, {"id": "t1", "fields": {"address": "a\x00b"}},
               {"id": "t1", "fields": {"address": "a\x1bb"}}, {"id": "t1", "fields": {"name": "a\u202eb"}},
               {"id": "t1", "fields": {"website": "javascript:alert(1)"}}, {"id": "t1", "fields": {"website": "ftp://a.test"}},
               {"id": "t1", "fields": {"website": "ornek.test"}}, {"id": "t1", "fields": {"website": "http://"}},
               {"id": "t1", "fields": {"website": "https://a.test/<script>"}},
               {"id": "t1", "fields": {"website": "https://a.test/ b"}},
               {"id": "t1", "fields": {"phone": "0312 <b>"}}, {"id": "t1", "fields": {"phone": "x" * 41}},
               {"id": "t1", "fields": {"category": "yok-kategori"}}, {"id": "t1", "fields": {"category": ""}},
               {"id": "t1", "fields": {"category": "Kafe & Kahve"}},
               {"id": "t1", "fields": {"name": "Geçerli", "website": "kötü"}}]
        for body in bad:
            st, d = self.post("/api/business/edit", body)
            self.assertEqual(st, 400, body)
            self.assertIn("error", d)
        st, d = self.post("/api/business/edit", {"id": "yok-kayit", "fields": {"name": "x"}})
        self.assertEqual(st, 404)
        for origin in ("http://evil.example", "null", None):
            st, d = self.post("/api/business/edit", {"id": "t1", "fields": {"name": "x"}}, origin=origin)
            self.assertEqual((st, d["error"]), (403, "origin_reddedildi"))
        st, _h, _raw = self.request("POST", "/api/business/edit", {"id": "t1", "fields": {"name": "x"}}, {
            "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}, host="evil.example")
        self.assertEqual(st, 403)
        st, _h, _raw = self.request("GET", "/api/business/edit")
        self.assertEqual(st, 404)
        for path in ("/api/business?id=t1", "/api/business/search?q=kafe"):
            st, _h, _raw = self.request("GET", path, host=f"evil.example:{self.port}")
            self.assertEqual(st, 403, path)
        self.assertFalse(self.overrides_file().exists())

    def test_4_valid_edit_goes_to_overrides_file_not_database(self):
        st, d = self.post("/api/business/edit", {"id": "t1", "fields": {
            "name": "  Düzeltilmiş Kafe ", "website": "https://ornek.test/a?b=1", "phone": "+90 (312) 000-00.00",
            "category": "restoran", "opening_hours": ""}})
        self.assertEqual(st, 200, d)
        self.assertTrue(d["ok"])
        saved = json.loads(self.overrides_file().read_text(encoding="utf-8"))
        self.assertEqual(saved["t1"]["fields"], {"name": "Düzeltilmiş Kafe", "website": "https://ornek.test/a?b=1",
                                                 "phone": "+90 (312) 000-00.00", "category": "restoran",
                                                 "opening_hours": None})
        self.assertEqual(d["override"]["fields"], saved["t1"]["fields"])
        st, d = self.post("/api/business/edit", {"id": "t1", "fields": {"address": "Yeni Sk. 5"}})
        self.assertEqual(st, 200)
        st, d = self.get("/api/business?id=t1")
        self.assertEqual(d["override"]["fields"]["address"], "Yeni Sk. 5")  # önceki düzeltmeyle birleşir
        self.assertEqual(d["override"]["fields"]["name"], "Düzeltilmiş Kafe")
        self.assertEqual(d["business"]["name"], "Test Kafe A")  # veritabanı değişmedi
        con = sqlite3.connect(self.db)
        try:
            self.assertEqual(con.execute("SELECT name, category, website FROM businesses WHERE yokla_id='t1'").fetchone(),
                             ("Test Kafe A", "kafe", "http://a.test"))
        finally:
            con.close()
        # gerçek proje verisine dokunulmadı
        now = self.real_overrides.read_bytes() if self.real_overrides.exists() else None
        self.assertEqual(now, self.real_before)


class TestBusinessEditWithoutModule(NewCase):
    def test_edit_disabled_with_reason_when_module_missing(self):
        st, d = self.get("/api/business?id=t1")
        self.assertEqual(st, 200)
        self.assertFalse(d["editable"])
        self.assertIn("overrides.py", d["edit_reason"])
        self.assertIsNone(d["categories"])
        st, d = self.post("/api/business/edit", {"id": "t1", "fields": {"name": "Yeni"}})
        self.assertEqual((st, d["error"]), (503, "modul_yok"))
        st, d = self.post("/api/business/edit", {"id": "t1", "fields": {"category": "kafe"}})
        self.assertEqual((st, d["error"]), (503, "kategori_listesi_yok"))
        self.assertFalse((self.data / "metadata" / "overrides.json").exists())


COVERAGE = {
    "generated_at": "2026-12-25T09:00:00+00:00", "db_total": 6, "published_total": 5,
    "sources": {"osm": {"snapshot": "2026-12-22", "raw": 20, "eligible": 10, "in_db": 5, "not_imported": 5,
                        "excluded": {"adsiz": 7, "kategori_disi": 3}}},
    "source_coverage_pct": 50.0, "source_coverage_note": "test notu",
    "real_coverage_pct": None, "real_coverage_note": "güvenilir payda yok",
    "reference_stats": [{"source": "TEST", "title": "t", "value": 100, "unit": "girişim", "year": 2024,
                         "definition": "d", "url": "https://ornek.test", "comparable": False, "note": "n",
                         "yokla_category": None}],
    "provinces": [{"slug": "ankara", "name": "Ankara", "db": 3, "eligible": 6, "not_imported": 3, "pct": 50.0,
                   "with_reviews": 2, "without_reviews": 1, "population": None, "per_1000": None, "low": True}],
    "districts": [{"il_slug": "ankara", "slug": "cankaya", "name": "Çankaya", "db": 2, "eligible": 4,
                   "not_imported": 2, "pct": 50.0, "low": False}],
    "neighbourhoods": {"total_polygons": 10, "with_business": 2, "without_business": 8},
    "categories": [{"key": "kafe", "label": "Kafe & Kahve", "db": 2, "eligible": 4, "not_imported": 2, "pct": 50.0}],
    "missing_regions": [{"il": "Ankara", "ilce": "Keçiören", "reason": "<script>alert(1)</script>"}],
    "missing_categories": [], "quality": {"closed_suspect": 1, "outside_province": 0, "address_conflict": None,
                                          "review_queue_open": 3, "duplicates_marked": 0},
    "reviews": {"with": 3, "without": 3}, "fill": {"last_run": None, "added": None, "by_source": {}, "rules": []},
}


class TestCoverage(NewCase):
    def test_missing_then_present_then_corrupt(self):
        path = self.tmp / "coverage" / "coverage.json"
        st, d = self.get("/api/coverage")
        self.assertEqual((st, d["available"], d["reason"], d["data"]), (200, False, "dosya_yok", None))
        self.assertEqual(Path(d["path"]), path)
        write_json(path, COVERAGE)
        st, d = self.get("/api/coverage")
        self.assertEqual((st, d["available"], d["reason"]), (200, True, None))
        self.assertEqual(d["data"], COVERAGE)  # dosya aynen aktarılır: panel alan eklemez, yüzde hesaplamaz
        self.assertIsNone(d["data"]["real_coverage_pct"])
        self.assertIsNone(d["data"]["provinces"][0]["per_1000"])
        path.write_text("{bozuk", encoding="utf-8")
        st, d = self.get("/api/coverage")
        self.assertEqual((st, d["available"], d["reason"]), (200, False, "dosya_bozuk"))
        path.write_text("[1, 2]", encoding="utf-8")
        st, d = self.get("/api/coverage")
        self.assertEqual((st, d["available"]), (200, False))
        path.unlink()
        st, _h, _raw = self.request("GET", "/api/coverage", host=f"evil.example:{self.port}")
        self.assertEqual(st, 403)

    def test_page_never_computes_coverage_percentages(self):
        html = (ROOT / "admin" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Türkiye Veri Kapsamı", html)
        self.assertIn("Henüz kapsam denetimi yapılmadı", html)
        self.assertIn("güvenilir payda yok", html)
        self.assertIn("© OpenStreetMap katkıcıları", (ROOT / "admin" / "server.py").read_text(encoding="utf-8"))
        js = html.split("// ---- Türkiye veri kapsamı")[1].split("// ---- Hata kayıtları")[0]
        for bad in ("/ p.eligible", "/ x.eligible", "/ c.db_total", "in_db /", "* 100"):
            self.assertNotIn(bad, js, bad)


class TestBackupsOverviewMap(NewCase):
    def set_progress(self, key, value):
        con = sqlite3.connect(self.db)
        try:
            con.execute("INSERT OR REPLACE INTO progress VALUES(?, ?)", (key, value))
            con.commit()
        finally:
            con.close()

    def test_backups_listing(self):
        st, d = self.get("/api/backups")
        self.assertEqual((st, d["available"], d["items"]), (200, False, []))
        bdir = self.tmp / "backups"
        bdir.mkdir()
        (bdir / "yokla_20261224T100000Z.db").write_bytes(b"x" * 100)
        (bdir / "yokla_20261225T100000Z.db").write_bytes(b"x" * 250)
        (bdir / "baska.db").write_bytes(b"x")
        (bdir / "yokla_20261225T100000Z.db.tmp").write_bytes(b"x")
        (bdir / "yokla_..db").write_bytes(b"x")
        os.symlink(self.db, bdir / "yokla_bag.db")
        st, d = self.get("/api/backups")
        self.assertTrue(d["available"])
        self.assertEqual([(x["name"], x["size"]) for x in d["items"]],
                         [("yokla_20261225T100000Z.db", 250), ("yokla_20261224T100000Z.db", 100)])
        self.assertEqual((d["count"], d["total_size"]), (2, 350))
        self.assertIsNotNone(datetime.fromisoformat(d["items"][0]["modified_at"]).tzinfo)
        self.assertEqual(Path(d["dir"]), bdir)
        st, _h, _raw = self.request("GET", "/api/backups", host=f"evil.example:{self.port}")
        self.assertEqual(st, 403)

    def test_overview_reads_only_files_and_processes(self):
        st, d = self.get("/api/overview")
        self.assertEqual(st, 200)
        self.assertIsNone(d["last_success"])  # dosya yok: tarih uydurulmaz
        self.assertEqual(d["updates"], {"businesses": None, "reviews": None, "analysis": None, "published": None})
        self.assertEqual((d["history"], d["history_available"], d["last_error"]), ([], False, None))
        self.assertEqual(d["system"]["state"], "idle")
        self.assertEqual(d["system"]["ollama"], {"reachable": False, "version": None})
        self.assertEqual(d["system"]["ollama_address"], "127.0.0.1:11434")
        self.assertFalse(d["system"]["scheduler"]["installed"])
        meta = self.data / "metadata"
        write_json(meta / "status.json", {"last_success": {"businesses": "2026-12-22T10:00:00+00:00",
                                                          "reviews": "2026-12-23T08:00:00+00:00", "analysis": None},
                                          "last_attempt": {"at": "2026-12-24T08:00:00+00:00", "kind": "analyze",
                                                           "ok": False, "error": "ollama kapalı"}})
        write_json(meta / "manifest.json", {**MANIFEST, "updates": {"published": "2026-12-23T09:30:00+00:00",
                                                                    "businesses": "bozuk tarih"}})
        write_json(meta / "history.json", [
            {"at": "2026-12-24T08:00:00+00:00", "kind": "analyze", "ok": False, "new": None, "updated": None,
             "error": "ollama kapalı"},
            {"at": "2026-12-23T08:00:00+00:00", "kind": "reviews", "ok": True, "new": 4, "updated": 1, "note": "tamam"},
            "bozuk satır"])
        (self.tmp / "yok.plist").write_text("<plist/>", encoding="utf-8")
        try:
            st, d = self.get("/api/overview")
            self.assertEqual(d["updates"], {"businesses": "2026-12-22T10:00:00+00:00", "reviews": "2026-12-23T08:00:00+00:00",
                                            "analysis": None, "published": "2026-12-23T09:30:00+00:00"})
            self.assertEqual(d["last_success"], {"at": "2026-12-23T09:30:00+00:00", "kind": "published"})
            self.assertEqual(d["last_attempt"]["ok"], False)
            self.assertEqual(len(d["history"]), 2)
            self.assertEqual((d["history"][1]["new"], d["history"][1]["updated"], d["history"][1]["ok"]), (4, 1, True))
            self.assertEqual((d["last_error"]["kind"], d["last_error"]["detail"]), ("analyze", "ollama kapalı"))
            self.assertTrue(d["system"]["scheduler"]["installed"])
            self.assertEqual(d["manifest_generated_at"], "2026-12-22T13:33:02+00:00")
            st, c = self.post("/api/control/pause", {"paused": True})
            self.assertEqual(st, 200)
            st, d = self.get("/api/overview")
            self.assertEqual(d["system"]["state"], "paused")
            self.post("/api/control/pause", {"paused": False})
        finally:
            (self.tmp / "yok.plist").unlink()
        st, _h, _raw = self.request("GET", "/api/overview", host=f"evil.example:{self.port}")
        self.assertEqual(st, 403)

    def test_live_status_new_updated_and_eta(self):
        now = (datetime.now(timezone.utc) + timedelta(seconds=3)).isoformat()
        base = {"stage": "keşif", "done": 50, "total": 200, "rate": 12.5, "ok": 48, "failed": 2, "pending": 150}
        self.set_progress("job.status", json.dumps({**base, "new": 7, "updated": 3, "updated_at": now}))
        st, d = self.get("/api/jobs")
        s = d["status"]
        self.assertEqual((s["new"], s["updated"], s["eta_s"], s["percent"]), (7, 3, 12, 25.0))
        for patch in ({"rate": None}, {"rate": 0}, {"total": None}):  # toplam ya da hız yoksa kalan süre uydurulmaz
            self.set_progress("job.status", json.dumps({**base, **patch, "updated_at": now}))
            st, d = self.get("/api/jobs")
            self.assertIsNone(d["status"]["eta_s"], patch)
            self.assertIsNone(d["status"]["new"])
        self.assertIsNone(d["run_counts"])
        self.set_progress("job.status", "")

    def test_map_endpoint(self):
        st, d = self.get("/api/map")
        self.assertEqual((st, d["available"]), (200, False))
        write_json(self.tmp / "map.json", {"viewBox": "0 0 1000 434.7", "provinces": [
            {"slug": "ankara", "name": "Ankara", "d": "M1,2L3.5,4L5,6Z"},
            {"slug": "kotu", "name": "Kötü", "d": "M0,0\"><script>alert(1)</script>"},
            {"slug": "<b>", "name": "x", "d": "M0,0L1,1Z"}]})
        st, d = self.get("/api/map")
        self.assertTrue(d["available"])
        self.assertEqual([p["slug"] for p in d["provinces"]], ["ankara"])
        self.assertIn("OpenStreetMap", d["attribution"])
        (self.tmp / "map.json").unlink()
        st, _h, raw = self.request("GET", "/tr_provinces.json")  # harita yalnız API üzerinden verilir
        self.assertEqual(st, 404)

    def test_generated_map_file(self):
        path = ROOT / "admin" / "tr_provinces.json"
        self.assertTrue(path.is_file(), "admin/build_map.py çalıştırılmamış")
        self.assertLessEqual(path.stat().st_size, 150 * 1024)
        doc = json.loads(path.read_text(encoding="utf-8"))
        slugs = [p["slug"] for p in doc["provinces"]]
        self.assertEqual((len(slugs), len(set(slugs))), (81, 81))
        self.assertIn("OpenStreetMap", doc["attribution"])
        index = ROOT / "data" / "indexes" / "provinces.json"
        if index.is_file():
            want = {p["slug"] for p in json.loads(index.read_text(encoding="utf-8"))["provinces"]}
            self.assertEqual(set(slugs), want)


REVIEW_SUMMARY = {
    "generated_at": "2026-12-25T12:04:43+00:00", "total_businesses": 6, "scanned": 5, "not_scannable": 1,
    "with_reviews": 2, "without_reviews": 3, "no_access_businesses": 1, "blocked_sources": ["google", "yelp"],
    "reviews_total": 9, "reviews_with_text": 7, "reviews_analyzed": 2, "reviews_pending": 5, "reviews_hidden": 0,
    "sources": [{"key": "mangrove", "name": "Mangrove Reviews", "status": "izinli", "collect": True, "adapter": True,
                 "reason": "CC BY 4.0, açık API", "license": "CC BY 4.0", "reviews": 9, "businesses": 2, "scanned": 5,
                 "last_success": "2026-12-25T12:03:09+00:00"},
                {"key": "google", "name": "Google Haritalar", "status": "izinsiz", "collect": False, "adapter": False,
                 "reason": "<script>alert(1)</script>", "license": None, "reviews": 0, "businesses": 0, "scanned": 0,
                 "last_success": None}],
    "last_run": {"at": "2026-12-25T12:04:41+00:00", "mode": "full", "requests": 30, "fetched": 100, "matched": 9,
                 "new": 0, "outside_turkey": 80, "unmatched": 4, "no_location": 7, "rules": {"osm_id": 2, "konum_ad": 7},
                 "seconds": 92.7, "reviews_per_min": 64.7},
    "unmatched": [{"name": "Test Mekân", "reason": "yakında aynı adlı işletme yok", "lat": 39.9, "lon": 32.8}],
    "last_success": "2026-12-25T12:04:41+00:00", "failed_queries": [],
    "analysis": {"model": "gemma3:4b", "last_success": None},
}
FAIL_JOB = [sys.executable, "-c", "import sys; print('hata'); sys.exit(7)"]


class TestReviews(NewCase):
    ollama_up = False

    @classmethod
    def prepare(cls):
        con = sqlite3.connect(cls.db)
        con.execute("UPDATE businesses SET status='yinelenen' WHERE yokla_id='t2'")
        con.execute("UPDATE businesses SET status='kaynakta_yok' WHERE yokla_id='t3'")
        con.commit()
        con.close()

    @classmethod
    def extras(cls):
        return {**super().extras(), "ollama_probe": lambda: {"reachable": cls.ollama_up, "version": None},
                "job_commands": {"reviews": ARGV_JOB, "reviews_full": ARGV_JOB, "reviews_retry": FAIL_JOB,
                                 "analyze": FAIL_JOB, "export": ARGV_JOB}}

    def path(self):
        return self.tmp / "reviews" / "summary.json"

    def reviews(self, ollama=False):
        type(self).ollama_up = ollama
        self.srv.app._ollama = None  # 10 sn'lik Ollama önbelleğini sıfırla
        st, d = self.get("/api/reviews")
        self.assertEqual(st, 200)
        return d

    def test_1_missing_then_present_then_corrupt(self):
        d = self.reviews()
        self.assertEqual((d["available"], d["reason"], d["data"], d["last_job"]), (False, "dosya_yok", None, None))
        self.assertEqual(Path(d["path"]), self.path())
        for k in ("full", "resume", "retry", "analyze"):  # özet yokken yalnız "Başlat" etkin
            self.assertEqual(d["actions"][k], {"enabled": False, "reason": "Henüz yorum taraması yapılmadı"}, k)
        write_json(self.path(), REVIEW_SUMMARY)
        d = self.reviews()
        self.assertEqual((d["available"], d["reason"]), (True, None))
        self.assertEqual(d["data"], REVIEW_SUMMARY)  # aynen aktarılır; panel sayı eklemez
        self.assertTrue(d["actions"]["full"]["enabled"])
        self.assertFalse(d["actions"]["resume"]["enabled"])  # henüz panelden yorum işi başlatılmadı
        self.path().write_text("{bozuk", encoding="utf-8")
        d = self.reviews()
        self.assertEqual((d["available"], d["reason"], d["data"]), (False, "dosya_bozuk", None))
        self.assertFalse(d["actions"]["retry"]["enabled"])
        self.path().write_text("[1]", encoding="utf-8")
        self.assertFalse(self.reviews()["available"])
        self.path().unlink()
        st, _h, _raw = self.request("GET", "/api/reviews", host=f"evil.example:{self.port}")
        self.assertEqual(st, 403)

    def test_2_retry_and_analyze_button_states(self):
        write_json(self.path(), REVIEW_SUMMARY)
        d = self.reviews(ollama=False)
        self.assertEqual(d["actions"]["retry"]["enabled"], False)
        self.assertIn("başarısız sorgu yok", d["actions"]["retry"]["reason"])
        self.assertFalse(d["actions"]["analyze"]["enabled"])
        self.assertIn("Ollama", d["actions"]["analyze"]["reason"])
        d = self.reviews(ollama=True)
        self.assertEqual(d["actions"]["analyze"], {"enabled": True, "reason": None})
        write_json(self.path(), {**REVIEW_SUMMARY, "reviews_pending": 0})
        d = self.reviews(ollama=True)
        self.assertEqual(d["actions"]["analyze"], {"enabled": False, "reason": "Analiz bekleyen yorum yok"})
        write_json(self.path(), {k: v for k, v in REVIEW_SUMMARY.items() if k != "reviews_pending"})
        self.assertFalse(self.reviews(ollama=True)["actions"]["analyze"]["enabled"])  # sayı yoksa varsayılmaz
        write_json(self.path(), {**REVIEW_SUMMARY, "failed_queries": [{"at": "2026-12-25T12:01:52+00:00", "error": "x"}]})
        self.assertEqual(self.reviews()["actions"]["retry"], {"enabled": True, "reason": None})
        self.path().unlink()

    def test_3_jobs_commands_resume_and_retry_after_failure(self):
        write_json(self.path(), REVIEW_SUMMARY)
        st, d = self.post("/api/jobs/start", {"job": "reviews_full"})
        self.assertEqual(st, 200, d)
        self.wait_idle()
        d = self.reviews()
        self.assertEqual((d["last_job"]["job"], d["last_job"]["failed"], d["last_job"]["resume_job"]),
                         ("reviews_full", False, "reviews_full"))
        self.assertTrue(d["actions"]["resume"]["enabled"])
        self.assertFalse(d["actions"]["retry"]["enabled"])
        st, d = self.post("/api/jobs/start", {"job": "analyze"})  # analiz hatası "yeniden dene"yi açmaz
        self.wait_idle()
        d = self.reviews()
        self.assertEqual((d["last_job"]["job"], d["last_job"]["failed"]), ("analyze", True))
        self.assertFalse(d["actions"]["retry"]["enabled"])
        st, d = self.post("/api/jobs/start", {"job": "reviews_retry"})  # sahte komut 7 koduyla biter
        self.assertEqual(st, 200, d)
        self.wait_idle()
        d = self.reviews()
        self.assertEqual((d["last_job"]["job"], d["last_job"]["exit_code"], d["last_job"]["failed"]), ("reviews_retry", 7, True))
        self.assertEqual(d["last_job"]["resume_job"], "reviews_full")  # yeniden denemeden sonra "devam" tam taramayı sürdürür
        self.assertEqual(d["actions"]["retry"], {"enabled": True, "reason": None})
        st, d = self.post("/api/jobs/start", {"job": "export"})  # yorum dışı iş son yorum işini değiştirmez
        self.wait_idle()
        self.assertEqual(self.reviews()["last_job"]["job"], "reviews_retry")
        for body in ({"job": "reviews_full", "args": ["--x"]}, {"job": "reviews --full"}, {"job": "reviews_retry", "il": "ankara"}):
            st, d = self.post("/api/jobs/start", body)
            self.assertEqual(st, 400, body)
        st, d = self.post("/api/jobs/start", {"job": "reviews_full"}, origin="http://evil.example")
        self.assertEqual((st, d["error"]), (403, "origin_reddedildi"))
        self.path().unlink()
        cmds = admin_server.default_job_commands(ROOT)
        self.assertEqual(cmds["reviews"][1:], ["-m", "pipeline.reviews"])
        self.assertEqual(cmds["reviews_full"][1:], ["-m", "pipeline.reviews", "--full"])
        self.assertEqual(cmds["reviews_retry"][1:], ["-m", "pipeline.reviews", "--retry"])
        self.assertEqual(cmds["analyze"][1:], ["-m", "pipeline.analyze"])

    def test_4_review_rate_is_per_minute_and_summary_counts_published(self):
        con = sqlite3.connect(self.db)
        now = (datetime.now(timezone.utc) + timedelta(seconds=3)).isoformat()
        base = {"done": 50, "total": 200, "rate": 12.5, "ok": 50, "failed": 0, "pending": 150, "updated_at": now}
        try:
            for stage, unit, eta in (("Yapay zekâ analizi", "min", 720), ("Yorum toplama: mangrove", "min", 720),
                                     ("OSM keşfi", "s", 12)):
                con.execute("INSERT OR REPLACE INTO progress VALUES('job.status', ?)", (json.dumps({**base, "stage": stage}),))
                con.commit()
                st, d = self.get("/api/jobs")
                self.assertEqual((d["status"]["rate_unit"], d["status"]["eta_s"]), (unit, eta), stage)
            con.execute("INSERT OR REPLACE INTO progress VALUES('job.status', '')")
            con.commit()
        finally:
            con.close()
        st, d = self.get("/api/summary")
        self.assertEqual((d["total_businesses"], d["published_businesses"]), (6, 4))

    def test_5_page_has_review_centre(self):
        html = (ROOT / "admin" / "index.html").read_text(encoding="utf-8")
        for text in ("Yorum Kontrol Merkezi", "Henüz yorum taraması yapılmadı", "Erişim izni bulunmayan işletme",
                     "izinli kaynaklarda aranamayan", "İzinsiz kaynaklara hiç istek gönderilmez", "Kayıtlı başarısız sorgu yok",
                     "Yeniden dene", "Tüm yorumları tara (sayfalama)", "Yayınlanan işletme"):
            self.assertIn(text, html, text)


class TestConfig(unittest.TestCase):
    def test_db_path_from_env_and_port_8765_refused(self):
        old = os.environ.get("YOKLA_DB")
        os.environ["YOKLA_DB"] = "/nonexistent/x.db"
        try:
            srv = admin_server.make_server(port=0, quiet=True)
            try:
                self.assertEqual(str(srv.app.db_path), "/nonexistent/x.db")
            finally:
                srv.server_close()
        finally:
            if old is None:
                del os.environ["YOKLA_DB"]
            else:
                os.environ["YOKLA_DB"] = old
        with self.assertRaises(SystemExit):
            admin_server.main(["--port", "8765"])


if __name__ == "__main__":
    unittest.main()

"""Aşamalı ölçüm: yerel veritabanından rastgele N GERÇEK işletme alınıp (sentetik kayıt yok) geçici klasörde
yineleme denetimi + dışa aktarma + doğrulama çalıştırılır. Üretim verisine yazmaz.
Kullanım: .venv/bin/python -m tests.perf_scale 100 1000 10000
"""
import json
import resource
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import validate
from pipeline import common, dedupe, export

SRC = common.DB_PATH


def measure(n):
    tmp = Path(tempfile.mkdtemp())
    common.DB_PATH, export.DATA_DIR = tmp / "t.db", tmp / "data"
    con = common.connect()
    con.execute("ATTACH ? AS src", (f"file:{SRC}?mode=ro",))
    con.execute("INSERT INTO businesses SELECT * FROM src.businesses WHERE source='osm' ORDER BY random() LIMIT ?", (n,))
    con.execute("UPDATE businesses SET status=NULL")
    con.commit()
    con.close()
    t0 = time.time()
    dedupe.run()
    t1 = time.time()
    export.run()
    t2 = time.time()
    errors, summary = validate.validate_data(tmp / "data")
    t3 = time.time()
    size = sum(f.stat().st_size for f in (tmp / "data").rglob("*.json"))
    out = {"n": n, "yineleme_sn": round(t1 - t0, 2), "aktarma_sn": round(t2 - t1, 2), "dogrulama_sn": round(t3 - t2, 2),
           "toplam_sn": round(t3 - t0, 2), "isletme_sn": round(n / (t3 - t0)), "yayinlanan": summary["toplam"],
           "dogrulama_hatasi": len(errors), "basari_orani": round(1 - len(errors) / max(summary["toplam"], 1), 4),
           "disk_mb": round(size / 1e6, 2), "db_mb": round((tmp / "t.db").stat().st_size / 1e6, 2),
           "tepe_ram_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576)}
    shutil.rmtree(tmp)
    return out


if __name__ == "__main__":
    import contextlib
    import io
    res = []
    for n in map(int, sys.argv[1:] or ["100", "1000", "10000"]):
        with contextlib.redirect_stdout(io.StringIO()):
            r = measure(n)
        res.append(r)
        print(json.dumps(r, ensure_ascii=False))
    Path(__file__).with_name("perf_scale_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))

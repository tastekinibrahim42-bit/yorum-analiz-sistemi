"""Yerel veritabanının tutarlı yedeği (SQLite çevrim içi yedekleme API'si; çalışan işi bozmaz).
Kullanım: .venv/bin/python -m pipeline.backup  →  data_local/backups/yokla_<UTC>.db
Eski yedekler silinmez (silme yönetici kararıdır)."""
import json
import sqlite3
import time
from datetime import datetime, timezone

from . import common


def run():
    t0 = time.time()
    out_dir = common.DB_PATH.parent / "backups"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"yokla_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.db"
    src = sqlite3.connect(f"file:{common.DB_PATH}?mode=ro", uri=True)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst, pages=20000, progress=lambda s, rem, tot: common.job_status(
            _status_con(), "Yedek alınıyor", tot - rem, tot) if tot and (tot - rem) % 100000 < 20000 else None)
        n = dst.execute("SELECT COUNT(*) FROM businesses").fetchone()[0]
        chk = dst.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        dst.close()
        src.close()
    if chk != "ok":
        out.unlink()
        raise SystemExit(f"Yedek bütünlük denetiminden geçmedi: {chk}")
    stats = {"dosya": str(out), "mb": round(out.stat().st_size / 1e6, 1), "isletme": n, "sn": round(time.time() - t0, 1)}
    con = _status_con()
    common.job_status(con, "Yedek tamamlandı", n, n)
    con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,note) VALUES('backup',?,?,?,?)",
                (datetime.fromtimestamp(t0, timezone.utc).isoformat(timespec="seconds"),
                 datetime.now(timezone.utc).isoformat(timespec="seconds"), n, json.dumps(stats, ensure_ascii=False)))
    con.commit()
    print(json.dumps(stats, ensure_ascii=False))
    return out


_con = None


def _status_con():
    global _con
    if _con is None:
        _con = common.connect()
    return _con


if __name__ == "__main__":
    run()

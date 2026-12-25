"""Güncelleme durumu ve geçmişi. Tarihler elle yazılmaz: yalnız `runs` tablosundaki gerçek çalıştırmalardan türetilir.
Başarısız çalıştırma `last_success` değerini DEĞİŞTİRMEZ; yalnız geçmişe ve `last_attempt` alanına yazılır.

data/metadata/status.json : {version, synced_at, last_success:{businesses,reviews,analysis}, last_attempt:{...}}
data/metadata/history.json: [{at, kind, ok, new, updated, failed, note}]  (en yeni başta, en çok 300 kayıt)
Tüm zamanlar ISO-8601 UTC'dir; arayüz Türkiye saatine (Europe/Istanbul) çevirir.
"""
import json

from . import common

VERSION = "4.1"
GROUP = {"discover": "businesses", "overture": "businesses", "coverage": "businesses",
         "reviews": "reviews", "analyze": "analysis"}
MAX_HISTORY = 300


def _paths():
    d = common.DATA_DIR / "metadata"
    return d / "status.json", d / "history.json"


def load():
    sp, hp = _paths()
    st = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {
        "version": VERSION, "synced_at": "", "last_success": {"businesses": None, "reviews": None, "analysis": None},
        "last_attempt": None}
    hist = json.loads(hp.read_text(encoding="utf-8")) if hp.exists() else []
    return st, hist


def run_ok(kind, ok, failed, errors):
    """Bir `runs` satırı başarılı mı? Hata kaydı olan ya da hiç kayıt işlemeyen keşif başarısızdır."""
    if errors:
        return False
    if kind in ("discover", "overture"):
        return (ok or 0) > 0
    if kind == "analyze":
        return (failed or 0) == 0
    return True


def sync(con, hydrated=False):
    """`runs` tablosunda `synced_at` sonrasında biten satırları durum ve geçmişe işler. Dönen değer: status sözlüğü."""
    st, hist = load()
    since = st.get("synced_at") or ""
    rows = con.execute(
        "SELECT kind,started_at,finished_at,ok,failed,new_count,updated_count,errors,note FROM runs "
        "WHERE kind IN ('discover','overture','coverage','reviews','analyze') AND COALESCE(finished_at,'')>? "
        "ORDER BY finished_at, id", (since,)).fetchall()
    for kind, started, finished, ok, failed, new, upd, errors, note in rows:
        good = run_ok(kind, ok, failed, errors)
        # Yayın verisinden yeniden kurulan (hydrate) veritabanında satır karşılaştırması yapılamaz: sayı yazılmaz
        counts_known = not (hydrated and kind == "discover")
        entry = {"at": finished, "kind": kind, "ok": good, "processed": ok,
                 "new": new if counts_known else None, "updated": upd if counts_known else None,
                 "failed": failed or 0, "error": (errors or None) and str(errors)[:300]}
        hist.insert(0, entry)
        st["last_attempt"] = {"at": finished, "kind": kind, "ok": good, "error": entry["error"]}
        g = GROUP[kind]
        if good and (st["last_success"].get(g) or "") < finished:
            st["last_success"][g] = finished
        if finished > since:
            since = finished
    st["synced_at"], st["version"] = since, VERSION
    del hist[MAX_HISTORY:]
    sp, hp = _paths()
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    hp.write_text(json.dumps(hist, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return st


def note_failure(stage, message, at):
    """Hat düzeyinde başarısızlık (doğrulama kaldı, kaynak indirilemedi): son başarılı tarihlere dokunmaz."""
    st, hist = load()
    hist.insert(0, {"at": at, "kind": stage, "ok": False, "processed": None, "new": None, "updated": None,
                    "failed": 1, "error": str(message)[:300]})
    del hist[MAX_HISTORY:]
    st["last_attempt"] = {"at": at, "kind": stage, "ok": False, "error": str(message)[:300]}
    sp, hp = _paths()
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    hp.write_text(json.dumps(hist, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

"""Yorum toplama orkestratörü ve yorum kontrol merkezi özeti.

Kaynak izinleri `pipeline/review_sources.json` dosyasındadır (bkz. docs/YORUM_KAYNAKLARI.md). Yalnız `collect: true`
olan ve adaptörü bulunan kaynaklardan toplanır; izinsiz kaynaklara HİÇ istek atılmaz. Adaptörler ayrı iş
parçacıklarında (kaynak başına bir tane, her biri kendi istek aralığıyla) çalışır.
Kullanım: .venv/bin/python -m pipeline.reviews [--full] [--retry] [--summary]
  --full    : sayfalama ile kaynağın tüm yorumlarını çek (varsayılan: Türkiye kutusu, artımlı)
  --retry   : yarım kalan/başarısız tam taramayı baştan başlat (kaldığı yer bilgisini siler)
  --summary : toplamadan yalnız özeti yeniden üret
Özet: data_local/reviews/summary.json (yönetim paneli okur).
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import common, reviews_mangrove
from .common import connect

ADAPTERS = {"mangrove": reviews_mangrove.run}
MODEL = "gemma3:4b"
PUB = reviews_mangrove.PUBLISHABLE


def sources():
    p = common.ROOT / "pipeline" / "review_sources.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8")).get("sources", [])
    return [{"key": "mangrove", "name": "Mangrove Reviews", "status": "izinli", "collect": True,
             "reason": "CC BY 4.0, açık API", "license": "CC BY 4.0"}]


def summary(write=True):
    con = connect()
    reviews_mangrove.ensure_schema(con)
    from . import analyze
    con.executescript(analyze.TABLE)
    analyze.ensure_schema(con)
    one = lambda q, a=(): con.execute(q, a).fetchone()[0]
    total = one(f"SELECT COUNT(*) FROM businesses WHERE {PUB}")
    scanned = one(f"SELECT COUNT(DISTINCT s.yokla_id) FROM review_scan s JOIN businesses b USING(yokla_id) WHERE {PUB}")
    with_r = one(f"SELECT COUNT(DISTINCT r.yokla_id) FROM reviews r JOIN businesses b USING(yokla_id) WHERE r.hidden=0 AND {PUB}")
    rev_total = one("SELECT COUNT(*) FROM reviews WHERE hidden=0")
    with_text = one("SELECT COUNT(*) FROM reviews WHERE hidden=0 AND text IS NOT NULL")
    pending = len(analyze.pending(con, MODEL))
    by = {}
    for src, n, nb in con.execute("SELECT source,COUNT(*),COUNT(DISTINCT yokla_id) FROM reviews WHERE hidden=0 GROUP BY 1"):
        by[src] = (n, nb)
    last_ok = one("SELECT MAX(finished_at) FROM runs WHERE kind='reviews' AND errors IS NULL")
    last = con.execute("SELECT note,finished_at FROM runs WHERE kind='reviews' AND errors IS NULL ORDER BY id DESC LIMIT 1").fetchone()
    note = json.loads(last[0]) if last and last[0] and last[0].startswith("{") else {}
    fails = [{"at": at, "error": err} for at, err in con.execute(
        "SELECT finished_at,errors FROM runs WHERE kind='reviews' AND errors IS NOT NULL ORDER BY id DESC LIMIT 20")]
    src_rows = []
    for s in sources():
        n, nb = by.get(s["key"], (0, 0))
        collect = bool(s.get("collect")) and s["key"] in ADAPTERS
        src_rows.append({
            "key": s["key"], "name": s.get("name", s["key"]), "status": s.get("status"), "collect": collect,
            "adapter": s["key"] in ADAPTERS, "reason": s.get("reason"), "license": s.get("license"),
            "reviews": n, "businesses": nb,
            "scanned": one("SELECT COUNT(*) FROM review_scan WHERE source=?", (s["key"],)) if collect else 0,
            "last_success": one("SELECT MAX(scanned_at) FROM review_scan WHERE source=?", (s["key"],)) if collect else None})
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total_businesses": total, "scanned": scanned, "not_scannable": total - scanned,
        "with_reviews": with_r, "without_reviews": scanned - with_r,
        # İzinli hiçbir kaynakta aranamayan işletme (konumu yok). İzinsiz kaynaklar ayrıca `sources` listesindedir.
        "no_access_businesses": total - scanned,
        "blocked_sources": [s["key"] for s in src_rows if s["status"] != "izinli"],
        "reviews_total": rev_total, "reviews_with_text": with_text,
        "reviews_analyzed": with_text - pending, "reviews_pending": pending,
        "reviews_hidden": one("SELECT COUNT(*) FROM reviews WHERE hidden=1"),
        "sources": src_rows,
        "last_run": {"at": last[1] if last else None, "mode": note.get("kip"), "requests": note.get("istek"),
                     "fetched": note.get("gelen"), "matched": note.get("eslesen"), "new": note.get("yeni"),
                     "outside_turkey": note.get("kapsam_disi"), "unmatched": note.get("eslesmedi"),
                     "no_location": note.get("konumsuz"), "rules": note.get("kural"), "seconds": note.get("sn"),
                     "reviews_per_min": note.get("yorum_dk")},
        "unmatched": [{"name": n, "reason": r, "lat": la, "lon": lo} for n, r, la, lo in con.execute(
            "SELECT name,reason,lat,lon FROM review_unmatched ORDER BY name LIMIT 200")],
        "last_success": last_ok, "failed_queries": fails,
        "analysis": {"model": MODEL, "last_success": one("SELECT MAX(finished_at) FROM runs WHERE kind='analyze' AND failed=0")},
    }
    if write:
        d = common.DB_PATH.parent / "reviews"
        d.mkdir(parents=True, exist_ok=True)
        (d / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    con.close()
    return out


def run(full=False, retry=False):
    """İzinli kaynakların adaptörlerini çalıştırır. Bir kaynak hata verirse diğerleri sürer; hata kayda geçer."""
    if retry:
        con = connect()
        con.execute("DELETE FROM progress WHERE key='mangrove.harvest'")
        con.commit()
        con.close()
        full = True
    todo = [s["key"] for s in sources() if s.get("collect") and s["key"] in ADAPTERS]
    errors = []

    def one(key):
        try:
            return ADAPTERS[key](full=full)
        except SystemExit as e:
            errors.append(str(e))

    with ThreadPoolExecutor(max_workers=max(1, min(4, len(todo)))) as ex:
        list(ex.map(one, todo))
    s = summary()
    print(json.dumps({k: s[k] for k in ("total_businesses", "scanned", "with_reviews", "reviews_total", "reviews_pending")},
                     ensure_ascii=False))
    if errors:
        raise SystemExit("; ".join(errors))
    return s


if __name__ == "__main__":
    if "--summary" in sys.argv:
        print(json.dumps(summary(), ensure_ascii=False)[:600])
    else:
        run(full="--full" in sys.argv, retry="--retry" in sys.argv)

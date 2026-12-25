"""Yayın verisi doğrulaması. Hata varsa çıkış kodu 1.
  python validate.py            → reviews_database.json + data/ (varsa)
Kurallar validation_rules.json dosyasındadır; tests/validate.mjs aynı dosyayı kullanır (Python/JS aynı sonuç).
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RULES = json.loads((ROOT / "validation_rules.json").read_text(encoding="utf-8"))


def norm(s):
    return str(s).replace("İ", "i").replace("I", "ı").lower()


def check_record(r):
    """Eski biçim (reviews_database.json) kaydının hataları (boşsa geçerli)."""
    errors = []
    for k in ("id", "name", "district", "address"):
        if not (isinstance(r.get(k), str) and r[k].strip()):
            errors.append(f"{k} eksik")
    # Puan/yorum sayısı yalnız saklanmasına izin veren kaynaktan gelirse dolu olur; aksi halde NULL
    if r.get("rating") is not None and (type(r["rating"]) not in (int, float)
                                        or not RULES["rating"][0] <= r["rating"] <= RULES["rating"][1]):
        errors.append("rating 1.0-5.0 arası sayı olmalı")
    if r.get("reviews") is not None and (type(r["reviews"]) is not int or r["reviews"] < 1):
        errors.append("reviews pozitif tam sayı olmalı")
    if not re.match(r"^https://(www\.google\.com/maps|maps\.google\.com/)", str(r.get("maps_url"))):
        errors.append("maps_url geçersiz")
    try:
        date.fromisoformat(r.get("last_updated"))
    except (TypeError, ValueError):
        errors.append("last_updated geçersiz")
    analyzed = r.get("analyzed_reviews", 0)
    for item in (r.get("likes") or []) + (r.get("complaints") or []):
        if not 1 <= item.get("count", 0) <= analyzed:
            errors.append(f"dayanaksız analiz: {item.get('title')}")
    return errors


def validate(db):
    errors, ids = [], set()
    for city, rows in db.items():
        for r in rows:
            errors += [f"{city}/{r.get('id')}: {e}" for e in check_record(r)]
            if r.get("id") in ids:
                errors.append(f"{city}/{r.get('id')}: yinelenen id")
            ids.add(r.get("id"))
    if not ids:
        errors.append("veri seti boş")
    return errors


def check_row(o, cats):
    """Yeni biçim (data/) kaydının hata kodları. tests/validate.mjs içindeki checkRow ile birebir aynı sıra ve kodlar."""
    e = []
    num = lambda v: type(v) in (int, float)
    cnt = lambda v: v is None or (type(v) is int and v >= 0)
    if not (isinstance(o.get("id"), str) and re.match(RULES["id_pattern"], o["id"])):
        e.append("id")
    if not (isinstance(o.get("name"), str) and o["name"].strip() and len(o["name"]) <= RULES["max_name"]):
        e.append("name")
    if o.get("cat") not in cats:
        e.append("cat")
    b = RULES["bbox"]
    if o.get("lat") is None and o.get("lon") is None:
        pass  # koordinat yoksa NULL kalır; kesin pin gösterilmez
    elif not (num(o.get("lat")) and num(o.get("lon")) and b["lat"][0] <= o["lat"] <= b["lat"][1]
            and b["lon"][0] <= o["lon"] <= b["lon"][1]):
        e.append("coord")
    if o.get("rating") is not None and not (num(o["rating"]) and RULES["rating"][0] <= o["rating"] <= RULES["rating"][1]):
        e.append("rating")
    if not cnt(o.get("reviews")) or not cnt(o.get("accessed")) or not cnt(o.get("analyzed")):
        e.append("count")
    elif (o.get("analyzed") or 0) > (o.get("accessed") or 0):
        e.append("analyzed>accessed")
    if o.get("src") not in RULES["sources"]:
        e.append("src")
    if o.get("src") in ("osm", "google-manuel", "overture") and (o.get("rating") is not None or o.get("reviews") is not None):
        e.append("osm_rating")
    if o.get("web") is not None and not (isinstance(o["web"], str) and re.match(RULES["url_pattern"], o["web"])):
        e.append("web")
    if o.get("rel") not in RULES["reliability"]:
        e.append("rel")
    if o.get("updated") is not None and not (isinstance(o["updated"], str) and re.match(RULES["date_pattern"], o["updated"])):
        e.append("updated")
    return e


SITE_LIMIT, FILE_LIMIT = 900 * 10**6, 50 * 10**6


def validate_data(data_dir):
    """data/ ağacı: (hata listesi, özet). Dizin sayıları dosyalarla tutarlı olmalı; kimlikler tekil olmalı."""
    errors, ids, counts = [], set(), {}
    man = json.loads((data_dir / "metadata" / "manifest.json").read_text(encoding="utf-8"))
    cats = {c["key"] for c in man["categories"]}
    index = json.loads((data_dir / "indexes" / "provinces.json").read_text(encoding="utf-8"))["provinces"]
    total = 0
    for p in index:
        for d in p["districts"]:
            f = data_dir / "provinces" / p["slug"] / f"{d['slug']}.json"
            if not f.exists():
                errors.append(f"{p['slug']}/{d['slug']}: dosya yok")
                continue
            doc = json.loads(f.read_text(encoding="utf-8"))
            if len(doc["rows"]) != d["count"]:
                errors.append(f"{p['slug']}/{d['slug']}: dizin sayısı uyuşmuyor")
            for row in doc["rows"]:
                o = dict(zip(doc["cols"], row))
                for code in check_row(o, cats):
                    errors.append(f"{p['slug']}/{d['slug']}/{o.get('id')}: {code}")
                    counts[code] = counts.get(code, 0) + 1
                if o.get("id") in ids:
                    errors.append(f"{o.get('id')}: yinelenen id")
                    counts["dup"] = counts.get("dup", 0) + 1
                ids.add(o.get("id"))
            total += len(doc["rows"])
    if total != man["totals"]["businesses"]:
        errors.append("manifest toplamı dosyalarla uyuşmuyor")
    if not total:
        errors.append("veri seti boş")
    for f in (data_dir / "analysis").glob("*/*.json") if (data_dir / "analysis").exists() else []:
        a = json.loads(f.read_text(encoding="utf-8"))
        if a["id"] not in ids:
            errors.append(f"analiz/{a['id']}: işletme yok")
        if a["analyzed"] > a["accessed"] or a["accessed"] != len(a["reviews"]):
            errors.append(f"analiz/{a['id']}: örneklem sayısı tutarsız")
        for item in a["likes"] + a["complaints"] + a.get("neutral", []):
            texts = [squash(a["reviews"][i]["text"] or "") for i in item["review_ids"] if 0 <= i < len(a["reviews"])]
            if item["count"] != len(item["review_ids"]) or not 1 <= item["count"] <= a["analyzed"] or len(texts) != item["count"]:
                errors.append(f"analiz/{a['id']}: dayanaksız sayı ({item['key']})")
            if not all(any(squash(q) in t for t in texts) for q in item["quotes"]):
                errors.append(f"analiz/{a['id']}: alıntı yorumda yok ({item['key']})")
        # V4.1: yeterlilik düzeyi ve konu sayıları gerçek yorum sayısıyla tutarlı olmalı (uydurma oran yok).
        if "level" in a:
            want = "yetersiz" if a["analyzed"] < 3 else "sinirli" if a["analyzed"] < 10 else "yeterli"
            if a["level"] != want:
                errors.append(f"analiz/{a['id']}: yeterlilik düzeyi yanlış")
            for x in a.get("aspects", []):
                if x["pos"] + x["neg"] + x["neu"] > a["analyzed"] or min(x["pos"], x["neg"], x["neu"]) < 0:
                    errors.append(f"analiz/{a['id']}: konu sayısı yorum sayısını aşıyor ({x['key']})")
            for r in a["reviews"]:
                if not r.get("source") or not r.get("license") or not r.get("collected"):
                    errors.append(f"analiz/{a['id']}: yorumda kaynak/lisans/toplanma tarihi eksik")
    # Depolama sınırı: GitHub Pages sitesi 1 GB, tek dosya 100 MB. Güvenlik payıyla denetlenir.
    sizes = [(f.stat().st_size, f) for f in data_dir.rglob("*") if f.is_file()]
    size, big = sum(s for s, _ in sizes), max(sizes, default=(0, None))
    if size > SITE_LIMIT:
        errors.append(f"depolama: data/ {size / 1e6:.0f} MB, sınır {SITE_LIMIT / 1e6:.0f} MB")
    if big[0] > FILE_LIMIT:
        errors.append(f"depolama: {big[1].relative_to(data_dir)} {big[0] / 1e6:.0f} MB, sınır {FILE_LIMIT / 1e6:.0f} MB")
    return errors, {"toplam": total, "kod_sayilari": counts, "boyut_mb": round(size / 1e6, 1), "dosya": len(sizes),
                    "en_buyuk_mb": round(big[0] / 1e6, 2)}


def squash(s):
    return re.sub(r"\s+", " ", norm(s)).strip()


if __name__ == "__main__":
    with open(sys.argv[1] if len(sys.argv) > 1 else ROOT / "reviews_database.json", encoding="utf-8") as f:
        db = json.load(f)
    errors = validate(db)
    msg = f"OK: {sum(map(len, db.values()))} eski kayıt geçerli"
    if (ROOT / "data" / "metadata" / "manifest.json").exists():
        e2, summary = validate_data(ROOT / "data")
        errors += e2
        msg += (f"; data/: {summary['toplam']} işletme geçerli; depolama {summary['boyut_mb']} MB / {summary['dosya']} dosya "
                f"(en büyük {summary['en_buyuk_mb']} MB; sınır {SITE_LIMIT // 10**6} MB, dosya {FILE_LIMIT // 10**6} MB)")
    print("\n".join(errors[:50]) + (f"\n… toplam {len(errors)} hata" if len(errors) > 50 else "") if errors else msg)
    sys.exit(1 if errors else 0)

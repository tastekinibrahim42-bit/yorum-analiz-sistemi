"""reviews_database.json doğrulaması. Hata varsa çıkış kodu 1."""
import json
import re
import sys
from datetime import date


def norm(s):
    return str(s).replace("İ", "i").replace("I", "ı").lower()


def check_record(r):
    """Kayıttaki hataların listesi (boşsa geçerli)."""
    errors = []
    for k in ("id", "name", "district", "address"):
        if not (isinstance(r.get(k), str) and r[k].strip()):
            errors.append(f"{k} eksik")
    if type(r.get("rating")) not in (int, float) or not 1.0 <= r["rating"] <= 5.0:
        errors.append("rating 1.0-5.0 arası sayı olmalı")
    if type(r.get("reviews")) is not int or r["reviews"] < 1:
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


if __name__ == "__main__":
    with open(sys.argv[1] if len(sys.argv) > 1 else "reviews_database.json", encoding="utf-8") as f:
        db = json.load(f)
    errors = validate(db)
    print("\n".join(errors) or f"OK: {sum(map(len, db.values()))} kayıt geçerli")
    sys.exit(1 if errors else 0)

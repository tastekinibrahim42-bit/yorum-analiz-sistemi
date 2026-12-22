"""Overture Maps Places → YOKLA. Yalnız doğrulama süzgecinden geçen kayıtlar eklenir:
  1. güven puanı >= MIN_CONF   2. kapalı değil   3. YOKLA kategorisine eşlenebiliyor (işletme)
  4. Türkiye il sınırı içinde (OSM idari poligonu)   5. mevcut kayıtlarla (OSM / elle doğrulanmış) çakışmıyor
  6. Overture içinde kendi kopyası değil (aynı ad ≤150 m → en yüksek güvenli kalır)
OSM kayıtlarına dokunulmaz. Kaynak her satırda 'overture' olarak işaretlenir.
Kullanım: .venv/bin/python -m pipeline.import_overture [--min-conf 0.9] [--il Aydın] [--dry-run]
"""
import hashlib
import json
import re
import resource
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher

import duckdb

from . import admin_areas
from .common import ROOT, connect, fold, job_status
from .dedupe import meters
from .extract_osm import COLS, DOMAIN, URL_OK

MIN_CONF = 0.9
CELL = 0.002  # ~222 m ızgara

TAX = {  # ince sınıf (taxonomy.primary) önceliklidir
    "bakery": "firin", "dessert_shop": "firin", "candy_store": "firin", "bagel_shop": "firin",
    "chocolatier": "firin", "donut_shop": "firin", "cupcake_shop": "firin", "patisserie_cake_shop": "firin",
    "ice_cream_shop": "kafe", "frozen_yogurt_shop": "kafe", "delicatessen": "kasap", "butcher_shop": "kasap",
    "cheese_shop": "kasap", "fishmonger": "kasap", "barber": "berber", "hair_salon": "kuafor",
    "hair_stylist": "kuafor", "car_inspection": "ekspertiz", "veterinarian": "veteriner",
    "emergency_pet_hospital": "veteriner",
}
BASIC = {
    **dict.fromkeys(["restaurant", "fast_food_restaurant", "casual_eatery"], "restoran"),
    **dict.fromkeys(["cafe", "coffee_shop", "non_alcoholic_beverage_venue", "smoothie_juice_bar"], "kafe"),
    **dict.fromkeys(["hotel", "lodging", "resort", "bed_and_breakfast", "private_lodging", "campground"], "otel"),
    "hospital": "hastane", "dental_clinic": "dis", "pharmacy_and_drug_store": "eczane",
    **dict.fromkeys(["diagnostics_imaging_or_lab_service", "outpatient_care_facility", "health_care",
                     "physical_medicine_and_rehabilitation", "behavioral_or_mental_health_clinic",
                     "specialized_health_care", "surgery", "vision_or_eye_care_clinic",
                     "reproductive_perinatal_and_womens_care", "medical_service"], "klinik"),
    **dict.fromkeys(["food_and_beverage_store", "convenience_store", "superstore", "warehouse_club_store",
                     "farmers_market"], "market"),
    **dict.fromkeys(["personal_or_beauty_service", "wellness_service"], "guzellik"),
    **dict.fromkeys(["gym", "fitness_studio", "sport_or_fitness_facility", "swimming_pool",
                     "sport_or_recreation_club"], "spor"),
    **dict.fromkeys(["automotive_service", "vehicle_parts_store", "vehicle_service"], "oto"),
    **dict.fromkeys(["gas_station", "ev_charging_station"], "akaryakit"),
    "shopping_mall": "avm", "electronics_store": "elektronik", "fashion_and_apparel_store": "giyim",
    **dict.fromkeys(["elementary_school", "high_school", "middle_school", "preschool", "place_of_learning",
                     "specialty_school", "education", "college_university", "educational_service"], "egitim"),
    **dict.fromkeys(["museum", "art_gallery", "travel_service"], "turistik"),
    **dict.fromkeys(["event_or_party_service", "event_venue"], "dugun"),
    **dict.fromkeys(["bar", "dance_club", "lounge", "music_venue", "movie_theater", "arcade", "theatre_venue",
                     "amusement_park", "arts_and_entertainment"], "eglence"),
    **dict.fromkeys(["bank_or_credit_union", "financial_service"], "banka"),
    **dict.fromkeys(["hardware_home_and_garden_store", "flowers_and_gifts_store", "books_music_and_video_store",
                     "sporting_goods_store", "animal_and_pet_store", "department_store",
                     "arts_crafts_and_hobby_store", "second_hand_store", "specialty_store", "shopping",
                     "personal_care_and_beauty_store", "toys_and_games_store", "office_supply_store",
                     "musical_instrument_and_pro_audio_store", "auto_dealer", "vehicle_dealer"], "magaza"),
    **dict.fromkeys(["home_service", "technical_service", "printing_service", "laundry_service"], "usta"),
    **dict.fromkeys(["real_estate_service", "professional_service", "attorney_or_law_firm", "legal_service",
                     "design_service", "media_service", "rental_service", "shipping_or_delivery_service"], "ofis"),
}
PET_SKIP = "animal_or_pet_service"  # yalnız veteriner alınır (TAX ile)


# Overture kategorileri makine üretimidir; işletme adındaki açık Türkçe meslek sözcüğü önceliklidir.
NAME_FIX = [(re.compile(r"\beczane"), "eczane"), (re.compile(r"\bveteriner"), "veteriner"),
            (re.compile(r"\bkuafor"), "kuafor"), (re.compile(r"\bberber"), "berber"),
            (re.compile(r"\bkasap"), "kasap"), (re.compile(r"\blokanta"), "restoran"), (re.compile(r"\bpastane"), "firin"),
            (re.compile(r"\bpet ?shop"), "magaza"), (re.compile(r"\bdis (klinigi|poliklinigi|hekimi)"), "dis")]
MALL = re.compile(r"\b(avm|alisveris merkezi|outlet|mall|center|centre|park|carsi|pasaj|plaza|forum)")
NOT_BUSINESS = re.compile(r"\b(dernegi|dernek|vakfi|vakif|sendika|sendikasi|partisi|muhtarligi)\b")
ESTATE = re.compile(r"\b(emlak|gayrimenkul|real estate|insaat|yapi)")


def classify(basic, tax, folded=""):
    if NOT_BUSINESS.search(folded):
        return None
    for rx, cat in NAME_FIX:
        if rx.search(folded):
            return cat
    if tax in TAX:
        return TAX[tax]
    if basic == PET_SKIP or (basic == "real_estate_service" and not ESTATE.search(folded)):
        return None
    cat = BASIC.get(basic)
    if cat == "avm" and not MALL.search(folded):
        return "magaza"
    return cat


def clean_web(v):
    if not v:
        return None
    v = v.strip()[:300]
    if not v.lower().startswith(("http://", "https://")) and DOMAIN.match(v):
        v = "http://" + v
    return v if URL_OK.match(v) else None


def similar(a, b):
    if a == b:
        return True
    if min(len(a), len(b)) >= 5 and (a in b or b in a):
        return True
    return len(a) > 4 and SequenceMatcher(None, a, b).ratio() >= 0.85


def latest():
    files = sorted((ROOT / ".cache" / "overture").glob("tr_places_*.parquet"))
    if not files:
        raise SystemExit("Overture dosyası yok: önce `python -m pipeline.fetch_overture` çalıştırın")
    return files[-1]


def run(min_conf=MIN_CONF, only_il=None, dry=False):
    t0, con, src = time.time(), connect(), latest()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    job_status(con, "Overture: dosya okunuyor")
    raw_total = duckdb.sql(f"SELECT COUNT(*) FROM '{src}'").fetchall()[0][0]
    recs = duckdb.sql(
        f"SELECT id,name,confidence,basic_category,tax,lon,lat,addr,locality,phone,web,brand,operating_status,"
        f"update_time,dataset FROM '{src}' WHERE confidence >= {float(min_conf)} AND name IS NOT NULL "
        f"AND lon IS NOT NULL AND lat IS NOT NULL ORDER BY confidence DESC").fetchall()
    st = {"dosya": src.name, "ham_kayit": raw_total, "guven_esigi": min_conf, "esik_ustu": len(recs)}
    cand = []
    for r in recs:
        if r[12] in ("permanently_closed", "temporarily_closed"):
            st["kapali"] = st.get("kapali", 0) + 1
            continue
        name = " ".join(r[1].split())[:300]
        f = fold(name)
        cat = classify(r[3], r[4], f)
        if not cat or len(f) < 2:
            st["isletme_degil"] = st.get("isletme_degil", 0) + 1
            continue
        cand.append((r, cat, name, f))
    job_status(con, "Overture: il/ilçe ataması", 0, len(cand))
    areas = admin_areas.load()
    lons, lats = [c[0][5] for c in cand], [c[0][6] for c in cand]
    il, ilce, mah = (admin_areas.locate(areas, lv, lons, lats) for lv in (4, 6, 8))
    del areas

    grid = defaultdict(list)  # mevcut kayıtlar (OSM + elle doğrulanmış) ve kabul edilen Overture kayıtları
    for name_norm, lat, lon in con.execute(
            "SELECT name_norm,lat,lon FROM businesses WHERE lat IS NOT NULL AND source!='overture'"):
        grid[(int(lat / CELL), int(lon / CELL))].append((name_norm, lat, lon, 0))
    rows, t1 = [], time.time()
    for i, (r, cat, name, f) in enumerate(cand):
        if i not in il or (only_il and il[i] != only_il):
            st["tr_disi_veya_il_disi"] = st.get("tr_disi_veya_il_disi", 0) + 1
            continue
        lat, lon = round(r[6], 6), round(r[5], 6)
        gx, gy = int(lat / CELL), int(lon / CELL)
        hit = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for n2, la2, lo2, own in grid.get((gx + dx, gy + dy), ()):
                    d = meters(lat, lon, la2, lo2)
                    if (own and d <= 150 and n2 == f) or (not own and d <= 100 and similar(f, n2)):
                        hit = "overture_ici_kopya" if own else "mevcut_kayitta_var"
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            st[hit] = st.get(hit, 0) + 1
            continue
        grid[(gx, gy)].append((f, lat, lon, 1))
        addr = ", ".join(x.strip() for x in (r[7], r[8]) if x and x.strip())[:300] or None
        row = [f"ovt-{r[0]}", "overture", r[0], name, f, il[i], ilce.get(i), mah.get(i), addr, lat, lon, cat,
               f"overture:{r[4] or r[3]}", (r[11] or None) and r[11][:300], (r[9] or None) and r[9][:60],
               clean_web(r[10]), None, None, (r[13] or "")[:10] or None, "kaynak"]
        row.append(hashlib.sha1(json.dumps(row, ensure_ascii=False).encode()).hexdigest()[:16])
        rows.append(row)
        if i % 50000 == 0 and i:
            job_status(con, "Overture: çakışma denetimi", i, len(cand), round(i / (time.time() - t1)), len(rows),
                       0, len(cand) - i)
    st["kabul"] = len(rows)
    old = dict(con.execute("SELECT yokla_id,row_hash FROM businesses WHERE source='overture'"))
    new = [r for r in rows if r[0] not in old]
    upd = [r for r in rows if r[0] in old and old[r[0]] != r[-1]]
    gone = [] if only_il else list(set(old) - {r[0] for r in rows})
    st.update(yeni=len(new), guncellenen=len(upd), kaynakta_yok=len(gone), ilcesiz=sum(1 for r in rows if not r[6]))
    if not dry:
        ph = ",".join("?" * len(COLS))
        con.executemany(f"INSERT INTO businesses({','.join(COLS)}) VALUES({ph})", new)
        con.executemany("UPDATE businesses SET " + ",".join(f"{c}=?" for c in COLS[1:]) + " WHERE yokla_id=?",
                        [r[1:] + [r[0]] for r in upd])
        con.executemany("UPDATE businesses SET status='kaynakta_yok', reliability='supheli' WHERE yokla_id=?",
                        [(g,) for g in gone])
        con.execute("INSERT OR REPLACE INTO progress VALUES('overture.snapshot', ?)",
                    (src.stem.replace("tr_places_", ""),))
    st.update(toplam_sn=round(time.time() - t0, 1), kayit_sn=round(len(recs) / (time.time() - t0)),
              tepe_ram_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576))
    if not dry:
        con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,failed,new_count,updated_count,duplicates,"
                    "remaining,note) VALUES('overture',?,?,?,0,?,?,?,0,?)",
                    (started, datetime.now(timezone.utc).isoformat(timespec="seconds"), len(rows), len(new),
                     len(upd), st.get("mevcut_kayitta_var", 0) + st.get("overture_ici_kopya", 0),
                     json.dumps(st, ensure_ascii=False)))
        con.commit()
    job_status(con, "Overture: tamamlandı", len(cand), len(cand), st["kayit_sn"], len(rows), 0, 0)
    print(json.dumps(st, ensure_ascii=False, indent=1))
    return st


if __name__ == "__main__":
    a = sys.argv[1:]
    run(float(a[a.index("--min-conf") + 1]) if "--min-conf" in a else MIN_CONF,
        a[a.index("--il") + 1] if "--il" in a else None, "--dry-run" in a)

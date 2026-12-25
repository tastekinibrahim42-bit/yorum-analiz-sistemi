"""OSM etiketi → YOKLA kategorisi. Eşleşmeyen (işletme olmayan) nesne None döner."""
LABELS = {
    "restoran": "Restoran & Lezzet", "kafe": "Kafe & Kahve", "otel": "Otel & Konaklama",
    "hastane": "Sağlık & Hastane", "klinik": "Klinik & Muayenehane", "dis": "Diş Hekimi",
    "eczane": "Eczane", "veteriner": "Veteriner", "market": "Market & Bakkal", "firin": "Fırın & Pastane",
    "kasap": "Kasap & Şarküteri", "berber": "Berber", "kuafor": "Kuaför", "guzellik": "Güzellik & Bakım",
    "spor": "Spor Salonu & Tesis", "oto": "Oto Servis & Yedek Parça", "ekspertiz": "Oto Ekspertiz & Muayene",
    "akaryakit": "Akaryakıt & Şarj", "avm": "Alışveriş Merkezi", "elektronik": "Elektronik Mağazası",
    "giyim": "Giyim & Ayakkabı", "egitim": "Eğitim Kurumu", "turistik": "Turistik Yer & İşletme",
    "dugun": "Düğün & Etkinlik Salonu", "eglence": "Eğlence & Gece Hayatı", "banka": "Banka & Finans",
    "magaza": "Mağaza", "usta": "Usta & Atölye", "ofis": "Ofis & Hizmet", "isletme": "Diğer İşletme",
}
AMENITY = {
    **dict.fromkeys(("restaurant", "fast_food", "food_court"), "restoran"),
    **dict.fromkeys(("cafe", "ice_cream"), "kafe"),
    **dict.fromkeys(("bar", "pub", "nightclub", "biergarten", "cinema", "theatre", "internet_cafe", "hookah_lounge"), "eglence"),
    "hospital": "hastane", **dict.fromkeys(("clinic", "doctors"), "klinik"), "dentist": "dis",
    "pharmacy": "eczane", "veterinary": "veteriner",
    **dict.fromkeys(("fuel", "charging_station"), "akaryakit"),
    **dict.fromkeys(("car_wash", "car_rental", "car_sharing"), "oto"), "vehicle_inspection": "ekspertiz",
    **dict.fromkeys(("bank", "bureau_de_change", "money_transfer"), "banka"),
    **dict.fromkeys(("school", "kindergarten", "university", "college", "language_school", "driving_school",
                     "music_school", "prep_school", "training", "childcare"), "egitim"),
    **dict.fromkeys(("events_venue", "conference_centre"), "dugun"), "marketplace": "market",
    **dict.fromkeys(("coworking_space", "post_office"), "ofis"),
    # 2026-12-25 kapsam denetimi: eşlenmediği için atlanan gerçek işletme türleri (docs/KAPSAM_DENETIMI.md)
    **dict.fromkeys(("public_bath", "spa"), "guzellik"), "studio": "ofis", "teahouse": "kafe",
    **dict.fromkeys(("dancing_school", "driver_training"), "egitim"), "dive_centre": "spor",
    **dict.fromkeys(("arts_centre", "music_venue", "concert_hall", "karaoke_box"), "eglence"),
    "motorcycle_rental": "oto",
}
SHOP = {
    **dict.fromkeys(("supermarket", "convenience", "greengrocer", "grocery", "wholesale", "deli", "spices", "dairy", "seafood", "beverages", "water"), "market"),
    **dict.fromkeys(("bakery", "pastry", "confectionery"), "firin"), "butcher": "kasap",
    **dict.fromkeys(("beauty", "cosmetics", "massage", "tattoo", "perfumery"), "guzellik"),
    **dict.fromkeys(("car_repair", "car_parts", "tyres", "car", "motorcycle", "motorcycle_repair"), "oto"),
    **dict.fromkeys(("electronics", "mobile_phone", "computer", "hifi", "appliance", "telecommunication"), "elektronik"),
    **dict.fromkeys(("clothes", "shoes", "boutique", "fashion", "tailor", "jewelry", "bag", "fabric", "leather", "watches"), "giyim"),
    **dict.fromkeys(("mall", "department_store"), "avm"),
}
TOURISM = {
    **dict.fromkeys(("hotel", "guest_house", "hostel", "motel", "apartment", "chalet", "camp_site", "caravan_site", "resort"), "otel"),
    **dict.fromkeys(("museum", "attraction", "theme_park", "zoo", "gallery", "aquarium"), "turistik"),
}
LEISURE = {
    **dict.fromkeys(("fitness_centre", "sports_centre", "sports_hall", "swimming_pool", "dance", "golf_course", "horse_riding", "ice_rink"), "spor"),
    **dict.fromkeys(("water_park", "amusement_arcade", "bowling_alley", "escape_game", "adult_gaming_centre", "trampoline_park", "miniature_golf"), "eglence"),
    "resort": "otel",
    **dict.fromkeys(("sauna", "turkish_bath"), "guzellik"), **dict.fromkeys(("beach_resort", "marina"), "turistik"),
    "indoor_play": "eglence",
}
HEALTH = {"hospital": "hastane", "dentist": "dis", "pharmacy": "eczane"}
SKIP = {"vacant", "no", "yes", "government", "diplomatic", "political_party", "religion", "association", "ngo"}


def classify(tags):
    """(kategori, 'anahtar=değer') ya da None. tags: sözlük benzeri (get destekler)."""
    v = tags.get("amenity")
    if v in AMENITY:
        return AMENITY[v], "amenity=" + v
    v = tags.get("shop")
    if v and v not in SKIP:
        if v == "hairdresser":
            return ("berber" if tags.get("male") == "yes" and tags.get("female") != "yes" else "kuafor"), "shop=" + v
        return SHOP.get(v, "magaza"), "shop=" + v
    v = tags.get("tourism")
    if v in TOURISM:
        return TOURISM[v], "tourism=" + v
    v = tags.get("leisure")
    if v in LEISURE:
        return LEISURE[v], "leisure=" + v
    v = tags.get("healthcare")
    if v and v not in SKIP:
        return HEALTH.get(v, "klinik"), "healthcare=" + v
    v = tags.get("craft")
    if v and v not in SKIP:
        return "usta", "craft=" + v
    v = tags.get("office")
    if v and v not in SKIP:
        return "ofis", "office=" + v
    return None

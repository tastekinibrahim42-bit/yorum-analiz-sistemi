# Türkiye Veri Kapsamı Denetimi (2026-12-25)

> **Güncel durum (2026-12-25, ana veritabanı, OSM 2026-12-24):** eklemeler ana veritabanına alındı ve yayınlandı.
> Yayınlanan toplam 521.465; OSM uygun 209.238 / veritabanında 209.238; Overture uygun 312.189 / veritabanında 312.189; kaynak kapsamı %100.0.
> Aşağıdaki tablolar denetimin 22.12 tarihli OSM dosyasıyla çalışma kopyasında yapılan ilk çalıştırmasına aittir; güncel sayılar yönetim panelindeki "Türkiye Veri Kapsamı" bölümünde (`data_local/coverage/coverage.json`).


Araç: `pipeline/coverage.py` · Makine-okur çıktı: `data_local/coverage/coverage.json` (ekleme öncesi: `coverage_before_fill.json`)
Çalıştırma: `.venv/bin/python -m pipeline.coverage` (denetim) · `--fill` (eksikleri ekle + dedupe + yeniden denetle) · `--readonly` (DB'ye hiçbir şey yazmaz)
Tüm sayılar ölçümdür. **Ekleme yalnız çalışma kopyasında yapıldı** (`data_local/work/yokla_kapsam.db`); ana veritabanı (`data_local/yokla.db`, 521.587 satır) değişmedi.

## 1. İki ayrı kavram
- **Kaynak kapsamı** = OSM + Overture'da YOKLA kurallarına uygun tekil kayıtların veritabanında bulunma oranı. Ölçülebilir.
- **Türkiye'nin gerçek işletme kapsamı** = Türkiye'deki tüm müşteriye açık işyerlerinin ne kadarı YOKLA'da. **Hesaplanmadı (`null`)**: şube/dükkân düzeyinde, aynı tanımda güvenilir bir toplam yok (`reference_stats.json` sonucu da bu yönde). Uydurma yüzde yazılmadı.

## 2. Kaynak başına: ham → uygun → DB'de → aktarılmamış

| | Ham | Uygun (tekil) | DB'de | Aktarılmamış | Kaynak kapsamı |
|---|---:|---:|---:|---:|---:|
| **Ekleme öncesi (ana DB, eski eşleme)** | | | | | |
| OSM (PBF 2026-12-22) | 483.277 | 208.135 | 207.767 | 368 | |
| Overture (2026-12-16.0) | 2.050.281 | 312.233 | 312.233 | 0 | |
| Toplam | | 520.368 | 520.000 | 368 | **%99,93** |
| **Ekleme sonrası (çalışma kopyası, genişletilmiş eşleme)** | | | | | |
| OSM | 483.277 | 208.928 | 208.928 | 0 | |
| Overture | 2.050.281 | 312.233 | 312.233 | 0 | |
| Toplam | | 521.161 | 521.161 | 0 | **%100** |

Genişletilmiş eşlemeyle ekleme öncesi oran %99,78 idi (1.161 eksik). Veritabanı: toplam 522.748 satır, yayınlanabilir **521.198** (önce 520.037); OSM 210.502, Overture 312.233, elle 13; `yinelenen` 1.550.

OSM ham = `amenity/shop/tourism/leisure/healthcare/craft/office` etiketli tüm nesneler: 262.589 düğüm, 218.455 yol, 2.233 ilişki.

### Dışlananlar (ekleme sonrası)
| OSM nedeni | Sayı | | Overture nedeni | Sayı |
|---|---:|---|---|---:|
| Adsız | 211.716 | | Kalite eşiği altında (güven < 0,9) | 1.142.854 |
| Kategori dışı (işletme değil / eşlenmemiş) | 60.529 | | Kategori dışı | 557.766 |
| DB'de `yinelenen` işaretli kopya | 1.550 | | OSM ile çakışan (≤100 m benzer ad) | 36.256 |
| ≤100 m içinde benzer adlı kayıt zaten var | 360 | | Overture içi kopya | 1.119 |
| İl sınırı dışı | 162 | | Kapalı (operating_status) | 40 |
| Kapalı işaretli | 25 | | İl sınırı dışı | 13 |
| Geometrisi kurulamayan ilişki | 7 | | | |

Her ham kayıt tek bir sonuca düşer (ham = uygun + dışlananlar; testle doğrulanır).

## 3. Bulunan boşluklar ve yapılan eklemeler (1.161 kayıt, tamamı OSM)
1. **İlişki (çokgen alan) nesneleri hiç okunmuyordu.** `extract_osm` yalnız düğüm ve yolu alıyor. 2.233 ilişkiden 375'i uygun ve DB'de yoktu (okul/üniversite yerleşkesi, hastane, AVM, otel, müze, pazar yeri). → **375 eklendi.**
2. **Eşlenmediği için atlanan işletme türleri** `pipeline/categories.py`'ye eklendi (29 kategori anahtarı değişmedi) → **786 eklendi** (437 düğüm + 349 yol):
   `amenity=public_bath, spa` + `leisure=sauna, turkish_bath` → Güzellik & Bakım · `amenity=arts_centre, music_venue, concert_hall, karaoke_box` + `leisure=indoor_play` → Eğlence · `leisure=marina, beach_resort` → Turistik · `amenity=studio` → Ofis · `amenity=dancing_school, driver_training` → Eğitim · `amenity=dive_centre` → Spor · `amenity=teahouse` → Kafe · `amenity=motorcycle_rental` → Oto.
3. Ekleme kuralı: adlı + işletme kategorili + il sınırı içinde + kapalı işaretli değil + ≤100 m içinde benzer adlı kayıt yok. Ekleme sonrası `pipeline.dedupe`: 0 yeni kesin kopya, inceleme kuyruğuna 2 yeni çift.

Eklenenlerin kategorisi: turistik 337, güzellik 240, eğlence 205, eğitim 166, ofis 69, spor 33, otel 30, hastane 23, market 12, AVM 11, oto 8, kafe 7, mağaza 5, restoran 4, klinik 3, diğer 8.
En sık etiketler: arts_centre 189, public_bath 182, marina 155, school 106, beach_resort 93, attraction 73, studio 60, sauna 41, university 32.

### Bilerek ALINMAYANLAR
- **`shop=yes` (863 adlı kayıt):** denendi; 30 kayıtlık rastgele örneklemdeki 12 `shop=yes` kaydından 1'i işletme değildi ("Yeşilkent Muhtarlığı"), birkaçı yanlış kategoriye düşüyordu (kıraathane, pide fırını → "Mağaza"). Geri alındı.
- **`amenity=taxi` (1.225), `office=yes` (481), `healthcare=yes` (124), `amenity=bicycle_rental` (236), `amenity=social_facility` (299):** işletme olabilir ama uygun kategori yok ya da tür belirsiz; karar gerekir.
- En sık kategori dışı OSM değerleri gerçekten işletme değil: place_of_worship 23.515, park 8.019, office=government 4.598, atm 2.623, pitch 1.706, parking 1.681, police 1.460 (ilk 40: `coverage.json → sources.osm.unmatched_top`).

## 4. Overture güven eşiği: ölçüm ve karar
Ölçüt: adlı, açık, işletme kategorili, il sınırı içindeki Overture kayıtlarından kaçının ≤100 m içinde benzer adlı bir OSM/elle doğrulanmış karşılığı var (bağımsız kaynak teyidi).

| Güven | Ham kayıt | Ölçülen (uygun kategorili) | OSM'de teyitli | Oran |
|---|---:|---:|---:|---:|
| < 0,5 | 351.474 | 261.634 | 3.621 | %1,38 |
| 0,5–0,6 | 227.926 | 153.050 | 2.445 | %1,60 |
| 0,6–0,7 | 246.563 | 166.441 | 3.591 | %2,16 |
| 0,7–0,8 | 441.219 | 299.697 | 11.932 | %3,98 |
| 0,8–0,9 | 362.051 | 262.032 | 11.877 | %4,53 |
| ≥ 0,9 (alınan) | 421.048 | 349.608 | 36.258 | %10,37 |

- Teyit oranı güvenle birlikte düzenli düşüyor; eşiğin hemen altındaki bant (%4,53) alınan kümenin yarısından az.
- Alt kırılımlar da eşiği aşmıyor: 0,8–0,9 bandında AllThePlaces %8,09 (42.099 kayıt), Microsoft %8,76 (7.628), Meta %3,68; telefon+web içerenler %3,97. Aynı veri setleri ≥ 0,9'da %24,8 / %25,4.
- **Karar: ölçümle savunulabilen ek kural bulunamadı; eşik altından kayıt ALINMADI.** 1.142.854 kayıt "aktarılmadı (kalite eşiği altında)" sayılır. (Not: bu oran geçerliliğin doğrudan ölçüsü değil, göreli bir göstergedir; OSM'nin kendi kapsamı düşüktür.)
- Kategori dışı Overture (ilk sıralar): kategorisiz 54.077, real_estate_service 48.842 (adında emlak/inşaat geçmeyenler), historic_site 43.270, manufacturer 34.951, building_or_construction_service 25.751, corporate_or_business_office 24.354, government_office 22.219, atm 22.019, park 19.784, muslim_place_of_worship 18.566 (ilk 40: `sources.overture.unmatched_top`).

## 5. İl bazında (81 il)
Kaynak kapsamı ekleme sonrası tüm illerde %100 (öncesinde en düşük: Tokat %99,08, Artvin %99,17, Yozgat %99,18, Kırşehir %99,22).
Yoğunluk için nüfus: TÜİK ADNKS 31.12.2025 (`reference_stats.json`; ikincil kaynaktan alınmış, toplamı TÜİK toplamıyla tutuyor). Medyan: 1.000 kişi başına 4,46 kayıt.
"Düşük" kuralı (il): kaynak kapsamı < %95 **veya** kişi başı yoğunluk il medyanının yarısından az. 10 il düşük:

| İl | Kayıt | Nüfus | 1.000 kişi başına |
|---|---:|---:|---:|
| Şırnak | 670 | 573.666 | 1,17 |
| Muş | 510 | 389.127 | 1,31 |
| Ağrı | 652 | 491.489 | 1,33 |
| Van | 1.612 | 1.112.013 | 1,45 |
| Siirt | 505 | 332.369 | 1,52 |
| Bingöl | 435 | 282.299 | 1,54 |
| Hakkâri | 448 | 279.681 | 1,60 |
| Şanlıurfa | 3.840 | 2.265.800 | 1,69 |
| Iğdır | 379 | 205.071 | 1,85 |
| Diyarbakır | 3.666 | 1.852.356 | 1,98 |

En yoğun: Muğla 17,03 · Nevşehir 12,15 · Balıkesir 11,87 · Antalya 11,64 · Tekirdağ 11,11. Kayıt sayısı en az iller: Tunceli 243, Ardahan 255, Bayburt 269.
Bu illerdeki eksik, **kaynakların kendisinin** (OSM/Overture) o bölgede zayıf olmasından kaynaklanır; aktarılmamış kaynak kaydı yoktur.

## 6. İlçe ve mahalle
- 1.002 ilçe satırı (OSM `admin_level=6` poligonları + DB'deki ilçeler). 115'i "düşük" (kural: yayınlanabilir kayıt < 10 veya kaynak kapsamı < %95).
- 27 poligonda hiç kayıt yok; 26'sı OSM'de ilçe düzeyinde etiketlenmiş adacıklar (Muğla 19, İzmir 6, İstanbul 1) + Sivas "Altınca Köyü" — gerçek ilçe değil, kaynak etiket hatası.
- 547 yayınlanabilir kaydın ilçesi atanamadı (ilçe poligonu dışında).
- Mahalle: OSM'de 14.072 mahalle poligonu var; 9.151'inde en az bir işletme, 4.921'inde yok. OSM'de poligonu bulunmayan mahalle/köyler bu sayıya dahil değildir, bu yüzden tam mahalle kapsamı ölçülemez.

## 7. Kategori bazında
Ekleme sonrası 29 kategorinin hepsinde aktarılmamış kaynak kaydı 0. Ekleme öncesi eksikler: eğitim 143, turistik 89, otel 30, hastane 23, spor 21, market 12, AVM 11 (ilişki nesneleri) + yeni eşlenen türler.
`isletme` (Diğer İşletme) etiketi tanımlı ama hiçbir kaynak eşlemesi onu üretmiyor (0 kayıt).
En büyük kategoriler: restoran 66.926, mağaza 56.183, eğitim 46.357, kafe 35.768, market 34.546, otel 32.947.

## 8. Yorum bulunan / bulunmayan
Yorumu bulunan **35** işletme, bulunmayan **521.163** (yayınlanabilir kayıtların %0,007'si yorumlu). Tek izinli kaynak Mangrove Reviews (CC BY 4.0). İl kırılımı: `provinces[].with_reviews / without_reviews`.

## 9. Kapanmış işletme, yanlış adres, mükerrer
| Denetim | Sayı | Açıklama |
|---|---:|---|
| Kapalı şüphesi | 24 | OSM'de `disused=yes` / `abandoned=yes` / `opening_hours=closed` olup DB'de açık görünen (ör. osm-n5108844422 "Şok", İstanbul). Overture'da kapalı olup DB'de açık görünen: 0. |
| Yalnız yaşam-döngüsü etiketli OSM nesnesi | 655 | `disused:shop` vb.; hiçbiri DB'de değil. |
| Koordinatı atanmış il dışında | 0 | |
| Adres çelişkisi | 1.480 | 1.452'si posta kodunun ilk iki hanesi il plakasıyla uyuşmuyor; 28'i Overture adresinin son parçası başka bir il adı (ör. Eskişehir/Odunpazarı kaydında "…, Ankara"). Konum doğru, adres metni şüpheli; inceleme adayıdır. |
| İnceleme kuyruğu (açık) | 2.879 | aynı ad yakın 1.381, benzer ad yakın 1.498 — otomatik birleştirilmez. |
| `yinelenen` işaretli | 1.550 | |

Bu kayıtlarda otomatik durum değişikliği/silme yapılmadı (silme onay gerektirir); örnekler `coverage.json → quality_detail.samples`.

## 10. Sınırlar
- Kaynak kapsamı %100, "Türkiye'deki işletmelerin tamamı" demek değildir; yalnız bu iki açık kaynağın uygun kayıtlarının tamamı alınmış demektir.
- Overture eşik altı 1,14 milyon kaydın bir kısmı gerçek işletmedir; ayırt edecek ölçülebilir kural bulunamadığı için alınmadı.
- Adsız 211.716 OSM nesnesi (çoğu otopark, bank, çeşme; bir kısmı adsız dükkân) rehbere girmez.
- Yeni eşlenen türlerde sınır örnekleri vardır (ör. `leisure=marina` altında "Port of Iskenderun", `beach_resort` altında halk plajı); "Turistik Yer & İşletme" kategorisine düşerler.
- `extract_osm` ilişki okumaz; ilişki kayıtlarını `coverage --fill` yönetir ve `extract_osm` bunları `kaynakta_yok` yapmasın diye `source_id LIKE 'r%'` satırları onun karşılaştırmasından çıkarıldı.
- Ölçülen süre: denetim + ekleme + dedupe + yeniden denetim tek komutta 316 sn (OSM taraması dahil), tepe bellek ≈ 1,5 GB. PBF başka süreçte kilitliyse (`.cache/osm/pbf.lock`) 30 sn aralıkla bekler.

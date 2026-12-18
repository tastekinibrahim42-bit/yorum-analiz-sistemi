# YOKLA — Test Sonuçları

Araç: `tests/audit.mjs` (Playwright + Chromium, gerçek tarayıcı etkileşimi) ve `tests/test_pipeline.py` (Python unittest).
Tarih: 2026-12-15. Ham sonuçlar: `tests/results_before.json`, `tests/results_after.json`.

| | Toplam | Geçti | Kaldı |
|---|---|---|---|
| ÖNCE — canlı site (v3.0, commit 81e1652) | 99 | 68 | 31 |
| SONRA — yerel düzeltilmiş sürüm | 109 | 108 | 1 |
| Python hat testleri (`tests/test_pipeline.py`) | 5 | 5 | 0 |

Notlar:
- Aynı betik iki sürüme de uygulandı; "önce" sütunundaki 99 test, koşullu testlerin (ör. "Bunu mu demek istediniz?") atlanması yüzünden "sonra"dan azdır.
- Ekran genişlikleri: 375, 390, 768, 1024, 1440, 1920 px. Ekran görüntüleri `docs/screenshots/before|after/`.
- Kalan tek başarısız test (#24): veri setinde ham müşteri yorumu metni yok; yalnızca özetler var. Çözmek için gerçek yorum verisi ve kaynak izni gerekir (bkz. BUG_TRACKER YK-010).
- Test edilmeyenler: gerçek Google Maps işletme eşleşme doğruluğu (pin konumu gözle doğrulanmadı, yalnızca URL içeriği), GitHub Actions cron çalışması (push gerektirir), `scraper.py`/`main.py` uçtan uca çalıştırma (Gemini anahtarı + Google erişimi gerekir), Safari/Firefox.

## ÖNCE (canlı site)
| # | Alan | Test | Sonuç | Ayrıntı |
|---|------|------|-------|---------|
| 1 | İlk izlenim | Sayfa başlığı ve slogan | GEÇTİ |  |
| 2 | Performans | load olayı süresi (ms) | GEÇTİ | 2565 ms |
| 3 | Performans | index.html boyutu | GEÇTİ | 150118 karakter; Tailwind CDN runtime derlemesi kullanılıyor |
| 4 | İlk izlenim | Ana başlık / açıklama görünür | GEÇTİ | {"h1":"Gitmeden Önce Yapay Zeka ile Mekanı Yokla","sub":"81 il ve 915 ilçedeki işletmelerin Google Haritalar d |
| 5 | Güvenilirlik | Rozet, senkron yokken "canlı" iddiası taşımıyor | KALDI | Doğrulanmış Canlı Veri |
| 6 | Konsol | Açılışta JS hatası | GEÇTİ |  |
| 7 | Ağ | Açılışta 4xx/5xx istek | KALDI | 404 https://tastekinibrahim42-bit.github.io/yorum-analiz-sistemi/reviews_database.json ; 404 https://tastekini |
| 8 | İlk izlenim | Varsayılan görünüm sonuç gösteriyor | GEÇTİ | {"title":"Yozgat — Sorgun İşletmeleri","count":"4 İşletme","cards":4,"h3":"Cezve Cafe Sorgun","detail":"block" |
| 9 | Senaryo Aydın | Aydın seçilince Makarbox listelenir | GEÇTİ | {"title":"Aydın — Efeler İşletmeleri","count":"1 İşletme","cards":1,"h3":"Makarbox Efeler","detail":"block","i |
| 10 | Kullanılabilirlik | Tıklama engellendi: .cat-tab[data-cat="restoran"] | KALDI | engelleyen: öneri kutusu açık |
| 11 | Senaryo Aydın | Restoran sekmesi Aydın sonuçlarını filtreler | GEÇTİ | {"title":"Aydın — Efeler İşletmeleri","count":"1 İşletme","cards":1,"h3":"Makarbox Efeler","detail":"block","i |
| 12 | Senaryo Aydın | Kafe sekmesinde sahte kart üretilmez | GEÇTİ | {"title":"Aydın — Efeler İşletmeleri","count":"0 İşletme","cards":1,"h3":"Aydın — Efeler (Kafe & Kahve)","deta |
| 13 | Senaryo İstanbul | İstanbul: veri yoksa dürüst uyarı | GEÇTİ | {"title":"İstanbul — Kadıköy İşletmeleri","count":"0 İşletme","cards":1,"h3":"İstanbul — Kadıköy (Tüm Mekanlar |
| 14 | Senaryo İstanbul | Otel sekmesi İstanbul için yönlendirme/harita sunar | GEÇTİ | İstanbul — Kadıköy (Otel & Konaklama)  Bu bölgede henüz doğrulanmamış işletmeler için hayali veri üretilmez. B |
| 15 | Harita | Boş durum Google Haritalar linki il+kategori içerir | GEÇTİ | https://www.google.com/maps/search/?api=1&query=İstanbul Kadıköy otel |
| 16 | Senaryo Konya | Konya iki işletme | KALDI | {"title":"Konya — Selçuklu İşletmeleri","count":"0 İşletme","cards":1,"h3":"Konya — Selçuklu (Tüm Mekanlar)"," |
| 17 | İlçe filtresi | Konya + Meram -> Havzan Etliekmek | GEÇTİ | {"title":"Konya — Meram İşletmeleri","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block","i |
| 18 | İlçe filtresi | küçük harf "meram" eşleşir | GEÇTİ | {"title":"Konya — Meram İşletmeleri","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block","i |
| 19 | İlçe filtresi | BÜYÜK harf "MERAM" eşleşir | GEÇTİ | {"title":"Konya — Meram İşletmeleri","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block","i |
| 20 | İlçe filtresi | Şehir ile uyuşmayan ilçe (Konya+İzmit) uyarılır (aria-invalid) ve liste yanıltılmaz | KALDI | {"title":"Konya — İzmit İşletmeleri","count":"0 İşletme","cards":1,"h3":"Konya — İzmit (Tüm Mekanlar)","detail |
| 21 | Arama | Tam ad: Havzan | GEÇTİ | {"title":"\"Havzan\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block"," |
| 22 | Arama | Küçük harf çok kelime | GEÇTİ | {"title":"\"havzan etliekmek\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail" |
| 23 | Arama | BÜYÜK harf | GEÇTİ | {"title":"\"HAVZAN\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block"," |
| 24 | Arama | Yazım hatası: bulunamaz ama yönlendirir | GEÇTİ | "Havzn Etlkmek" — Doğrulanmış Veri Bulunamadı |
| 25 | Arama | Yazım hatası "Zerl Ekspertis" -> öneri ya da dürüst boş durum | GEÇTİ | {"title":"\"Zerl Ekspertis\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"Zerl Ekspertis\" — Doğrula |
| 26 | Arama | Büyük İ/İ: "İZMİT" ilçe olarak tanınır | KALDI | {"title":"\"İZMİT\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"İZMİT\" — Doğrulanmış Veri Bulunama |
| 27 | Arama | Küçük i: "izmit" ilçe olarak tanınır (Türkçe i/İ) | KALDI | {"title":"\"izmit\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"izmit\" — Doğrulanmış Veri Bulunama |
| 28 | Arama | "ISPARTA" (I/ı) il olarak tanınır | GEÇTİ | {"title":"\"ISPARTA\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"ISPARTA\" — Doğrulanmış Veri Bulu |
| 29 | Arama | Olmayan işletme: "Doğrulanmış Veri Bulunamadı" | GEÇTİ | {"title":"\"Mehmet Usta Kebap\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"Mehmet Usta Kebap\" — D |
| 30 | Harita | Olmayan işletme canlı harita embed gösterir | GEÇTİ | https://maps.google.com/maps?q=Mehmet Usta Kebap, Selçuklu, Konya&t=&z=14&ie=UTF8&iwloc=&output=embed |
| 31 | Veri bütünlüğü | Olmayan işletme için puan/yorum üretilmiyor | GEÇTİ |  |
| 32 | Arama | Boş arama çökmez, liste döner | GEÇTİ | {"title":"Konya — Selçuklu İşletmeleri","count":"0 İşletme","cards":1,"h3":"Konya — Selçuklu (Tüm Mekanlar)"," |
| 33 | Arama | Sadece boşluk | GEÇTİ | {"title":"Konya — Selçuklu İşletmeleri","count":"0 İşletme","cards":1,"h3":"Konya — Selçuklu (Tüm Mekanlar)"," |
| 34 | Arama | Tek harf "a" aşırı geniş eşleşme yapmaz | KALDI | {"title":"\"a\" Arama Sonuçları","count":"13 İşletme","cards":13,"h3":"Zerel Oto Ekspertiz (Noter Onaylı)","de |
| 35 | Arama | Şehir seçili değilken (Antalya dışı) "Akra" bulunur | GEÇTİ | {"title":"\"Akra\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Akra Hotel","detail":"block","iframe": |
| 36 | Arama | İlçe adıyla arama (Sorgun) | GEÇTİ | {"title":"Yozgat — Sorgun İşletmeleri","count":"4 İşletme","cards":4,"h3":"Cezve Cafe Sorgun","detail":"block" |
| 37 | Arama | İl + işletme (Yozgat Cezve) | GEÇTİ | {"title":"\"Yozgat Cezve\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"Yozgat Cezve\" — Doğrulanmış |
| 38 | Arama | İl + ilçe + işletme | GEÇTİ | {"title":"\"Antalya Muratpaşa Akra\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"Antalya Muratpaşa  |
| 39 | Arama | 500 karakterlik girdi sayfayı bozmaz | KALDI |  |
| 40 | Güvenlik | XSS yükü #1 çalışmamalı | KALDI | <img src=x onerror="window.__x1=1"> |
| 41 | Güvenlik | XSS yükü #2 çalışmamalı | GEÇTİ | <svg/onload=window.__x2=1> |
| 42 | Güvenlik | XSS yükü #3 çalışmamalı | GEÇTİ | "><script>window.__x3=1</script> |
| 43 | Güvenlik | XSS yükü #4 çalışmamalı | GEÇTİ | '-window.__x4=1-' |
| 44 | Öneriler | Odaklanınca öneri kutusu açılır | KALDI | {"hidden":true,"txt":"\n        \n          \n            \n              \n            \n            \n       |
| 45 | Öneriler | "asy" yazınca GRAND ASYA önerilir | KALDI | {"hidden":true,"txt":"\n        \n          \n            \n              \n            \n            \n       |
| 46 | Öneriler | Eşleşme yokken öneri kutusu gizli (yanıltıcı sonuç göstermez) | GEÇTİ |                                                              |
| 47 | Öneriler | Öneriye tıklayınca detay açılır | KALDI | {"title":"\"'-window.__x4=1-'\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"'-window.__x4=1-'\" — D |
| 48 | Erişilebilirlik | Öneri kutusu klavye (ok tuşu/Escape) desteği var mı | KALDI | kaynakta ArrowDown işleme aranıyor |
| 49 | Erişilebilirlik | Tüm input/select etiketli | KALDI | etiketsiz: mainCitySelect,districtInput,customSearchInput |
| 50 | Erişilebilirlik | Adsız buton/link yok | KALDI | 1 adet |
| 51 | Erişilebilirlik | iframe title var | KALDI | 2 adet |
| 52 | SEO/Meta | meta description + og:title + favicon | KALDI | {"inputsNoLabel":["mainCitySelect","districtInput","customSearchInput"],"btnNoName":1,"imgNoAlt":0,"iframeNoTi |
| 53 | Erişilebilirlik | Tab ile odak ilerler | GEÇTİ | A# |
| 54 | Güvenlik | Kaynakta API anahtarı örüntüsü yok | GEÇTİ |  |
| 55 | Güvenlik | Harici script SRI/pin (Tailwind CDN @4 sürüm kilidi yok) | KALDI | cdn.jsdelivr.net/npm/@tailwindcss/browser@4 - integrity yok |
| 56 | Güvenlik | target=_blank linklerde rel=noopener | KALDI |  |
| 57 | Güvenlik | Content-Security-Policy meta | KALDI |  |
| 58 | Şehir seçimi | Kocaeli seçilince 1 işletme görünür | GEÇTİ | 0 İşletme / kart 1 |
| 59 | Şehir seçimi | Balıkesir seçilince 1 işletme görünür | GEÇTİ | 0 İşletme / kart 1 |
| 60 | Şehir seçimi | Konya seçilince 2 işletme görünür | KALDI | 0 İşletme / kart 1 |
| 61 | Şehir seçimi | Yozgat seçilince 5 işletme görünür | KALDI | 1 İşletme / kart 1 |
| 62 | Şehir seçimi | Aydın seçilince 1 işletme görünür | GEÇTİ | 1 İşletme / kart 1 |
| 63 | Şehir seçimi | Antalya seçilince 3 işletme görünür | GEÇTİ | 3 İşletme / kart 3 |
| 64 | Arama | Yazım hatasında doğrulanmış ada benzer öneri sunulur | KALDI | [] |
| 65 | Veri bütünlüğü | Alakasız ad için benzer-öneri uydurulmaz | GEÇTİ | "Qwxzy Lokantasi" — Doğrulanmış Veri Bulunamadı |
| 66 | Öneriler | Başka ilin işletmesi de önerilir (Konya seçiliyken "asya") | KALDI |  Akra Hotel Muratpaşa, Antalya • Otel & Konaklama 4.7 ★ 11362 Yorum 7 Mehmet Res |
| 67 | Erişilebilirlik | ArrowDown öneriye odaklanır | KALDI |  |
| 68 | Öneriler | Klavye Enter ile Balıkesir işletmesi açılır ve il değişir | KALDI | Konya |
| 69 | Erişilebilirlik | Escape öneri kutusunu kapatır | GEÇTİ |  |
| 70 | Güvenlik | CSP ihlali konsol hatası yok | GEÇTİ |  |
| 71 | JSON | Bozuk JSON: site çalışır, 13 işletme | GEÇTİ |  |
| 72 | JSON | Dizi/geçersiz şema ("[]") güvenli | GEÇTİ |  |
| 73 | JSON | Şema bozuk ({"Kocaeli":"xyz"}) çökertmez | GEÇTİ |  |
| 74 | JSON | Aynı id tekrar gelirse tekilleştirilir | KALDI | Kocaeli kayıt sayısı: 2 |
| 75 | JSON | Geçerli kayıt birleşir, adresi/puanı geçersiz kayıtlar atılır | KALDI | Kocaeli: 4 |
| 76 | JSON | Geçerli senkronda rozet güncellenir | GEÇTİ | Canlı GitHub Senkronizasyonu Aktif |
| 77 | Güvenlik | JSON alanındaki HTML etiketi metin olarak görünür (kaçışlı) | GEÇTİ |  |
| 78 | Güvenlik | JSON içinden gelen HTML (XSS) çalışmamalı | GEÇTİ |  |
| 79 | Veri bütünlüğü | Eksik alanlı (adres/doğrulama yok) dış veri doğrulanmış gibi gösterilmiyor | GEÇTİ | doğrulanmamış kayıt arayüze girdi mi? |
| 80 | Ağ | Tüm JSON istekleri ağ hatasıyla düşse de site çalışır | GEÇTİ |  |
| 81 | Ağ | Çevrimdışıyken arama ve kartlar çalışır (harita iframe hariç) | GEÇTİ | {"title":"\"Akra\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Akra Hotel","detail":"block","iframe": |
| 82 | Responsive | 375px: yatay taşma yok | GEÇTİ | taşma 0px |
| 83 | Responsive | 375px: dokunma hedefi <36px olan öğe sayısı | KALDI | 9 adet; en küçük yazı 10px |
| 84 | Konsol | 375px: JS hatası yok | GEÇTİ |  |
| 85 | Responsive | 390px: yatay taşma yok | GEÇTİ | taşma 0px |
| 86 | Responsive | 390px: dokunma hedefi <36px olan öğe sayısı | KALDI | 9 adet; en küçük yazı 10px |
| 87 | Konsol | 390px: JS hatası yok | GEÇTİ |  |
| 88 | Responsive | 768px: yatay taşma yok | GEÇTİ | taşma 0px |
| 89 | Responsive | 768px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 9 adet; en küçük yazı 10px |
| 90 | Konsol | 768px: JS hatası yok | GEÇTİ |  |
| 91 | Responsive | 1024px: yatay taşma yok | GEÇTİ | taşma 0px |
| 92 | Responsive | 1024px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 9 adet; en küçük yazı 10px |
| 93 | Konsol | 1024px: JS hatası yok | GEÇTİ |  |
| 94 | Responsive | 1440px: yatay taşma yok | GEÇTİ | taşma 0px |
| 95 | Responsive | 1440px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 9 adet; en küçük yazı 10px |
| 96 | Konsol | 1440px: JS hatası yok | GEÇTİ |  |
| 97 | Responsive | 1920px: yatay taşma yok | GEÇTİ | taşma 0px |
| 98 | Responsive | 1920px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 9 adet; en küçük yazı 10px |
| 99 | Konsol | 1920px: JS hatası yok | GEÇTİ |  |

## SONRA (yerel)
| # | Alan | Test | Sonuç | Ayrıntı |
|---|------|------|-------|---------|
| 1 | İlk izlenim | Sayfa başlığı ve slogan | GEÇTİ |  |
| 2 | Performans | load olayı süresi (ms) | GEÇTİ | 995 ms |
| 3 | Performans | index.html boyutu | GEÇTİ | 161985 karakter; Tailwind CDN runtime derlemesi kullanılıyor |
| 4 | İlk izlenim | Ana başlık / açıklama görünür | GEÇTİ | {"h1":"Gitmeden Önce Yapay Zeka ile Mekanı Yokla","sub":"81 il ve 915 ilçede arama yapın. Şu an 6 ilde 13 işle |
| 5 | Güvenilirlik | Rozet, senkron yokken "canlı" iddiası taşımıyor | GEÇTİ | Doğrulanmış veri seti · 13 işletme |
| 6 | Konsol | Açılışta JS hatası | GEÇTİ |  |
| 7 | Ağ | Açılışta 4xx/5xx istek | GEÇTİ |  |
| 8 | İlk izlenim | Varsayılan görünüm sonuç gösteriyor | GEÇTİ | {"title":"Yozgat İşletmeleri","count":"5 İşletme","cards":5,"h3":"Cezve Cafe Sorgun","detail":"block","iframe" |
| 9 | Senaryo Aydın | Aydın seçilince Makarbox listelenir | GEÇTİ | {"title":"Aydın İşletmeleri","count":"1 İşletme","cards":1,"h3":"Makarbox Efeler","detail":"block","iframe":nu |
| 10 | Senaryo Aydın | Restoran sekmesi Aydın sonuçlarını filtreler | GEÇTİ | {"title":"Aydın İşletmeleri","count":"1 İşletme","cards":1,"h3":"Makarbox Efeler","detail":"block","iframe":nu |
| 11 | Senaryo Aydın | Kafe sekmesinde sahte kart üretilmez | GEÇTİ | {"title":"Aydın İşletmeleri","count":"0 İşletme","cards":1,"h3":"Aydın (Kafe & Kahve)","detail":"none","iframe |
| 12 | Senaryo İstanbul | İstanbul: veri yoksa dürüst uyarı | GEÇTİ | {"title":"İstanbul İşletmeleri","count":"0 İşletme","cards":1,"h3":"İstanbul (Tüm Mekanlar)","detail":"none"," |
| 13 | Senaryo İstanbul | Otel sekmesi İstanbul için yönlendirme/harita sunar | GEÇTİ | İstanbul (Otel & Konaklama)  Bu bölgede henüz doğrulanmamış işletmeler için hayali veri üretilmez. Bölgedeki t |
| 14 | Harita | Boş durum Google Haritalar linki il+kategori içerir | GEÇTİ | https://www.google.com/maps/search/?api=1&query=İstanbul  otel |
| 15 | Senaryo Konya | Konya iki işletme | GEÇTİ | {"title":"Konya İşletmeleri","count":"2 İşletme","cards":2,"h3":"Havzan Etliekmek","detail":"block","iframe":n |
| 16 | İlçe filtresi | Konya + Meram -> Havzan Etliekmek | GEÇTİ | {"title":"Konya — Meram İşletmeleri","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block","i |
| 17 | İlçe filtresi | küçük harf "meram" eşleşir | GEÇTİ | {"title":"Konya — Meram İşletmeleri","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block","i |
| 18 | İlçe filtresi | BÜYÜK harf "MERAM" eşleşir | GEÇTİ | {"title":"Konya — Meram İşletmeleri","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block","i |
| 19 | İlçe filtresi | Şehir ile uyuşmayan ilçe (Konya+İzmit) uyarılır (aria-invalid) ve liste yanıltılmaz | GEÇTİ | {"title":"Konya — Meram İşletmeleri","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block","i |
| 20 | Detay | Kartta "Analizi gör" detay bölümünü açar | GEÇTİ | block |
| 21 | Detay | Puan ve yorum sayısı görünür | GEÇTİ | 4 ★ / 7954 |
| 22 | Harita | Detay haritası ad + açık adres içerir | GEÇTİ | https://maps.google.com/maps?q=Havzan Etliekmek, Armağan Mah., Yeni Meram Cad., Gönül Sokak No:1, Meram/Konya& |
| 23 | Güvenilirlik | Puan/yorum sayısı için kaynak ve doğrulama tarihi gösteriliyor | GEÇTİ | detay metninde kaynak/tarih ifadesi aranıyor |
| 24 | Güvenilirlik | Gerçek yorum alıntısına ulaşılabiliyor (tekil yorum metni) | KALDI | Arayüz yalnızca AI özetleri gösteriyor; ham yorum yok |
| 25 | Buton | Raporu kopyala çalışır (hata yok) | GEÇTİ | Kopyalandı |
| 26 | Buton | Yazdır butonu (dialog yok sayıldı) | GEÇTİ | window.print tetiklendi |
| 27 | Olumsuz yorum | Şikayet bölümü dolu | GEÇTİ | Pazar ve Cuma Saatlerindeki Masa Bekleme 380 Bahsetme  Öğle pik saatlerinde kapıda oluşan kısa süreli sıra. |
| 28 | Arama | Tam ad: Havzan | GEÇTİ | {"title":"\"Havzan\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block"," |
| 29 | Arama | Küçük harf çok kelime | GEÇTİ | {"title":"\"havzan etliekmek\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail" |
| 30 | Arama | BÜYÜK harf | GEÇTİ | {"title":"\"HAVZAN\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Havzan Etliekmek","detail":"block"," |
| 31 | Arama | Yazım hatası: bulunamaz ama yönlendirir | GEÇTİ | "Havzn Etlkmek" — Doğrulanmış Veri Bulunamadı |
| 32 | Arama | Yazım hatası "Zerl Ekspertis" -> öneri ya da dürüst boş durum | GEÇTİ | {"title":"\"Zerl Ekspertis\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"Zerl Ekspertis\" — Doğrula |
| 33 | Arama | Büyük İ/İ: "İZMİT" ilçe olarak tanınır | GEÇTİ | {"title":"Kocaeli — İzmit İşletmeleri","count":"1 İşletme","cards":1,"h3":"Zerel Oto Ekspertiz (Noter Onaylı)" |
| 34 | Arama | Küçük i: "izmit" ilçe olarak tanınır (Türkçe i/İ) | GEÇTİ | {"title":"Kocaeli — İzmit İşletmeleri","count":"1 İşletme","cards":1,"h3":"Zerel Oto Ekspertiz (Noter Onaylı)" |
| 35 | Arama | "ISPARTA" (I/ı) il olarak tanınır | GEÇTİ | {"title":"\"ISPARTA\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"ISPARTA\" — Doğrulanmış Veri Bulu |
| 36 | Arama | Olmayan işletme: "Doğrulanmış Veri Bulunamadı" | GEÇTİ | {"title":"\"Mehmet Usta Kebap\" Arama Sonuçları","count":"0 İşletme","cards":1,"h3":"\"Mehmet Usta Kebap\" — D |
| 37 | Harita | Olmayan işletme canlı harita embed gösterir | GEÇTİ | https://maps.google.com/maps?q=Mehmet Usta Kebap, İzmit, Kocaeli&t=&z=14&ie=UTF8&iwloc=&output=embed |
| 38 | Veri bütünlüğü | Olmayan işletme için puan/yorum üretilmiyor | GEÇTİ |  |
| 39 | Arama | Boş arama çökmez, liste döner | GEÇTİ | {"title":"Kocaeli — İzmit İşletmeleri","count":"1 İşletme","cards":1,"h3":"Zerel Oto Ekspertiz (Noter Onaylı)" |
| 40 | Arama | Sadece boşluk | GEÇTİ | {"title":"Kocaeli — İzmit İşletmeleri","count":"1 İşletme","cards":1,"h3":"Zerel Oto Ekspertiz (Noter Onaylı)" |
| 41 | Arama | Tek harf "a" aşırı geniş eşleşme yapmaz | GEÇTİ | {"title":"Kocaeli — İzmit İşletmeleri","count":"1 İşletme","cards":1,"h3":"Zerel Oto Ekspertiz (Noter Onaylı)" |
| 42 | Arama | Şehir seçili değilken (Antalya dışı) "Akra" bulunur | GEÇTİ | {"title":"\"Akra\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Akra Hotel","detail":"block","iframe": |
| 43 | Arama | İlçe adıyla arama (Sorgun) | GEÇTİ | {"title":"Yozgat — Sorgun İşletmeleri","count":"4 İşletme","cards":4,"h3":"Cezve Cafe Sorgun","detail":"block" |
| 44 | Arama | İl + işletme (Yozgat Cezve) | GEÇTİ | {"title":"\"Yozgat Cezve\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Cezve Cafe Sorgun","detail":"b |
| 45 | Arama | İl + ilçe + işletme | GEÇTİ | {"title":"\"Antalya Muratpaşa Akra\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Akra Hotel","detail" |
| 46 | Arama | 500 karakterlik girdi sayfayı bozmaz | GEÇTİ |  |
| 47 | Güvenlik | XSS yükü #1 çalışmamalı | GEÇTİ | <img src=x onerror="window.__x1=1"> |
| 48 | Güvenlik | XSS yükü #2 çalışmamalı | GEÇTİ | <svg/onload=window.__x2=1> |
| 49 | Güvenlik | XSS yükü #3 çalışmamalı | GEÇTİ | "><script>window.__x3=1</script> |
| 50 | Güvenlik | XSS yükü #4 çalışmamalı | GEÇTİ | '-window.__x4=1-' |
| 51 | Öneriler | Odaklanınca öneri kutusu açılır | GEÇTİ | {"hidden":false,"txt":"Akra Hotel\n\nMuratpaşa, Antalya • Otel & Konaklama\n\n4.7 ★\n11362 Yorum\n7 Mehmet Res |
| 52 | Öneriler | "asy" yazınca GRAND ASYA önerilir | GEÇTİ | {"hidden":false,"txt":"GRAND ASYA HOTEL · Bandırma, Balıkesir\n4.4 ★"} |
| 53 | Öneriler | Eşleşme yokken öneri kutusu gizli (yanıltıcı sonuç göstermez) | GEÇTİ |                                 GRAND ASYA HOTEL · Bandırma, |
| 54 | Öneriler | Öneriye tıklayınca detay açılır | GEÇTİ | {"title":"Yozgat İşletmeleri","count":"5 İşletme","cards":5,"h3":"Cezve Cafe Sorgun","detail":"block","iframe" |
| 55 | Erişilebilirlik | Öneri kutusu klavye (ok tuşu/Escape) desteği var mı | GEÇTİ | kaynakta ArrowDown işleme aranıyor |
| 56 | Erişilebilirlik | Tüm input/select etiketli | GEÇTİ | etiketsiz:  |
| 57 | Erişilebilirlik | Adsız buton/link yok | GEÇTİ | 0 adet |
| 58 | Erişilebilirlik | iframe title var | GEÇTİ | 0 adet |
| 59 | SEO/Meta | meta description + og:title + favicon | GEÇTİ | {"inputsNoLabel":[],"btnNoName":0,"imgNoAlt":0,"iframeNoTitle":0,"main":true,"lang":"tr","viewport":true,"desc |
| 60 | Erişilebilirlik | Tab ile odak ilerler | GEÇTİ | A# |
| 61 | Güvenlik | Kaynakta API anahtarı örüntüsü yok | GEÇTİ |  |
| 62 | Güvenlik | Harici script SRI/pin (Tailwind CDN @4 sürüm kilidi yok) | GEÇTİ | cdn.jsdelivr.net/npm/@tailwindcss/browser@4 - integrity yok |
| 63 | Güvenlik | target=_blank linklerde rel=noopener | GEÇTİ |  |
| 64 | Güvenlik | Content-Security-Policy meta | GEÇTİ |  |
| 65 | Şehir seçimi | Kocaeli seçilince 1 işletme görünür | GEÇTİ | 1 İşletme / kart 1 |
| 66 | Şehir seçimi | Balıkesir seçilince 1 işletme görünür | GEÇTİ | 1 İşletme / kart 1 |
| 67 | Şehir seçimi | Konya seçilince 2 işletme görünür | GEÇTİ | 2 İşletme / kart 2 |
| 68 | Şehir seçimi | Yozgat seçilince 5 işletme görünür | GEÇTİ | 5 İşletme / kart 5 |
| 69 | Şehir seçimi | Aydın seçilince 1 işletme görünür | GEÇTİ | 1 İşletme / kart 1 |
| 70 | Şehir seçimi | Antalya seçilince 3 işletme görünür | GEÇTİ | 3 İşletme / kart 3 |
| 71 | Arama | Yazım hatasında doğrulanmış ada benzer öneri sunulur | GEÇTİ | ["Zerel Oto Ekspertiz (Noter Onaylı) · İzmit, Kocaeli"] |
| 72 | Arama | Öneri düğmesi doğru işletmeyi açar | GEÇTİ | Zerel Oto Ekspertiz (Noter Onaylı) |
| 73 | Veri bütünlüğü | Alakasız ad için benzer-öneri uydurulmaz | GEÇTİ | "Qwxzy Lokantasi" — Doğrulanmış Veri Bulunamadı |
| 74 | Öneriler | Başka ilin işletmesi de önerilir (Konya seçiliyken "asya") | GEÇTİ | GRAND ASYA HOTEL · Bandırma, Balıkesir 4.4 ★ |
| 75 | Erişilebilirlik | ArrowDown öneriye odaklanır | GEÇTİ |  |
| 76 | Öneriler | Klavye Enter ile Balıkesir işletmesi açılır ve il değişir | GEÇTİ | Balıkesir |
| 77 | Erişilebilirlik | Escape öneri kutusunu kapatır | GEÇTİ |  |
| 78 | Güvenlik | CSP ihlali konsol hatası yok | GEÇTİ |  |
| 79 | JSON | Bozuk JSON: site çalışır, 13 işletme | GEÇTİ |  |
| 80 | JSON | Dizi/geçersiz şema ("[]") güvenli | GEÇTİ |  |
| 81 | JSON | Şema bozuk ({"Kocaeli":"xyz"}) çökertmez | GEÇTİ |  |
| 82 | JSON | Aynı id tekrar gelirse tekilleştirilir | GEÇTİ | Kocaeli kayıt sayısı: 1 |
| 83 | JSON | Geçerli kayıt birleşir, adresi/puanı geçersiz kayıtlar atılır | GEÇTİ | Kocaeli: 2 |
| 84 | JSON | Geçerli senkronda rozet güncellenir | GEÇTİ | Güncel veri senkronu · +1 işletme |
| 85 | Güvenlik | JSON alanındaki HTML etiketi metin olarak görünür (kaçışlı) | GEÇTİ |  |
| 86 | Güvenlik | JSON içinden gelen HTML (XSS) çalışmamalı | GEÇTİ |  |
| 87 | Veri bütünlüğü | Eksik alanlı (adres/doğrulama yok) dış veri doğrulanmış gibi gösterilmiyor | GEÇTİ | doğrulanmamış kayıt arayüze girdi mi? |
| 88 | Ağ | Tüm JSON istekleri ağ hatasıyla düşse de site çalışır | GEÇTİ |  |
| 89 | Ağ | Çevrimdışıyken arama ve kartlar çalışır (harita iframe hariç) | GEÇTİ | {"title":"\"Akra\" Arama Sonuçları","count":"1 İşletme","cards":1,"h3":"Akra Hotel","detail":"block","iframe": |
| 90 | Responsive | 375px: yatay taşma yok | GEÇTİ | taşma 0px |
| 91 | Responsive | 375px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 0 adet; en küçük yazı 10px |
| 92 | Responsive | 375px: detay açıkken taşma yok | GEÇTİ | taşma 0px |
| 93 | Konsol | 375px: JS hatası yok | GEÇTİ |  |
| 94 | Responsive | 390px: yatay taşma yok | GEÇTİ | taşma 0px |
| 95 | Responsive | 390px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 0 adet; en küçük yazı 10px |
| 96 | Responsive | 390px: detay açıkken taşma yok | GEÇTİ | taşma 0px |
| 97 | Konsol | 390px: JS hatası yok | GEÇTİ |  |
| 98 | Responsive | 768px: yatay taşma yok | GEÇTİ | taşma 0px |
| 99 | Responsive | 768px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 9 adet; en küçük yazı 10px |
| 100 | Konsol | 768px: JS hatası yok | GEÇTİ |  |
| 101 | Responsive | 1024px: yatay taşma yok | GEÇTİ | taşma 0px |
| 102 | Responsive | 1024px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 9 adet; en küçük yazı 10px |
| 103 | Konsol | 1024px: JS hatası yok | GEÇTİ |  |
| 104 | Responsive | 1440px: yatay taşma yok | GEÇTİ | taşma 0px |
| 105 | Responsive | 1440px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 9 adet; en küçük yazı 10px |
| 106 | Konsol | 1440px: JS hatası yok | GEÇTİ |  |
| 107 | Responsive | 1920px: yatay taşma yok | GEÇTİ | taşma 0px |
| 108 | Responsive | 1920px: dokunma hedefi <36px olan öğe sayısı | GEÇTİ | 9 adet; en küçük yazı 10px |
| 109 | Konsol | 1920px: JS hatası yok | GEÇTİ |  |

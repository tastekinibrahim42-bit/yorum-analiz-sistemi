# Yorum kaynakları — izin ve erişim denetimi

Denetim tarihi: 25.12.2026. Yalnız herkese açık koşul ve belge sayfaları okundu; hiçbir siteden yorum indirilmedi, hesap açılmadı, anahtar alınmadı. Makinece okunur sürüm: `pipeline/review_sources.json`.

Soru: YOKLA yorum **metnini kendi veritabanında saklayıp**, yerel yapay zekâ ile analiz edip **sitede yeniden yayınlayabilir mi** — 0 TL ile?

Alıntılar sayfalardan otomatik özetleyici aracılığıyla alındı; yayın öncesi kritik olanlar bağlantıdan gözle teyit edilmeli. "Doğrulanamadı" yazan satırlar sayfada görülemeyen bilgilerdir.

## Özet tablo

| Kaynak | Ücretsiz API | Metni saklama | Yeniden yayın | Kazıma | Sonuç |
|---|---|---|---|---|---|
| Mangrove Reviews | Var, anahtarsız | İzinli | İzinli (CC BY 4.0, atıfla) | Gerek yok (açık API) | **Toplanır** — TR'de yalnız 78 yorum |
| lib.reviews | Günlük döküm | İzinli | İzinli (CC BY-SA 4.0) | Belirtilmemiş | **Toplanabilir** — zaten Mangrove içinde |
| YOKLA'da doğrudan yorum (Mangrove'a yazma) | Var | İzinli | İzinli (CC BY 4.0) | — | **Uygulanabilir** — tek ölçeklenebilir yol |
| Google Haritalar / Places API | Hayır (yorum alanı ücretli SKU, ayda 1.000 çağrı ücretsiz, faturalandırma hesabı) | **Yasak** | **Yasak** (yalnız canlı gösterim) | **Yasak** | Toplanamaz; en çok 5 yorum, sayfalama yok |
| Tripadvisor (Terra / Content API) | Hayır (ömür boyu 1.000 çağrı) | **Yasak** (yalnız Location ID) | Yalnız canlı, "as-is" | **Yasak** | Toplanamaz; YZ/ML kullanımı da yasak |
| Foursquare Places API | Hayır (tips Premium) | **Yasak** (pay-as-you-go: önbellek yok) | Yalnız canlı | Doğrulanamadı | Toplanamaz; en çok 50 tip |
| Foursquare OS Places | Açık veri | İzinli | İzinli (Apache-2.0) | — | Yorum içermiyor |
| Yelp Places API | Hayır (229 USD/ay; 30 gün deneme) | **Yasak** (>24 saat) | Yalnız canlı | **Yasak** | Toplanamaz; 3 × ~160 karakter alıntı |
| Trustpilot | Hayır | Yasak | Yasak | **Yasak** | Toplanamaz |
| Booking.com | Hayır | Yasak | Yasak | **Yasak** | Toplanamaz |
| Facebook / Instagram | Hayır | Yasak | Yasak | **Yasak** (yazılı izin şart) | Toplanamaz |
| Yandex Haritalar API | Var (sınırlı) | **Yasak** (≤30 gün önbellek) | Yalnız Yandex widget'ı | Okunmadı | Toplanamaz |
| Şikayetvar, Yemeksepeti, Getir, Zomato | Yok / doğrulanamadı | İzin yok | İzin yok | Doğrulanamadı | Toplanamaz (izin kanıtı yok) |
| Apple Maps, HERE, TomTom | — | — | — | — | Yorum metni vermiyor (Apple/HERE tam doğrulanamadı) |
| Overture, Wikidata | Açık veri | İzinli | İzinli | — | Yorum içermiyor |
| Wikivoyage | Açık veri | İzinli | İzinli (CC BY-SA 4.0) | — | Yorum değil rehber metni |
| Akademik/HF veri setleri | İndirilebilir | — | **Hayır** | — | Uygun değil (üst kaynak Google/Yelp, ya da işletmeye bağlı değil) |

## Kaynak kaynak gerekçe

### Mangrove Reviews — izinli
Yorumlar CC BY 4.0 açık veri; API anahtarsız, `limit` + `offset` ile sayfalanıyor (JSON'da varsayılan 1.000, üst sınır 3.500; 5,8 MB üstü yanıt 413). İçe aktarılan yorumlar kendi `license` alanını taşır (lib.reviews: CC BY-SA 4.0) — bu alan saklanmalı ve gösterilmeli.
> "This information will be public and freely available to copy in the open data set." — https://mangrove.reviews/terms

Kapsam (ana ajan ölçümü): dünya 29.990, Türkiye sınır kutusu 78 yorum.

### Google Haritalar / Places API — izinsiz
> "Customer will not export, extract, or otherwise scrape Google Maps Content for use outside the Services." … "(iii) copy and save business names, addresses, or user reviews" — §3.2.3(a), https://cloud.google.com/maps-platform/terms

> "Customer will not cache Google Maps Content except as expressly permitted under the Maps Service Specific Terms." — §3.2.3(b), aynı sayfa

> "List of reviews about this place, sorted by relevance. A maximum of 5 reviews can be returned." — https://developers.google.com/maps/documentation/places/web-service/reference/rest/v1/places

- Saklanabilen: `place_id` (süresiz) ve enlem/boylam (30 gün) — https://cloud.google.com/maps-platform/terms/maps-service-terms , https://developers.google.com/maps/documentation/places/web-service/policies
- `reviews` alanı "Place Details Enterprise + Atmosphere" SKU'sunu tetikler; Enterprise SKU'larda ayda 1.000 ücretsiz çağrı, kullandıkça-öde için Cloud Billing hesabı gerekir; faturalandırmasız demo anahtarı yorumları desteklemez — https://developers.google.com/maps/billing-and-pricing/overview , https://developers.google.com/maps/documentation/places/web-service/data-fields
- §3.2.3(c): Google içeriğiyle YZ modeli eğitme/test etme de yasak.
- Web sitesi: "mass download or create bulk feeds of the content" yasak — https://www.google.com/intl/en/help/terms_maps/
- 521.465 işletme × ayda 1.000 ücretsiz çağrı = pratikte de imkânsız; hukuken zaten saklama yok.

### Tripadvisor — izinsiz
> "except that the Location ID attribute can be cached solely to improve the speed of your application." — https://docs.terra.tripadvisor.com/docs/caching-policy.md

> "the free allowance is granted once per account lifetime and does not repeat monthly." (ilk 1.000 birim) — https://docs.terra.tripadvisor.com/docs/usage-based-pricing.md

- API koşulları §3.1.2: YZ/ML ile bağlantılı kullanım ayrı imzalı sözleşme ister; içerik "as-is", Tripadvisor markası ve geri bağlantıyla gösterilmeli — https://docs.terra.tripadvisor.com/docs/api-master-terms.md
- Eski Content API: "returns up to 5 of the most recent reviews" — https://tripadvisor-content-api.readme.io/reference/getlocationreviews ; yeni Terra'da sayfalama var ama havuz sözleşmeyle sınırlı.
- Site koşulları robot/spider/scraper ile erişimi yasaklıyor — https://tripadvisor.mediaroom.com/us-terms-of-use
- Doğrulanamadı: kayıtta kart zorunluluğu.

### Foursquare — izinsiz (API), yorum yok (açık veri seti)
> "Pay as You Go & Sandbox Customers: no caching permitted." — https://docs.foursquare.com/fsq-developers-places/reference/usage-guidelines

- `tips` Premium alanlar tablosunda — https://docs.foursquare.com/fsq-developers-places/reference/response-fields ; uç nokta en çok 50 tip döndürür — https://docs.foursquare.com/fsq-developers-places/reference/place-tips
- Open Source Places (Apache-2.0) şemasında tip/yorum/puan yok — https://docs.foursquare.com/data-products/docs/places-os-data-schema
- Doğrulanamadı: resmî fiyat sayfası ve lisans sözleşmesi (site yanıt vermedi); Premium fiyatı ve kazıma maddesi.

### Yelp — izinsiz
> "cache, record, pre-fetch, or otherwise store any portion of the Yelp Content for a period longer than twenty-four (24) hours from receipt" — https://terms.yelp.com/developers/api_terms/

> "The Yelp Places API does not return full review text." — https://docs.developer.yelp.com/docs/fusion-faq

- Ücret: Base 229 USD/ay; yalnız 30 günlük deneme (5.000 çağrı) — https://business.yelp.com/data/products/places-api/
- §9: Yelp içeriğini üretken YZ modeline vermek yasak (yerel Ollama analizi de buna girer).
- `tr_TR` yerel ayarı listede — https://docs.developer.yelp.com/docs/resources-supported-locales ; Türkiye'deki gerçek kapsam doğrulanamadı.

### lib.reviews — izinli, ama katkısı yok
CC BY-SA 4.0, günlük tam döküm — https://lib.reviews/terms , https://lib.reviews/static/downloads/ . İçeriği zaten Mangrove'a aktarılmış (904 yorum); ayrıca toplamak mükerrer olur. ShareAlike: bu yorumları içeren türev metin aynı lisansla yayınlanmalı.

### OpenStreetMap ekosistemi / MapComplete
OSM yorum tutmaz. MapComplete yorumları Mangrove'a yazdığı için ayrı kaynak değildir (MapComplete tarafı bu oturumda resmî sayfadan doğrulanamadı).

### Wikivoyage, Wikidata, Overture
- Wikivoyage: CC BY-SA 4.0 — https://en.wikivoyage.org/wiki/Wikivoyage:Copyleft . Rehber metnidir; "müşteri yorumu" diye gösterilemez, puan/tarih/yorum kimliği yoktur.
- Wikidata: CC0, yorum yok — https://www.wikidata.org/wiki/Wikidata:Licensing
- Overture place şemasında yorum/puan alanı yok — https://docs.overturemaps.org/schema/reference/places/place/

### Diğer ticari siteler
- Trustpilot: "any text mining, data mining or web scraping of our platform for any purpose without our express permission." — https://corporate.trustpilot.com/legal/for-reviewers/terms-of-use-for-consumers
- Booking.com: "you're not allowed to access, monitor, copy, scrape/crawl, download, reproduce" — https://www.booking.com/content/terms.html
- Meta: "You will not engage in Automated Data Collection without first obtaining Meta's express written permission." — https://www.facebook.com/apps/site_scraping_tos_terms.php
- Yandex: "You may not store the data you receive from the API." — https://yandex.com/dev/commercial/doc/en/ ; yalnız 30 güne kadar geçici önbellek — https://yandex.ru/legal/maps_api/en/
- Şikayetvar: açık lisans/API yok, "Her hakkı saklıdır"; kullanım şartları sayfası açılamadı (doğrulanamadı).
- Yemeksepeti, Getir: koşul sayfaları HTTP 403 (doğrulanamadı; engel aşılmadı). Zomato: zaman aşımı.
- TomTom: yanıtta yorum alanı yok — https://docs.tomtom.com/search-api/documentation/place-by-id-service/place-by-id . HERE ve Apple: yorum alanı görülmedi (tam doğrulanamadı).

### Akademik / açık veri setleri
- Google Local Reviews (UCSD): "up to Sep 2021 in the United States", lisans yok — https://cseweb.ucsd.edu/~jmcauley/datasets.html . Türkiye yok; kaynağı Google.
- Yelp Open Dataset: "intended for educational use", 11 metropol — https://business.yelp.com/data/resources/open-dataset/
- HF `opdullah/turkish-google-maps-15M`: Türkiye işletmeleri var ama Google yorumlarından türetilmiş; kendi lisansı: "These terms do not grant rights over third-party content." — https://huggingface.co/datasets/opdullah/turkish-google-maps-15M/raw/main/LICENSE.md . Google koşulları nedeniyle uygun değil; ayrıca kullanıcı bilgisi içeriyor.
- Diğer Türkçe setler (ürün/film/tweet duygu analizi): fiziksel işletmeye bağlı değil, çoğu `license:unknown`.

## YOKLA üzerinden doğrudan yorum (Mangrove'a yazma)

- Sunucusuz mümkün: `mangrove-reviews` (npm) → `generateKeypair`, `signAndSubmitReview`, `keypairToJwk`/`jwkToKeypair`, `getReviews` — https://github.com/open-reviews/mangrove (libraries/mangrove-reviews-js). Gönderim `PUT /submit/{jwt}`, ES256 imzalı — https://docs.mangrove.reviews/
- Lisans: yorum CC BY 4.0 açık veri olur; YOKLA dahil herkes kopyalayabilir.
- Anahtar: tarayıcıda üretilir, YOKLA sunucusunda tutulmaz. Kullanıcıya anahtarı dışa aktarma seçeneği verilmeli; kaybolursa kurtarma yok ("there is no recovery method in case of loss").
- Silme: "A review can only be deleted by its author"; üçüncü taraf kopyaları geri alınamaz.
- İşletme eşleştirme: `geo:` URI (koordinat + `q` ad + `u` belirsizlik yarıçapı) — şube karışmaması için YOKLA koordinatı ve adı aynen kullanılmalı.

KVKK için genel not (hukuki görüş değildir): gönderim öncesi kısa aydınlatma metni — veri sorumlusu/kim işliyor, yorumun **herkese açık, CC BY 4.0 ile kalıcı ve yurt dışındaki Mangrove sunucusuna** aktarılacağı, hangi verilerin işlendiği (yorum metni, puan, açık anahtar; isteğe bağlı takma ad), silmenin yalnız kullanıcının anahtarıyla mümkün olduğu, üçüncü kişilerin kişisel verisinin (çalışan adı, telefon, plaka) yazılmaması gerektiği, başvuru kanalı. Açık rıza kutusu ve 18 yaş beyanı önerilir; ad/e-posta gibi gereksiz alan toplanmamalı.

## 0 TL ve izinli yöntemle Türkiye geneli yorum toplamanın gerçekçi yolları

1. **Bugün toplanabilen gerçek veri: Mangrove (lib.reviews dahil).** Türkiye'de 78 yorum. 521.465 işletmenin neredeyse tamamı "yorum bulunamadı" kalır; bu dürüstçe gösterilmeli.
2. **Büyüyebilen tek yol: YOKLA'da kullanıcıların doğrudan yorum yazması** (Mangrove üzerinden, CC BY 4.0). Maliyet 0 TL; hacim kullanıcı katılımına bağlı.
3. **Google, Tripadvisor, Foursquare, Yelp, Trustpilot, Booking, Yandex, Meta, Şikayetvar, Yemeksepeti, Getir: yorum metnini saklayıp yeniden yayınlamaya izin yok.** Ücretsiz kotalar da Türkiye geneli için yetersiz. Bu kaynaklar için panelde "erişim izni yok" sayılmalı.
4. İzinli tek alternatif gösterim biçimi: yorumu **saklamadan** işletme sayfasından kaynağa bağlantı vermek (ör. Google Haritalar araması bağlantısı). Bu, yorum toplama veya analiz değildir.
5. Wikivoyage/Wikidata/Overture/Foursquare OS: yorum içermez; yalnız eşleştirme veya ayrı "rehber notu" alanı için kullanılabilir.

Sonuç: Türkiye geneli için izinli, ücretsiz ve toplu bir müşteri yorumu kaynağı **yoktur**. Kazınmış veri setleri veya ücretli/koşullu API'lerle bu açığı kapatmak kaynak koşullarını ihlal eder.

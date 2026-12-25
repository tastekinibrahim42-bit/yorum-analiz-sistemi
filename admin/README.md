# YOKLA ADMIN PANEL

Yalnız yöneticinin kullandığı yerel veri toplama, kapsam denetimi, analiz ve yayın paneli. Kullanıcı sitesinden (YOKLA WEB) bağımsızdır: panel kapalıyken site çalışmaya devam eder.

## Çalıştırma

```bash
cd ~/yorum-analiz-sistemi && .venv/bin/python admin/server.py
```

Tarayıcıda: http://127.0.0.1:8790  — durdurmak için `Ctrl+C`.

Seçenekler: `--port N` (8765 reddedilir), `--db YOL`, `--data-dir YOL` (ya da `YOKLA_DB`, `YOKLA_DATA_DIR`). Ek paket gerekmez; yalnız Python standart kütüphanesi kullanılır.

## Bölümler

| Bölüm | İçerik |
|---|---|
| Genel Kontrol Merkezi | Sistem durumu (çalışıyor / boşta / duraklatıldı / panel dışı iş), son başarılı güncelleme, son hata, Ollama erişimi, zamanlayıcı kurulu mu; toplam işletme, toplam yorum, analiz edilen yorum, veri bulunan il ve ilçe, kategori ve kaynak dağılımı, veritabanı boyutu |
| Veri Yönetimi | Gerçek işlere bağlı düğmeler (aşağıdaki tablo), işletme arama ve düzeltme formu, yedek listesi |
| Yorum Kontrol Merkezi | Yorum özeti (`data_local/reviews/summary.json`): toplam / taranan / yorum bulunan / bulunamayan / erişim izni bulunmayan işletme, toplanan, analiz edilen ve bekleyen yorum, kaynak tablosu, dakikada yorum, tahmini kalan süre, son başarılı güncelleme, başarısız sorgular, eşleşmeyen yorumlar; Başlat / Tümünü tara / Durdur / Devam et / Yeniden dene / Analiz düğmeleri |
| Canlı İşlem Takibi | İş seçici, Başlat / Durdur / Devam et, ilerleme yüzdesi, işlenen kayıt, yeni eklenen, güncellenen, saniyede işlenen kayıt, geçen ve tahmini kalan süre, başarısız işlemler, canlı log; duraklatma ve bölge önceliği |
| Türkiye Veri Kapsamı | Kapsam denetimi sonucu: kaynak kapsamı ve gerçek kapsam (ayrı kutular), kaynaklara göre uygun / aktarılmamış kayıt, il haritası, il ve ilçe tabloları, eksik bölgeler ve kategoriler, yorumu olan / olmayan işletme, resmî istatistik karşılaştırması |
| İller ve İlçeler, Kategoriler | İl, ilçe ve kategori bazında veritabanı sayıları |
| Veri Kalitesi | Eksik alanlar, şüpheli kayıtlar, yinelenen kayıt inceleme kuyruğu |
| İşlem Geçmişi, Hata Kayıtları | Panel işleri (log dosyalarıyla), güncelleme geçmişi (`history.json`), `runs` tablosu, ölçülen hızlar, hatalar |
| Yayın | Git durumu, doğrulamalı GitHub yayını, canlı site karşılaştırması |
| Depolama | Veritabanı ve `data/` boyutları |

Panel sayı ya da ilerleme üretmez: bütün değerler veritabanından, log dosyalarından ve hattın yazdığı dosyalardan okunur. Veri yoksa "veri yok" ya da "—" gösterilir. Tarihler Türkiye saatiyle (Europe/Istanbul) gösterilir.

## İşler ve düğmeler

Komutlar `server.py` içindeki sabit `JOB_ARGS` sözlüğünden gelir. Aynı anda tek iş çalışır (ikincisi HTTP 409).

| Düğme (bölüm) | İş | Komut (proje kökünden, `.venv/bin/python`) |
|---|---|---|
| Türkiye genelinde yeni işletme topla (Veri Yönetimi) | `discover` | `-m pipeline.run discover` |
| Seçilen ili güncelle | `discover_il` | `-m pipeline.run discover --il <il-slug>` |
| Seçilen ilçeyi güncelle | `discover_ilce` | `-m pipeline.run discover --il <il-slug> --ilce <ilce-slug>` |
| Yeni yorumları topla (Veri Yönetimi) · Yorum toplamayı başlat (Yorum Kontrol Merkezi) | `reviews` | `-m pipeline.reviews` |
| Tüm yorumları tara (sayfalama) | `reviews_full` | `-m pipeline.reviews --full` |
| Yeniden dene | `reviews_retry` | `-m pipeline.reviews --retry` |
| Devam et (Yorum Kontrol Merkezi) | son yorum işi | `reviews` → `reviews`, `reviews_full` / `reviews_retry` → `reviews_full`, `analyze` → `analyze` |
| Durdur (Yorum Kontrol Merkezi) | — | `POST /api/jobs/stop` (yalnız çalışan iş bir yorum işiyse etkin) |
| Yapay zekâ analizini başlat | `analyze` | `-m pipeline.analyze` |
| Mükerrer kayıtları kontrol et | `dedupe` | `-m pipeline.dedupe` |
| Veri yedeği oluştur | `backup` | `-m pipeline.backup` → `data_local/backups/yokla_<UTC>.db` |
| Web sitesini güncelle | `export` | `-m pipeline.export` (ardından yayın adımı) |
| GitHub'a veri yükle | — | Yayın bölümündeki onaylı akışa götürür (`POST /api/publish`) |
| İşletme bilgilerini düzenle | — | `POST /api/business/edit` → `pipeline.overrides.set_override` |
| Kapsam denetimini başlat (Türkiye Veri Kapsamı) | `coverage` | `-m pipeline.coverage` |
| Eksik verileri tamamla | `coverage_fill` | `-m pipeline.coverage --fill` |
| İş seçici (Canlı İşlem Takibi) | `update`, `full`, `overture` ve yukarıdaki bölgesiz işler | `-m pipeline.run update`, `-m pipeline.run discover update`, `-m pipeline.import_overture` |

- **Bölge işleri (beyaz liste):** `--il` / `--ilce` değerleri yalnız `data/indexes/provinces.json` içindeki slug değerleriyle birebir eşleşirse komuta eklenir; komuta istekteki metin değil dosyadan okunan değer yazılır. Başka hiçbir istek değeri komut satırına girmez.
- **Devre dışı düğme:** İşin modül dosyası yoksa ya da modül kaynağında komuttaki seçenek (`--il`, `--ilce`, `--fill`) geçmiyorsa düğme devre dışıdır, nedeni yanında yazar ve sunucu başlatma isteğini 503 ile reddeder. "Eksik verileri tamamla" kapsam denetimi dosyası olmadan da devre dışıdır.
- Çıktı: `data_local/logs/job_<UTC zaman>_<iş>.log`; iş kayıtları: `data_local/logs/jobs.json` (panel yeniden başlasa da korunur).
- Durdur: yalnız panelin başlattığı sürece `SIGTERM` gönderir.
- Devam et: son işi (bölge işiyse aynı il/ilçeyle) yeniden başlatır. Hat artımlı çalışır; işlenmiş kayıtlar yeniden işlenmez.
- İlerleme: hattın `progress` tablosuna yazdığı `job.status` kaydından (`stage, done, total, rate, ok, failed, pending, new, updated, updated_at`) okunur. Kayıt yoksa ya da 120 saniyeden eskiyse "çalışan iş yok" gösterilir. Tahmini kalan süre yalnız `total` ve `rate` varsa hesaplanır (`(total - done) / rate`); yoksa "—". `new` / `updated` yoksa, iş sırasında açılmış son `runs` satırının `new_count` / `updated_count` değerleri gösterilir.
- Panel `Ctrl+C` ile kapatılırsa çalışan iş arka planda sürer; panel yeniden açıldığında aynı iş görünür ve durdurulabilir.

## İşletme düzeltmeleri

Arama veritabanında salt okunur yapılır (en çok 30 sonuç). Kayıt veritabanına yazılmaz: `pipeline/overrides.py` içindeki `set_override` çağrılır ve düzeltme `data/metadata/overrides.json` dosyasına yazılır; dışa aktarmada uygulanır, kaynak yeniden okunsa da kaybolmaz. Siteye yansıması için "Web sitesini güncelle" ve ardından yayın gerekir.

İzinli alanlar ve sınırlar: `name` (150), `address` (300), `phone` (40; rakam, boşluk ve `+ ( ) - . /`), `website` (300; `http://` ya da `https://`), `opening_hours` (300), `category` (manifest'teki anahtarlardan biri). Kontrol karakteri ve satır sonu reddedilir. Ad ve kategori boş olamaz; diğer alanlarda boş değer "bu alanı boş yayınla" anlamına gelir. Modül yoksa form açılır ama kayıt devre dışıdır (HTTP 503 + açıklama). Kayıtlı bir düzeltmeyi tümüyle silme işlemi panelde yoktur.

## Yorum Kontrol Merkezi

Bölüm `data_local/reviews/summary.json` dosyasını (`pipeline.reviews` her toplama/analiz sonunda yazar) ve çalışan işin `job.status` kaydını okur; panel sayı üretmez, eksik alan "veri yok" görünür. `GET /api/reviews` dosyayı `data` alanında aynen aktarır ve şunları ekler: `available`, `reason`, `last_job` (panelden başlatılan son yorum işi), `actions` (düğme durumları ve nedenleri).

- Özet dosyası yoksa "Henüz yorum taraması yapılmadı" yazar ve yalnız "Yorum toplamayı başlat" etkindir.
- **Yeniden dene** yalnız `failed_queries` boş değilse ya da panelden başlatılan son yorum toplama işi hatayla bittiyse (sıfırdan farklı çıkış kodu ya da sonucu bilinmeyen iş) etkindir.
- **Yapay zekâ analizini başlat** bu bölümde, `reviews_pending` 0 ise ("Analiz bekleyen yorum yok") ya da Ollama erişilemiyorsa devre dışıdır. Veri Yönetimi'ndeki aynı adlı düğmede bu ek koşullar yoktur; orada hat Ollama kapalıysa bunu loga yazar.
- **Devam et** panelden başlatılmış son yorum işini aynı kiple yeniden başlatır; iş geçmişinde yorum işi yoksa devre dışıdır.
- Hız birimi: yorum işlerinde `job.status.rate` dakikada işlenen yorumdur; kalan süre `(total - done) / rate` dakika olarak hesaplanır. Panel dışından başlatılan işte iş adı bilinmediği için birim aşama adından ("yorum" ya da "analiz" geçiyorsa dakika) anlaşılır.
- İzinsiz kaynaklara (`blocked_sources`) hiç istek gönderilmez; bölümde bu kaynakların adları ve gerekçeleri listelenir.
- Genel Kontrol Merkezi'ndeki yorum kutuları özet dosyası varsa aynı özetten, yoksa veritabanı alan toplamlarından okunur (hangisi olduğu kutunun altında yazar). "Yayınlanan işletme" kutusu `status` değeri `yinelenen` / `kaynakta_yok` olmayan kayıtları sayar; veritabanı toplamı ikinci satırdadır.

## Türkiye Veri Kapsamı

Bölüm `data_local/coverage/coverage.json` dosyasını (`pipeline.coverage` üretir) yalnız okur. Dosya yoksa "Henüz kapsam denetimi yapılmadı" yazar; harita ve il tablosu yalnız veritabanındaki işletme sayılarını gösterir. Panel yüzde hesaplamaz: `source_coverage_pct` ve `real_coverage_pct` dosyada ne ise o gösterilir (yüzde birimi, 0-100); `real_coverage_pct` boşsa "Hesaplanamıyor: güvenilir payda yok" ve dosyadaki not yazılır. Kaynakların uygun kayıt sayıları toplanmaz (kaynaklar örtüşür); kaynak kaynak gösterilir.

Harita: il sınırları `admin/tr_provinces.json` dosyasından satır içi SVG olarak çizilir (dış kütüphane yok). Ölçü düğmeleri: işletme sayısı, 1000 kişi başına (dosyada nüfus yoksa devre dışı), kaynak kapsamı % (kapsam denetimi yoksa devre dışı). İşletme sayısı ve kişi başına ölçülerinde renk sınıfları illerin beşte birlik dilimleridir; kapsam yüzdesinde sabit %20'lik aralıklardır. Düşük kapsamlı iller (`low: true`) turuncu çerçeveyle ve tabloda "düşük kapsam" etiketiyle işaretlenir; hangi ilin düşük olduğuna panel değil kapsam denetimi karar verir.

Harita dosyasını yeniden üretmek için (yalnız `.cache/osm/admin_areas.pkl` okunur; shapely gerekir):

```bash
cd ~/yorum-analiz-sistemi && .venv/bin/python admin/build_map.py
```

İl sınırları © OpenStreetMap katkıcıları (ODbL).

## Yayın

`POST /api/publish` yalnız `{"confirm": "YAYINLA"}` ile çalışır; arayüzde onay kutusu işaretlenip `YAYINLA` yazılmadan düğme açılmaz. Sıra: dal `main` mı, `validate.py`, `git add data reviews_database.json`, değişiklik varsa commit (yalnız bu yollar), `git push origin main`. Doğrulama başarısızsa commit ve push yapılmaz. Her adımın çıktısı `data_local/logs/publish_<UTC zaman>.log` dosyasına yazılır. İş çalışırken yayın reddedilir.

Canlı site kontrolü yalnız düğmeyle yapılır: yayındaki `data/metadata/manifest.json` okunur (10 sn zaman aşımı) ve yerel manifest ile karşılaştırılır.

## Uçlar

GET: `/api/summary`, `/api/provinces`, `/api/districts?il=`, `/api/categories`, `/api/sources`, `/api/missing`, `/api/runs`, `/api/speed`, `/api/queue`, `/api/control`, `/api/progress`, `/api/storage`, `/api/jobs`, `/api/jobs/log?name=&tail=`, `/api/errors`, `/api/git`, `/api/live[?check=1]`, `/api/overview`, `/api/regions`, `/api/backups`, `/api/coverage`, `/api/reviews`, `/api/map`, `/api/business/search?q=&il=`, `/api/business?id=`

POST: `/api/control/pause`, `/api/control/priority`, `/api/jobs/start` (`{"job"}`; bölge işlerinde `{"job","il"}` ya da `{"job","il","ilce"}`), `/api/jobs/stop`, `/api/publish`, `/api/business/edit` (`{"id","fields"}`)

`/api/overview`: son başarılı güncellemeler `data/metadata/manifest.json` içindeki `updates` ve `data/metadata/status.json` içindeki `last_success` alanlarından, geçmiş `data/metadata/history.json` dosyasından okunur. Ollama denetimi yalnız `127.0.0.1:11434` adresine, 2 saniye zaman aşımıyla yapılır. Zamanlayıcı: `~/Library/LaunchAgents/com.yokla.guncelle.plist` dosyası var mı diye bakılır.

## Güvenlik

- Sunucu yalnız `127.0.0.1` adresine bağlanır; ağdaki başka cihazlar erişemez. Paneli internete açmayın, GitHub Pages'e koymayın.
- `Host` başlığı yalnız `127.0.0.1`/`localhost` + panel portu olabilir (DNS rebinding koruması); POST isteklerinde `Origin` panelin kendisi olmalıdır.
- Veritabanı salt okunur açılır. Tek veritabanı yazması `control.paused` ve `control.priority` anahtarlarıdır. İşletme düzeltmeleri veritabanına değil `overrides.json` dosyasına yazılır.
- İş komutları sabittir; il/ilçe değerleri beyaz listeden gelir. Harita ve kapsam dosyaları yalnız API üzerinden, doğrulanarak verilir.
- Sayfa tek dosyadır; dış kaynak, CDN ya da izleme yoktur. İçerik güvenlik politikası (CSP) yalnız sayfanın kendi betiğine izin verir; dinamik metin `textContent` ile yazılır.
- Log ucu yalnız log klasöründeki `*.log` dosya adlarını kabul eder; yol kaçışı ve klasör dışını gösteren bağlar reddedilir.

## Test

```bash
cd ~/yorum-analiz-sistemi && .venv/bin/python -m unittest tests.test_admin -v
```

Testler geçici klasörde ve sahte komutlarla çalışır: gerçek veri hattını başlatmaz, gerçek veritabanına ya da `data/` klasörüne yazmaz, GitHub'a push yapmaz, ağa çıkmaz.

# YOKLA 4.0 Veri Sözleşmesi (pipeline ↔ arayüz ↔ panel)

## Yerel ana veritabanı: `data_local/yokla.db` (SQLite, git'e girmez)
- `businesses`: yokla_id PK, source, source_id, name, name_norm, il, ilce, mahalle, address, lat, lon,
  category, osm_kind, brand, phone, website, opening_hours, status, rating, review_count,
  reviews_accessed, reviews_analyzed, updated_at, verified_at, reliability. Eksik alan NULL.
- `runs`: id, kind(discover|update|reviews|analyze|export), started_at, finished_at, ok, failed, new_count,
  updated_count, duplicates, reviews_accessed, reviews_analyzed, errors(JSON), remaining, note.
- `review_queue`: id, a_id, b_id, reason, score, created_at, resolved (belirsiz eşleşmeler; otomatik birleştirilmez).
- `progress`: key PK, value (kaldığı yerden devam; panel `control.paused`, `control.priority` anahtarlarını yazar).

## Yayınlanan statik veri: `data/` (GitHub Pages)
- `data/metadata/manifest.json`:
  `{version, generated_at, totals:{businesses,provinces,districts}, sources:[{key,name,license,attribution,url,snapshot}], categories:[{key,label}]}`
  Ek alanlar: `updates:{businesses,reviews,analysis}` (son BAŞARILI işlem zamanları, ISO-UTC; `pipeline/status.py` üretir),
  `filled:{address,phone,website,opening_hours}` (dolu alan sayıları), `totals.reviews_accessed/reviews_analyzed`.
- `data/metadata/status.json`, `data/metadata/history.json`: güncelleme durumu ve geçmişi (bkz. `docs/OTOMASYON.md`).
- `data/metadata/overrides.json` (varsa): yöneticinin elle düzeltmeleri `{id:{fields,edited_at}}`; dışa aktarmada satıra uygulanır.
- `data/indexes/provinces.json`:
  `[{slug,name,plate,count,districts:[{slug,name,count}]}]` (81 il, alfabetik)
- `data/provinces/<il-slug>/<ilce-slug>.json` (sütunlu, küçük boyut):
  `{il, ilce, generated_at, cols:[...], rows:[[...]]}`
  cols = id,name,cat,lat,lon,addr,mahalle,phone,web,hours,status,rating,reviews,accessed,analyzed,src,src_id,updated,verified,rel
- `data/provinces/<il-slug>/_search.json` (il içi arama; ilçe dosyaları ihtiyaç halinde):
  `{il, ilceler:[slug...], ilce_adlari:[...], cats:[key...], cols:["id","name","ilce_i","cat_i"], rows:[[...]]}`
- `data/analysis/<il-slug>/<id>.json` (yalnız gerçek yorumu analiz edilmiş işletmeler):
  `{id, analyzed, accessed, total, model, generated_at, reviews_updated, analyzed_at, sentiment:{pos,neg,neu}, likes:[{title,count,review_ids}], complaints:[...]}`

## Kurallar
- slug: Türkçe harfler ASCII'ye (ç→c, ğ→g, ı→i, İ→i, ö→o, ş→s, ü→u), küçük harf, harf/rakam dışı → `-`.
- `rating`/`reviews` yalnız kaynağı olan kayıtta dolu; OSM kayıtlarında null → arayüz "Puan verisi yok" gösterir.
- `rel` (güvenilirlik): `dogrulandi` (elle/kaynakta doğrulanmış), `kaynak` (tek açık kaynak), `supheli` (kalite kontrolünden uyarı).
- `src`: `osm` (© OpenStreetMap katkıcıları, ODbL), `google-manuel` (13 eski doğrulanmış kayıt), ileride diğerleri.
- Atıf: arayüz alt bilgisinde "© OpenStreetMap katkıcıları (ODbL)" ZORUNLU.

## Yorumlar (V4.1)
- Yerel tablolar: `reviews` (review_id = kaynak yorum kimliği, source, yokla_id, rating 0–100, text, text_hash, author = yalnız takma ad,
  created_at = yorum tarihi, fetched_at = toplanma tarihi, url, license, lang, issuer_hash, match_rule, hidden),
  `review_scan` (işletme × kaynak tarama durumu), `review_unmatched` (eşleşmeyen yorumlar ve nedeni).
  Yaş, cinsiyet, ad-soyad saklanmaz.
- `data/analysis/<il>/<id>.json` ek alanları: `level` (yetersiz | sinirli | yeterli), `thresholds`, `overall`, `aspect_group`,
  `aspects[] {key,title,pos,neg,neu}` (yorum adedi; yüzde değil), `sources[]`; her yorumda `source`, `license`, `collected`, `lang`.
- `pipeline/review_sources.json`: kaynak izin kaydı. Yalnız `collect: true` VE adaptörü olan kaynak sorgulanır.
- `data_local/reviews/summary.json`: panelin okuduğu özet (yayınlanmaz).
- Depolama: `validate.py` `data/` toplamı 900 MB'ı ya da tek dosya 50 MB'ı aşarsa yayını durdurur (Pages sınırı 1 GB / 100 MB).

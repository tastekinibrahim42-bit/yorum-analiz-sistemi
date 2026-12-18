# YOKLA — İyileştirme Günlüğü (2026-12-15)

Tüm değişiklikler yerel; GitHub'a gönderilmedi. Her madde BUG_TRACKER numarasına bağlıdır.

## index.html
| Değişiklik | Hata | Kanıt |
|---|---|---|
| Şehir değişince ilçe filtresi boş (tüm ilçeler); ilk ilçe artık dayatılmıyor, başlangıç ilçesi boş | YK-001 | Kocaeli 0→1, Balıkesir 0→1, Konya 0→2, Yozgat 1→5 |
| `esc()` ile tüm dinamik alanlar kaçışlı; `onclick="…'${id}'…"` yerine `data-biz` + tek olay yöneticisi | YK-002 | XSS yükleri çalışmıyor; JSON'dan gelen `<b>` metin olarak görünüyor |
| `norm()` (tr-TR küçük harf + aksan/ı-i katlama) ile tüm karşılaştırmalar | YK-003 | "izmit", "İZMİT", "ispanak ŞİŞ" |
| Tek JSON uç noktası, şema doğrulama (`sanitizeBiz`: id, ad, ilçe, açık adres, puan 0-5, yorum ≥1), `id` ile tekilleştirme, rozet yalnızca geçerli kayıt eklenirse değişir | YK-004/008 | 3×404 → 0; adresi olmayan kayıt giriyor mu testi geçti |
| Öneri kutusu: eşleşme yoksa gizlenir, sekme/şehir/ilçe değişiminde kapanır, tüm illerde arar, ↑↓/Enter/Escape | YK-007/013 | testler #44-#60 (after) |
| Hero metni ve rozet gerçek kapsamı gösterir ("6 ilde 13 işletme") | YK-009 | ekran görüntüsü after/01 |
| Detayda "Kaynak: Google Haritalar · Son doğrulama tarihi: kayıtlı değil" | YK-010 | tarih uydurulmadı |
| Arama: tüm sözcükler ad/ilçe/il/kategoride geçmeli, ≥2 karakter, 120 karakter sınırı, başlık kırpma + `overflow-wrap` | YK-011/012 | "a" artık 13 sonuç döndürmüyor |
| "Bunu mu demek istediniz?" — Levenshtein ile yalnızca doğrulanmış adlardan; alakasız adda öneri yok | YK-014 | "Zerl Ekspertis"→Zerel; "Qwxzy"→öneri yok |
| aria-label'lar, iframe `title`, combobox/listbox rolleri | YK-013 | etiketsiz alan 3→0 |
| `rel="noopener noreferrer"`, Tailwind 4.3.5 sabit + SRI, CSP meta, og meta, favicon | YK-016/017 | CSP ihlali yok |
| Dokunma hedefleri ≥36 px | YK-018 | 375/390 px testi |
| Detay haritası (Google embed) ekrana yaklaşınca yüklenir | performans | 26→6 istek, 19→0 Google Haritalar isteği (açılışta) |

## Python / otomasyon
| Değişiklik | Hata |
|---|---|
| `scraper.py`: sahte yorum ve şablon analiz kaldırıldı; yorum yoksa veya AI hata verirse kayıt yazılmaz; prompt'taki örnek sayılar (4.4, 15…) ve uydurma `avg_rating`/ilçe oranları çıkarıldı; `source` ve `collected_at` eklendi | YK-005 |
| `export_json.py` (yeni): yalnızca tüm zorunlu alanları gerçek olan kayıtları JSON'a aktarır | YK-004/005 |
| `reviews_database.json` (yeni): `{}` — bilinçli boş, sahte kayıt yok | YK-004 |
| `cron.yml`: `permissions: contents: write`, `timeout-minutes: 45`, `concurrency`, checkout@v4 / setup-python@v5, export adımı, `git pull --rebase` | YK-006 |
| `main.py`: `city`/`sector` filtreler, veri yoksa 404 "Doğrulanmış Veri Bulunamadı", yalnızca 127.0.0.1 | YK-015 |
| `.gitignore` (yeni): `.env`, `__pycache__`, `node_modules` | güvenlik |

## Performans (aynı makine, yerel sunucu, 5 çalıştırma medyanı, Playwright)
| | Önce | Sonra |
|---|---|---|
| HTTP isteği (açılış + 3 sn) | 26 | 6 |
| Google Haritalar istekleri | 19 | 0 |
| 404 | 3 | 0 |
| content-length toplamı | ~644 KB | ~211 KB |
| `load` olayı | ~2323 ms | ~1110 ms |
| FCP | ~596 ms | ~600 ms (fark yok) |

FCP değişmedi; kazanç yük sonrası ağ trafiğinde. Tailwind hâlâ tarayıcıda derleniyor (CDN runtime), bu bir sonraki performans kalemi (ROADMAP).

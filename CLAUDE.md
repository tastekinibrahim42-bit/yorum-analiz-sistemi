# YOKLA — Kalıcı Proje Kuralları (Claude Code için)

Proje: **YOKLA — Gitmeden Önce Mekanı Yokla** · Sahibi: İbrahim Taştekin
Repo: https://github.com/tastekinibrahim42-bit/yorum-analiz-sistemi · Canlı: https://tastekinibrahim42-bit.github.io/yorum-analiz-sistemi/
Yeni oturumda ÖNCE `docs/PROJECT_STATUS.md`, `docs/BUG_TRACKER.md` ve `CHANGELOG.md` oku; tamamlanan işi tekrarlama.

## Değiştirilemez kurallar
1. **Sahte veri yok:** Puan, yorum, yorum sayısı, adres, koordinat, memnuniyet oranı, çalışma saati, fiyat, AI analizi UYDURULMAZ. Veri yoksa "Doğrulanmış Veri Bulunamadı" + canlı Google Haritalar. Demo/test verisi gerçek veriden ayrı tutulur ve yayına girmez.
2. **Harita:** Bağlantılar işletme adı + `biz.address` ile kurulur; adres doğrulanamıyorsa kesin pin gösterilmez. Place ID/koordinat varsa kullan.
3. **Güvenlik:** API anahtarı koda, commit'e, terminal çıktısına, frontend'e girmez (`os.getenv`, `.env`, GitHub Secrets). Sızıntı bulunursa raporla ve anahtarın yenilenmesini öner. Dinamik her alan `esc()` ile kaçışlanır; dış JSON `sanitizeBiz()`'ten geçer.
4. **Veri toplama:** CAPTCHA/erişim engeli aşılmaz; kaynağın kullanım koşullarına uyulur (Google Haritalar kazıma/yeniden yayın koşulları henüz incelenmedi — bkz. ROADMAP); kaynak ve doğrulama tarihi kaydedilir.
5. **Tasarım:** Plus Jakarta Sans, sade SVG ikon, `diffused-shadow`, sekme filtreler. Emoji yığını, kalın çerçeve, gereksiz gradient/animasyon yok.
6. **Onay gerekir:** GitHub push, canlıya yayın, dosya/DB satırı silme, ücretli servis, mimariyi kökten değiştirme. Yerel geliştirme için onay gerekmez.
7. Test edilmeyen özellik başarılı raporlanmaz. Yapılamayan işlem yapılmış gibi gösterilmez.

## Çalışma düzeni
- Tek ana ajan; `index.html` tek dosya olduğu için paralel düzenleme yok.
- Testler: `cd tests && node audit.mjs <URL> <ekran_klasörü> <sonuç.json>` (playwright-core + yerel Chromium gerekir) ve `python3 -m unittest tests.test_scraper`.
- Yerel sunucu: `python3 -m http.server <boş_port> --bind 127.0.0.1` (8765 portu başka bir uygulamaya aittir, kullanma).
- Her hata `docs/BUG_TRACKER.md`'ye YK-NNN ile yazılır; düzeltme `docs/IMPROVEMENT_LOG.md` ve `CHANGELOG.md`'ye işlenir.

## Durum (2026-12-22, v4.0)
- Veri kaynağı: OpenStreetMap (Geofabrik PBF, ODbL) → `pipeline/` → yerel SQLite `data_local/yokla.db` → yayın verisi `data/` (il/ilçe bölümlü). Biçim: `docs/DATA_CONTRACT.md`. Atıf zorunlu: "© OpenStreetMap katkıcıları (ODbL)".
- Çalıştırma: `.venv/bin/python -m pipeline.run discover update` (PBF yalnız değiştiyse iner). Yayından önce `python3 validate.py` geçmeli.
- Yorum: yalnız Mangrove Reviews (CC BY 4.0). Google/Yelp/TripAdvisor yorumları SAKLANMAZ (koşulları yasaklıyor). Analiz: yerel Ollama `gemma3:4b` (8 GB bellek sınırı); `ollama serve` açık değilse analiz atlanır.
- Yönetim paneli: `python3 admin/server.py` (127.0.0.1:8790).
- Testler: `.venv/bin/python -m unittest tests.test_pipeline tests.test_scraper tests.test_admin`; `node tests/validate.mjs`; `.venv/bin/python -m tests.perf_scale`.
- Kullanıcı 2026-12-22'de bu proje için commit/push/yayın onayı verdi; şart: başarılı test + yedek.
- `index.html` tek dosya: aynı anda yalnız bir ajan düzenler.
- Açık karar: 13 eski kayıttaki Google puan/yorum sayısı (Google koşulları saklamayı yasaklıyor) — kullanıcı kararı bekliyor, silinmedi.

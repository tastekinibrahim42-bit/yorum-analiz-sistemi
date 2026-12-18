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

## Bilinen açık konular (2026-12-16)
- Tek veri kaynağı `reviews_database.json`; `python3 validate.py` geçmeden yayınlanmaz.
- `scraper.py` Places API kullanır (GOOGLE_PLACES_API_KEY henüz yok). 13 kayıt 2026-12-16'da Google Haritalar'da tarayıcıdan okundu; yorum metni analizi yok.
- Push onay bekliyor.

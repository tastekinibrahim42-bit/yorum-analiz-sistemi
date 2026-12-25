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

## Durum (2026-12-25, v4.1 canlı)
- Kaynaklar: OpenStreetMap (Geofabrik PBF, ODbL) + Overture Maps Places (güven ≥ 0,9) → `pipeline/` → yerel SQLite `data_local/yokla.db` → `data/` (il/ilçe bölümlü). Biçim: `docs/DATA_CONTRACT.md`. Atıflar alt bilgide zorunlu.
- Çalıştırma: `.venv/bin/python -m pipeline.run discover update` (`--il SLUG [--ilce SLUG]` kısmi; `--ci` bulut kipi). Kapsam: `-m pipeline.coverage [--fill]`. Yedek: `-m pipeline.backup`.
- Yayın: `main`'e push → `.github/workflows/pages.yml` yalnız `index.html` + `data/` yayınlar (Pages kaynağı = GitHub Actions). `admin/` siteye GİRMEZ.
- Otomasyon: `gunluk.yml` her gün 03:00 TSİ veri commit'i atar → yerelde çalışmadan önce `git pull --rebase`. Yerel zamanlayıcı: `scripts/otomatik_guncelleme_kur.sh`. Ayrıntı: `docs/OTOMASYON.md`.
- Güncelleme tarihleri elle yazılmaz (`pipeline/status.py`). Başarısız işlem son başarılı tarihi değiştirmez.
- Yorum: yalnız Mangrove Reviews (CC BY 4.0); `-m pipeline.reviews [--full|--retry|--summary]`. Kaynak izinleri: `docs/YORUM_KAYNAKLARI.md`. Google/Yelp/Tripadvisor/Foursquare yorumları TOPLANMAZ, SAKLANMAZ. Web sitesi alan adıyla eşleştirme yasak (yanlış eşleşme). Analiz: yerel Ollama `gemma3:4b` (8 GB bellek sınırı).
- Yönetim paneli: `YOKLA_ADMIN.command` ya da `.venv/bin/python admin/server.py` (127.0.0.1:8790).
- Testler: `.venv/bin/python -m unittest tests.test_status tests.test_pipeline tests.test_scraper tests.test_coverage tests.test_reviews tests.test_admin`; `node tests/validate.mjs`; `cd tests && node frontend_v4.mjs <URL> && node update_info.mjs <URL>`.
- Kullanıcı 2026-12-25'te YOKLA için geliştirme, commit, push ve canlı yayın onayını verdi (bütçe 0 TL; ücretli API, sahte veri yok; ALKANTEKS'e dokunulmaz).
- `index.html` tek dosya: aynı anda yalnız bir ajan düzenler. PBF okuyan süreçler `.cache/osm/pbf.lock` kilidini kullanır.
- Açık kararlar: `docs/PROJECT_STATUS.md`.

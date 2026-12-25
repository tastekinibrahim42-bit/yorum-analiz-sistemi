# Proje Durumu — 2026-12-25 (v4.1, canlı)

- Canlı: https://tastekinibrahim42-bit.github.io/yorum-analiz-sistemi/
- Yayınlanan işletme: 521.465 (81 il, 1.001 ilçe, 29 kategori); OSM 209.263, Overture 312.189, elle doğrulanmış 13.
- Gerçek yorum: 35 (Mangrove, 35 işletme); analiz edilen: 32 (3 yorum yalnız puan, metin yok). Yorumu olmayan işletme: 521.430.
- Yorum taraması (V4.1): 521.464 işletme Mangrove'da tarandı (1 kaydın konumu yok); kaynaktaki 29.944 yorumun tamamı okundu. Diğer kaynaklar izinsiz: `docs/YORUM_KAYNAKLARI.md`.
- Kaynak kapsamı (OSM + Overture'daki uygun kayıtların YOKLA'daki oranı): %100.0. Gerçek Türkiye kapsamı: güvenilir payda yok, yüzde verilmez (`docs/KAPSAM_RESMI_ISTATISTIK.md`).
- Otomasyon: `docs/OTOMASYON.md`. Kapsam: `docs/KAPSAM_DENETIMI.md`. Yönetim paneli: `admin/README.md` (`YOKLA_ADMIN.command`).

## Açık kararlar
1. Eşlenmemiş OSM türleri (karar bekliyor): `shop=yes` 863, `amenity=taxi` 1.225, `office=yes` 481, `amenity=social_facility` 299, `amenity=bicycle_rental` 236, `healthcare=yes` 124.
2. `leisure=marina/beach_resort` eşlemesi ticari liman ve halk plajlarını da "Turistik Yer" altına alıyor; daraltılabilir.
3. Kalite raporundaki kayıtlar yalnız raporlandı, değiştirilmedi: kapalı şüphesi 24, adres çelişkisi 1.480, inceleme kuyruğu ~2.900.
4. Lisanslı belediye açık verileri (İzmir, Konya: CC BY 4.0; İBB) ek kaynak olarak eklenebilir; henüz eklenmedi.
5. Kullanıcıların YOKLA üzerinden Mangrove'a yorum yazması: yorum sayısını artırmanın tek izinli yolu. Sunucusuz yapılabilir (npm `mangrove-reviews`); KVKK aydınlatma metni ve kullanıcı kararı gerekir. Yapılmadı.

## Çözülemeyenler
- İzinli ücretsiz kaynaklarda Türkiye geneli puan verisi yok; gerçek yorum sayısı çok düşük (yalnız Mangrove).
- Overture güven < 0,9 kayıtları doğrulanamadığı için dışarıda (1.142.854).
- Türkiye'deki toplam fiziksel tüketici işletmesi için resmî payda yok (TÜİK yerel birim sayısına erişilemedi).

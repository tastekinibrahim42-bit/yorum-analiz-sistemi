# Yol Haritası
1. **Onaylar:** sahte DB satırlarını temizle, push et, cron'u elle çalıştırıp doğrula.
2. **Veri kaynağı kararı:** Google Maps kazıma koşullarını incele; resmî API (Places) veya elle doğrulama seç. Her kayıt için `placeId`, `sourceUrl`, `verifiedAt`.
3. **Şema uyumu:** scraper'ı işletme bazlı kayıt üretecek şekilde yeniden tasarla (ad, adres, puan, sayı, analiz).
4. **Analiz önbelleği:** yorum karması değişmediyse yeniden AI çağırma; Gemini SDK'sı (`google-generativeai`) eskiyor, sağlayıcıdan bağımsız ince katman.
5. **Performans:** Tailwind CDN runtime yerine derlenmiş CSS; yazı tipi alt kümesi.
6. **Arayüz:** müşteri için "işletme aksiyon önerileri" bölümünü gizle/ayır; ham yorumlardan alıntı (izin ve kaynak varsa); 10 px yazıları büyüt; renk kontrastını ölç.
7. **Kapsam:** il/ilçe bazlı işletme ekleme akışı.

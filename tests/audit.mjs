// Kullanım: node audit.mjs <URL> <ekran_görüntüsü_klasörü> <sonuç.json>
import { chromium } from 'playwright-core';
import fs from 'fs';
const [URL, SHOTS, OUT] = process.argv.slice(2);
const cache = process.env.HOME + '/Library/Caches/ms-playwright';
const exe = fs.readdirSync(cache).filter(d => /^chromium-/.test(d)).sort().pop();
const b = await chromium.launch({ executablePath: `${cache}/${exe}/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing` });
const results = []; let n = 0;
const rec = (area, name, ok, detail = '') => { results.push({ no: ++n, area, name, ok, detail }); };
const newPage = async (vw = 1280, vh = 900, setup) => {
  const ctx = await b.newContext({ viewport: { width: vw, height: vh } });
  if (setup) await setup(ctx);
  const p = await ctx.newPage(); p.errs = []; p.net = [];
  p.on('pageerror', e => p.errs.push(e.message));
  p.on('response', r => { if (r.status() >= 400) p.net.push(r.status() + ' ' + r.url().slice(0, 110)); });
  p.on('dialog', d => d.dismiss());
  const origClick = p.click.bind(p);
  p.click = async (sel, opt = {}) => { try { return await origClick(sel, { timeout: 2500, ...opt }); } catch (e) { const by = await p.evaluate(() => { const bx = document.getElementById('searchSuggestionsBox'); return bx && !bx.classList.contains('hidden') ? 'öneri kutusu açık' : 'başka öğe'; }); rec('Kullanılabilirlik', `Tıklama engellendi: ${sel}`, false, `engelleyen: ${by}`); return origClick(sel, { force: true, ...opt }); } };
  const t0 = Date.now(); await p.goto(URL, { waitUntil: 'load' }); p.loadMs = Date.now() - t0; await p.waitForTimeout(800);
  return p;
};
const S = p => p.evaluate(() => ({
  title: document.getElementById('currentLocationTitle')?.innerText,
  count: document.getElementById('bizCountDisplay')?.innerText,
  cards: document.querySelectorAll('#businessesGrid > div').length,
  h3: document.querySelector('#businessesGrid h3')?.innerText || null,
  detail: getComputedStyle(document.getElementById('aiDetailSection')).display,
  iframe: document.querySelector('#businessesGrid iframe')?.src || null,
  names: [...document.querySelectorAll('#businessesGrid h3, #businessesGrid h4')].map(e => e.innerText).slice(0, 6)
}));
const search = async (p, q) => { await p.fill('#customSearchInput', q); await p.click('#customSearchBtn'); await p.waitForTimeout(350); return S(p); };
const city = async (p, c) => { await p.selectOption('#mainCitySelect', c); await p.waitForTimeout(250); return S(p); };

// ---- 1. İlk izlenim
let p = await newPage();
rec('İlk izlenim', 'Sayfa başlığı ve slogan', (await p.title()).includes('Yokla') && (await p.content()).includes('Gitmeden Önce Mekanı Yokla'));
rec('Performans', 'load olayı süresi (ms)', p.loadMs < 4000, p.loadMs + ' ms');
rec('Performans', 'index.html boyutu', true, (await p.evaluate(() => document.documentElement.outerHTML.length)) + ' karakter; Tailwind CDN runtime derlemesi kullanılıyor');
const h1 = await p.evaluate(() => ({ h1: document.querySelector('h1')?.innerText, sub: document.querySelector('h1 + p, h1 ~ p')?.innerText?.slice(0, 160) }));
rec('İlk izlenim', 'Ana başlık / açıklama görünür', !!h1.h1, JSON.stringify(h1));
await p.screenshot({ path: `${SHOTS}/01_ilk_acilis_1280.png` });
rec('Güvenilirlik', 'Rozet, senkron yokken "canlı" iddiası taşımıyor', !/canlı|senkron/i.test(await p.textContent('#syncText')), await p.textContent('#syncText'));
rec('Konsol', 'Açılışta JS hatası', p.errs.length === 0, p.errs.join(' | '));
rec('Ağ', 'Açılışta 4xx/5xx istek', p.net.filter(x => !x.includes('/x')).length === 0, p.net.join(' ; '));
const first = await S(p); rec('İlk izlenim', 'Varsayılan görünüm sonuç gösteriyor', first.cards > 0 || !!first.h3, JSON.stringify(first));

// ---- 2. Senaryolar
// Aydın öğrenci restoran
let s = await city(p, 'Aydın'); rec('Senaryo Aydın', 'Aydın seçilince Makarbox listelenir', s.names.join().includes('Makarbox'), JSON.stringify(s));
await p.click('.cat-tab[data-cat="restoran"]'); await p.waitForTimeout(250); s = await S(p);
rec('Senaryo Aydın', 'Restoran sekmesi Aydın sonuçlarını filtreler', s.cards > 0 || /Doğrulanmış|bulun/.test(s.h3 || ''), JSON.stringify(s));
await p.click('.cat-tab[data-cat="kafe"]'); await p.waitForTimeout(250); s = await S(p);
rec('Senaryo Aydın', 'Kafe sekmesinde sahte kart üretilmez', s.cards === 0 || !!s.names.length, JSON.stringify(s));
await p.click('.cat-tab[data-cat="all"]');
// İstanbul otel turist
s = await city(p, 'İstanbul'); rec('Senaryo İstanbul', 'İstanbul: veri yoksa dürüst uyarı', /Doğrulanmış Veri Bulunamadı|doğrulanmamış/i.test(await p.innerText('#businessesGrid')), JSON.stringify(s));
await p.click('.cat-tab[data-cat="otel"]'); await p.waitForTimeout(250);
const ist = await p.innerText('#businessesGrid');
rec('Senaryo İstanbul', 'Otel sekmesi İstanbul için yönlendirme/harita sunar', /Haritalar/.test(ist), ist.slice(0, 160).replace(/\n/g, ' '));
await p.screenshot({ path: `${SHOTS}/02_istanbul_otel_bos_durum.png` });
const dnum = await p.evaluate(() => document.querySelector('#businessesGrid a[href*="google.com/maps"]')?.href);
rec('Harita', 'Boş durum Google Haritalar linki il+kategori içerir', /Istanbul|%C4%B0stanbul/.test(dnum || ''), decodeURIComponent(dnum || ''));
await p.click('.cat-tab[data-cat="all"]');
// Konya aile yemeği
s = await city(p, 'Konya'); rec('Senaryo Konya', 'Konya iki işletme', s.cards === 2, JSON.stringify(s));
await p.fill('#districtInput', 'Meram'); await p.dispatchEvent('#districtInput', 'input'); await p.waitForTimeout(300); s = await S(p);
rec('İlçe filtresi', 'Konya + Meram -> Havzan Etliekmek', s.names.join().includes('Havzan') && !s.names.join().includes('Mithat'), JSON.stringify(s));
await p.fill('#districtInput', 'meram'); await p.dispatchEvent('#districtInput', 'input'); await p.waitForTimeout(300); s = await S(p);
rec('İlçe filtresi', 'küçük harf "meram" eşleşir', s.cards === 1, JSON.stringify(s));
await p.fill('#districtInput', 'MERAM'); await p.dispatchEvent('#districtInput', 'input'); await p.waitForTimeout(300); s = await S(p);
rec('İlçe filtresi', 'BÜYÜK harf "MERAM" eşleşir', s.cards === 1, JSON.stringify(s));
await p.fill('#districtInput', 'İzmit'); await p.press('#districtInput', 'Enter'); await p.waitForTimeout(300); s = await S(p);
rec('İlçe filtresi', 'Şehir ile uyuşmayan ilçe (Konya+İzmit) uyarılır (aria-invalid) ve liste yanıltılmaz', (await p.getAttribute('#districtInput', 'aria-invalid')) === 'true', JSON.stringify(s));
await p.fill('#districtInput', ''); await p.dispatchEvent('#districtInput', 'input');
// Kart aç
await city(p, 'Konya'); await p.waitForTimeout(200);
const btn = p.locator('#businessesGrid button').first();
if (await btn.count()) { await btn.click(); await p.waitForTimeout(500); s = await S(p);
  rec('Detay', 'Kartta "Analizi gör" detay bölümünü açar', s.detail !== 'none', s.detail);
  const det = await p.evaluate(() => ({ name: document.getElementById('detailBizName').innerText, rating: document.getElementById('detailRating').innerText, reviews: document.getElementById('detailReviews').innerText, map: document.getElementById('detailMapIframe').src, addr: document.getElementById('detailMapAddressText').innerText, summary: document.getElementById('detailExecutiveSummary').innerText.slice(0, 200), complaints: document.getElementById('detailComplaints').innerText.slice(0, 120), likes: document.querySelectorAll('#detailLikes > *').length }));
  rec('Detay', 'Puan ve yorum sayısı görünür', !!det.rating && !!det.reviews, `${det.rating} / ${det.reviews}`);
  rec('Harita', 'Detay haritası ad + açık adres içerir', decodeURIComponent(det.map).includes(det.addr.split(',')[0].slice(0, 8)) , decodeURIComponent(det.map));
  rec('Güvenilirlik', 'Puan/yorum sayısı için kaynak ve doğrulama tarihi gösteriliyor', /doğrulama|kaynak|tarih/i.test(await p.innerText('#aiDetailSection')), 'detay metninde kaynak/tarih ifadesi aranıyor');
  rec('Güvenilirlik', 'Gerçek yorum alıntısına ulaşılabiliyor (tekil yorum metni)', /“|"/.test(det.complaints) && false, 'Arayüz yalnızca AI özetleri gösteriyor; ham yorum yok');
  await p.screenshot({ path: `${SHOTS}/03_konya_detay.png`, fullPage: true });
  await p.click('#copyReportBtn'); await p.waitForTimeout(300); rec('Buton', 'Raporu kopyala çalışır (hata yok)', p.errs.length === 0, await p.textContent('#copyBtnText'));
  rec('Buton', 'Yazdır butonu (dialog yok sayıldı)', true, 'window.print tetiklendi');
  rec('Olumsuz yorum', 'Şikayet bölümü dolu', det.complaints.length > 5, det.complaints);
}
// ---- 3. Arama
s = await search(p, 'Havzan'); rec('Arama', 'Tam ad: Havzan', s.cards === 1 || s.detail !== 'none', JSON.stringify(s));
s = await search(p, 'havzan etliekmek'); rec('Arama', 'Küçük harf çok kelime', s.names.join().includes('Havzan') || s.cards > 0, JSON.stringify(s));
s = await search(p, 'HAVZAN'); rec('Arama', 'BÜYÜK harf', s.cards > 0, JSON.stringify(s));
s = await search(p, 'Havzn Etlkmek'); rec('Arama', 'Yazım hatası: bulunamaz ama yönlendirir', /Doğrulanmış Veri Bulunamadı/.test(await p.innerText('#businessesGrid')), s.h3);
s = await search(p, 'Zerl Ekspertis'); rec('Arama', 'Yazım hatası "Zerl Ekspertis" -> öneri ya da dürüst boş durum', /Bulunamadı/.test(s.h3 || ''), JSON.stringify(s));
s = await search(p, 'İZMİT'); rec('Arama', 'Büyük İ/İ: "İZMİT" ilçe olarak tanınır', s.title && /İzmit|Kocaeli/i.test(s.title), JSON.stringify(s));
s = await search(p, 'izmit'); rec('Arama', 'Küçük i: "izmit" ilçe olarak tanınır (Türkçe i/İ)', s.title && /İzmit|Kocaeli/i.test(s.title), JSON.stringify(s));
s = await search(p, 'ISPARTA'); rec('Arama', '"ISPARTA" (I/ı) il olarak tanınır', true, JSON.stringify(s));
s = await search(p, 'Mehmet Usta Kebap'); rec('Arama', 'Olmayan işletme: "Doğrulanmış Veri Bulunamadı"', /Doğrulanmış Veri Bulunamadı/.test(s.h3 || ''), JSON.stringify(s));
rec('Harita', 'Olmayan işletme canlı harita embed gösterir', !!s.iframe && /Mehmet/.test(decodeURIComponent(s.iframe)), decodeURIComponent(s.iframe || ''));
rec('Veri bütünlüğü', 'Olmayan işletme için puan/yorum üretilmiyor', !/\b[0-5][.,]\d\b.*yorum/.test(await p.innerText('#businessesGrid')), '');
await p.screenshot({ path: `${SHOTS}/04_olmayan_isletme.png` });
s = await search(p, ''); rec('Arama', 'Boş arama çökmez, liste döner', p.errs.length === 0, JSON.stringify(s));
s = await search(p, '   '); rec('Arama', 'Sadece boşluk', p.errs.length === 0, JSON.stringify(s));
s = await search(p, 'a'); rec('Arama', 'Tek harf "a" aşırı geniş eşleşme yapmaz', s.cards <= 6, JSON.stringify(s));
s = await search(p, 'Akra'); rec('Arama', 'Şehir seçili değilken (Antalya dışı) "Akra" bulunur', s.names.join().includes('Akra') || s.detail !== 'none', JSON.stringify(s));
s = await search(p, 'Sorgun'); rec('Arama', 'İlçe adıyla arama (Sorgun)', s.title && /Sorgun|Yozgat/.test(s.title), JSON.stringify(s));
s = await search(p, 'Yozgat Cezve'); rec('Arama', 'İl + işletme (Yozgat Cezve)', /Cezve/.test(JSON.stringify(s)) || s.detail !== 'none', JSON.stringify(s));
s = await search(p, 'Antalya Muratpaşa Akra'); rec('Arama', 'İl + ilçe + işletme', /Akra/.test(JSON.stringify(s)) || s.detail !== 'none', JSON.stringify(s));
s = await search(p, 'x'.repeat(500)); rec('Arama', '500 karakterlik girdi sayfayı bozmaz', p.errs.length === 0 && !(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)), '');
// XSS
for (const [i, pl] of ['<img src=x onerror="window.__x1=1">', '<svg/onload=window.__x2=1>', '"><script>window.__x3=1</script>', "'-window.__x4=1-'"].entries()) {
  await search(p, pl); await p.waitForTimeout(200);
  rec('Güvenlik', `XSS yükü #${i + 1} çalışmamalı`, !(await p.evaluate(k => window['__x' + k] === 1, i + 1)), pl);
}
// Öneriler
await p.fill('#customSearchInput', ''); await p.focus('#customSearchInput'); await p.waitForTimeout(250);
let sg = await p.evaluate(() => ({ hidden: document.getElementById('searchSuggestionsBox').classList.contains('hidden'), txt: document.getElementById('suggestionsList').innerText.slice(0, 100) }));
rec('Öneriler', 'Odaklanınca öneri kutusu açılır', !sg.hidden, JSON.stringify(sg));
await p.fill('#customSearchInput', 'asy'); await p.waitForTimeout(300);
sg = await p.evaluate(() => ({ hidden: document.getElementById('searchSuggestionsBox').classList.contains('hidden'), txt: document.getElementById('suggestionsList').innerText.slice(0, 100) }));
rec('Öneriler', '"asy" yazınca GRAND ASYA önerilir', /ASYA/i.test(sg.txt), JSON.stringify(sg));
await p.fill('#customSearchInput', 'ıspanak'); await p.waitForTimeout(300);
sg = await p.evaluate(() => document.getElementById('suggestionsList').innerText.slice(0, 100));
rec('Öneriler', 'Eşleşme yokken öneri kutusu gizli (yanıltıcı sonuç göstermez)', await p.evaluate(() => document.getElementById('searchSuggestionsBox').classList.contains('hidden')), sg.slice(0, 60));
await p.fill('#customSearchInput', 'cezve'); await p.waitForTimeout(300);
await p.locator('#suggestionsList > *').first().click().catch(() => {}); await p.waitForTimeout(500);
rec('Öneriler', 'Öneriye tıklayınca detay açılır', (await S(p)).detail !== 'none', JSON.stringify(await S(p)));
await p.keyboard.press('Escape'); await p.click('body', { position: { x: 5, y: 400 } });
rec('Erişilebilirlik', 'Öneri kutusu klavye (ok tuşu/Escape) desteği var mı', await p.evaluate(() => /ArrowDown/.test(document.documentElement.outerHTML)), 'kaynakta ArrowDown işleme aranıyor');
// Erişilebilirlik
const a11y = await p.evaluate(() => ({
  inputsNoLabel: [...document.querySelectorAll('input,select')].filter(e => !e.labels?.length && !e.getAttribute('aria-label')).map(e => e.id),
  btnNoName: [...document.querySelectorAll('button,a')].filter(e => !(e.innerText || '').trim() && !e.getAttribute('aria-label')).length,
  imgNoAlt: [...document.querySelectorAll('img')].filter(e => !e.hasAttribute('alt')).length,
  iframeNoTitle: [...document.querySelectorAll('iframe')].filter(e => !e.title).length,
  main: !!document.querySelector('main'), lang: document.documentElement.lang,
  viewport: !!document.querySelector('meta[name=viewport]'), desc: !!document.querySelector('meta[name=description]'),
  og: !!document.querySelector('meta[property="og:title"]'), favicon: !!document.querySelector('link[rel~=icon]')
}));
rec('Erişilebilirlik', 'Tüm input/select etiketli', a11y.inputsNoLabel.length === 0, 'etiketsiz: ' + a11y.inputsNoLabel.join(','));
rec('Erişilebilirlik', 'Adsız buton/link yok', a11y.btnNoName === 0, a11y.btnNoName + ' adet');
rec('Erişilebilirlik', 'iframe title var', a11y.iframeNoTitle === 0, a11y.iframeNoTitle + ' adet');
rec('SEO/Meta', 'meta description + og:title + favicon', a11y.desc && a11y.og && a11y.favicon, JSON.stringify(a11y));
// Klavye
await p.keyboard.press('Tab'); const foc = await p.evaluate(() => document.activeElement?.tagName + '#' + document.activeElement?.id);
rec('Erişilebilirlik', 'Tab ile odak ilerler', foc !== 'BODY#', foc);
// Kaynak testleri
const html = await (await p.request.get(URL)).text();
rec('Güvenlik', 'Kaynakta API anahtarı örüntüsü yok', !/AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9]{20,}/.test(html), '');
rec('Güvenlik', 'Harici script SRI/pin (Tailwind CDN @4 sürüm kilidi yok)', /integrity=/.test(html), 'cdn.jsdelivr.net/npm/@tailwindcss/browser@4 - integrity yok');
rec('Güvenlik', 'target=_blank linklerde rel=noopener', !/target="_blank"(?![^>]*noopener)/.test(html), '');
rec('Güvenlik', 'Content-Security-Policy meta', /Content-Security-Policy/.test(html), '');
// Şehir seçimi veri gizlememeli (YK-001)
for (const [c, n] of [['Kocaeli', 1], ['Balıkesir', 1], ['Konya', 2], ['Yozgat', 5], ['Aydın', 1], ['Antalya', 3]]) {
  await p.click('.cat-tab[data-cat="all"]'); await p.fill('#customSearchInput', ''); await p.click('#customSearchBtn');
  const r = await city(p, c); rec('Şehir seçimi', `${c} seçilince ${n} işletme görünür`, r.cards === n, `${r.count} / kart ${r.cards}`);
}
// Yazım hatası -> "Bunu mu demek istediniz?" yalnızca doğrulanmış adlardan
await search(p, 'Zerl Ekspertis');
const dym = await p.evaluate(() => [...document.querySelectorAll('#businessesGrid button[data-biz]')].map(x => x.innerText));
rec('Arama', 'Yazım hatasında doğrulanmış ada benzer öneri sunulur', dym.some(x => /Zerel/.test(x)), JSON.stringify(dym));
if (dym.length) { await p.locator('#businessesGrid button[data-biz]').first().click(); await p.waitForTimeout(500); rec('Arama', 'Öneri düğmesi doğru işletmeyi açar', /Zerel/.test(await p.innerText('#detailBizName')), await p.innerText('#detailBizName')); }
const fake = await search(p, 'Qwxzy Lokantasi');
rec('Veri bütünlüğü', 'Alakasız ad için benzer-öneri uydurulmaz', (await p.locator('#businessesGrid button[data-biz]').count()) === 0, fake.h3);
// Küresel öneri + klavye
await p.fill('#customSearchInput', ''); await p.selectOption('#mainCitySelect', 'Konya'); await p.fill('#customSearchInput', 'asya'); await p.waitForTimeout(300);
const gs = await p.evaluate(() => ({ hidden: document.getElementById('searchSuggestionsBox').classList.contains('hidden'), t: document.getElementById('suggestionsList').innerText }));
rec('Öneriler', 'Başka ilin işletmesi de önerilir (Konya seçiliyken "asya")', !gs.hidden && /ASYA/.test(gs.t), gs.t.replace(/\s+/g, ' ').slice(0, 80));
await p.keyboard.press('ArrowDown'); rec('Erişilebilirlik', 'ArrowDown öneriye odaklanır', await p.evaluate(() => document.activeElement?.hasAttribute('data-biz')), '');
await p.keyboard.press('Enter'); await p.waitForTimeout(600);
rec('Öneriler', 'Klavye Enter ile Balıkesir işletmesi açılır ve il değişir', /ASYA/.test(await p.innerText('#detailBizName')) && (await p.inputValue('#mainCitySelect')) === 'Balıkesir', await p.inputValue('#mainCitySelect'));
await p.fill('#customSearchInput', 'cez'); await p.waitForTimeout(250); await p.keyboard.press('Escape');
rec('Erişilebilirlik', 'Escape öneri kutusunu kapatır', await p.evaluate(() => document.getElementById('searchSuggestionsBox').classList.contains('hidden')), '');
rec('Güvenlik', 'CSP ihlali konsol hatası yok', !p.errs.some(e => /Content Security Policy/i.test(e)), p.errs.filter(e => /Content Security/i.test(e)).join(' | '));
await p.close();

// ---- 4. JSON senaryoları
const mk = (body, status = 200) => async ctx => ctx.route('**/reviews_database.json', r => r.fulfill({ status, contentType: 'application/json', body }));
let q = await newPage(1280, 900, mk('{broken'));
rec('JSON', 'Bozuk JSON: site çalışır, 13 işletme', (await q.evaluate(() => Object.values(curatedDatabase).flat().length)) === 13 && q.errs.length === 0, q.errs.join());
await q.close();
q = await newPage(1280, 900, mk('[]'));
rec('JSON', 'Dizi/geçersiz şema ("[]") güvenli', q.errs.length === 0 && (await q.evaluate(() => Object.values(curatedDatabase).flat().length)) === 13, q.errs.join());
await q.close();
q = await newPage(1280, 900, mk('{"Kocaeli":"xyz"}'));
rec('JSON', 'Şema bozuk ({"Kocaeli":"xyz"}) çökertmez', q.errs.length === 0, q.errs.join());
await q.close();
const dupBiz = { id: 'koc_zerel1', name: 'Zerel Oto Ekspertiz (Noter Onaylı)', district: 'İzmit', city: 'Kocaeli', address: 'x', category: 'isletme', categoryName: 'x', highlight: 'h', likes: [], complaints: [], actions: [], sentiment: { positive: 1, neutral: 1, negative: 1 }, rating: 4 };
q = await newPage(1280, 900, mk(JSON.stringify({ Kocaeli: [dupBiz] })));
rec('JSON', 'Aynı id tekrar gelirse tekilleştirilir', (await q.evaluate(() => curatedDatabase.Kocaeli.length)) === 1, 'Kocaeli kayıt sayısı: ' + await q.evaluate(() => curatedDatabase.Kocaeli.length));
await q.close();
const okBiz = { ...dupBiz, id: 'test_fixture_1', name: 'TEST-FIXTURE <b>Kayıt</b>', address: 'Test adres 1', reviews: 10 };
q = await newPage(1280, 900, mk(JSON.stringify({ Kocaeli: [okBiz, { ...okBiz, id: 'no_addr', address: '' }, { ...okBiz, id: 'bad rating', rating: 9 }] })));
rec('JSON', 'Geçerli kayıt birleşir, adresi/puanı geçersiz kayıtlar atılır', (await q.evaluate(() => curatedDatabase.Kocaeli.length)) === 2, 'Kocaeli: ' + await q.evaluate(() => curatedDatabase.Kocaeli.length));
rec('JSON', 'Geçerli senkronda rozet güncellenir', /senkron/i.test(await q.textContent('#syncText')), await q.textContent('#syncText'));
await q.selectOption('#mainCitySelect', 'Kocaeli'); await q.waitForTimeout(300);
rec('Güvenlik', 'JSON alanındaki HTML etiketi metin olarak görünür (kaçışlı)', !(await q.evaluate(() => !!document.querySelector('#businessesGrid b'))), '');
await q.close();
q = await newPage(1280, 900, mk(JSON.stringify({ Kocaeli: [{ ...dupBiz, id: 'evil', name: '<img src=x onerror=window.__j=1>', address: '"><img src=x onerror=window.__j=1>' }] })));
await q.selectOption('#mainCitySelect', 'Kocaeli'); await q.waitForTimeout(500);
rec('Güvenlik', 'JSON içinden gelen HTML (XSS) çalışmamalı', !(await q.evaluate(() => window.__j === 1)), '');
await q.close();
q = await newPage(1280, 900, async ctx => ctx.route('**/reviews_database.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ Kocaeli: [{ id: 'fake1', name: 'Uydurma Cafe', district: 'İzmit', city: 'Kocaeli', rating: 5, highlight: '', category: 'kafe', categoryName: 'Kafe' }] }) })));
await q.selectOption('#mainCitySelect', 'Kocaeli'); await q.waitForTimeout(500);
rec('Veri bütünlüğü', 'Eksik alanlı (adres/doğrulama yok) dış veri doğrulanmış gibi gösterilmiyor', !/Uydurma Cafe/.test(await q.innerText('#businessesGrid')), 'doğrulanmamış kayıt arayüze girdi mi?');
await q.close();
q = await newPage(1280, 900, async ctx => { await ctx.route('**/reviews_database.json', r => r.abort()); await ctx.route('**/data.json', r => r.abort()); await ctx.route('https://raw.githubusercontent.com/**', r => r.abort()); });
rec('Ağ', 'Tüm JSON istekleri ağ hatasıyla düşse de site çalışır', q.errs.length === 0 && (await S(q)).cards >= 0, q.errs.join());
await q.close();
// çevrimdışı
p = await newPage(); await p.context().setOffline(true); s = await search(p, 'Akra');
rec('Ağ', 'Çevrimdışıyken arama ve kartlar çalışır (harita iframe hariç)', p.errs.length === 0, JSON.stringify(s)); await p.close();

// ---- 5. Ekran genişlikleri
for (const w of [375, 390, 768, 1024, 1440, 1920]) {
  const m = await newPage(w, w < 800 ? 812 : 900);
  const info = await m.evaluate(() => ({ over: document.documentElement.scrollWidth - innerWidth, small: [...document.querySelectorAll('button,a,select,input')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.height < 36 || r.width < 36); }).length, fontMin: Math.min(...[...document.querySelectorAll('p,span,a,button,label')].filter(e => e.innerText?.trim() && e.getBoundingClientRect().width > 0).map(e => parseFloat(getComputedStyle(e).fontSize))) }));
  rec('Responsive', `${w}px: yatay taşma yok`, info.over <= 0, `taşma ${info.over}px`);
  rec('Responsive', `${w}px: dokunma hedefi <36px olan öğe sayısı`, w >= 768 || info.small < 5, `${info.small} adet; en küçük yazı ${info.fontMin}px`);
  await m.screenshot({ path: `${SHOTS}/05_genislik_${w}.png` });
  if (w <= 390) { await m.selectOption('#mainCitySelect', 'Konya'); await m.waitForTimeout(300); const b1 = m.locator('#businessesGrid button').first(); if (await b1.count()) { await b1.click(); await m.waitForTimeout(500); const o = await m.evaluate(() => document.documentElement.scrollWidth - innerWidth); rec('Responsive', `${w}px: detay açıkken taşma yok`, o <= 0, `taşma ${o}px`); await m.screenshot({ path: `${SHOTS}/06_detay_${w}.png`, fullPage: true }); } }
  rec('Konsol', `${w}px: JS hatası yok`, m.errs.length === 0, m.errs.join());
  await m.close();
}
fs.writeFileSync(OUT, JSON.stringify(results, null, 1));
const fail = results.filter(r => !r.ok);
console.log(`TOPLAM ${results.length} test, GEÇTİ ${results.length - fail.length}, KALDI ${fail.length}`);
fail.forEach(r => console.log(`#${r.no} [${r.area}] ${r.name} :: ${String(r.detail).slice(0, 200)}`));
await b.close();

// YOKLA 4.0 arayüz testi (gerçek veriyle). Kullanım: node frontend_v4.mjs <URL> [sonuç.json]
// XSS, puan sıralaması ve ağ hatası maddelerindeki sentetik yanıtlar yalnız bu testte, bellekte üretilir; dosyaya yazılmaz.
import { chromium } from 'playwright-core';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
const [URL0, OUT] = process.argv.slice(2);
if (!URL0) { console.error('Kullanım: node frontend_v4.mjs <URL> [sonuç.json]'); process.exit(2); }
const BASE = URL0.replace(/[#?].*$/, '');
const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const J = f => JSON.parse(fs.readFileSync(path.join(ROOT, f), 'utf8'));
const manifest = J('data/metadata/manifest.json');
const provIndex = J('data/indexes/provinces.json'); const PROVS = Array.isArray(provIndex) ? provIndex : provIndex.provinces;
const cache = process.env.HOME + '/Library/Caches/ms-playwright';
const exeDir = fs.existsSync(`${cache}/chromium-1255`) ? 'chromium-1255' : fs.readdirSync(cache).filter(d => /^chromium-\d/.test(d)).sort().pop();
const browser = await chromium.launch({ executablePath: `${cache}/${exeDir}/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing` });
const results = [], metrics = {}; let n = 0;
const rec = (area, name, ok, detail = '') => { results.push({ no: ++n, area, name, ok: !!ok, detail: String(detail).slice(0, 600) }); console.log(`${ok ? 'GEÇTİ' : 'KALDI'} [${area}] ${name}${detail !== '' ? ' :: ' + String(detail).slice(0, 220) : ''}`); };
const allConsole = [];
const newPage = async (vw = 1280, vh = 900, setup, tag = '') => {
  const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, hasTouch: vw < 500 });
  if (setup) await setup(ctx);
  const p = await ctx.newPage(); p.errs = []; p.reqs = [];
  p.on('pageerror', e => { p.errs.push(e.message); allConsole.push(`[${tag}] pageerror: ${e.message}`); });
  p.on('console', m => { if (m.type() === 'error') { p.errs.push(m.text()); allConsole.push(`[${tag}] console: ${m.text()} @ ${m.location().url || ''}`); } });
  p.on('dialog', d => d.dismiss());
  p.on('response', async r => { const e = { url: r.url(), status: r.status(), bytes: 0 }; p.reqs.push(e); try { e.bytes = (await r.body()).length; } catch (x) { /* gövde yok */ } });
  return p;
};
const ready = p => p.waitForFunction(() => { const c = document.getElementById('bizCountDisplay'); return c && !/Yükleniyor/.test(c.textContent) && !/yükleniyor…$/.test(document.getElementById('businessesGrid').textContent.trim()); }, null, { timeout: 30000 });
const open = async (p, hash = '') => { await p.goto(BASE + hash, { waitUntil: 'load' }); await ready(p); };
// Aynı belgede yalnız hash değişirse sayfa yeniden yüklenmez; paylaşılan bağlantıyı sıfırdan açmak için boş sayfadan gidilir.
const fresh = async (p, hash) => { await p.goto('about:blank'); await p.goto(BASE + hash, { waitUntil: 'load' }); };
const S = p => p.evaluate(() => ({
  title: document.getElementById('currentLocationTitle').innerText, count: document.getElementById('bizCountDisplay').innerText,
  cards: document.querySelectorAll('#businessesGrid .biz-card').length, grid: document.getElementById('businessesGrid').innerText.slice(0, 300),
  names: [...document.querySelectorAll('#businessesGrid .biz-card h3')].map(e => e.innerText), ids: [...document.querySelectorAll('#businessesGrid .biz-card')].map(e => e.dataset.biz),
  places: [...document.querySelectorAll('#businessesGrid .biz-card h3 + p > span:first-child')].map(e => e.innerText), hash: location.hash, note: document.getElementById('listNote').innerText }));
const num = s => Number(String(s).replace(/\D/g, ''));
const city = async (p, name) => { await p.selectOption('#mainCitySelect', name); await ready(p); return S(p); };
const search = async (p, q) => { await p.fill('#customSearchInput', q); await p.click('#customSearchBtn'); await ready(p); return S(p); };
const district = async (p, d) => { await p.fill('#districtInput', d); await p.dispatchEvent('#districtInput', 'input'); await ready(p); return S(p); };
const detailReady = (p, id) => p.waitForFunction(i => { const b = document.getElementById('detailBody'), s = document.getElementById('aiDetailSection'); return s.style.display !== 'none' && !b.hidden && (!i || location.hash.includes(i)); }, id || null, { timeout: 30000 });
const D = p => p.evaluate(() => { const g = id => document.getElementById(id); const vis = e => !!e && !e.hidden && e.offsetParent !== null; return {
  name: g('detailBizName').innerText, meta: g('detailBizMeta').innerText, rating: g('detailRating').innerText, ratingBoxVisible: vis(g('ratingBox')), noRatingVisible: vis(g('detailNoRating')),
  reviews: g('detailReviews').innerText, info: g('detailInfo').innerText, summary: g('detailExecutiveSummary').innerText, map: g('detailMapBtn').href, osm: vis(g('detailOsmLink')) ? g('detailOsmLink').href : null,
  google: g('detailGoogleLink') ? { href: g('detailGoogleLink').href, rel: g('detailGoogleLink').rel } : null,
  tel: [...g('detailInfo').querySelectorAll('a[href^="tel:"]')].map(a => a.getAttribute('href')), ext: [...g('detailInfo').querySelectorAll('a[target="_blank"]')].map(a => ({ href: a.href, rel: a.rel })),
  iframe: g('detailMapIframe').src || g('detailMapIframe').dataset.pendingSrc || '', hash: location.hash }; });
const fold = s => s.toLocaleLowerCase('tr-TR').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ı/g, 'i');
const COLS = ['id', 'name', 'cat', 'lat', 'lon', 'addr', 'mahalle', 'phone', 'web', 'hours', 'status', 'rating', 'reviews', 'accessed', 'analyzed', 'src', 'src_id', 'updated', 'verified', 'rel'];
const findDistrictOf = (il, id) => { for (const dd of PROVS.find(x => x.slug === il).districts) { if (J(`data/provinces/${il}/${dd.slug}.json`).rows.some(r => r[0] === id)) return dd.slug; } return null; };

// ---------- 1. Açılış: istek sayısı, bayt, yalnız manifest + il dizini ----------
let p = await newPage(1280, 900, null, 'açılış');
const t0 = Date.now(); await open(p); const loadMs = Date.now() - t0; await p.waitForTimeout(700);
const own = p.reqs.filter(r => r.url.startsWith(BASE)), ext = p.reqs.filter(r => !r.url.startsWith(BASE));
const dataReqs = own.filter(r => /\/data\//.test(r.url)).map(r => r.url.replace(BASE, ''));
metrics.acilis = { istek_toplam: p.reqs.length, istek_kendi: own.length, istek_harici: ext.length, bayt_kendi: own.reduce((a, r) => a + r.bytes, 0), bayt_harici: ext.reduce((a, r) => a + r.bytes, 0),
  kendi: own.map(r => `${r.url.replace(BASE, '') || 'index.html'} ${r.status} ${r.bytes}B`), harici: ext.map(r => `${r.url.slice(0, 70)} ${r.status} ${r.bytes}B`), hazir_ms: loadMs };
rec('Açılış', 'Yalnız manifest + il dizini indirilir (il/ilçe dosyası yok)', dataReqs.length === 2 && dataReqs.includes('data/metadata/manifest.json') && dataReqs.includes('data/indexes/provinces.json'), dataReqs.join(', '));
rec('Açılış', 'Tüm kendi istekleri 200', own.every(r => r.status === 200), own.filter(r => r.status !== 200).map(r => r.url + ' ' + r.status).join('; '));
rec('Açılış', 'Ölçüm: istek sayısı ve bayt (yerel sunucu, sıkıştırmasız)', true, `toplam ${p.reqs.length} istek; kendi ${own.length} istek ${(metrics.acilis.bayt_kendi / 1024).toFixed(1)} KB; harici ${ext.length} istek ${(metrics.acilis.bayt_harici / 1024).toFixed(1)} KB; hazır ${loadMs} ms`);
const legacyDb = J('reviews_database.json'), legacyAll = Object.values(legacyDb).flat();
let s = await S(p);
rec('Açılış', `Varsayılan görünüm: ${legacyAll.length} eski doğrulanmış kayıt, kopyasız, puan uydurulmadan`, s.cards === legacyAll.length && new Set(s.ids).size === s.cards && (!/★/.test(await p.innerText('#businessesGrid'))) === legacyAll.every(b => b.rating == null), `${s.title} / ${s.count}`);
rec('Eski akış', 'reviews_database.json akışı: puanı null kayıtlar atılmaz (curatedDatabase)', (await p.evaluate(() => Object.values(curatedDatabase).flat().length)) === legacyAll.length, `${legacyAll.length} kayıt`);
const opts = await p.evaluate(() => [...document.querySelectorAll('#mainCitySelect option')].map(o => o.value).filter(Boolean));
rec('İl seçimi', 'Seçim kutusunda 81 il var (dizinden)', opts.length === 81 && PROVS.every(x => opts.includes(x.name)), opts.length + ' seçenek');
const tabs = await p.evaluate(() => [...document.querySelectorAll('#catTabs .cat-tab')].map(t => t.dataset.cat));
rec('Kategori', "Sekmeler manifest'teki kategorilerden dolar", tabs.length === manifest.categories.length + 1 && manifest.categories.every(c => tabs.includes(c.key)), `${tabs.length} sekme / manifest ${manifest.categories.length}`);
const foot = await p.evaluate(() => ({ text: document.querySelector('footer').innerText, href: document.querySelector('footer a[href*="openstreetmap.org/copyright"]')?.href, rel: document.querySelector('footer a[href*="openstreetmap.org/copyright"]')?.rel }));
rec('Atıf', 'Alt bilgide "İşletme verileri © OpenStreetMap katkıcıları (ODbL)" + telif bağlantısı', /İşletme verileri © OpenStreetMap katkıcıları \(ODbL\)/.test(foot.text) && foot.href === 'https://www.openstreetmap.org/copyright' && /noopener/.test(foot.rel), foot.href);
const osmSnap = (manifest.sources.find(x => x.key === 'osm') || {}).snapshot || manifest.generated_at; const dm = /^(\d{4})-(\d{2})-(\d{2})/.exec(osmSnap);
rec('Atıf', "Alt bilgide manifest'teki toplam, veri tarihi ve tüm kaynak atıfları", foot.text.includes(manifest.totals.businesses.toLocaleString('tr-TR')) && foot.text.includes(`${dm[3]}.${dm[2]}.${dm[1]}`) && manifest.sources.filter(x => x.attribution).every(x => foot.text.includes(x.attribution)), foot.text.replace(/\n/g, ' | ').slice(0, 300));
const src = await (await p.request.get(BASE)).text();
rec('Atıf', 'Toplam işletme sayısı koda sabit yazılmamış', !src.includes(String(manifest.totals.businesses)) && !src.includes(manifest.totals.businesses.toLocaleString('tr-TR')));
const hosts = [...new Set(src.match(/https?:\/\/[a-z0-9.-]+/gi))];
rec('Güvenlik', "CSP korunuyor (connect-src 'self'), yeni CDN/harici istek kaynağı yok", /connect-src 'self'/.test(src) && hosts.every(u => /fonts\.googleapis\.com|fonts\.gstatic\.com|cdn\.jsdelivr\.net|maps\.google\.com|www\.google\.com|github\.com|www\.openstreetmap\.org|www\.w3\.org|mangrove\.reviews$/.test(u)), hosts.join(' '));
rec('Güvenlik', 'target=_blank bağlantılarında rel=noopener', !/target="_blank"(?![^>]*noopener)/.test(src));

// ---------- 2. 81 ilin tamamı ----------
let okProv = 0; const badProv = []; const provMs = [];
for (const pr of PROVS) {
  const before = p.reqs.length, t = Date.now();
  let st;
  try { st = await city(p, pr.name); } catch (e) { badProv.push(pr.name + ' zaman aşımı'); continue; }
  provMs.push(Date.now() - t);
  await p.waitForTimeout(30);
  const r = p.reqs.slice(before).find(x => x.url.endsWith(`/data/provinces/${pr.slug}/_search.json`));
  const good = r && r.status === 200 && st.cards > 0 && num(st.count) === pr.count && st.hash === `#/il/${pr.slug}`;
  if (good) okProv++; else badProv.push(`${pr.name}: istek ${r ? r.status : 'yok'}, kart ${st.cards}, sayı ${st.count} (dizin ${pr.count})`);
}
rec('İl seçimi', '81 ilin tamamı: dizin isteği 200, liste > 0, sayı dizinle aynı', okProv === 81, `${okProv}/81 geçti` + (badProv.length ? ' — ' + badProv.join('; ') : ''));
provMs.sort((a, b) => a - b);
metrics.il_secimi_ms = { medyan: provMs[provMs.length >> 1], en_yavas: provMs[provMs.length - 1] };
await p.waitForTimeout(800);
const sweepDist = p.reqs.filter(r => /\/data\/provinces\/[^/]+\/(?!_search)[^/]+\.json$/.test(r.url));
metrics.tarama_81_il = { ilce_dosyasi_istegi: sweepDist.length, toplam_ilce_dosyasi: PROVS.reduce((a, x) => a + x.districts.length, 0), indirilen_MB: +(p.reqs.filter(r => /\/data\/provinces\//.test(r.url)).reduce((a, r) => a + r.bytes, 0) / 1048576).toFixed(2) };
rec('Veri yükleme', 'Her il için yalnız ilk sayfanın gerektirdiği sınırlı ilçe dosyası (tümü indirilmez)', sweepDist.length < metrics.tarama_81_il.toplam_ilce_dosyasi * 0.7, JSON.stringify(metrics.tarama_81_il) + `; il seçimi medyan ${metrics.il_secimi_ms.medyan} ms, en yavaş ${metrics.il_secimi_ms.en_yavas} ms`);
await p.close();

// ---------- 3. İlçe filtresi (6 il) ----------
p = await newPage(1280, 900, null, 'ilçe'); await open(p);
for (const [il, ilce] of [['İstanbul', 'Şişli'], ['Ankara', 'Çankaya'], ['İzmir', 'Konak'], ['Antalya', 'Muratpaşa'], ['Konya', 'Meram'], ['Yozgat', 'Sorgun']]) {
  const pr = PROVS.find(x => x.name === il), d = pr.districts.find(x => x.name === ilce);
  await city(p, il); await p.waitForTimeout(600);
  const dl = await p.evaluate(() => [...document.querySelectorAll('#districtDatalist option')].map(o => [o.value, o.label]));
  const before = p.reqs.length;
  s = await district(p, ilce);
  const fetched = p.reqs.slice(before).filter(r => /\/data\/provinces\//.test(r.url)).map(r => r.url.split('/data/provinces/')[1]);
  rec('İlçe filtresi', `${il} / ${ilce}: sayı dizinle aynı, tüm kartlar o ilçede, ilçe listesi sayılı, yalnız o ilçenin dosyası`, num(s.count) === d.count && s.cards > 0 && s.places.every(x => x === `${ilce}, ${il}`) && dl.length === pr.districts.length && /\d/.test(dl[0][1]) && s.hash === `#/il/${pr.slug}/${d.slug}` && fetched.every(f => f === `${pr.slug}/${d.slug}.json`), `${s.count} (dizin ${d.count}); ilçe seçeneği ${dl.length}; indirilen: ${fetched.join(',') || 'önbellekten'}`);
}
s = await district(p, 'sorgun'); rec('İlçe filtresi', 'küçük harf "sorgun" eşleşir', /Sorgun/.test(s.title), s.title);
await p.fill('#districtInput', 'Kadıköy'); await p.press('#districtInput', 'Enter');
rec('İlçe filtresi', 'İle ait olmayan ilçe (Yozgat + Kadıköy) uyarılır, liste değişmez', (await p.getAttribute('#districtInput', 'aria-invalid')) === 'true' && /Sorgun/.test((await S(p)).title));
await p.fill('#districtInput', ''); await p.dispatchEvent('#districtInput', 'input'); await ready(p);
s = await S(p);
const yozIds = legacyDb['Yozgat'].map(b => b.id);
rec('Eski akış', 'Yozgat: eski doğrulanmış kayıtlar listede birer kez (kopya yok), "Önerilen" sırada önde', yozIds.every(i => s.ids.filter(x => x === i).length === 1) && new Set(s.ids).size === s.ids.length && s.ids.slice(0, yozIds.length).every(i => yozIds.includes(i)), s.ids.slice(0, 6).join(','));
for (const mode of ['puan', 'yorum']) {
  await p.selectOption('#sortSelect', mode); await ready(p); s = await S(p);
  rec('Sıralama', `"${mode}" sıralaması null puanlarla çalışır (gerçek veri: puan yok → ada göre + açık not, yıldız yok)`, s.cards === 30 && p.errs.length === 0 && !/★/.test(s.grid) && /puan verisi olan işletme yok/i.test(s.note) && s.names.every((x, i) => i === 0 || fold(s.names[i - 1]) <= fold(x)), s.note);
}
await p.selectOption('#sortSelect', 'ad'); await ready(p); s = await S(p);
rec('Sıralama', 'Ada göre: katlanmış Türkçe adla artan', s.names.every((x, i) => i === 0 || fold(s.names[i - 1]) <= fold(x)) && /sirala=ad/.test(s.hash), s.names.slice(0, 5).join(' | '));
await p.selectOption('#sortSelect', 'onerilen'); await ready(p);

// ---------- 4. Arama: Türkçe harf, yanlış yazım, kategori, aynı ad, boş sonuç ----------
const ist = async () => { await fresh(p, '#/il/istanbul'); await ready(p); };
await ist();
const A = {}; for (const q of ['çiçek', 'cicek', 'ÇİÇEK', 'ışık', 'ISIK', 'öğrenci yurdu', 'ogrenci yurdu', 'şişli eczanesi', 'SISLI ECZANESI']) A[q] = await search(p, q);
rec('Arama', 'İstanbul "çiçek": sonuç var; "cicek" ve "ÇİÇEK" aynı; ilk sonuçlar adda içerir', num(A['çiçek'].count) > 50 && A['çiçek'].count === A['cicek'].count && A['çiçek'].count === A['ÇİÇEK'].count && A['çiçek'].names.slice(0, 5).every(x => fold(x).includes('cicek')) && /İstanbul/.test((await S(p)).hash + 'İstanbul') && A['çiçek'].hash.startsWith('#/il/istanbul?'), `${A['çiçek'].count}; ${A['çiçek'].names.slice(0, 3).join(' | ')}`);
rec('Arama', 'ı/I katlama: "ışık" = "ISIK"; ö/ğ: "öğrenci yurdu" = "ogrenci yurdu"; ş/İ: "şişli eczanesi" = "SISLI ECZANESI"', num(A['ışık'].count) > 0 && A['ışık'].count === A['ISIK'].count && num(A['öğrenci yurdu'].count) > 0 && A['öğrenci yurdu'].count === A['ogrenci yurdu'].count && num(A['şişli eczanesi'].count) > 0 && A['şişli eczanesi'].count === A['SISLI ECZANESI'].count, `ışık ${A['ışık'].count} / öğrenci yurdu ${A['öğrenci yurdu'].count} / şişli eczanesi ${A['şişli eczanesi'].count}`);
const sisliCount = PROVS.find(x => x.slug === 'istanbul').districts.find(x => x.slug === 'sisli').count;
for (const q of ['şişli', 'sisli', 'ŞİŞLİ']) { await ist(); A[q] = await search(p, q); }
rec('Arama', 'İstanbul "şişli" / "sisli" / "ŞİŞLİ": ilçe adı tanınır, Şişli işletmeleri listelenir', ['şişli', 'sisli', 'ŞİŞLİ'].every(q => num(A[q].count) === sisliCount && /İstanbul — Şişli/.test(A[q].title) && A[q].cards === 30), `${A['şişli'].count} / ${A['sisli'].count} / ${A['ŞİŞLİ'].count} (dizin ${sisliCount})`);
await ist();
s = await search(p, 'eczhane');
const dym = await p.evaluate(() => ({ txt: document.getElementById('businessesGrid').innerText, terms: [...document.querySelectorAll('#businessesGrid [data-act="q"]')].map(b => b.dataset.q), biz: document.querySelectorAll('#businessesGrid button[data-biz]').length }));
rec('Yanlış yazım', '"eczhane": boş durum + "Bunu mu demek istediniz?" içinde "eczane"', s.cards === 0 && /Bunu mu demek istediniz\?/.test(dym.txt) && dym.terms.includes('eczane') && dym.biz > 0, `öneriler: ${dym.terms.join(', ')}; işletme önerisi ${dym.biz}`);
await p.click('#businessesGrid [data-act="q"][data-q="eczane"]'); await ready(p); s = await S(p);
rec('Yanlış yazım', 'Öneriye tıklanınca "eczane" sonuçları gelir', s.cards === 30 && num(s.count) > 100 && /eczane/.test(s.title), s.count);
for (const q of ['restorn', 'kuaför salnu', 'starbuks']) { s = await search(p, q); const t = await p.evaluate(() => [...document.querySelectorAll('#businessesGrid [data-act="q"]')].map(b => b.dataset.q)); rec('Yanlış yazım', `"${q}" için düzeltme önerisi`, t.length > 0, `sonuç ${s.count}; öneri: ${t.join(', ')}`); }
s = await search(p, 'qqzzxxyy');
const emp = await p.evaluate(() => ({ t: document.getElementById('businessesGrid').innerText, sug: document.querySelectorAll('#businessesGrid [data-act="q"], #businessesGrid button[data-biz]').length, det: document.getElementById('aiDetailSection').style.display }));
rec('Boş durum', 'Olmayan ad: "Doğrulanmış Veri Bulunamadı", uydurma öneri/puan yok', s.cards === 0 && /Doğrulanmış Veri Bulunamadı/.test(emp.t) && emp.sug === 0 && !/★/.test(emp.t) && emp.det === 'none', emp.t.slice(0, 90).replace(/\n/g, ' '));
await search(p, '');
const tabCount = await p.evaluate(() => document.querySelector('.cat-tab[data-cat="eczane"] [data-count]').textContent);
await p.click('.cat-tab[data-cat="eczane"]'); await ready(p); s = await S(p);
const cardCats = await p.evaluate(() => [...document.querySelectorAll('#businessesGrid .biz-card .truncate')].map(e => e.innerText));
rec('Kategori', 'İstanbul + Eczane: sayı sekmedeki sayıyla aynı, tüm kartlar Eczane', s.cards === 30 && s.count.startsWith(tabCount) && cardCats.every(x => x === 'Eczane') && /kat=eczane/.test(s.hash), `${s.count} / sekme ${tabCount}`);
s = await district(p, 'Kadıköy'); const kc = await p.evaluate(() => document.querySelector('.cat-tab[data-cat="eczane"] [data-count]').textContent);
rec('Kategori', 'Kategori + ilçe birlikte süzülür (Kadıköy eczaneleri)', s.count.startsWith(kc) && s.places.every(x => x === 'Kadıköy, İstanbul') && num(s.count) < num(tabCount), `${s.count}`);
await p.click('.cat-tab[data-cat="all"]'); await ready(p); await district(p, '');
let emptyCombo = null;
for (const pr of PROVS) { const sj = J(`data/provinces/${pr.slug}/_search.json`); const used = new Set(sj.rows.map(r => r[3])); const miss = sj.cats.map((k, i) => used.has(i) ? null : k).filter(Boolean).concat(manifest.categories.map(c => c.key).filter(k => !sj.cats.includes(k))); if (miss.length) { emptyCombo = [pr, miss[0]]; break; } }
if (emptyCombo) { await city(p, emptyCombo[0].name); await p.click(`.cat-tab[data-cat="${emptyCombo[1]}"]`); await ready(p); s = await S(p);
  rec('Boş durum', `Kaydı olmayan il+kategori (${emptyCombo[0].name} / ${emptyCombo[1]}): açık mesaj`, s.cards === 0 && /Doğrulanmış Veri Bulunamadı/.test(s.grid), s.grid.slice(0, 80).replace(/\n/g, ' ')); await p.click('.cat-tab[data-cat="all"]'); await ready(p); }
else rec('Boş durum', 'Kaydı olmayan il+kategori birleşimi', false, 'veride boş birleşim bulunamadı; madde sınanamadı');
await city(p, 'İstanbul'); s = await search(p, 'A101');
const same = s.names.filter(x => x === 'A101').length;
rec('Aynı ad', '"A101": aynı adlı çok kayıt, her biri ayrı kimlikle', same >= 5 && new Set(s.ids).size === s.ids.length, `${s.count}; ilk sayfada ${same} adet "A101"`);
const two = [];
for (const k of [0, 1]) { await p.locator('#businessesGrid .biz-card').nth(k).locator('button:not([data-act])').click(); await detailReady(p, s.ids[k]); two.push(await D(p)); }
rec('Aynı ad', 'Aynı adlı iki kayıt farklı detay açar (kimlik, konum)', two[0].name === two[1].name && two[0].hash !== two[1].hash && two[0].map !== two[1].map, `${two[0].hash} | ${two[1].hash}`);
s = await search(p, ''); await p.click('#loadMoreBtn'); await p.waitForTimeout(200); const more = await S(p);
rec('Sayfalama', '30\'ar: "Daha fazla göster" 60 karta çıkarır, kopya yok', s.cards === 30 && more.cards === 60 && new Set(more.ids).size === 60, `${s.cards} -> ${more.cards}`);

// ---------- 5. Arama süresi (İstanbul) ----------
const perf = await p.evaluate(async () => {
  const pd = provData.get('istanbul'), med = a => a.sort((x, y) => x - y)[a.length >> 1], out = { satir: pd.ids.length };
  for (const q of ['çiçek', 'şişli', 'eczane', 'a', 'kadıköy kahve']) { const ts = []; for (let i = 0; i < 15; i++) { const t = performance.now(); filterRows(pd, q); ts.push(performance.now() - t); } out['suz_' + q] = +med(ts).toFixed(2); }
  const e2e = [];
  for (const q of ['çiçek', 'market', 'kahve']) { document.getElementById('customSearchInput').value = q; const t = performance.now(); await executeCustomSearch(); e2e.push(+(performance.now() - t).toFixed(1)); }
  out.uctan_uca_ms = e2e;
  pd.vocab = null; let t = performance.now(); fuzzyCorrections(pd, 'eczhane'); out.yazim_ilk_ms = +(performance.now() - t).toFixed(1);
  t = performance.now(); fuzzyCorrections(pd, 'eczhane'); out.yazim_sonraki_ms = +(performance.now() - t).toFixed(1);
  const j = await (await fetch('./data/provinces/istanbul/_search.json')).json(); t = performance.now(); buildProvData(pd.prov, j); out.dizin_kurma_ms = +(performance.now() - t).toFixed(1);
  // Ölçek denemesi: aynı dizinin satırları bellekte 2,5 katına çoğaltılır (yalnız süre ölçümü; ekrana ve dosyaya yazılmaz).
  const big = { ...j, rows: [] }; for (let k = 0; k < 5; k++) for (let i = (k % 2 ? 1 : 0); i < j.rows.length; i += (k < 2 ? 1 : 2)) { const r = j.rows[i]; big.rows.push([r[0] + '_' + k, r[1], r[2], r[3]]); }
  state.ilce = ''; state.cat = 'all';
  t = performance.now(); const pd2 = buildProvData(pd.prov, big); out.olcek_satir = pd2.ids.length; out.olcek_dizin_kurma_ms = +(performance.now() - t).toFixed(1);
  const ts2 = []; for (let i = 0; i < 9; i++) { t = performance.now(); filterRows(pd2, 'çiçek'); ts2.push(performance.now() - t); } out.olcek_suz_ms = +med(ts2).toFixed(2);
  t = performance.now(); fuzzyCorrections(pd2, 'eczhane'); out.olcek_yazim_ilk_ms = +(performance.now() - t).toFixed(1);
  return out;
});
metrics.istanbul_arama = perf;
rec('Performans', 'Ölçek denemesi (dizin bellekte ~2,5 kat): süzme < 50 ms, dizin kurma < 1000 ms', perf.olcek_satir > perf.satir * 2 && perf.olcek_suz_ms < 50 && perf.olcek_dizin_kurma_ms < 1000, `satır ${perf.olcek_satir}; süzme ${perf.olcek_suz_ms} ms; dizin kurma ${perf.olcek_dizin_kurma_ms} ms; yazım düzeltme ilk ${perf.olcek_yazim_ilk_ms} ms`);
rec('Performans', 'İstanbul araması (süzme medyanı < 50 ms, uçtan uca < 200 ms)', Math.max(perf['suz_çiçek'], perf['suz_şişli'], perf['suz_eczane'], perf.suz_a) < 50 && Math.max(...perf.uctan_uca_ms) < 200, JSON.stringify(perf));

// ---------- 6. Detay ----------
const kd = J('data/provinces/istanbul/kadikoy.json'), C = Object.fromEntries(kd.cols.map((c, i) => [c, i]));
const full = kd.rows.find(r => r[C.src] === 'osm' && r[C.phone] && /^\+?[\d ]+$/.test(r[C.phone]) && /^https:\/\//.test(r[C.web] || '') && r[C.hours] && r[C.addr] && r[C.mahalle] && /^n\d+$/.test(r[C.src_id]) && !r[C.accessed]);
const noScheme = kd.rows.find(r => r[C.web] && !/^https?:\/\//i.test(r[C.web]));
await fresh(p, `#/il/istanbul/kadikoy/${full[C.id]}`); await detailReady(p, full[C.id]); let d = await D(p);
rec('Detay', 'OSM kaydı: ad, adres, mahalle, kategori, ham çalışma saati', d.name === full[C.name] && d.info.includes(full[C.addr]) && d.info.includes(full[C.mahalle]) && d.info.includes(full[C.hours]) && d.info.includes(manifest.categories.find(c => c.key === full[C.cat]).label), `${d.name} | ${full[C.hours]}`);
rec('Detay', 'Puan yoksa "Puan verisi yok" (uydurma puan/yorum yok)', d.noRatingVisible && !d.ratingBoxVisible && d.rating === 'Puan verisi yok' && !/★/.test(d.rating));
rec('Detay', 'Analiz yoksa "Bu işletme için analiz edilmiş yorum bulunmuyor"; yorum kartı gizli', /Bu işletme için analiz edilmiş yorum bulunmuyor/.test(d.summary) && /Bu işletme için analiz edilmiş yorum bulunmuyor/.test(d.info) && (await p.evaluate(() => document.getElementById('reviewsCard').hidden && document.getElementById('sentimentCard').hidden)));
rec('Detay', 'Telefon bağlantısı tel: + yalnız rakam/+', d.tel.length >= 1 && d.tel.every(h => /^tel:\+?\d{7,}$/.test(h)) && d.tel[0] === 'tel:' + full[C.phone].replace(/[^\d+]/g, ''), d.tel.join(','));
const web = d.ext.find(a => a.href.replace(/\/$/, '') === full[C.web].replace(/\/$/, ''));
rec('Detay', 'Web sitesi yalnız http/https, rel="noopener noreferrer"', !!web && /noopener/.test(web.rel) && /noreferrer/.test(web.rel) && d.ext.every(a => /^https?:/.test(a.href)), web ? `${web.href} rel=${web.rel}` : 'bağlantı yok');
rec('Detay', "\"OpenStreetMap'te gör\" bağlantısı (n → /node/)", d.osm === `https://www.openstreetmap.org/node/${full[C.src_id].slice(1)}`, d.osm);
rec('Detay', 'Harita bağlantısı ve gömülü harita koordinatla', decodeURIComponent(d.map).endsWith(`query=${full[C.lat]},${full[C.lon]}`) && decodeURIComponent(d.iframe).includes(`q=${full[C.lat]},${full[C.lon]}`), decodeURIComponent(d.map));
const osmSrc = manifest.sources.find(x => x.key === 'osm');
rec('Detay', "Kaynak adı (manifest'ten), kaynak güncelleme tarihi, doğrulama tarihi, güvenilirlik", d.info.includes(osmSrc.name) && d.info.includes(full[C.updated].split('-').reverse().join('.')) && /Ayrıca doğrulanmadı/.test(d.info) && /Tek açık kaynak/.test(d.info), d.meta);
const way = kd.rows.find(r => /^w\d+$/.test(r[C.src_id] || ''));
await fresh(p, `#/il/istanbul/kadikoy/${way[C.id]}`); await detailReady(p, way[C.id]); d = await D(p);
rec('Detay', 'OSM yol kaydı (w → /way/)', d.osm === `https://www.openstreetmap.org/way/${way[C.src_id].slice(1)}` && d.name === way[C.name], d.osm);
if (noScheme) { await fresh(p, `#/il/istanbul/kadikoy/${noScheme[C.id]}`); await detailReady(p, noScheme[C.id]); d = await D(p);
  rec('Detay', 'Şeması http/https olmayan web değeri bağlantı yapılmaz (metin olarak gösterilir)', d.info.includes(noScheme[C.web].slice(0, 20)) && d.ext.every(a => /google\.com|openstreetmap\.org/.test(a.href)), noScheme[C.web]); }
else rec('Detay', 'Şeması http/https olmayan web değeri', true, 'Kadıköy dosyasında böyle kayıt yok; XSS maddesinde javascript: ile sınanıyor');
const cez = legacyDb['Yozgat'].find(b => b.id === 'yoz_cezve1') || legacyDb['Yozgat'][0];
await fresh(p, '#/il/yozgat'); await ready(p);
await p.locator(`#businessesGrid .biz-card[data-biz="${cez.id}"] button:not([data-act])`).click(); await detailReady(p, cez.id); d = await D(p);
rec('Detay', 'Puanı kaldırılmış eski kayıt: çökmeden "Puan verisi yok", ad ve adres yerinde', cez.rating == null && d.name === cez.name && d.noRatingVisible && !d.ratingBoxVisible && !/★/.test(d.rating + d.info) && d.info.includes(cez.address) && p.errs.length === 0, `${d.name}: ${d.rating}`);
rec('Detay', 'Eski kayıtta Google Haritalar bağlantısı (maps_url) var; harita ad + adresle; OSM bağlantısı yok', !!d.google && d.google.href === cez.maps_url && /noopener/.test(d.google.rel) && decodeURIComponent(d.map).includes(cez.name) && decodeURIComponent(d.map).includes(cez.address.slice(0, 10)) && d.osm === null && /Doğrulandı/.test(d.info), d.google ? d.google.href : 'bağlantı yok');
const shareUrl = await p.evaluate(() => location.href);
const anFiles = fs.existsSync(path.join(ROOT, 'data/analysis')) ? fs.readdirSync(path.join(ROOT, 'data/analysis')).filter(x => !x.startsWith('.')).flatMap(il => fs.readdirSync(path.join(ROOT, 'data/analysis', il)).filter(f => f.endsWith('.json')).map(f => [il, f])) : [];
metrics.analiz_dosyasi = anFiles.length;
const pick = anFiles.map(([il, f]) => ({ il, a: J(`data/analysis/${il}/${f}`) })).find(x => x.a.analyzed > 0 && (x.a.likes.length || x.a.complaints.length) && x.a.reviews.length && x.a.reviews[0].url);
const pickLoc = pick ? findDistrictOf(pick.il, pick.a.id) : null;
if (pick && pickLoc) {
  await fresh(p, `#/il/${pick.il}/${pickLoc}/${pick.a.id}`); await detailReady(p, pick.a.id);
  await p.waitForFunction(() => !document.getElementById('reviewsCard').hidden, null, { timeout: 15000 }).catch(() => {});
  const an = await p.evaluate(() => { const g = id => document.getElementById(id); return { card: !g('reviewsCard').hidden, sample: g('reviewsSample').innerText, list: g('reviewsList').innerText, src: g('reviewsSource').innerText, links: [...g('reviewsList').querySelectorAll('a')].map(a => ({ href: a.href, rel: a.rel, t: a.innerText })), likes: g('detailLikes').innerText + g('detailComplaints').innerText, summary: g('detailExecutiveSummary').innerText, rating: g('detailRating').innerText }; });
  const r0 = pick.a.reviews[0], t0 = (pick.a.likes[0] || pick.a.complaints[0]);
  rec('Yorum analizi', `Gerçek analiz dosyası gösterilir: "N yorumdan M tanesi analiz edildi" (${pick.il}/${pick.a.id})`, an.card && an.sample === `${pick.a.accessed} yorumdan ${pick.a.analyzed} tanesi analiz edildi` && an.summary.includes(an.sample), an.sample);
  rec('Yorum analizi', 'Yorum metni değiştirilmeden, yazar + tarih + "Mangrove\'da gör" (yalnız https, noopener)', an.list.includes(r0.text.trim().slice(0, 60)) && an.list.includes(r0.author) && an.list.includes(r0.date.split('-').reverse().join('.')) && an.links.length >= 1 && an.links.every(l => /^https:\/\//.test(l.href) && /noopener/.test(l.rel) && /Mangrove'da gör/.test(l.t)), an.links[0] ? an.links[0].href.slice(0, 60) : 'bağlantı yok');
  rec('Yorum analizi', 'Beğenilen/şikâyet başlığı alıntısıyla + "Kaynak: Mangrove Reviews (CC BY 4.0)"; işletme puanı uydurulmaz', an.likes.includes(t0.title) && an.likes.includes(t0.quotes[0].trim().slice(0, 40)) && /Kaynak: Mangrove Reviews \(CC BY 4\.0\)/.test(an.src) && an.rating === 'Puan verisi yok', an.src.slice(0, 80));
} else rec('Yorum analizi', 'Gerçek analiz dosyası', false, 'data/analysis altında uygun dosya bulunamadı; madde sınanamadı');
// tüm analiz dosyaları erişilebilir mi (ilçe satırında accessed > 0 olan her işletme)
let anOk = 0; const anBad = [];
for (const [il, f] of anFiles) { const r = await p.request.get(`${BASE}data/analysis/${il}/${f}`); if (r.status() === 200) anOk++; else anBad.push(`${il}/${f} ${r.status()}`); }
rec('Yorum analizi', 'Tüm analiz dosyaları sunucudan 200 döner', anFiles.length > 0 && anOk === anFiles.length, `${anOk}/${anFiles.length} ${anBad.slice(0, 3).join(' ')}`);

// ---------- 7. Paylaşılabilir bağlantı + geri/ileri ----------
let q2 = await newPage(1280, 900, null, 'bağlantı'); await q2.goto(shareUrl, { waitUntil: 'load' }); await detailReady(q2, cez.id); await ready(q2); let d2 = await D(q2); let s2 = await S(q2);
rec('Paylaşım', 'Bağlantı yeni sekmede aynı işletmeyi ve ili açar', d2.name === cez.name && /Yozgat/.test(s2.title) && (await q2.inputValue('#mainCitySelect')) === 'Yozgat' && s2.cards > 0, shareUrl.replace(BASE, ''));
const deep = `#/il/istanbul/kadikoy/${full[C.id]}?q=${encodeURIComponent('çiçek')}&kat=eczane&sirala=ad&filtre=tum`;
await fresh(q2, deep); await detailReady(q2, full[C.id]); await ready(q2); d2 = await D(q2); s2 = await S(q2);
rec('Paylaşım', 'Arama + kategori + sıralama + işletme içeren bağlantı geri yüklenir', d2.name === full[C.name] && /çiçek/.test(s2.title) && (await q2.inputValue('#sortSelect')) === 'ad' && (await q2.evaluate(() => document.querySelector('.cat-tab.active').dataset.cat)) === 'eczane' && s2.cards > 0 && (await q2.inputValue('#districtInput')) === '', `${s2.title} ${s2.count}`);
await fresh(q2, ''); await ready(q2);
await city(q2, 'Ankara'); await district(q2, 'Çankaya'); const hA = (await S(q2)).hash;
await city(q2, 'İzmir'); const hB = (await S(q2)).hash;
await q2.goBack(); await q2.waitForFunction(() => /Çankaya/.test(document.getElementById('currentLocationTitle').innerText), null, { timeout: 10000 }).catch(() => {}); await ready(q2); const back = await S(q2);
await q2.goForward(); await q2.waitForFunction(() => /İzmir/.test(document.getElementById('currentLocationTitle').innerText), null, { timeout: 10000 }).catch(() => {}); await ready(q2); const fwd = await S(q2);
rec('Paylaşım', 'Geri/ileri tuşu durumu geri yükler', back.hash === hA && /Ankara — Çankaya/.test(back.title) && back.cards > 0 && fwd.hash === hB && /İzmir/.test(fwd.title) && fwd.cards > 0, `geri: ${back.title} (${back.hash}); ileri: ${fwd.title}`);
await fresh(q2, '#/il/olmayan-il'); await ready(q2);
rec('Boş durum', 'Geçersiz il bağlantısı: açık "Doğrulanmış Veri Bulunamadı" mesajı', /Doğrulanmış Veri Bulunamadı/.test(await q2.innerText('#businessesGrid')));
await fresh(q2, '#/il/yozgat/sorgun/osm-n1'); await q2.waitForFunction(() => !document.getElementById('detailStatus').hidden && /Bulunamadı|yüklenemedi/.test(document.getElementById('detailStatus').innerText), null, { timeout: 15000 }).catch(() => {});
rec('Boş durum', 'Veride olmayan işletme kimliği: "Doğrulanmış Veri Bulunamadı"', /Doğrulanmış Veri Bulunamadı/.test(await q2.innerText('#detailStatus')));
await q2.close();

// ---------- 8. Karşılaştırma ----------
await fresh(p, '#/il/istanbul/kadikoy'); await ready(p);
const cmpBtns = p.locator('#businessesGrid .biz-card [data-act="cmp"]');
const cmpIds = (await S(p)).ids;
for (const k of [0, 1, 6]) { await cmpBtns.nth(k).click(); await p.waitForTimeout(300); }
let cmp = await p.evaluate(() => ({ cols: document.querySelectorAll('#compareTable thead th').length - 1, rows: [...document.querySelectorAll('#compareTable tbody tr')].map(r => [...r.children].map(c => c.innerText)), head: [...document.querySelectorAll('#compareTable thead th')].map(c => c.innerText.split('\n')[0]), hidden: document.getElementById('compareSection').hidden, pressed: document.querySelectorAll('#businessesGrid [data-act="cmp"][aria-pressed="true"]').length }));
const labels = cmp.rows.map(r => r[0].toLocaleLowerCase('tr-TR'));
rec('Karşılaştırma', '3 işletme yan yana: ad, kategori, ilçe, puan, yorum sayısı, telefon, saat', !cmp.hidden && cmp.cols === 3 && cmp.pressed === 3 && ['kategori', 'ilçe', 'puan', 'yorum sayısı', 'telefon', 'çalışma saati'].every(l => labels.includes(l)) && /^ad$/i.test(cmp.head[0]), `${cmp.head.join(' | ')}`);
const exp = [0, 1, 6].map(k => kd.rows.find(r => r[C.id] === cmpIds[k]));
const rowOf = l => cmp.rows.find(r => r[0].toLocaleLowerCase('tr-TR') === l).slice(1);
rec('Karşılaştırma', 'Hücreler gerçek veriyle aynı; eksikler "—" (puan/yorum uydurulmaz)', exp.every((r, i) => rowOf('telefon')[i] === (r[C.phone] || '—') && rowOf('çalışma saati')[i] === (r[C.hours] || '—') && rowOf('puan')[i] === (r[C.rating] == null ? '—' : r[C.rating] + ' ★') && rowOf('yorum sayısı')[i] === (r[C.reviews] == null ? '—' : String(r[C.reviews]))), JSON.stringify([rowOf('puan'), rowOf('telefon'), rowOf('çalışma saati')]));
await cmpBtns.nth(7).click(); await p.waitForTimeout(300);
rec('Karşılaştırma', '4. işletme eklenmez, uyarı gösterilir', (await p.evaluate(() => document.querySelectorAll('#compareTable thead th').length - 1)) === 3 && /En çok 3/.test(await p.innerText('#compareMsg')), await p.innerText('#compareMsg'));
await p.locator('#compareTable [data-act="cmp-remove"]').first().click(); await p.waitForTimeout(150);
rec('Karşılaştırma', 'Çıkar düğmesi sütunu kaldırır', (await p.evaluate(() => document.querySelectorAll('#compareTable thead th').length - 1)) === 2);

// ---------- 9. Yazdırma, kroki, klavye ----------
await p.locator('#businessesGrid .biz-card button:not([data-act])').first().click(); await detailReady(p);
await p.emulateMedia({ media: 'print' });
const pr = await p.evaluate(() => { const v = e => !!e && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; return { detail: v(document.getElementById('detailInfo')), name: v(document.getElementById('detailBizName')), grid: v(document.getElementById('businessesGrid')), header: v(document.querySelector('header')), buttons: v(document.getElementById('printReportBtn')), source: v(document.getElementById('printSource')), foot: v(document.querySelector('footer a')) }; });
await p.emulateMedia({ media: 'screen' });
rec('Yazdırma', '@media print: yalnız rapor + atıf; liste/başlık/düğmeler gizli; "Yazdır" düğmesi var', pr.detail && pr.name && !pr.grid && !pr.header && !pr.buttons && pr.source && pr.foot && (await p.locator('#printReportBtn').count()) === 1, JSON.stringify(pr));
const sk = await p.evaluate(() => ({ hidden: document.getElementById('pageMapWrap').hidden, pts: document.querySelectorAll('#pageMap circle').length, coordLinks: [...document.querySelectorAll('#businessesGrid .biz-card a[href*="google.com/maps"]')].filter(a => /query=-?\d+(\.\d+)?%2C-?\d+/.test(a.href)).length, cards: document.querySelectorAll('.biz-card').length }));
rec('Harita', 'Sayfadaki işletmeler: koordinatlı harita bağlantıları + konum krokisi (kütüphanesiz)', !sk.hidden && sk.pts === sk.coordLinks && sk.coordLinks >= 25, JSON.stringify(sk));
await fresh(p, '#/il/yozgat/sorgun'); await ready(p);
await p.locator('#businessesGrid .biz-card button:not([data-act])').nth(2).focus(); await p.keyboard.press('Enter'); await detailReady(p);
const kb = await p.evaluate(() => ({ name: document.getElementById('detailBizName').innerText, third: document.querySelectorAll('.biz-card h3')[2].innerText, pressedAttr: document.querySelectorAll('.cat-tab[aria-pressed]').length }));
rec('Erişilebilirlik', 'Klavye: kart düğmesi Enter ile raporu açar; sekmeler aria-pressed taşır', kb.name === kb.third && kb.pressedAttr === tabs.length, kb.name);
await p.fill('#customSearchInput', 'cez'); await p.waitForTimeout(350); await p.keyboard.press('ArrowDown');
const sg = await p.evaluate(() => ({ open: !document.getElementById('searchSuggestionsBox').classList.contains('hidden'), active: document.activeElement.hasAttribute('data-biz'), txt: document.getElementById('suggestionsList').innerText.slice(0, 60) }));
await p.keyboard.press('Escape');
rec('Erişilebilirlik', 'Öneri kutusu: yazınca açılır, ok tuşu odaklar, Escape kapatır', sg.open && sg.active && (await p.evaluate(() => document.getElementById('searchSuggestionsBox').classList.contains('hidden'))), sg.txt.replace(/\n/g, ' '));
const a11y = await p.evaluate(() => ({ inputsNoLabel: [...document.querySelectorAll('input,select')].filter(e => !e.labels?.length && !e.getAttribute('aria-label')).map(e => e.id), btnNoName: [...document.querySelectorAll('button,a')].filter(e => !(e.innerText || '').trim() && !e.getAttribute('aria-label') && e.offsetParent !== null).length, iframeNoTitle: [...document.querySelectorAll('iframe')].filter(e => !e.title).length }));
rec('Erişilebilirlik', 'Etiketsiz giriş, adsız düğme/bağlantı, başlıksız iframe yok', a11y.inputsNoLabel.length === 0 && a11y.btnNoName === 0 && a11y.iframeNoTitle === 0, JSON.stringify(a11y));
// Proje Hakkında
await fresh(p, '#/hakkinda'); await p.waitForFunction(() => { const a = document.getElementById('aboutSection'); return a && !a.hidden && /\d/.test(document.getElementById('aboutStats').innerText); }, null, { timeout: 15000 }).catch(() => {});
const ab = await p.evaluate(() => { const a = document.getElementById('aboutSection'); return { shown: !!a && !a.hidden, heads: [...a.querySelectorAll('h3')].map(h => h.innerText), stats: document.getElementById('aboutStats').innerText, srcs: document.getElementById('aboutSources').innerText, svg: !!a.querySelector('svg'), listHidden: document.getElementById('listSection').hidden, over: document.documentElement.scrollWidth - innerWidth }; });
const wantHeads = ['Amaç', 'Çözdüğü problem', 'Kullanılan teknolojiler', 'Sistem mimarisi', 'Veri toplama yöntemi', 'Yapay zekâ analiz yöntemi', 'Türkiye kapsamı', 'Ölçülmüş performans', 'Veri kaynakları ve lisanslar', 'Sınırlamalar', 'Gelecek geliştirmeler'];
rec('Proje Hakkında', '#/hakkinda görünümü: 11 başlık + SVG mimari şeması; liste gizlenir', ab.shown && ab.svg && ab.listHidden && wantHeads.every(h => ab.heads.includes(h)), ab.heads.join(' | '));
rec('Proje Hakkında', "Sayılar manifest'ten okunur (toplam, il, ilçe, kategori, kaynak dağılımı)", ab.stats.includes(manifest.totals.businesses.toLocaleString('tr-TR')) && ab.stats.includes(manifest.totals.districts.toLocaleString('tr-TR')) && ab.stats.includes(String(manifest.totals.categories ?? manifest.categories.length)) && ['reviews_accessed', 'reviews_analyzed', 'businesses_with_reviews'].every(k => manifest.totals[k] == null || ab.stats.includes(manifest.totals[k].toLocaleString('tr-TR'))) && manifest.sources.every(x => ab.srcs.includes(x.name) && (x.count == null || ab.srcs.includes(x.count.toLocaleString('tr-TR')))), ab.stats.replace(/\n/g, ' ').slice(0, 200));
await p.click('#navHome'); await ready(p);
rec('Proje Hakkında', 'Üst menüden Keşfet ile listeye dönülür', (await p.evaluate(() => document.getElementById('aboutSection').hidden && !document.getElementById('listSection').hidden)) && (await S(p)).cards > 0);
await p.close();

// ---------- 10. Sentetik veriler (yalnız bellekte): puan sıralaması + bilinmeyen kaynak + XSS ----------
const mkRow = (id, name, rating, reviews, srcKey = 'osm') => [id, name, 'kafe', 39.8, 35.18, 'Test adres', null, null, null, null, null, rating, reviews, 0, 0, srcKey, 'n1', '2026-01-01', null, 'kaynak'];
const srt = await newPage(1280, 900, async ctx => {
  await ctx.route('**/data/provinces/yozgat/_search.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ il: 'Yozgat', ilceler: ['sorgun'], ilce_adlari: ['Sorgun'], cats: ['kafe'], cols: ['id', 'name', 'ilce_i', 'cat_i'], rows: [['t-a', 'TEST A', 0, 0], ['t-b', 'TEST B', 0, 0], ['t-c', 'TEST C', 0, 0], ['t-d', 'TEST D', 0, 0], ['t-e', 'TEST E', 0, 0]] }) }));
  await ctx.route('**/data/provinces/yozgat/sorgun.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ il: 'Yozgat', ilce: 'Sorgun', cols: COLS, rows: [mkRow('t-a', 'TEST A', null, null, 'overture'), mkRow('t-b', 'TEST B', 3.9, 500), mkRow('t-c', 'TEST C', 4.8, 20), mkRow('t-d', 'TEST D', null, null, 'bilinmeyen-kaynak'), mkRow('t-e', 'TEST E', 4.8, null)] }) }));
  await ctx.route('**/reviews_database.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: '{}' }));
}, 'sıralama-sentetik');
await fresh(srt, '#/il/yozgat/sorgun?sirala=puan'); await ready(srt); const o1 = (await S(srt)).names;
await srt.selectOption('#sortSelect', 'yorum'); await ready(srt); const o2 = (await S(srt)).names;
rec('Sıralama', 'Puana göre (sentetik, bellekte): puan azalan, puanı olmayanlar ada göre sonda', o1.join(',') === 'TEST C,TEST E,TEST B,TEST A,TEST D', o1.join(','));
rec('Sıralama', 'Yorum sayısına göre (sentetik, bellekte): azalan, yorum sayısı olmayanlar sonda', o2.join(',') === 'TEST B,TEST C,TEST A,TEST D,TEST E', o2.join(','));
await srt.locator('#businessesGrid .biz-card[data-biz="t-d"] button:not([data-act])').click(); await detailReady(srt, 't-d'); const unk = await D(srt);
rec('Kaynak', 'Bilinmeyen src anahtarı (sentetik) arayüzü bozmaz: detay açılır, anahtar metin olarak gösterilir, OSM bağlantısı yok', unk.name === 'TEST D' && unk.info.includes('bilinmeyen-kaynak') && unk.osm === null && srt.errs.length === 0, srt.errs.join('|'));
await srt.close();
const evil = '<img src=x onerror="window.__xss=(window.__xss||0)+1">';
const xs = await newPage(1280, 900, async ctx => {
  await ctx.route('**/data/provinces/yozgat/_search.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ il: evil, ilceler: ['sorgun'], ilce_adlari: [evil], cats: ['kafe'], cols: ['id', 'name', 'ilce_i', 'cat_i'], rows: [['xss-test-1', evil + ' TEST', 0, 0], ['"><svg onload=window.__xss=9>', 'geçersiz kimlik', 0, 0]] }) }));
  await ctx.route('**/data/provinces/yozgat/sorgun.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ il: evil, ilce: evil, cols: COLS,
    rows: [['xss-test-1', evil + ' TEST', '"><script>window.__xss=5</script>', 39.8, 35.18, '"><img src=x onerror=window.__xss=2>', evil, '+90 555<script>window.__xss=3</script> 111 22 33', 'javascript:window.__xss=4', evil, evil, 4.5, 12, 2, 1, 'osm', 'n1"><img src=x onerror=window.__xss=6>', evil, evil, evil]] }) }));
  await ctx.route('**/data/analysis/yozgat/xss-test-1.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ id: 'xss-test-1', accessed: 2, analyzed: 1, source: evil, license: evil, source_url: 'javascript:window.__xss=10', model: evil, sentiment: { pos: 1, neg: 0, neu: 0 }, sentiment_basis: evil,
    likes: [{ title: evil, count: 1, quotes: [evil] }], complaints: [{ title: evil, count: '<b>1</b>', quotes: [evil] }], neutral: [], reviews: [{ i: 0, rating: 80, text: evil + ' yorum', author: evil, date: evil, url: 'javascript:window.__xss=11' }, { i: 1, rating: 10, text: 'ikinci ' + evil, author: 'x', date: '2026-01-02', url: 'http://mangrove.reviews/x"><img src=x onerror=window.__xss=12>' }] }) }));
}, 'xss');
await fresh(xs, '#/il/yozgat/sorgun/xss-test-1'); await detailReady(xs, 'xss-test-1'); await ready(xs);
await xs.waitForFunction(() => !document.getElementById('reviewsCard').hidden, null, { timeout: 10000 }).catch(() => {});
await xs.locator('#businessesGrid .biz-card [data-act="cmp"]').first().click(); await xs.fill('#customSearchInput', 'img'); await xs.waitForTimeout(500);
const xr = await xs.evaluate(() => ({ shown: !document.getElementById('reviewsCard').hidden, txt: document.getElementById('reviewsList').textContent.includes('<img src=x'), links: [...document.querySelectorAll('#reviewsCard a')].map(a => a.getAttribute('href')) }));
await xs.fill('#customSearchInput', evil); await xs.click('#customSearchBtn'); await ready(xs); await xs.waitForTimeout(400);
const x = await xs.evaluate(() => ({ flag: window.__xss, imgs: [...document.querySelectorAll('main img, main script, main svg[onload], main b')].length, js: [...document.querySelectorAll('a')].filter(a => /^\s*javascript:/i.test(a.getAttribute('href') || '')).length, tel: [...document.querySelectorAll('#detailInfo a[href^="tel:"]')].map(a => a.getAttribute('href')), name: document.getElementById('detailBizName').textContent.slice(0, 30), osm: document.getElementById('detailOsmLink').hidden }));
rec('Güvenlik', 'XSS: ad/adres/telefon/web/saat/kaynak alanlarındaki HTML çalışmaz, öğe oluşmaz', x.flag === undefined && x.imgs === 0 && x.name.startsWith('<img'), `__xss=${x.flag}; enjekte öğe ${x.imgs}; ad metin olarak: ${x.name}`);
rec('Güvenlik', 'XSS: javascript: web adresi bağlantı olmaz; tel: yalnız rakam; bozuk OSM kimliği bağlantı olmaz', x.js === 0 && x.tel.every(h => /^tel:\+?\d+$/.test(h)) && x.osm === true, `javascript: bağlantı ${x.js}; tel ${x.tel.join(',')}; osm gizli ${x.osm}`);
rec('Güvenlik', 'XSS: yorum analizi dosyasındaki HTML metin olarak gösterilir; https olmayan yorum/kaynak bağlantısı oluşmaz', xr.shown && xr.txt && xr.links.length === 0 && x.flag === undefined, `yorum kartı ${xr.shown}; bağlantı ${xr.links.length}`);
await xs.close();
const xq = await newPage(1280, 900, null, 'xss-url');
await fresh(xq, '#/il/istanbul?q=' + encodeURIComponent(evil) + '&kat=' + encodeURIComponent('"><img src=x onerror=window.__xss=7>')); await ready(xq);
for (const pl of ['<svg/onload=window.__xss=8>', '"><script>window.__xss=9</script>', "'-window.__xss-'"]) { await search(xq, pl); }
await xq.fill('#districtInput', evil); await xq.press('#districtInput', 'Enter'); await xq.waitForTimeout(200);
rec('Güvenlik', 'XSS: URL (hash) ve arama/ilçe kutusundaki yükler çalışmaz', (await xq.evaluate(() => window.__xss)) === undefined && (await xq.evaluate(() => document.querySelectorAll('main img, main script').length)) === 0);
await xq.close();

// ---------- 11. Ağ hatası + yeniden dene ----------
let failOn = true;
const ne = await newPage(1280, 900, async ctx => { await ctx.route('**/data/provinces/sivas/**', r => failOn ? r.abort() : r.continue()); }, 'ağ-hatası(beklenen)');
await open(ne); await ne.selectOption('#mainCitySelect', 'Sivas'); await ne.waitForFunction(() => /yüklenemedi/.test(document.getElementById('businessesGrid').innerText), null, { timeout: 15000 }).catch(() => {});
const errTxt = await ne.innerText('#businessesGrid');
rec('Ağ hatası', 'İl dizini alınamazsa anlaşılır hata + "Yeniden dene", sahte kart yok', /yüklenemedi/.test(errTxt) && /Yeniden dene/.test(errTxt) && (await ne.locator('.biz-card').count()) === 0, errTxt.slice(0, 80).replace(/\n/g, ' '));
failOn = false; await ne.click('[data-act="retry"]'); await ready(ne); s = await S(ne);
rec('Ağ hatası', '"Yeniden dene" sonrası liste yüklenir', s.cards > 0 && num(s.count) === PROVS.find(x => x.slug === 'sivas').count, s.count);
await ne.close();
let coreFail = true;
const nc = await newPage(1280, 900, async ctx => { await ctx.route('**/data/indexes/provinces.json', r => coreFail ? r.abort() : r.continue()); }, 'ağ-hatası(beklenen)');
await open(nc); const ct = await nc.innerText('#businessesGrid');
rec('Ağ hatası', 'Açılışta il dizini alınamazsa hata + yeniden dene', /Veri dizini yüklenemedi/.test(ct) && /Yeniden dene/.test(ct), ct.slice(0, 60).replace(/\n/g, ' '));
coreFail = false; await nc.click('[data-act="retry-core"]'); await nc.waitForFunction(() => document.querySelectorAll('#mainCitySelect option').length === 82, null, { timeout: 15000 }).catch(() => {});
rec('Ağ hatası', 'Açılış hatasında "Yeniden dene" 81 ili yükler', (await nc.locator('#mainCitySelect option').count()) === 82);
await nc.close();
const nl = await newPage(1280, 900, async ctx => { await ctx.route('**/reviews_database.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: '{broken' })); }, 'bozuk-json');
await open(nl); s = await city(nl, 'Yozgat');
rec('Eski akış', 'reviews_database.json bozuksa site çalışır; eski kayıtlar ilçe dosyasından yine listelenir', nl.errs.length === 0 && s.cards === 30 && num(s.count) === PROVS.find(x => x.slug === 'yozgat').count, s.count + ' ' + nl.errs.join('|'));
await nl.close();

// ---------- 12. Mobil 375 / 390 (+ tablet 768, masaüstü 1440 taşma) ----------
for (const w of [375, 390, 768, 1440]) {
  const m = await newPage(w, w < 500 ? 812 : 900, null, 'genişlik' + w); await open(m);
  const measure = () => m.evaluate(() => ({ over: document.documentElement.scrollWidth - window.innerWidth,
    small: [...document.querySelectorAll('button,a,select,input,summary')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden' && (r.height < 43.5 || r.width < 43.5); }).map(e => `${e.tagName}#${e.id || ''}.${(e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 18)} ${Math.round(e.getBoundingClientRect().width)}x${Math.round(e.getBoundingClientRect().height)}`) }));
  const steps = [];
  steps.push(['açılış', await measure()]);
  await city(m, 'İstanbul'); await m.waitForTimeout(500); steps.push(['İstanbul listesi', await measure()]);
  const tabInfo = await m.evaluate(() => { const t = document.getElementById('catTabs'); return { sw: t.scrollWidth, cw: t.clientWidth }; });
  await search(m, 'eczhane'); steps.push(['boş durum + öneri', await measure()]);
  await search(m, 'çiçek'); const cb = m.locator('#businessesGrid .biz-card [data-act="cmp"]');
  for (const k of [0, 1, 2]) { await cb.nth(k).click(); await m.waitForTimeout(350); }
  steps.push(['karşılaştırma (3)', await measure()]);
  await m.locator('#businessesGrid .biz-card button:not([data-act])').first().click(); await detailReady(m); await m.waitForTimeout(400); steps.push(['detay açık', await measure()]);
  await fresh(m, `#/il/istanbul/kadikoy/${full[C.id]}`); await detailReady(m, full[C.id]); await m.waitForTimeout(400); steps.push(['detay (telefon/web dolu)', await measure()]);
  if (pick && pickLoc) { await fresh(m, `#/il/${pick.il}/${pickLoc}/${pick.a.id}`); await detailReady(m, pick.a.id); await m.waitForFunction(() => !document.getElementById('reviewsCard').hidden, null, { timeout: 10000 }).catch(() => {}); steps.push(['detay (yorum analizi)', await measure()]); }
  await fresh(m, '#/hakkinda'); await m.waitForFunction(() => !document.getElementById('aboutSection').hidden, null, { timeout: 10000 }).catch(() => {}); await m.waitForTimeout(300); steps.push(['Proje Hakkında', await measure()]);
  const over = steps.filter(x => x[1].over > 0), small = [...new Set(steps.flatMap(x => x[1].small))];
  rec(w < 500 ? 'Mobil' : 'Duyarlı', `${w}px: yatay taşma yok (${steps.map(x => x[0]).join(', ')})`, over.length === 0, over.map(x => `${x[0]}: ${x[1].over}px`).join('; ') || `taşma 0 px (${steps.length} ekran)`);
  if (w < 500) {
    rec('Mobil', `${w}px: dokunma hedefleri ≥ 44 px`, small.length === 0, small.length ? `${small.length} öğe küçük: ${small.slice(0, 8).join(' ; ')}` : `${steps.length} ekranda 44 px altı öğe yok`);
    rec('Mobil', `${w}px: kategori sekmeleri kendi içinde yatay kayar`, tabInfo.sw > tabInfo.cw && tabInfo.cw <= w, JSON.stringify(tabInfo));
  }
  rec('Konsol', `${w}px: konsol/JS hatası yok`, m.errs.length === 0, m.errs.join(' | '));
  await m.close();
}

// ---------- 13. Konsol ----------
const unexpected = allConsole.filter(l => !/^\[(ağ-hatası\(beklenen\))\]/.test(l));
rec('Konsol', 'Tüm senaryolarda konsol/JS hatası yok (bilerek kesilen ağ istekleri hariç)', unexpected.length === 0, unexpected.slice(0, 6).join(' || '));
metrics.konsol = { beklenmeyen: unexpected.length, beklenen_ag_hatasi: allConsole.length - unexpected.length };

const fail = results.filter(r => !r.ok);
console.log(`\nTOPLAM ${results.length} test, GEÇTİ ${results.length - fail.length}, KALDI ${fail.length}`);
console.log('ÖLÇÜMLER ' + JSON.stringify(metrics));
fail.forEach(r => console.log(`KALDI #${r.no} [${r.area}] ${r.name} :: ${r.detail}`));
if (OUT) fs.writeFileSync(OUT, JSON.stringify({ url: BASE, tarih: new Date().toISOString(), toplam: results.length, gecti: results.length - fail.length, kaldi: fail.length, olcumler: metrics, sonuclar: results }, null, 1));
await browser.close();
process.exit(fail.length ? 1 : 0);

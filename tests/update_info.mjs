// YOKLA V4.0 güncelleme bilgisi testi: ana sayfa, alt bilgi ve işletme detayındaki sayı/tarihlerin
// manifest.json ve analiz dosyasındaki GERÇEK değerlerle aynı olduğunu ve Türkiye saatiyle gösterildiğini denetler.
// Kullanım: node update_info.mjs <URL>
import { chromium } from 'playwright-core';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
const BASE = process.argv[2].replace(/[#?].*$/, '');
const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const J = f => JSON.parse(fs.readFileSync(path.join(ROOT, f), 'utf8'));
const m = J('data/metadata/manifest.json');
const cache = process.env.HOME + '/Library/Caches/ms-playwright';
const dir = fs.readdirSync(cache).filter(d => /^chromium-\d/.test(d)).sort().pop();
const browser = await chromium.launch({ executablePath: `${cache}/${dir}/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing` });
let fail = 0;
const ok = (name, cond, detail = '') => { if (!cond) fail++; console.log(`${cond ? 'GEÇTİ' : 'KALDI'} ${name}${detail ? ' :: ' + detail : ''}`); };
const nf = n => Number(n).toLocaleString('tr-TR');
const tr = iso => new Intl.DateTimeFormat('tr-TR', { timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }).format(new Date(iso));
const last = Object.values(m.updates).filter(Boolean).sort().pop();
for (const [w, h] of [[1280, 900], [390, 800]]) {
  const p = await (await browser.newContext({ viewport: { width: w, height: h } })).newPage();
  const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', c => { if (c.type() === 'error') errs.push(c.text()); });
  await p.goto(BASE);
  await p.waitForFunction(() => !document.getElementById('homeStats').hidden);
  const hs = await p.textContent('#homeStats'), ft = await p.textContent('#footerData');
  for (const [where, t] of [['ana sayfa', hs], ['alt bilgi', ft]]) {
    ok(`${w}px ${where}: YOKLA V4.1`, t.includes('YOKLA V4.1'));
    ok(`${w}px ${where}: toplam işletme`, t.includes(nf(m.totals.businesses)), nf(m.totals.businesses));
    ok(`${w}px ${where}: il ve ilçe`, t.includes(`${m.totals.provinces} il`) && t.includes(`${nf(m.totals.districts)} ilçe`));
    ok(`${w}px ${where}: gerçek yorum / analiz`, t.includes(nf(m.totals.reviews_accessed)) && t.includes(nf(m.totals.reviews_analyzed)));
    ok(`${w}px ${where}: son güncelleme TSİ`, t.includes(tr(last)), tr(last));
  }
  ok(`${w}px yatay taşma yok`, await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  // Yorumu olan gerçek bir işletme
  const af = fs.readdirSync(path.join(ROOT, 'data/analysis')).flatMap(il => fs.readdirSync(path.join(ROOT, 'data/analysis', il)).map(f => [il, f]))
    .map(([il, f]) => [il, J(`data/analysis/${il}/${f}`)]).find(([, a]) => a.analyzed > 0);
  const [il, a] = af;
  const prov = J(`data/provinces/${il}/_search.json`); const row = prov.rows.find(r => r[0] === a.id);
  await p.goto(`${BASE}#/il/${il}/${prov.ilceler[row[2]]}/${a.id}`);
  await p.waitForFunction(() => { const e = document.getElementById('detailAiUpd'); return e && !/Yükleniyor/.test(e.textContent); }, null, { timeout: 15000 }).catch(() => {});
  const info = await p.textContent('#detailInfo').catch(() => '');
  ok(`${w}px detay: yorum güncelleme tarihi`, info.includes(tr(a.reviews_updated)), tr(a.reviews_updated));
  ok(`${w}px detay: analiz güncelleme tarihi`, info.includes(tr(a.analyzed_at)), tr(a.analyzed_at));
  ok(`${w}px detay: veri kaynağı ve işletme bilgisi tarihi`, info.includes('Veri kaynağı') && info.includes('İşletme bilgisi son güncelleme') && info.includes(tr(m.updates.businesses)));
  // V4.1: konu tablosu, yeterlilik düzeyi, yorum başına kaynak + toplanma tarihi; az yorumda yüzde yok
  const v = await p.evaluate(() => { const g = id => document.getElementById(id); const vis = e => !e.hidden && getComputedStyle(e).display !== 'none';
    return { aspect: vis(g('aspectCard')), level: g('aspectLevel').innerText, table: g('aspectTable').innerText, score: g('sentimentScoreText').innerText,
      bars: vis(g('sentimentBarRow')), ratios: vis(g('sentimentRatioRow')), sample: g('sentimentSample').innerText, list: g('reviewsList').innerText, sum: g('detailExecutiveSummary').innerText, ascard: g('aspectCard').hidden }; });
  const asp = (a.aspects || []).filter(x => x.pos + x.neu + x.neg > 0);
  ok(`${w}px detay: konu bazlı tablo gerçek sayılarla`, asp.length ? (v.aspect && asp.every(x => v.table.includes(x.title) && v.table.includes(`${x.pos} olumlu`))) : v.ascard, v.table.slice(0, 80));
  if (a.analyzed < 3) {
    ok(`${w}px detay: yetersiz yorumda yüzde/oran gösterilmez`, /Yetersiz yorum/.test(v.score) && !v.bars && !v.ratios && !/%/.test(v.score + v.sample) && /Yetersiz yorum/.test(v.level), v.score);
    ok(`${w}px detay: genel değerlendirme kesin sonuç vermez`, v.sum.includes(a.overall.slice(0, 40)) && /Yetersiz yorum/.test(a.overall));
  }
  const r0 = a.reviews.find(r => r.text);
  ok(`${w}px detay: yorumda kaynak, lisans, toplanma ve yorum tarihi`, v.list.includes('Kaynak: Mangrove Reviews (CC BY 4.0)') && v.list.includes('Toplanma: ' + tr(r0.collected)) && v.list.includes(r0.date.split('-').reverse().join('.')), v.list.slice(-160));
  // Yorumu olmayan işletme: sahte analiz/tarih yok
  const other = prov.rows.find(r => r[0] !== a.id && !fs.existsSync(path.join(ROOT, `data/analysis/${il}/${r[0]}.json`)));
  await p.goto(`${BASE}#/il/${il}/${prov.ilceler[other[2]]}/${other[0]}`);
  await p.waitForFunction(id => document.getElementById('detailBizName').textContent && location.hash.includes(id) && document.getElementById('detailAiUpd'), other[0]);
  await p.waitForTimeout(400);
  const i2 = await p.textContent('#detailInfo');
  ok(`${w}px yorumsuz işletme: yorum yok bilgisi`, i2.includes('Bu işletme için yorum bulunmuyor') && i2.includes('Analiz edilmiş yorum yok'));
  ok(`${w}px yorumsuz işletme: analiz kartı gizli`, await p.evaluate(() => document.getElementById('sentimentCard').hidden && document.getElementById('reviewsCard').hidden && document.getElementById('aspectCard').hidden));
  ok(`${w}px konsol hatası yok`, errs.length === 0, errs.join(' | ').slice(0, 300));
  await p.context().close();
}
await browser.close();
console.log(fail ? `SONUÇ: ${fail} KALDI` : 'SONUÇ: tümü geçti');
process.exit(fail ? 1 : 0);

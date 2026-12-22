// validate.py içindeki check_row'un JavaScript eşi; kurallar validation_rules.json'dan okunur.
// Kullanım: node tests/validate.mjs  → data/ için {toplam, kod_sayilari} JSON'u (Python çıktısıyla aynı olmalı)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const RULES = JSON.parse(fs.readFileSync(path.join(ROOT, 'validation_rules.json'), 'utf8'));
const num = v => typeof v === 'number' && Number.isFinite(v);
const cnt = v => v == null || (Number.isInteger(v) && v >= 0);
export function checkRow(o, cats) {
  const e = [], b = RULES.bbox;
  if (!(typeof o.id === 'string' && new RegExp(RULES.id_pattern).test(o.id))) e.push('id');
  if (!(typeof o.name === 'string' && o.name.trim() && [...o.name].length <= RULES.max_name)) e.push('name');
  if (!cats.has(o.cat)) e.push('cat');
  if (o.lat == null && o.lon == null) { /* koordinat yok: NULL */ }
  else if (!(num(o.lat) && num(o.lon) && b.lat[0] <= o.lat && o.lat <= b.lat[1] && b.lon[0] <= o.lon && o.lon <= b.lon[1])) e.push('coord');
  if (o.rating != null && !(num(o.rating) && RULES.rating[0] <= o.rating && o.rating <= RULES.rating[1])) e.push('rating');
  if (!cnt(o.reviews) || !cnt(o.accessed) || !cnt(o.analyzed)) e.push('count');
  else if ((o.analyzed || 0) > (o.accessed || 0)) e.push('analyzed>accessed');
  if (!RULES.sources.includes(o.src)) e.push('src');
  if (['osm', 'google-manuel', 'overture'].includes(o.src) && (o.rating != null || o.reviews != null)) e.push('osm_rating');
  if (o.web != null && !(typeof o.web === 'string' && new RegExp(RULES.url_pattern).test(o.web))) e.push('web');
  if (!RULES.reliability.includes(o.rel)) e.push('rel');
  if (o.updated != null && !(typeof o.updated === 'string' && new RegExp(RULES.date_pattern).test(o.updated))) e.push('updated');
  return e;
}
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const D = path.join(ROOT, 'data');
  if (process.argv[2] === '--rows') {  // stdin: {cats:[], rows:[{}]} → her satırın hata kodları
    const inp = JSON.parse(fs.readFileSync(0, 'utf8'));
    console.log(JSON.stringify(inp.rows.map(r => checkRow(r, new Set(inp.cats)))));
  } else {
    const cats = new Set(JSON.parse(fs.readFileSync(path.join(D, 'metadata/manifest.json'), 'utf8')).categories.map(c => c.key));
    const counts = {}, ids = new Set(); let total = 0;
    for (const p of JSON.parse(fs.readFileSync(path.join(D, 'indexes/provinces.json'), 'utf8')).provinces)
      for (const d of p.districts) {
        const doc = JSON.parse(fs.readFileSync(path.join(D, 'provinces', p.slug, d.slug + '.json'), 'utf8'));
        for (const row of doc.rows) {
          const o = Object.fromEntries(doc.cols.map((c, i) => [c, row[i]]));
          for (const c of checkRow(o, cats)) counts[c] = (counts[c] || 0) + 1;
          if (ids.has(o.id)) counts.dup = (counts.dup || 0) + 1;
          ids.add(o.id); total++;
        }
      }
    console.log(JSON.stringify({ toplam: total, kod_sayilari: counts }));
  }
}

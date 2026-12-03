// Excel'den kopyalanan (sekme ayraçlı) veya CSV metnini çocuk listesine çevirir.

export function parseTable(text) {
  text = String(text || '').replace(/^﻿/, '');
  const firstLine = text.split(/\r?\n/).find(l => l.trim()) || '';
  const delim = ['\t', ';', ','].map(d => [d, firstLine.split(d).length]).sort((a, b) => b[1] - a[1])[0][0];
  const rows = [];
  let row = [], cell = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"' && cell === '') quoted = true;
    else if (c === delim) { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      row.push(cell); cell = '';
      rows.push(row); row = [];
    } else cell += c;
  }
  row.push(cell);
  rows.push(row);
  return rows.map(r => r.map(c => c.trim())).filter(r => r.some(c => c));
}

const norm = s => s.toLocaleLowerCase('tr').replace(/[^a-zçğıöşü0-9]/g, '');
const HEADERS = {
  name: ['ad', 'adi', 'adsoyad', 'isim', 'cocuk', 'çocuk', 'çocukadı', 'name', 'ad soyad'],
  birth: ['dogum', 'doğum', 'dogumtarihi', 'doğumtarihi', 'birth', 'birthdate'],
  therapist: ['terapist', 'ergoterapist', 'sorumlu', 'therapist', 'atananterapist', 'atanan terapist'],
  focus: ['calisilan', 'çalışılan', 'hedef', 'hedefler', 'calisilanlar', 'çalışılanlar', 'focus'],
  summary: ['ozet', 'özet', 'summary'],
  status: ['durum', 'status']
};

// "Donuk" (dondurulmuş) -> 'paused'; ayrıldı/pasif -> 'ended'; aktif veya boş -> ''. Parantez içinde "(Donuk)" yazan her hücre de donuk sayılır.
export function parseStatus(v) {
  const t = String(v || '').toLocaleLowerCase('tr');
  if (/donuk|dondur/.test(t)) return 'paused';
  if (/ayrıl|ayril|pasif|iptal/.test(t)) return 'ended';
  return '';
}

export function parseDate(s) {
  s = String(s || '').trim();
  let m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
  let y, mo, d;
  if (m) [, y, mo, d] = m;
  else if ((m = s.match(/^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$/))) [, d, mo, y] = m;
  else return '';
  y = +y; mo = +mo; d = +d;
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return '';
  return `${y}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

// rows -> { children: [{name, birth, therapist, focus:[], summary}], skipped: [satır no] }
export function mapChildren(rows) {
  if (!rows.length) return { children: [], skipped: [], hasHeader: false };
  const first = rows[0].map(norm);
  const col = {};
  for (const [key, names] of Object.entries(HEADERS)) {
    const i = first.findIndex(h => names.map(norm).includes(h));
    if (i >= 0) col[key] = i;
  }
  const hasHeader = col.name !== undefined;
  if (!hasHeader) col.name = 0;
  const body = hasHeader ? rows.slice(1) : rows;
  const children = [], skipped = [];
  body.forEach((r, idx) => {
    const name = (r[col.name] || '').trim();
    if (!name) { skipped.push(idx + 1 + (hasHeader ? 1 : 0)); return; }
    children.push({
      name,
      birth: col.birth !== undefined ? parseDate(r[col.birth]) : '',
      therapist: col.therapist !== undefined ? (r[col.therapist] || '').trim() : '',
      focus: col.focus !== undefined ? (r[col.focus] || '').split(/[|;\n]/).map(s => s.trim()).filter(Boolean) : [],
      summary: col.summary !== undefined ? (r[col.summary] || '').trim() : '',
      status: (col.status !== undefined ? parseStatus(r[col.status]) : '') || (r.some(x => /\(\s*donuk\s*\)/i.test(x)) ? 'paused' : '')
    });
  });
  return { children, skipped, hasHeader };
}

// Yalnızca tanınan sütunları (ad, doğum, terapist, çalışılan) bırakır; TC, telefon, veli gibi sütunlar hiç okunmaz.
export function keepColumns(rows) {
  if (!rows.length) return rows;
  const first = rows[0].map(norm);
  const keep = first.map((h, i) => ['name', 'birth', 'therapist', 'focus'].some(k => HEADERS[k].map(norm).includes(h)) ? i : -1).filter(i => i >= 0);
  return keep.length ? rows.map(r => keep.map(i => r[i] ?? '')) : rows;
}

// Birden çok sayfa (ör. her ergoterapist için bir sayfa) tek tabloya birleştirilir.
// Sayfada "Terapist" sütunu yoksa ve ad sütunu olan birden çok sayfa varsa, sayfa adı terapist adı sayılır.
export function combineSheets(sheets) {
  const colIdx = (rows, key) => (rows[0] || []).map(norm).findIndex(h => HEADERS[key].map(norm).includes(h));
  const usable = sheets.filter(sh => colIdx(sh.rows, 'name') >= 0);
  if (!usable.length) return sheets.length ? keepColumns(sheets[0].rows) : [];
    const bySheet = usable.length > 1;
  const out = [['Ad Soyad', 'Doğum Tarihi', 'Terapist', 'Çalışılan', 'Durum']];
  const seen = new Set(); // aynı çocuk birden çok sayfada geçebilir (özet + terapist sayfaları): ilk satır geçerli
  for (const { name, rows } of usable) {
    const n = colIdx(rows, 'name'), b = colIdx(rows, 'birth'), t = colIdx(rows, 'therapist'), f = colIdx(rows, 'focus'), d = colIdx(rows, 'status');
    for (const r of rows.slice(1)) {
      const nm = String(r[n] ?? '').trim();
      if (!nm) continue;
      if (seen.has(nm.toLocaleLowerCase('tr'))) continue;
      seen.add(nm.toLocaleLowerCase('tr'));
      const own = t >= 0 ? String(r[t] ?? '').trim() : '';
      const status = (d >= 0 ? parseStatus(r[d]) : '') || (r.some(x => /\(\s*donuk\s*\)/i.test(String(x))) ? 'paused' : '');
      out.push([r[n], b >= 0 ? r[b] ?? '' : '', own || (bySheet ? name : ''), f >= 0 ? r[f] ?? '' : '', status === 'paused' ? 'Donuk' : status === 'ended' ? 'Ayrıldı' : '']);
    }
  }
  return out;
}

const TITLES = ['hn', 'hanım', 'hanim', 'bey', 'hoca', 'ergoterapist', 'ergoterapisti', 'et', 'uzm', 'uzman', 'dr'];
const words = s => String(s || '').toLocaleLowerCase('tr').split(/\s+/).map(w => w.replace(/\.$/, '')).filter(w => w && !TITLES.includes(w));
const key = s => words(s).join('').replace(/[^a-zçğıöşü0-9@.]/g, '');
// Excel'deki terapist adını tanımlı kişilerle eşleştirir: unvanlar (hoca, ergoterapist…) yok sayılır;
// tam ad/e-posta eşleşmezse, tek eşleşen ilk ad kullanılır.
export function matchMember(raw, members) {
  const k = key(raw);
  if (!k) return null;
  const exact = members.find(m => key(m.name) === k || key(m.id) === k);
  if (exact) return exact;
  const first = s => (words(s)[0] || '').replace(/[^a-zçğıöşü0-9]/g, '');
  const same = members.filter(m => first(m.name) === first(raw));
  return same.length === 1 && first(raw) ? same[0] : null;
}

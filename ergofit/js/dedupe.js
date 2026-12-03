// Aynı çocuğun iki kayıtta geçmesi (ör. farklı yazılmış ad) için bulma ve birleştirme yardımcıları.

const FOLD = { ı: 'i', İ: 'i', ş: 's', Ş: 's', ğ: 'g', Ğ: 'g', ü: 'u', Ü: 'u', ö: 'o', Ö: 'o', ç: 'c', Ç: 'c' };
const fold = s => String(s || '').replace(/[ıİşŞğĞüÜöÖçÇ]/g, c => FOLD[c]).toLowerCase();
// Büyük/küçük harf, Türkçe karakter, fazla boşluk ve kelime sırası farkı yok sayılır
export const nameTokens = name => fold(name).split(/[^a-z0-9]+/).filter(Boolean);
export const nameKey = name => nameTokens(name).sort().join(' ');

function relation(a, b) {
  const ta = nameTokens(a.name), tb = nameTokens(b.name);
  if (!ta.length || !tb.length) return null;
  if (nameKey(a.name) === nameKey(b.name)) return 'exact';
  const [small, big] = ta.length <= tb.length ? [ta, tb] : [tb, ta];
  // Biri diğerinin kelime altkümesi (örn. "Efe Ahlas" / "Efe Ahlas Örnek"): olası eşleşme, elle onaylanır
  if (small.length >= 2 && small.every(t => big.includes(t))) return 'similar';
  return null;
}
const richness = c => (c.birth ? 1 : 0) + Object.keys(c.focus || {}).length + (c.summary ? 1 : 0);

// Çiftleri döner: { keep, drop, kind }. Daha eski kayıt (geçmişi olan) saklanır.
export function findDuplicates(children) {
  const list = [...children].sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0) || richness(b) - richness(a) || a.id.localeCompare(b.id));
  const out = [], used = new Set();
  for (let i = 0; i < list.length; i++) {
    for (let j = i + 1; j < list.length; j++) {
      if (used.has(list[j].id) || used.has(list[i].id)) continue;
      const kind = relation(list[i], list[j]);
      if (kind) { out.push({ keep: list[i], drop: list[j], kind }); used.add(list[j].id); }
    }
  }
  return out.sort((a, b) => (a.kind === b.kind ? 0 : a.kind === 'exact' ? -1 : 1));
}

// Saklanan kayda eklenecek bilgiler: boş olan terapist/doğum tarihi ve eksik çalışmalar
export function mergePatch(keep, drop) {
  const patch = {};
  const hasT = c => c.therapistEmail || c.therapistName;
  if (!hasT(keep) && hasT(drop)) { patch.therapistEmail = drop.therapistEmail || ''; patch.therapistName = drop.therapistName || ''; }
  if (!keep.birth && drop.birth) patch.birth = drop.birth;
  // Durum: daha "pasif" olan kazanır (donuk/ayrıldı bilgisi kaybolmasın)
  const rank = { active: 0, paused: 1, ended: 2 };
  const ks = keep.status || 'active', ds = drop.status || 'active';
  if (rank[ds] > rank[ks]) patch.status = ds;
  if (!keep.summary && drop.summary) {
    patch.summary = drop.summary;
    for (const k of ['summaryBy', 'summaryNoteCount']) if (drop[k] !== undefined) patch[k] = drop[k];
  }
  const have = new Set(Object.values(keep.focus || {}).map(f => fold(f.text)));
  for (const [id, f] of Object.entries(drop.focus || {})) if (!have.has(fold(f.text))) patch[`focus.${id}`] = f;
  return patch;
}

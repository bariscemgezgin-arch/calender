// Duyu profili kaydı için alan tanımları. Ölçeğin soruları ve norm tabloları bilerek burada YOK (lisanslı materyal):
// ergoterapist, resmi formdan hesaplanan ham puanı ve sınıflamayı buraya girer.

export const VERSIONS = [
  'Bebek (0-6 ay)', 'Yürümeye başlayan (7-35 ay)', 'Çocuk (3-14 yaş)', 'Okul arkadaşı (3-14 yaş)', 'Diğer / belirtilmemiş'
];
export const FILLED_BY = ['Anne', 'Baba', 'Bakım veren', 'Öğretmen', 'Diğer'];

export const QUADRANTS = [
  { key: 'seeking', label: 'Arama', hint: 'Duyusal girdiyi aktif arar' },
  { key: 'avoiding', label: 'Kaçınma', hint: 'Duyusal girdiden uzaklaşır' },
  { key: 'sensitivity', label: 'Duyarlılık', hint: 'Girdiyi hemen fark eder' },
  { key: 'registration', label: 'Kayıt', hint: 'Girdiyi geç fark eder' }
];
export const SECTIONS = [
  { key: 'auditory', label: 'İşitsel' },
  { key: 'visual', label: 'Görsel' },
  { key: 'touch', label: 'Dokunsal' },
  { key: 'movement', label: 'Hareket' },
  { key: 'body', label: 'Beden pozisyonu' },
  { key: 'oral', label: 'Oral' },
  { key: 'conduct', label: 'Davranış' },
  { key: 'social', label: 'Sosyal-duygusal' },
  { key: 'attention', label: 'Dikkat' }
];
export const LEVELS = [
  { v: 1, label: 'Çok daha az' },
  { v: 2, label: 'Daha az' },
  { v: 3, label: 'Çoğu çocuk gibi' },
  { v: 4, label: 'Daha fazla' },
  { v: 5, label: 'Çok daha fazla' }
];
export const levelLabel = v => LEVELS.find(l => l.v === Number(v))?.label || '';

// Form alanlarından {anahtar: {raw, level}} çıkarır; boş satırlar atılır, geçersiz değer hata verir.
export function parseScores(form, defs, prefix) {
  const out = {};
  for (const d of defs) {
    const rawStr = String(form[`${prefix}_${d.key}_raw`] ?? '').trim();
    const level = Number(form[`${prefix}_${d.key}_level`] || 0);
    if (rawStr === '' && !level) continue;
    const raw = rawStr === '' ? null : Number(rawStr);
    if (raw !== null && (!Number.isInteger(raw) || raw < 0 || raw > 300)) throw new Error(`${d.label}: ham puan 0-300 arası tam sayı olmalı`);
    if (level && !LEVELS.some(l => l.v === level)) throw new Error(`${d.label}: geçersiz sınıflama`);
    out[d.key] = { raw, level: level || null };
  }
  return out;
}

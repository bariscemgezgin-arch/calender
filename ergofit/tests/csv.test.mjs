import test from 'node:test';
import assert from 'node:assert/strict';
import { parseTable, mapChildren, parseDate, combineSheets, matchMember } from '../js/csv.js';

test('başlıklı noktalı virgül CSV', () => {
  const { children, hasHeader } = mapChildren(parseTable('Ad Soyad;Doğum Tarihi;Terapist;Çalışılan\nAda Test;05.03.2019;Ayşe;"kalem tutma; makas"\nBora Test;;;'));
  assert.equal(hasHeader, true);
  assert.equal(children.length, 2);
  assert.deepEqual(children[0], { name: 'Ada Test', birth: '2019-03-05', therapist: 'Ayşe', focus: ['kalem tutma', 'makas'], summary: '', status: '' });
});

test('Excel yapıştırması (sekme), başlıksız', () => {
  const { children, hasHeader } = mapChildren(parseTable('Ada Test\nBora Test\n\nCem Test'));
  assert.equal(hasHeader, false);
  assert.deepEqual(children.map(c => c.name), ['Ada Test', 'Bora Test', 'Cem Test']);
});

test('tırnak içinde virgül ve satır sonu', () => {
  const rows = parseTable('ad,not\n"Ada, Test","a\nb"\n');
  assert.deepEqual(rows[1], ['Ada, Test', 'a\nb']);
});

test('tarih biçimleri', () => {
  assert.equal(parseDate('2020-1-9'), '2020-01-09');
  assert.equal(parseDate('9/1/2020'), '2020-01-09');
  assert.equal(parseDate('31.02.2020'), '');
  assert.equal(parseDate('abc'), '');
});

test('her terapist için ayrı sayfa: sayfa adı terapist olur', () => {
  const rows = combineSheets([
    { name: 'Ayşe', rows: [['Ad Soyad', 'Doğum Tarihi', 'TC'], ['Ada Test', '2019-01-02', '1']] },
    { name: 'Mehmet', rows: [['Ad Soyad'], ['Bora Test'], ['']] },
    { name: 'İstatistik', rows: [['Tarih', 'Sayı'], ['x', 1]] }
  ]);
  const { children } = mapChildren(rows);
  assert.deepEqual(children.map(c => [c.name, c.therapist, c.birth]), [['Ada Test', 'Ayşe', '2019-01-02'], ['Bora Test', 'Mehmet', '']]);
});

test('tek sayfa + istatistik sayfası: sayfa adı terapist sayılmaz', () => {
  const rows = combineSheets([{ name: 'Öğrenciler', rows: [['Ad Soyad'], ['Ada Test']] }, { name: 'Kayıt', rows: [['Tarih'], ['1']] }]);
  assert.equal(mapChildren(rows).children[0].therapist, '');
});

test('terapist sütunu varsa sayfa adı kullanılmaz', () => {
  const rows = combineSheets([{ name: 'A', rows: [['Ad', 'Terapist'], ['Ada', 'Ayşe']] }, { name: 'B', rows: [['Ad'], ['Bora']] }]);
  assert.deepEqual(mapChildren(rows).children.map(c => c.therapist), ['Ayşe', 'B']);
});

test('terapist adı eşleştirme', () => {
  const ms = [{ id: 'a@x.com', name: 'Ayşe Yılmaz' }, { id: 'm@x.com', name: 'Mehmet Kaya' }, { id: 'm2@x.com', name: 'Mehmet Demir' }];
  assert.equal(matchMember('Ayşe Yılmaz', ms).id, 'a@x.com');
  assert.equal(matchMember('AYŞE hn', ms).id, 'a@x.com');
  assert.equal(matchMember('Mehmet', ms), null); // iki Mehmet: belirsiz
  assert.equal(matchMember('mehmet kaya', ms).id, 'm@x.com');
  assert.equal(matchMember('', ms), null);
});

test('atama dosyası düzeni: Atama sayfası + terapist sayfaları + özet; çocuklar çift sayılmaz', () => {
  const rows = combineSheets([
    { name: 'Atama', rows: [['Sıra', 'Ad Soyad', 'Atanan terapist'], [1, 'Ada TEST', 'Barış hoca'], [2, 'Bora TEST', 'Aleyna hoca']] },
    { name: 'Özet', rows: [['Sıklık grubuna göre dağılım'], ['']] },
    { name: 'Barış hoca', rows: [['Ad Soyad', 'Görülme'], ['Ada TEST', 8]] },
    { name: 'Aleyna hoca', rows: [['Ad Soyad', 'Görülme'], ['Bora TEST', 8]] }
  ]);
  const { children } = mapChildren(rows);
  assert.deepEqual(children.map(c => [c.name, c.therapist]), [['Ada TEST', 'Barış hoca'], ['Bora TEST', 'Aleyna hoca']]);
  assert.equal(matchMember('Barış hoca', [{ id: 'b@x', name: 'Barış' }]).id, 'b@x');
});

test('üye adında unvan (Ergoterapist …) olsa da eşleşir', () => {
  const ms = [{ id: 'b@x', name: 'Ergoterapist Barış Cem' }, { id: 'a@x', name: 'Ergoterapist Aleyna' }];
  assert.equal(matchMember('Barış hoca', ms).id, 'b@x');
  assert.equal(matchMember('Aleyna hoca', ms).id, 'a@x');
  assert.equal(matchMember('Ergoterapist Aleyna Hn.', ms).id, 'a@x');
  assert.equal(matchMember('Zeynep hoca', ms), null);
});

test('Durum sütunu ve (Donuk) yazan hücreler pasif sayılır', () => {
  const rows = combineSheets([{ name: 'Öğrenciler', rows: [
    ['ID', 'Ad Soyad', 'Doğum Tarihi', 'Branşlar', 'Durum'],
    ['1', 'Ada Test', '2019-01-02', 'Gelişim (Donuk)', 'Donuk'],
    ['2', 'Bora Test', '2020-01-02', 'Gelişim', 'Aktif'],
    ['3', 'Cem Test', '', 'Gelişim (Donuk)', '']
  ] }]);
  assert.deepEqual(mapChildren(rows).children.map(c => [c.name, c.status]), [['Ada Test', 'paused'], ['Bora Test', ''], ['Cem Test', 'paused']]);
});

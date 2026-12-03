import test from 'node:test';
import assert from 'node:assert/strict';
import { findDuplicates, mergePatch, nameKey } from '../js/dedupe.js';

const c = (id, name, createdAt, extra = {}) => ({ id, name, createdAt, ...extra });

test('büyük/küçük harf, Türkçe karakter, boşluk, sıra farkı', () => {
  assert.equal(nameKey('Ahlas  EFE'), nameKey('efe ahlas'));
  assert.equal(nameKey('Işık ÇAĞLAR'), nameKey('isik caglar'));
});
test('kesin eşleşme: eski kayıt saklanır, yeni silinir', () => {
  const d = findDuplicates([c('n', 'AHLAS EFE', 200, { therapistName: 'Barış hoca' }), c('o', 'Ahlas  Efe', 100), c('x', 'Başka Çocuk', 150)]);
  assert.equal(d.length, 1); assert.equal(d[0].keep.id, 'o'); assert.equal(d[0].drop.id, 'n'); assert.equal(d[0].kind, 'exact');
});
test('altküme isimler olası eşleşme olarak işaretlenir; tek kelimelik eşleşme sayılmaz', () => {
  const d = findDuplicates([c('a', 'Efe Ahlas', 1), c('b', 'Efe Ahlas Örnek', 2), c('c', 'Efe Kaya', 3), c('d', 'Efe', 4)]);
  assert.equal(d.length, 1); assert.equal(d[0].kind, 'similar');
});
test('birleştirme: boş terapist ve doğum tarihi tamamlanır, dolu olana dokunulmaz', () => {
  const keep = c('o', 'A B', 1, { focus: { f1: { text: 'Makas' } } });
  const drop = c('n', 'a b', 2, { therapistEmail: 't@x', therapistName: 'Barış', birth: '2020-01-02', focus: { f2: { text: 'makas' }, f3: { text: 'Boya' } } });
  assert.deepEqual(mergePatch(keep, drop), { therapistEmail: 't@x', therapistName: 'Barış', birth: '2020-01-02', 'focus.f3': { text: 'Boya' } });
  assert.deepEqual(mergePatch({ ...keep, therapistName: 'Aleyna', birth: '2019-01-01' }, drop), { 'focus.f3': { text: 'Boya' } });
});
test('üç aynı kayıt: ikisi de en eskiyle birleşir', () => {
  const d = findDuplicates([c('a', 'Ada Test', 1), c('b', 'ada test', 2), c('c', 'ADA TEST', 3)]);
  assert.deepEqual(d.map(x => [x.keep.id, x.drop.id]), [['a', 'b'], ['a', 'c']]);
});

test('birleştirme: donuk durumu, özet ve eksik bilgiler tek kayıtta toplanır', () => {
  const keep = c('o', 'A B', 1, { status: 'active' });
  const drop = c('n', 'a b', 2, { status: 'paused', summary: 'Özet', birth: '2020-01-02' });
  assert.deepEqual(mergePatch(keep, drop), { birth: '2020-01-02', status: 'paused', summary: 'Özet' });
  assert.deepEqual(mergePatch({ ...keep, status: 'paused' }, { ...drop, status: 'active', summary: '', birth: '' }), {});
});

import test from 'node:test';
import assert from 'node:assert/strict';
import { parseScores, QUADRANTS, levelLabel } from '../js/sensory.js';

test('dolu satırlar alınır, boşlar atılır', () => {
  const s = parseScores({ q_seeking_raw: '42', q_seeking_level: '4', q_avoiding_raw: '', q_avoiding_level: '', q_sensitivity_raw: '30', q_sensitivity_level: '' }, QUADRANTS, 'q');
  assert.deepEqual(s, { seeking: { raw: 42, level: 4 }, sensitivity: { raw: 30, level: null } });
});
test('geçersiz puan reddedilir', () => {
  assert.throws(() => parseScores({ q_seeking_raw: '-3' }, QUADRANTS, 'q'));
  assert.throws(() => parseScores({ q_seeking_raw: '4.5' }, QUADRANTS, 'q'));
  assert.throws(() => parseScores({ q_seeking_raw: 'abc' }, QUADRANTS, 'q'));
});
test('sınıflama etiketi', () => { assert.equal(levelLabel(3), 'Çoğu çocuk gibi'); assert.equal(levelLabel(9), ''); });

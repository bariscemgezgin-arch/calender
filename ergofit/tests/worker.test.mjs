import test from 'node:test';
import assert from 'node:assert/strict';
import { verifyIdToken } from '../worker/summary-worker.js';

const enc = o => Buffer.from(JSON.stringify(o)).toString('base64url');
const { publicKey, privateKey } = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
const jwk = { ...(await crypto.subtle.exportKey('jwk', publicKey)), kid: 'k1', alg: 'RS256' };
const jwks = { keys: [jwk] };
const NOW = 1_800_000_000;

async function mint(over = {}, key = privateKey) {
  const h = enc({ alg: 'RS256', kid: 'k1' });
  const p = enc({ aud: 'proj', iss: 'https://securetoken.google.com/proj', sub: 'u1', iat: NOW - 10, exp: NOW + 3000, email: 'a@b.c', email_verified: true, ...over });
  const sig = Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, new TextEncoder().encode(`${h}.${p}`))).toString('base64url');
  return `${h}.${p}.${sig}`;
}

test('geçerli token kabul edilir', async () => {
  assert.equal((await verifyIdToken(await mint(), 'proj', jwks, NOW)).email, 'a@b.c');
});
test('süresi dolmuş, yanlış proje, doğrulanmamış e-posta reddedilir', async () => {
  await assert.rejects(verifyIdToken(await mint({ exp: NOW - 1 }), 'proj', jwks, NOW));
  await assert.rejects(verifyIdToken(await mint({ aud: 'baska', iss: 'https://securetoken.google.com/baska' }), 'proj', jwks, NOW));
  await assert.rejects(verifyIdToken(await mint({ email_verified: false }), 'proj', jwks, NOW));
});
test('başka anahtarla imzalanmış token reddedilir', async () => {
  const other = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
  await assert.rejects(verifyIdToken(await mint({}, other.privateKey), 'proj', jwks, NOW));
});
test('bozuk token reddedilir', async () => {
  await assert.rejects(verifyIdToken('abc', 'proj', jwks, NOW));
});

import worker from '../worker/summary-worker.js';

async function callWorker(geminiHandler, env = {}) {
  const realFetch = globalThis.fetch, calls = [];
  const { default: _ } = { default: null };
  globalThis.fetch = async (url, init) => {
    url = String(url);
    if (url.includes('securetoken')) return new Response(JSON.stringify(jwks));
    if (url.includes('firestore.googleapis.com')) return new Response(JSON.stringify({ fields: { role: { stringValue: 'editor' } } }));
    if (url.includes('generativelanguage')) { calls.push(url); return geminiHandler(url); }
    throw new Error('unexpected ' + url);
  };
  try {
    const now = Math.floor(Date.now() / 1000);
    const token = await mint({ iat: now - 10, exp: now + 3000, email: 'ed@x.com' });
    const res = await worker.fetch(new Request('https://w.example', {
      method: 'POST', headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json', origin: 'https://bariscemgezgin-arch.github.io' },
      body: JSON.stringify({ system: 's', user: 'u' })
    }), { FIREBASE_PROJECT_ID: 'proj', GEMINI_API_KEY: 'k', ...env });
    return { status: res.status, body: await res.json(), calls };
  } finally { globalThis.fetch = realFetch; }
}
const ok = text => new Response(JSON.stringify({ candidates: [{ content: { parts: [{ text }] } }] }));

test('worker: model bulunamazsa sıradaki modele geçer', async () => {
  const r = await callWorker(url => url.includes('gemini-3.5-flash-lite') ? new Response('{"error":{"message":"models/x is not found"}}', { status: 404 }) : ok('Özet metni'));
  assert.equal(r.status, 200); assert.equal(r.body.summary, 'Özet metni'); assert.equal(r.calls.length, 2);
});
test('worker: yanlış anahtar gerçek sebebi gösterir ve diğer modelleri denemez', async () => {
  const r = await callWorker(() => new Response('{"error":{"message":"API key not valid"}}', { status: 403 }));
  assert.equal(r.status, 502); assert.match(r.body.error, /403.*API key not valid/); assert.equal(r.calls.length, 1);
});
test('worker: anahtar hiç yoksa açık mesaj verir', async () => {
  const r = await callWorker(() => new Response('{"error":{"message":"API key missing"}}', { status: 400 }), { GEMINI_API_KEY: '' });
  assert.match(r.body.error, /GEMINI_API_KEY/);
});
test('worker: kota dolunca kota mesajı', async () => {
  const r = await callWorker(() => new Response('{}', { status: 429 }));
  assert.match(r.body.error, /kota/);
});

// Izolované testy handleru: žádný skutečný účet Google ani síť.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import handler from '../server/api/google.js';

const origin = 'https://calendar13x28.github.io';
const configuredKey = 'test-only-encryption-key';
function response() {
  return { code: 200, payload: undefined, headers: {},
    setHeader(k,v) { this.headers[k] = v; },
    status(n) { this.code = n; return this; },
    json(x) { this.payload = x; return this; },
    end() { return this; }
  };
}
async function call(body, { method = 'POST', from = origin } = {}) {
  const res = response();
  await handler({ method, headers: { origin: from }, body }, res);
  return res;
}
async function withMock(key, fn) {
  const prev = Object.fromEntries(['ENC_KEY','GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET'].map(k => [k, process.env[k]]));
  const originalFetch = globalThis.fetch;
  if (key === undefined) delete process.env.ENC_KEY; else process.env.ENC_KEY = key;
  process.env.GOOGLE_CLIENT_ID = 'test-id';
  process.env.GOOGLE_CLIENT_SECRET = 'test-secret';
  const calls = [];
  globalThis.fetch = async (url, opt) => {
    calls.push([url, opt]);
    const params = new URLSearchParams(opt.body);
    if (params.get('grant_type') === 'authorization_code') {
      return { status: 200, json: async () => ({ access_token: 'test-access', refresh_token: 'test-refresh', expires_in: 3600, scope: 'test' }) };
    }
    assert.equal(params.get('grant_type'), 'refresh_token');
    assert.equal(params.get('refresh_token'), 'test-refresh');
    return { status: 200, json: async () => ({ access_token: 'test-renewed', expires_in: 3600, scope: 'test' }) };
  };
  try { await fn(calls); }
  finally {
    globalThis.fetch = originalFetch;
    for (const [k,v] of Object.entries(prev)) { if (v === undefined) delete process.env[k]; else process.env[k] = v; }
  }
}

for (const [name, key] of [['chybí',undefined],['prázdný',''],['jen mezery','   ']]) {
  test('ENC_KEY ' + name + ': žádná akce ani požadavek do Google', async () => {
    await withMock(key, async calls => {
      for (const body of [{action:'exchange', code:'test-code'}, {action:'refresh', blob:'x'}, {action:'revoke', blob:'x'}]) {
        const res = await call(body);
        assert.equal(res.code, 503);
        assert.deepEqual(res.payload, {error:'server'});
        assert.equal(res.headers['Cache-Control'], 'no-store');
      }
      assert.equal(calls.length, 0);
    });
  });
}
test('platný klíč: stejný formát a funkční výměna i obnova', async () => {
  await withMock(configuredKey, async calls => {
    const exchange = await call({action:'exchange', code:'test-code'});
    assert.equal(exchange.code, 200);
    assert.equal(exchange.payload.access_token, 'test-access');
    assert.equal(typeof exchange.payload.blob, 'string');
    assert.notEqual(exchange.payload.blob, 'test-refresh');
    const refresh = await call({action:'refresh', blob:exchange.payload.blob});
    assert.equal(refresh.code, 200);
    assert.equal(refresh.payload.access_token, 'test-renewed');
    assert.equal(calls.length, 2);
  });
});
test('neplatný blob zůstává odmítnut bez volání Google', async () => {
  await withMock(configuredKey, async calls => {
    const res = await call({action:'refresh', blob:'bad'});
    assert.equal(res.code, 401);
    assert.equal(calls.length, 0);
  });
});
test('OPTIONS, nepovolená metoda a origin zůstávají beze změny', async () => {
  await withMock(undefined, async calls => {
    assert.equal((await call({}, {method:'OPTIONS'})).code, 204);
    assert.equal((await call({}, {method:'GET'})).code, 405);
    assert.equal((await call({}, {from:'https://example.test'})).code, 403);
    assert.equal(calls.length, 0);
  });
});

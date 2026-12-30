// Test offline vrstvy (sw.js) bez prohlížeče: síť i úložiště jsou nahrazené jednoduchými náhražkami.
// Spuštění: node tests/sw-test.js [cesta k sw.js]
const fs = require('fs'), path = require('path');
const src = fs.readFileSync(process.argv[2] || path.join(__dirname, '..', 'sw.js'), 'utf8');
const store = new Map(); let net = null; const results = [];
const R = (body, status = 200, type = 'basic') => ({ ok: status >= 200 && status < 300, status, type, body, clone() { return R(body, status, type); } });
global.Response = { error: () => ({ ok: false, status: 0, type: 'error', body: 'ERROR' }) };
global.caches = {
  open: async () => ({ put: async (req, r) => store.set(req.url, r), addAll: async () => {} }),
  match: async (req) => store.get(typeof req === 'string' ? 'https://x.github.io' + req : req.url),
  keys: async () => [], delete: async () => true };
global.fetch = async (req) => { if (net === 'down') throw new Error('offline'); return net(req); };
const handlers = {};
global.self = { addEventListener: (n, f) => (handlers[n] = f), skipWaiting() {}, clients: { claim() {} } };
global.location = { origin: 'https://x.github.io' };
eval(src);
const run = async (url, mode = 'no-cors') => { let p; handlers.fetch({ request: { url, method: 'GET', mode }, respondWith: x => (p = x) }); return p; };
const check = (n, ok, d = '') => results.push([n, !!ok, d]);
const tick = () => new Promise(r => setTimeout(r, 10));
(async () => {
  store.set('https://x.github.io/index.html', R('APP'));
  net = () => R('NOVÁ VERZE'); await run('https://x.github.io/index.html', 'navigate'); await tick();
  check('úspěšná odpověď se uloží', store.get('https://x.github.io/index.html').body === 'NOVÁ VERZE');
  net = () => R('Chyba serveru', 500); const r1 = await run('https://x.github.io/index.html', 'navigate'); await tick();
  check('chybová odpověď nepřepíše uloženou kopii', store.get('https://x.github.io/index.html').body === 'NOVÁ VERZE');
  check('při chybě serveru se otevře uložená aplikace', r1.body === 'NOVÁ VERZE', r1.body);
  net = 'down'; const r2 = await run('https://x.github.io/icons/neni.png');
  check('offline: chybějící obrázek nedostane místo sebe HTML', !r2 || r2.ok === false, r2 && r2.body);
  const r3 = await run('https://x.github.io/', 'navigate');
  check('offline: otevření aplikace vrátí uloženou kopii', r3 && r3.body === 'NOVÁ VERZE', r3 && r3.body);
  let ok = 0; for (const [n, p, d] of results) { if (p) ok++; console.log((p ? 'PROŠLO  ' : 'SELHALO ') + n + (p || !d ? '' : '  →  ' + d)); }
  console.log(`\n${ok}/${results.length} prošlo`); process.exit(ok === results.length ? 0 : 1);
})();

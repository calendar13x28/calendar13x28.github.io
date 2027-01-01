// Malý server pro Kalendář 13 × 28: drží tajný klíč Googlu a vyměňuje dlouhodobé přihlášení za krátké.
// Nic neukládá. Dlouhodobé přihlášení (refresh token) dostane aplikace zašifrované klíčem serveru,
// takže ho bez serveru nejde použít a server zase nemá žádnou databázi uživatelů.
import crypto from 'node:crypto';

const ORIGINS = ['https://calendar13x28.github.io'];
const TOKEN_URL = 'https://oauth2.googleapis.com/token';
const key = () => crypto.createHash('sha256').update(process.env.ENC_KEY).digest();
const b64u = b => Buffer.from(b).toString('base64url');

function seal(text) {
  const iv = crypto.randomBytes(12), c = crypto.createCipheriv('aes-256-gcm', key(), iv);
  const enc = Buffer.concat([c.update(text, 'utf8'), c.final()]);
  return b64u(Buffer.concat([iv, c.getAuthTag(), enc]));
}
function open(blob) {
  const raw = Buffer.from(String(blob), 'base64url');
  const d = crypto.createDecipheriv('aes-256-gcm', key(), raw.subarray(0, 12));
  d.setAuthTag(raw.subarray(12, 28));
  return Buffer.concat([d.update(raw.subarray(28)), d.final()]).toString('utf8');
}
async function google(params) {
  const r = await fetch(TOKEN_URL, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ client_id: process.env.GOOGLE_CLIENT_ID, client_secret: process.env.GOOGLE_CLIENT_SECRET, ...params }) });
  return { status: r.status, body: await r.json().catch(() => ({})) };
}

export default async function handler(req, res) {
  const origin = req.headers.origin || '';
  if (ORIGINS.includes(origin)) { res.setHeader('Access-Control-Allow-Origin', origin); res.setHeader('Vary', 'Origin'); }
  res.setHeader('Access-Control-Allow-Methods', 'POST, OPTIONS'); res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
  res.setHeader('Cache-Control', 'no-store');
  if (req.method === 'OPTIONS') return res.status(204).end();
  if (req.method !== 'POST') return res.status(405).json({ error: 'method' });
  if (!ORIGINS.includes(origin)) return res.status(403).json({ error: 'origin' });
  // Bez nakonfigurovaného klíče nesmíme vydat ani otevřít obnovovací token.
  if (!process.env.ENC_KEY || !process.env.ENC_KEY.trim()) return res.status(503).json({ error: 'server' });
  const b = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});
  try {
    if (b.action === 'exchange') { // jednorázový kód z přihlašovacího okna Googlu → přístup + zašifrované dlouhodobé přihlášení
      if (typeof b.code !== 'string' || b.code.length > 2000) return res.status(400).json({ error: 'code' });
      const g = await google({ grant_type: 'authorization_code', code: b.code, redirect_uri: 'postmessage' });
      if (g.status !== 200) return res.status(400).json({ error: g.body.error || 'exchange' });
      return res.json({ access_token: g.body.access_token, expires_in: g.body.expires_in, scope: g.body.scope,
        blob: g.body.refresh_token ? seal(g.body.refresh_token) : null });
    }
    if (b.action === 'refresh') { // nový hodinový přístup bez okna Googlu
      let rt; try { rt = open(b.blob); } catch (e) { return res.status(401).json({ error: 'invalid_grant' }); }
      const g = await google({ grant_type: 'refresh_token', refresh_token: rt });
      if (g.status !== 200) return res.status(g.body.error === 'invalid_grant' ? 401 : 400).json({ error: g.body.error || 'refresh' });
      return res.json({ access_token: g.body.access_token, expires_in: g.body.expires_in, scope: g.body.scope });
    }
    if (b.action === 'revoke') { // odpojení: Google přístup zruší úplně
      try { await fetch('https://oauth2.googleapis.com/revoke?token=' + encodeURIComponent(open(b.blob)), { method: 'POST' }); } catch (e) {}
      return res.json({ ok: true });
    }
    return res.status(400).json({ error: 'action' });
  } catch (e) { return res.status(500).json({ error: 'server' }); }
}

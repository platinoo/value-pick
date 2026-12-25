// Gives our own GitHub job a short-lived download link for Network Rail's timetable.
// The Network Rail login lives only in Vercel (NR_USER, NR_PASS). Only this project's main branch can ask:
// GitHub signs a token saying which project is calling, and we check that signature here.
const crypto = require('node:crypto');
const ISS = 'https://token.actions.githubusercontent.com', AUD = 'platino-timetable', REPO = 'platinoo/value-pick';
const FILES = {
  schedule: 'https://publicdatafeeds.networkrail.co.uk/ntrod/CifFileAuthenticate?type=CIF_ALL_FULL_DAILY&day=toc-full',
  corpus: 'https://publicdatafeeds.networkrail.co.uk/ntrod/SupportingFileAuthenticate?type=CORPUS',
};
const part = s => JSON.parse(Buffer.from(s, 'base64url'));

async function caller(auth, { get = fetch, now = Date.now() } = {}) {
  const t = (auth || '').replace(/^Bearer /, '').split('.');
  if (t.length !== 3) return false;
  try {
    const h = part(t[0]), c = part(t[1]), s = now / 1000;
    if (h.alg !== 'RS256' || c.iss !== ISS || c.aud !== AUD || c.repository !== REPO || c.ref !== 'refs/heads/main') return false;
    if (!(c.exp > s) || c.nbf > s + 60) return false;
    const jwk = (await (await get(ISS + '/.well-known/jwks')).json()).keys.find(k => k.kid === h.kid);
    return !!jwk && crypto.verify('RSA-SHA256', Buffer.from(t[0] + '.' + t[1]), crypto.createPublicKey({ key: jwk, format: 'jwk' }), Buffer.from(t[2], 'base64url'));
  } catch { return false; }
}

async function handler(req, res, opt = {}) {
  const get = opt.get || fetch;
  res.setHeader('Cache-Control', 'no-store');
  if (!await caller(req.headers.authorization, opt)) return res.status(403).json({ error: 'not-allowed' });
  const f = FILES[new URL(req.url, 'http://x').searchParams.get('file')];
  if (!f) return res.status(400).json({ error: 'file' });
  const user = (process.env.NR_USER || '').trim(), pass = (process.env.NR_PASS || '').trim();
  if (!user || !pass) return res.status(503).json({ error: 'login-missing' });
  try {
    const r = await get(f, { redirect: 'manual', headers: { authorization: 'Basic ' + Buffer.from(user + ':' + pass).toString('base64') }, signal: AbortSignal.timeout(30000) });
    const url = r.headers.get('location');
    if (r.status >= 300 && r.status < 400 && /^https:\/\/[^/]+\.amazonaws\.com\//.test(url || '')) return res.status(200).json({ url });
    res.status(502).json({ error: 'network-rail-' + r.status });
  } catch { res.status(502).json({ error: 'network-rail-unreachable' }); }
}
module.exports = { handler, caller };
// Login added 25 December 2026

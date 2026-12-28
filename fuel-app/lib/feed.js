// Reads the government's Fuel Finder feed. Keys come only from the server's private settings.
const BASE = 'https://www.fuel-finder.service.gov.uk/api/v1/';
const UA = 'PlatinoFuel/1.0';
const FUELS = ['E10', 'E5', 'B7_STANDARD', 'B7_PREMIUM'];
const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];
const cfg = { pause: 2100, retry: 6000 };          // the service allows 30 requests a minute, one at a time
const wait = ms => new Promise(r => setTimeout(r, ms));
let token = null;

async function getToken() {
  if (token && token.until > Date.now()) return token.value;
  const { FUEL_CLIENT_ID: id, FUEL_CLIENT_SECRET: secret } = process.env;
  if (!id || !secret) throw new Error('keys-missing');
  const r = await fetch(BASE + 'oauth/generate_access_token', {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'User-Agent': UA },
    body: JSON.stringify({ client_id: id.trim(), client_secret: secret.trim() }) });
  if (!r.ok) throw new Error('login-' + r.status);
  const j = await r.json(), d = j.data || j;
  if (!d.access_token) throw new Error('login-empty');
  token = { value: d.access_token, until: Date.now() + ((d.expires_in || 3600) - 120) * 1000 };
  return token.value;
}

async function all(path) {
  const rows = [];
  for (let n = 1; n <= 40; n++) {
    let r; const began = Date.now();
    for (let tries = 0; ; tries++) {
      r = await fetch(`${BASE}${path}?batch-number=${n}`, { headers: { Authorization: 'Bearer ' + await getToken(), Accept: 'application/json', 'User-Agent': UA } });
      if (r.status === 401 && tries < 1) { token = null; continue; }
      if ((r.status === 429 || r.status >= 500) && tries < 6) { await wait(cfg.retry * (tries + 1)); continue; }
      break;
    }
    if (r.status === 404 && n > 1) break;
    if (!r.ok) throw new Error('feed-' + r.status);
    const j = await r.json(), a = Array.isArray(j) ? j : j.data;
    if (!Array.isArray(a)) throw new Error('feed-shape');
    rows.push(...a);
    if (a.length < 500) break;
    await wait(Math.max(0, cfg.pause - (Date.now() - began)));   // count the time the answer took
  }
  return rows;
}

const inUK = (a, b) => a > 49.8 && a < 61 && b > -8.7 && b < 1.9;
// Some stations send latitude and longitude swapped, or the wrong sign. Fix only if that lands in the UK.
function place(l) {
  const a = parseFloat(l?.latitude), b = parseFloat(l?.longitude);
  for (const [x, y] of [[a, b], [b, a], [a, -b]]) if (inUK(x, y)) return [+x.toFixed(5), +y.toFixed(5)];
  return null;
}
const small = new Set(['and', 'of', 'the', 'on', 'in', 'at']), keep = new Set(['PFS', 'SGN', 'TGC', 'BP', 'MFG', 'JET', 'SPAR', 'M&S', 'EG', 'UK', 'A1', 'M1']);
function tidy(s) {
  s = String(s || '').replace(/\s+/g, ' ').trim();
  if (s !== s.toUpperCase()) return s;
  return s.split(' ').map((w, i) => keep.has(w) || /\d/.test(w) ? w : i && small.has(w.toLowerCase()) ? w.toLowerCase() : w.toLowerCase().replace(/(^|[-(/])([a-z])/g, (_, p, c) => p + c.toUpperCase())).join(' ');
}
// One entry a day from Monday: '24' = all day, '0600-2300', '' = not given
function hours(o) {
  const a = DAYS.map(d => {
    const x = o?.usual_days?.[d]; if (!x) return '';
    if (x.is_24_hours) return '24';
    const f = t => /^\d\d:\d\d/.test(t || '') ? t.slice(0, 2) + t.slice(3, 5) : '';
    const s = f(x.open), e = f(x.close);
    return !s || !e || s === e ? '' : s + '-' + e;
  });
  return a.every(x => x === a[0]) ? a[0] : a;
}
const postcode = p => { p = String(p || '').toUpperCase().replace(/\s/g, ''); return p.length > 4 ? p.slice(0, -3) + ' ' + p.slice(-3) : p; };

async function stations() {
  const seen = new Map();
  for (const s of await all('pfs')) {
    const p = place(s.location);
    if (!p || s.temporary_closure || s.permanent_closure || !s.node_id) continue;
    const brand = tidy(s.brand_name), l = s.location;
    seen.set(s.node_id, [s.node_id.slice(0, 12), tidy(s.trading_name).replace(/\s*-?\s*(Petrol Filling Station|PFS)$/i, '') || brand, brand, p[0], p[1], tidy(l.address_line_1).slice(0, 80), postcode(l.postcode), hours(s.opening_times)]);
  }
  return { at: Date.now(), s: [...seen.values()] };
}

function pence(v) {
  v = Number(v); if (v > 0.5 && v < 5) v *= 100;       // a few stations send pounds instead of pence
  return v >= 80 && v <= 350 ? Math.round(v * 10) / 10 : null;
}
async function prices() {
  const p = {};
  for (const s of await all('pfs/fuel-prices')) {
    if (!s.node_id) continue;
    const row = FUELS.map(f => {
      const x = (s.fuel_prices || []).find(y => y.fuel_type === f), v = x && pence(x.price);
      return v ? [v, Math.floor((Date.parse(x.price_change_effective_timestamp || x.price_last_updated) || 0) / 6e4)] : 0;
    });
    if (row.some(Boolean)) p[s.node_id.slice(0, 12)] = row;
  }
  return { at: Date.now(), p };
}

// Shared answer code: check the data looks whole, let Vercel keep it, never show a key or an inner error.
const running = {}, kept = {};   // kept: the last good answer, while this server stays awake
function handler(name, make, count, minimum, seconds) {
  return async (req, res) => {
    try {
      let data = kept[name];
      if (!data || Date.now() - data.at > seconds * 900) {
        data = await (running[name] ||= make().finally(() => { delete running[name]; }));
        if (count(data) < minimum) throw new Error('too-few-' + count(data));
        kept[name] = data;
      }
      res.setHeader('Access-Control-Allow-Origin', '*');       res.setHeader('Content-Type', 'application/json; charset=utf-8');
      res.setHeader('Cache-Control', `public, max-age=60, s-maxage=${seconds}, stale-while-revalidate=172800, stale-if-error=172800`);
      res.statusCode = 200; res.end(JSON.stringify(data));
    } catch (e) {
      const why = /^(keys-missing|login-|feed-|too-few-)/.test(e.message) ? e.message : 'network';
      console.error('fuel', name, why);
      res.setHeader('Cache-Control', 'no-store'); res.setHeader('Content-Type', 'application/json');
      res.statusCode = 503; res.end(JSON.stringify({ error: why }));
    }
  };
}
module.exports = { stations, prices, handler, cfg, place, tidy, hours, pence };

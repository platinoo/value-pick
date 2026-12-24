// Checks the feed reader against a pretend Fuel Finder service.
const assert = require('assert'), F = require('./lib/feed');
F.cfg.pause = 0; F.cfg.retry = 1;
const day = (o, c, all = false) => ({ open: o, close: c, is_24_hours: all }), id = i => String(i).padStart(12, '0') + 'f'.repeat(52);
const N = 6200; let busy = 0, limited = false, calls = 0;
const st = i => ({ node_id: id(i), trading_name: 'MILL LANE BP', brand_name: 'BP', temporary_closure: i === 1, permanent_closure: null,
  location: i === 2 ? { latitude: '-1.5', longitude: '53.4', postcode: 's12ab' } : i === 3 ? { latitude: '0', longitude: '0' } : { address_line_1: '1 HIGH ST', latitude: '53.38', longitude: '-1.47', postcode: 'S1 2AB' },
  opening_times: { usual_days: Object.fromEntries(['monday','tuesday','wednesday','thursday','friday','saturday','sunday'].map(d => [d, i === 4 ? day('00:00:00','00:00:00') : i === 5 ? day('00:00:00','00:00:00', true) : day('06:00:00', d === 'sunday' ? '20:00:00' : '23:00:00')])) } });
const pr = i => ({ node_id: id(i), fuel_prices: [{ fuel_type: 'E10', price: i === 6 ? 1.359 : i === 7 ? 13 : 135.9, price_last_updated: '2026-12-20T10:00:00Z' }, { fuel_type: 'HVO', price: 190 }] });
global.fetch = async (u, o) => {
  assert(!busy, 'one request at a time'); busy = 1; await 0; busy = 0; calls++;
  const ok = (b, s = 200) => ({ ok: s < 300, status: s, json: async () => b });
  if (u.endsWith('generate_access_token')) { assert.deepEqual(JSON.parse(o.body), { client_id: 'a', client_secret: 'b' }); return ok({ data: { access_token: 't', expires_in: 3600 } }); }
  assert.equal(o.headers.Authorization, 'Bearer t');
  const n = +u.split('=')[1]; if (n === 2 && !limited) { limited = true; return ok({}, 429); }
  const a = Array.from({ length: N }, (_, i) => i).slice((n - 1) * 500, n * 500);
  return a.length ? ok(a.map(u.includes('fuel-prices') ? pr : st)) : ok({}, 404);
};
const call = h => new Promise(r => { const H = {}; const res = { setHeader: (k, v) => H[k] = v, end: b => r({ s: res.statusCode, H, b: JSON.parse(b), size: b.length }) }; h({}, res); });
(async () => {
  let r = await call(require('./api/prices')); assert.equal(r.s, 503); assert.equal(r.b.error, 'keys-missing'); assert.equal(r.H['Cache-Control'], 'no-store');
  process.env.FUEL_CLIENT_ID = 'a '; process.env.FUEL_CLIENT_SECRET = 'b\n';
  r = await call(require('./api/stations')); assert.equal(r.s, 200); const s = Object.fromEntries(r.b.s.map(x => [+x[0], x]));
  assert.equal(r.b.s.length, N - 2); assert(!s[1] && !s[3]); assert.deepEqual([s[2][3], s[2][4], s[2][6]], [53.4, -1.5, 'S1 2AB']);
  assert.equal(s[0][1], 'Mill Lane BP'); assert.equal(s[4][7], ''); assert.equal(s[5][7], '24'); assert.equal(s[0][7][6], '0600-2000');
  const p = await call(require('./api/prices')); assert.equal(p.b.p[id(6).slice(0, 12)][0][0], 135.9); assert(!p.b.p[id(7).slice(0, 12)]);
  console.log('all good', calls, 'requests, sizes', r.size, p.size);
})().catch(e => { console.error(e); process.exit(1); });

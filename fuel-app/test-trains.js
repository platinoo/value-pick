const assert = require('node:assert');
const { board, handler, _reset } = require('./lib/trains');
(async () => {
const now = Date.parse('2026-12-23T23:40:00Z'), all = Array.from({ length: 34 }, (_, i) => ({ m: 1420 + i * 4 + 2 }))
  .map(({ m }, i) => ({ serviceID: 's' + i, std: String(Math.floor(m / 60) % 24).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0'), off: m - 1420 }));
let calls = [];
const get = async (u, o) => { calls.push(u); assert.equal(o.headers['x-apikey'], 'k'); u = new URL(u);
  if (!u.pathname.includes('dep1_1')) return { ok: false, status: 500 };
  const f = +u.searchParams.get('timeOffset'), w = +u.searchParams.get('timeWindow'); assert(f + w === 120 && f >= 0);
  return { ok: true, json: async () => ({ locationName: 'X', trainServices: all.filter(s => s.off >= f && s.off <= f + w).slice(0, 10) }) }; };
let j = await board('KGX', '', { key: 'k', get, now });
assert.equal(j.trainServices.length, all.filter(s => s.off <= 120).length); assert.equal(j.until, 120); assert.equal(new Set(j.trainServices.map(s => s.serviceID)).size, j.trainServices.length);
calls = []; await board('KGX', 'LDS', { key: 'k', get, now }); assert(calls.every(u => u.includes('dep1_1') && u.includes('filterCrs=LDS')));
_reset(); await assert.rejects(board('KGX', '', { key: 'k', now, get: async () => ({ ok: false, status: 401 }) }), { status: 401 });
const res = () => { const r = { h: {}, setHeader: (a, b) => r.h[a] = b, status: c => (r.c = c, r), json: b => (r.b = b) }; return r; };
let r = res(); await handler({ url: '/api/trains?crs=K%2F' }, r); assert.equal(r.c, 400);
delete process.env.RAIL_KEY; r = res(); await handler({ url: '/api/trains?crs=KGX' }, r); assert.deepEqual([r.c, r.b.error], [503, 'keys-missing']);
console.log('trains helper: all checks passed');
})().catch(e => { console.error(e); process.exit(1); });

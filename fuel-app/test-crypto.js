const assert = require('node:assert');
const { coins, market, history, handler, _reset } = require('./lib/crypto');
(async () => {
const list = Array.from({ length: 200 }, (_, i) => ({ id: i + 1, symbol: 'C' + i, name: 'Coin ' + i, cmc_rank: i + 1, circulating_supply: 5, max_supply: null, tags: i === 2 ? ['stablecoin'] : ['pow'],
  quote: [{ symbol: 'USD', price: i === 9 ? 0 : 100.123456789 / (i + 1), percent_change_24h: -3.3411, market_cap: 1e9 }] }));
let calls = [];
const get = async (u, h) => { calls.push([u, h.headers || null]); const p = new URL(u).pathname.replace('/public-api', '');
  const ok = data => ({ ok: true, json: async () => ({ status: { timestamp: 'T' }, data }) });
  if (p.endsWith('listings/latest')) return ok(list);
  if (p.includes('global-metrics')) return ok({ btc_dominance: 55.3754, eth_dominance: 10.7, quote: { USD: { total_market_cap: 1.7e12, total_market_cap_yesterday_percentage_change: -2.946 } } });
  if (p.includes('fear')) return ok({ value: 12, update_time: 'U' });
  if (p.includes('historical')) return ok({ quotes: [{ timestamp: '2026-12-25T00:00:00Z', quote: { USD: { price: 1 } } }, { timestamp: '2026-12-26T00:00:00Z', quote: { USD: { price: 2 } } }] });
  return { ok: true, json: async () => ({ date: '2026-12-24', rates: { GBP: .8, EUR: .9, TRY: 45 } }) }; };
let j = await coins({ key: 'k', get });
assert.equal(j.coins.length, 199); assert.equal(j.coins[0].d1, -3.34); assert.equal(j.coins[2].st, 1); assert(!('st' in j.coins[0])); assert.equal(calls[0][1]['X-CMC_PRO_API_KEY'], 'k'); assert(!calls[0][0].includes('public-api'));
calls = []; await coins({ get }); assert(calls[0][0].includes('/public-api/')); assert(!('X-CMC_PRO_API_KEY' in calls[0][1]));
calls = []; j = await market({ key: 'k', get }); assert.deepEqual([j.market.btc, j.market.d1, j.mood.v, j.fx.GBP], [55.38, -2.95, 12, .8]);
assert.equal(calls.find(c => c[0].includes("frankfurter"))[1], null, "the key must not go to the currency site");
assert.deepEqual((await history(1, { key: 'k', get })).days, [['2026-12-25', 1], ['2026-12-26', 2]]);
await assert.rejects(history(9999, { key: 'k', get }), { code: 404 });
_reset(); await assert.rejects(coins({ key: 'k', get: async () => ({ ok: false, status: 429, json: async () => ({ status: { error_code: 1022 } }) }) }), /cmc-1022/);
const res = () => { const r = { h: {}, setHeader: (a, b) => r.h[a] = b, status: c => (r.c = c, r), json: b => (r.b = b) }; return r; };
let r = res(); await handler({ url: '/api/crypto?id=1;2' }, r); assert.equal(r.c, 400); r = res(); await handler({ url: '/api/crypto?part=x' }, r); assert.equal(r.c, 400);
console.log('crypto helper: all checks passed');
})().catch(e => { console.error(e); process.exit(1); });

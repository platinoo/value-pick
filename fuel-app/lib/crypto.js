// Platino Crypto: adds the CoinMarketCap key and passes on prices. The key lives only in Vercel (CMC_KEY).
//   /api/crypto              the 200 biggest coins, kept 10 minutes
//   /api/crypto?part=market  whole-market numbers, mood index and currency rates, kept 1 hour
//   /api/crypto?id=1         90 daily prices of one of those coins, kept 1 day
// The free plan has 15,000 credits a month; each answer above costs 1, 2 and 1.
const HOST = 'https://pro-api.coinmarketcap.com';
const sig = v => v == null || !isFinite(v) ? null : +Number(v).toPrecision(8), pc = v => v == null || !isFinite(v) ? null : +Number(v).toFixed(2);
let known = null;

function api({ key, get = fetch }) {
  return async (path, q) => {
    const r = await get(HOST + (key ? '' : '/public-api') + path + '?' + new URLSearchParams(q || {}),
      { headers: { accept: 'application/json', ...(key ? { 'X-CMC_PRO_API_KEY': key } : {}) }, signal: AbortSignal.timeout(12000) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok || !j.data) throw Object.assign(Error('cmc-' + ((j.status && j.status.error_code) || r.status)), { status: r.status });
    return j;
  };
}
const usd = c => Array.isArray(c.quote) ? c.quote.find(q => q.symbol === 'USD') || c.quote[0] : c.quote && c.quote.USD;

async function coins(o) {
  const j = await api(o)('/v3/cryptocurrency/listings/latest', { start: 1, limit: 200, convert: 'USD' });
  const list = j.data.map(c => { const q = usd(c) || {};
    return { id: c.id, s: c.symbol, n: c.name, r: c.cmc_rank, p: sig(q.price), h1: pc(q.percent_change_1h), d1: pc(q.percent_change_24h), w1: pc(q.percent_change_7d),
      m1: pc(q.percent_change_30d), m3: pc(q.percent_change_90d), cap: sig(q.market_cap), vol: sig(q.volume_24h), sup: sig(c.circulating_supply), max: sig(c.max_supply),
      ...((c.tags || []).some(t => (t.slug || t) === 'stablecoin') ? { st: 1 } : {}) }; }).filter(c => c.p > 0);
  if (list.length < 50 || !list.some(c => c.id === 1)) throw Error('cmc-short');
  known = new Set(list.map(c => c.id));
  return { made: j.status.timestamp, coins: list };
}

async function market(o) {
  const get = o.get || fetch, ask = api(o);
  const [g, f, x] = await Promise.allSettled([ask('/v1/global-metrics/quotes/latest', { convert: 'USD' }), ask('/v3/fear-and-greed/latest'),
    get('https://api.frankfurter.dev/v1/latest?base=USD&symbols=GBP,EUR,TRY', { signal: AbortSignal.timeout(8000) }).then(r => r.ok ? r.json() : Promise.reject(Error('fx')))]);
  const out = {};
  if (g.status === 'fulfilled') { const d = g.value.data, q = usd(d) || {};
    out.market = { cap: sig(q.total_market_cap), d1: pc(q.total_market_cap_yesterday_percentage_change), vol: sig(q.total_volume_24h), btc: pc(d.btc_dominance), eth: pc(d.eth_dominance) }; }
  if (f.status === 'fulfilled') out.mood = { v: Math.round(f.value.data.value), made: f.value.data.update_time };
  if (x.status === 'fulfilled' && x.value.rates && x.value.rates.GBP) out.fx = { ...x.value.rates, date: x.value.date };
  if (!Object.keys(out).length) throw Error('market');
  return out;
}

async function history(id, o) {
  if (!known) await coins(o);
  if (!known.has(id)) throw Object.assign(Error('coin'), { code: 404 });
  const j = await api(o)('/v2/cryptocurrency/quotes/historical', { id, interval: 'daily', count: 90, convert: 'USD' });
  const d = j.data.quotes ? j.data : j.data[id];
  const days = d.quotes.map(q => [q.timestamp.slice(0, 10), sig(q.quote.USD.price)]).filter(x => x[1] > 0);
  if (days.length < 2) throw Error('cmc-short');
  return { id, days };
}

async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  const q = new URL(req.url, 'http://x').searchParams, id = q.get('id'), part = q.get('part'), o = { key: (process.env.CMC_KEY || '').trim() };
  const fail = (code, error) => { res.setHeader('Cache-Control', 'no-store'); res.status(code).json({ error }); };
  if (id !== null && !/^\d{1,7}$/.test(id) || part !== null && part !== 'market') return fail(400, 'ask');
  try {
    const [j, keep] = id ? [await history(+id, o), 86400] : part ? [await market(o), 3600] : [await coins(o), 600];
    if (part && !(j.market && j.mood && j.fx)) res.setHeader('Cache-Control', 'public, max-age=0, s-maxage=300');
    else res.setHeader('Cache-Control', `public, max-age=0, s-maxage=${keep}, stale-while-revalidate=${keep}, stale-if-error=86400`);
    res.status(200).json(j);
  } catch (e) { fail(e.code || 502, o.key ? String(e.message).slice(0, 40) : 'keys-missing'); }
}
module.exports = { coins, market, history, handler, _reset: () => { known = null; } };

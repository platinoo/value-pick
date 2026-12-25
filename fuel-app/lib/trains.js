// Platino Trains: adds the Rail Data Marketplace key and passes on the Live Departure Board from National Rail.
// The key lives only in Vercel (RAIL_KEY). RAIL_URL is optional: the product's own address, if it ever changes.
const PATH = '/LDBWS/api/20220120/GetDepBoardWithDetails/';
const BASES = ['dep1_2', 'dep1_1', 'dep'].map(v => 'https://api1.raildata.org.uk/1010-live-departure-board-' + v + PATH);
let good = '';

const mins = s => { const [h, m] = String(s).split(':').map(Number); return h * 60 + m; };

async function board(crs, to, { key, url, get = fetch, now = Date.now() }) {
  const own = (url || '').match(/^https:\/\/api1\.raildata\.org\.uk\/.*?\/Get[A-Za-z]+/);
  const bases = good ? [good] : [...(own ? [own[0].replace(/\/Get[A-Za-z]+$/, '/GetDepBoardWithDetails/')] : []), ...BASES];
  const ask = async (base, q) => {
    const r = await get(base + crs + '?' + new URLSearchParams({ ...q, ...(to ? { filterCrs: to, filterType: 'to' } : {}) }),
      { headers: { 'x-apikey': key, accept: 'application/json' }, signal: AbortSignal.timeout(12000) });
    if (!r.ok) throw Object.assign(Error('rail-' + r.status), { status: r.status });
    return r.json();
  };
  let first, err;
  for (const b of bases) {
    try { first = await ask(b, { numRows: 10, timeOffset: 0, timeWindow: 120 }); good = b; break; } catch (e) { if (!err || e.status !== 404 && e.status !== 500) err = e; }
  }
  if (!first) { good = ''; throw err; }
  // The feed gives a few trains at a time, so keep asking from the last one until the two hours are covered.
  const here = mins(new Date(now).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/London' }));
  const lists = { trainServices: new Map(), busServices: new Map() };
  const add = j => { let n = 0; for (const k in lists) for (const s of j[k] || []) if (!lists[k].has(s.serviceID)) { lists[k].set(s.serviceID, s); n++; } return n; };
  add(first);
  let last = first, until = 120;
  for (let i = 0; (last.trainServices || []).length >= 10; i++) {
    const at = Math.max(...last.trainServices.map(s => ((mins(s.std) - here + 2160) % 1440) - 720));
    if (at >= 119) break;
    if (i === 7) { until = at; break; }
    try { last = await ask(good, { numRows: 10, timeOffset: Math.max(at, 0), timeWindow: 120 - Math.max(at, 0) }); } catch { until = at; break; }
    if (!add(last)) { until = at; break; }
  }
  return { crs, locationName: first.locationName, generatedAt: first.generatedAt, until, nrccMessages: first.nrccMessages || [],
    trainServices: [...lists.trainServices.values()], busServices: [...lists.busServices.values()] };
}

async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  const q = new URL(req.url, 'http://x').searchParams, crs = (q.get('crs') || '').toUpperCase(), to = (q.get('to') || '').toUpperCase();
  const fail = (code, error) => { res.setHeader('Cache-Control', 'no-store'); res.status(code).json({ error }); };
  if (!/^[A-Z]{3}$/.test(crs) || to && !/^[A-Z]{3}$/.test(to)) return fail(400, 'station');
  const key = (process.env.RAIL_KEY || '').trim();
  if (!key) return fail(503, 'keys-missing');
  try {
    const j = await board(crs, to, { key, url: process.env.RAIL_URL });
    res.setHeader('Cache-Control', 'public, max-age=0, s-maxage=30, stale-while-revalidate=30');
    res.status(200).json(j);
  } catch (e) { fail(502, e.status === 401 || e.status === 403 ? 'key-refused' : String(e.message).slice(0, 40)); }
}
module.exports = { board, handler, _reset: () => { good = ''; } };

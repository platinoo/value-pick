// Live scores for Platino Picks, from The Odds API (team@the-odds-api.com).
// One credit per league per look, and only while that league has a match on. The same plan also pays for
// the predictions, so below KEEP credits this stops asking. On the free plan (500) it therefore stays off.
const FEED = 'https://platinoo.github.io/value-pick/football/matches.json', API = 'https://api.the-odds-api.com/v4/sports';
const SPORT = { E0: 'soccer_epl', SP1: 'soccer_spain_la_liga', I1: 'soccer_italy_serie_a', D1: 'soccer_germany_bundesliga', F1: 'soccer_france_ligue_one', SC0: 'soccer_spl',
  T1: 'soccer_turkey_super_league', E1: 'soccer_efl_champ', N1: 'soccer_netherlands_eredivisie', P1: 'soccer_portugal_primeira_liga', SWZ: 'soccer_switzerland_superleague', NOR: 'soccer_norway_eliteserien' };
const KEEP = 600, EVERY = 115e3, END_EVERY = 10 * 6e4, MIN = 6e4, WINDOW = 180 * MIN;
let st;
const reset = () => { st = { left: null, leftAt: 0, feed: null, feedAt: 0, div: {}, end: {}, score: {} }; };
reset();

async function ask(path, params, o) {
  const r = await o.get(`${API}${path}?${new URLSearchParams({ apiKey: o.key, ...params })}`, { signal: AbortSignal.timeout(9000) });
  const left = r.headers.get('x-requests-remaining');
  if (left !== null && left !== '') { st.left = +left; st.leftAt = o.now; }
  if (!r.ok) throw Error('odds-' + r.status);   // never the address: it holds the key
  return r.json();
}

// The look that is running now, so visitors who come at the same moment share it
let busy = null;
async function look(o) {
  if (!st.feed || o.now - st.feedAt > 10 * MIN) {
    try { const r = await o.get(FEED, { signal: AbortSignal.timeout(9000) }); if (!r.ok) throw Error('feed'); st.feed = (await r.json()).matches; st.feedAt = o.now; }
    catch (e) { if (!st.feed) throw Error('feed'); }
  }
  const on = st.feed.filter(m => { const t = o.now - Date.parse(m.ko); return t >= 0 && t < WINDOW; });
  const ids = new Set(st.feed.map(m => m.id)); for (const id in st.score) if (!ids.has(id)) delete st.score[id];
  if (!on.length) return { on: true, scores: [] };
  // /sports costs nothing and says how many credits are left
  if (st.left === null || st.left < KEEP && o.now - st.leftAt > 30 * MIN) await ask('', {}, o);
  if (st.left === null || st.left < KEEP) return { on: false, scores: [] };
  const byDiv = {}; for (const m of on) if (!st.score[m.id]?.end) (byDiv[m.id.split('|')[0]] ||= []).push(m);
  await Promise.all(Object.entries(byDiv).map(async ([d, ms]) => {
    if (!SPORT[d] || o.now - (st.div[d] || 0) < EVERY) return;
    st.div[d] = o.now;
    const take = (games, upto) => { for (const g of games) { const id = `${d}|${g.home_team}|${g.away_team}`, m = ms.find(x => x.id === id);
      if (!m || !g.scores || Math.abs(Date.parse(g.commence_time) - Date.parse(m.ko)) > 36e5 * 6) continue;
      const pick = n => { const v = g.scores.find(s => s.name === n)?.score; return v === null || v === undefined || v === '' || !Number.isFinite(+v) ? null : +v; }, h = pick(g.home_team), a = pick(g.away_team);
      if (h !== null && a !== null) st.score[id] = { h, a, end: !!g.completed, at: g.last_update }; } };
    try {
      take(await ask(`/${SPORT[d]}/scores`, {}, o));
      // a finished match leaves the live list, so look back one day for it (2 credits), not often
      const gone = ms.some(m => !st.score[m.id]?.end && o.now - Date.parse(m.ko) > 108 * MIN);
      if (gone && o.now - (st.end[d] || 0) > END_EVERY && st.left >= KEEP) { st.end[d] = o.now; take(await ask(`/${SPORT[d]}/scores`, { daysFrom: 1 }, o)); }
    } catch (e) { if (o.log) o.log(String(e.message).slice(0, 40)); }
  }));
  // a score nobody has confirmed for 10 minutes is not live any more, so it is not shown as live
  return { on: true, scores: on.filter(m => { const s = st.score[m.id]; return s && (s.end || o.now - Date.parse(s.at) < 10 * MIN); }).map(m => { const s = st.score[m.id]; return { id: m.id, h: s.h, a: s.a, end: s.end }; }) };
}
const scores = o => busy ||= look({ get: fetch, now: Date.now(), ...o }).finally(() => { busy = null; });

async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  // no options at all: each different address would be a new look
  if (req.url.includes('?')) { res.setHeader('Cache-Control', 'public, s-maxage=86400'); return res.status(400).json({ error: 'ask' }); }
  const key = (process.env.ODDS_API_KEY || '').trim();
  if (!key) { res.setHeader('Cache-Control', 'public, max-age=0, s-maxage=300'); return res.status(200).json({ on: false, scores: [] }); }
  try { const j = await scores({ key, log: m => console.error(m) }); res.setHeader('Cache-Control', `public, max-age=0, s-maxage=${j.on ? 60 : 900}, stale-while-revalidate=30`); res.status(200).json(j); }
  catch (e) { res.setHeader('Cache-Control', 'public, max-age=0, s-maxage=60'); res.status(502).json({ error: 'scores' }); }
}
module.exports = { scores, handler, _reset: reset };

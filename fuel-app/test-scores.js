const assert = require('node:assert');
const { scores, handler, _reset } = require('./lib/scores');
(async () => {
const T = Date.parse('2027-01-02T15:30Z'), M = 6e4, iso = t => new Date(t).toISOString();
const feed = { matches: [{ id: 'E0|Arsenal|Ipswich Town', ko: '2027-01-02T15:00Z' }, { id: 'E0|Brentford|Crystal Palace', ko: '2027-01-02T15:00Z' }, { id: 'SP1|Espanyol|Barcelona', ko: '2027-01-02T20:00Z' }] };
let left = 19000, calls = [], live, done, now = T;
const g = (h, a, s, completed = false) => ({ home_team: h, away_team: a, commence_time: '2027-01-02T15:00:00Z', completed, last_update: iso(now), scores: s && [{ name: a, score: s[1] }, { name: h, score: s[0] }] });
const get = async u => { calls.push(u); const ok = (j, h = {}) => ({ ok: true, headers: new Map(Object.entries(h)), json: async () => j });
  if (u.includes('matches.json')) return ok(feed);
  const q = new URL(u); if (q.pathname.endsWith('/scores')) { left -= q.searchParams.has('daysFrom') ? 2 : 1; return ok(q.searchParams.has('daysFrom') ? done() : live(), { 'x-requests-remaining': String(left) }); }
  return ok([], { 'x-requests-remaining': String(left) }); };
const api = () => calls.filter(u => u.includes('/scores')), run = n => { now = n; return scores({ key: 'SECRET', get, now: n }); };
live = () => [g('Arsenal', 'Ipswich Town', ['2', '0']), g('Brentford', 'Crystal Palace', null), g('Chelsea', 'Spurs', ['1', '1'])]; done = () => [];
let j = await run(T); assert.deepEqual(j, { on: true, scores: [{ id: 'E0|Arsenal|Ipswich Town', h: 2, a: 0, end: false }] });
assert.equal(api().length, 1, 'only the league with a match on'); assert(api()[0].includes('soccer_epl'));
await Promise.all([run(T + M), run(T + M)]); assert.equal(api().length, 1, 'not again within two minutes');
await run(T + 2 * M); assert.equal(api().length, 2);
// finished matches leave the live list
live = () => []; done = () => [g('Arsenal', 'Ipswich Town', ['3', '1'], true), g('Brentford', 'Crystal Palace', ['0', '0'], true)]; calls = [];
j = await run(T + 90 * M); assert.deepEqual(j.scores.map(s => [s.h, s.a, s.end]), [[3, 1, true], [0, 0, true]]); assert.equal(api().length, 2);
calls = []; await run(T + 95 * M); assert.equal(api().length, 0, 'nothing left to ask once all are finished');
// an old live score is dropped, not shown as live
_reset(); live = () => [{ ...g('Arsenal', 'Ipswich Town', ['1', '0']), last_update: iso(T - 20 * M) }]; j = await run(T); assert.deepEqual(j.scores, []);
// free plan: off, and no credits spent
_reset(); left = 478; calls = []; j = await run(T); assert.deepEqual(j, { on: false, scores: [] }); assert.equal(api().length, 0); assert.equal(left, 478);
// nothing on: the odds service is not called at all
_reset(); calls = []; j = await run(Date.parse('2027-01-02T10:00Z')); assert.deepEqual(j.scores, []); assert(calls.every(u => u.includes('matches.json')));
// the key never gets into an error
_reset(); await assert.rejects(scores({ key: 'SECRET', now: T, get: async u => u.includes('matches') ? { ok: true, json: async () => feed } : { ok: false, status: 401, headers: new Map() } }), e => e.message === 'odds-401');
const res = () => { const r = { h: {}, setHeader: (a, b) => r.h[a] = b, status: c => (r.c = c, r), json: b => (r.b = b) }; return r; };
let r = res(); await handler({ url: '/api/scores?x=1' }, r); assert.equal(r.c, 400); delete process.env.ODDS_API_KEY; r = res(); await handler({ url: '/api/scores' }, r); assert.deepEqual(r.b, { on: false, scores: [] });
console.log('scores helper: all checks passed');
})().catch(e => { console.error(e); process.exit(1); });

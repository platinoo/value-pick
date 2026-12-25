const assert = require('node:assert'), crypto = require('node:crypto');
const { handler } = require('./lib/timetable');
const { publicKey, privateKey } = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 }), other = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 });
const b = o => Buffer.from(JSON.stringify(o)).toString('base64url'), now = Date.now();
const good = { iss: 'https://token.actions.githubusercontent.com', aud: 'platino-timetable', repository: 'platinoo/value-pick', ref: 'refs/heads/main', nbf: now / 1000 - 5, exp: now / 1000 + 300 };
const tok = (c = {}, k = privateKey, h = {}) => { const x = b({ alg: 'RS256', kid: 'a', ...h }) + '.' + b({ ...good, ...c }); return 'Bearer ' + x + '.' + crypto.sign('RSA-SHA256', Buffer.from(x), k).toString('base64url'); };
let nr = { status: 302, loc: 'https://nrod.s3.eu-west-1.amazonaws.com/x?sig=1' };
const get = async (u, o) => u.endsWith('jwks') ? { json: async () => ({ keys: [{ ...publicKey.export({ format: 'jwk' }), kid: 'a' }] }) }
  : (assert.equal(o.headers.authorization, 'Basic ' + Buffer.from('u:p').toString('base64')), { status: nr.status, headers: { get: () => nr.loc } });
const ask = async (authorization, url = '/?file=schedule') => { const r = { setHeader() {}, status(c) { r.c = c; return r; }, json(j) { r.b = j; } }; await handler({ url, headers: { authorization } }, r, { get, now }); return [r.c, r.b.url || r.b.error]; };
(async () => {
  assert.deepEqual(await ask(tok()), [503, 'login-missing']); process.env.NR_USER = 'u'; process.env.NR_PASS = 'p';
  assert.deepEqual(await ask(tok()), [200, nr.loc]);
  for (const t of [undefined, 'Bearer x', tok({ repository: 'evil/x' }), tok({ ref: 'refs/heads/x' }), tok({ aud: 'z' }), tok({ exp: 1 }), tok({ iss: 'q' }), tok({}, other.privateKey), tok({}, privateKey, { alg: 'none' }), tok({}, privateKey, { kid: 'b' })]) assert.equal((await ask(t))[0], 403);
  assert.equal((await ask(tok(), '/?file=x'))[0], 400);
  nr = { status: 401 }; assert.deepEqual(await ask(tok()), [502, 'network-rail-401']);
  nr = { status: 302, loc: 'https://evil.example/' }; assert.equal((await ask(tok()))[0], 502);
  console.log('timetable link: all checks passed');
})();

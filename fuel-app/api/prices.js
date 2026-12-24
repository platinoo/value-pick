const { prices, handler } = require('../lib/feed');
module.exports = handler('prices', prices, d => Object.keys(d.p).length, 5000, 1800);

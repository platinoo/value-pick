const { stations, handler } = require('../lib/feed');
module.exports = handler('stations', stations, d => d.s.length, 5000, 43200);

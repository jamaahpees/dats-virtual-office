'use strict';
const catalog = require('../config/catalog.json');
if (process.argv[2] !== 'list') { console.error('Usage: node src/cli.cjs list'); process.exitCode = 1; }
else for (const a of catalog.agents) console.log(`${a.id.padEnd(30)} ${a.division.padEnd(22)} ${a.displayName}`);

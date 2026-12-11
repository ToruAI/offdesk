#!/usr/bin/env node
// Thin npm entry point: runs the Python package with `uvx`, pinned to this package's version.
'use strict';
const { spawnSync } = require('node:child_process');
const { version } = require('../package.json');

const from = process.env.OFFDESK_FROM || `offdesk==${version}`;
const result = spawnSync('uvx', ['--from', from, 'offdesk', ...process.argv.slice(2)], { stdio: 'inherit' });

if (result.error && result.error.code === 'ENOENT') {
  console.error([
    'offdesk needs uv, the Python package runner (it also installs Python for you).',
    'Install it, open a new terminal and run the command again:',
    '  macOS / Linux:  curl -LsSf https://astral.sh/uv/install.sh | sh',
    '  Homebrew:       brew install uv',
    '  Windows:        powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"',
    'More: https://docs.astral.sh/uv/getting-started/installation/',
  ].join('\n'));
  process.exit(127);
}
if (result.error) {
  console.error(`offdesk: ${result.error.message}`);
  process.exit(1);
}
if (result.signal) process.kill(process.pid, result.signal);
process.exit(result.status === null ? 1 : result.status);

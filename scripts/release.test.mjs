import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { pathToFileURL } from 'node:url';
import { join, resolve } from 'node:path';
import { planOrRelease } from './release.mjs';

const config = JSON.parse(readFileSync(new URL('../.releaserc.json', import.meta.url), 'utf8'));
const dryRunPlugins = config.plugins.filter((plugin) => plugin !== '@semantic-release/github');

function fixture(run) {
  const temp = mkdtempSync(join(tmpdir(), 'vex-release-test-'));
  const checkout = join(temp, 'checkout');
  const remote = join(temp, 'origin.git');
  const git = (args, cwd = checkout) => execFileSync('git', args, {
    cwd, encoding: 'utf8', env: { PATH: process.env.PATH, HOME: temp },
  }).trim();
  return (async () => {
    try {
      git(['init', '--bare', '--initial-branch=main', remote], temp);
      git(['clone', pathToFileURL(remote).href, checkout], temp);
      git(['config', 'user.name', 'Vex fixture']);
      git(['config', 'user.email', 'fixture@example.invalid']);
      writeFileSync(join(checkout, '.releaserc.json'), JSON.stringify(config));
      writeFileSync(join(checkout, 'README.md'), 'Baseline\n');
      writeFileSync(join(checkout, 'CHANGELOG.md'), '# Changelog\n');
      git(['add', '.']);
      git(['commit', '-m', 'chore: Set baseline']);
      git(['tag', 'v2.0.0']);
      symlinkSync(resolve('node_modules'), join(checkout, 'node_modules'), 'dir');
      await run({ temp, checkout, git, remote });
    } finally {
      rmSync(temp, { recursive: true, force: true });
    }
  })();
}

test('Plans a patch release and notes without writing a tag or changelog', async () => {
  await fixture(async ({ temp, checkout, git }) => {
    git(['commit', '--allow-empty', '-m', 'fix(ci): Restore release validation']);
    git(['push', '--tags', 'origin', 'main']);
    const outcome = await planOrRelease({
      cwd: checkout, env: { PATH: process.env.PATH, HOME: temp, CI: 'true' },
      dryRun: true, plugins: dryRunPlugins,
    });
    assert.equal(outcome.nextRelease.version, '2.0.1');
    assert.match(outcome.nextRelease.notes, /Restore release validation/i);
    assert.equal(git(['tag', '--list']), 'v2.0.0');
    assert.equal(readFileSync(join(checkout, 'CHANGELOG.md'), 'utf8'), '# Changelog\n');
  });
});

test('Rejects an attempt to publish outside the main push workflow', () => {
  const result = spawnSync(process.execPath, ['scripts/release.mjs', '--publish'], {
    env: { PATH: process.env.PATH }, encoding: 'utf8',
  });
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /reserved for authenticated main push CI/);
});

test('Release configuration and lockfile do not include an npm publisher', () => {
  const lock = JSON.parse(readFileSync(new URL('../package-lock.json', import.meta.url), 'utf8'));
  const allPlugins = config.plugins.map((entry) => Array.isArray(entry) ? entry[0] : entry);
  assert.ok(allPlugins.includes('@semantic-release/github'));
  assert.ok(!allPlugins.includes('@semantic-release/npm'));
  assert.ok(!Object.keys(lock.packages).some(
    (path) => /(?:^|\/)node_modules\/(?:semantic-release|@semantic-release\/npm|npm)$/.test(path),
  ));
});

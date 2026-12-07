import { appendFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { randomUUID } from 'node:crypto';
import semanticRelease, { getLogger, resolveConfig, resolveEnvCi } from '@semantic-release/core';

export async function planOrRelease({ cwd, env, dryRun, plugins }) {
  const { stdout, stderr } = process;
  const context = {
    cwd,
    env,
    envCi: resolveEnvCi({ cwd, env }),
    logger: getLogger({ stdout, stderr }),
    stdout,
    stderr,
  };
  const { options } = await resolveConfig(context, { dryRun }, { buildPlugins: false });
  return semanticRelease({ context: { ...context, options }, plugins: plugins ?? options.plugins });
}

function recordOutputs(file, result, dryRun) {
  const published = Boolean(!dryRun && result?.nextRelease?.version && result.releases?.length);
  const marker = `release-notes-${randomUUID()}`;
  appendFileSync(file, [
    `new_release_published=${published}`,
    `new_release_version=${result?.nextRelease?.version ?? ''}`,
    `release_notes<<${marker}`,
    result?.nextRelease?.notes ?? '',
    marker,
    '',
  ].join('\n'));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const flags = process.argv.slice(2);
  if (flags.length > 1 || (flags.length && !['--publish', '--dry-run'].includes(flags[0]))) {
    throw new Error('Usage: node scripts/release.mjs [--dry-run | --publish]');
  }
  const dryRun = flags[0] !== '--publish';
  if (!dryRun && (process.env.GITHUB_ACTIONS !== 'true' || process.env.GITHUB_EVENT_NAME !== 'push' ||
      process.env.GITHUB_REF !== 'refs/heads/main' || !process.env.GITHUB_TOKEN)) {
    throw new Error('Publication is reserved for authenticated main push CI.');
  }
  const result = await planOrRelease({ cwd: process.cwd(), env: { ...process.env }, dryRun });
  if (process.env.GITHUB_OUTPUT) recordOutputs(process.env.GITHUB_OUTPUT, result, dryRun);
}

# Release tooling

Vex creates GitHub releases. It does not publish an npm package.

The release job runs the same pinned semantic-release core and GitHub plugins
that the dependency audit checks. Node 26.14.0 is pinned in the workflows.
Install the lockfile with:

```sh
npm ci --legacy-peer-deps --ignore-scripts
npm run test:release
npm audit --legacy-peer-deps --audit-level=high
```

The plugin manifests still declare the monolithic semantic-release CLI as a
peer. The wrapper supplies their runtime contract through the upstream core API
instead. The install flag prevents the unused CLI and its npm publisher from
being pulled in as peers. It does not disable dependency collection or auditing.

The release tests use a throwaway local Git repository and omit the external
GitHub publisher. They verify the next version, notes, unchanged release tag and
changelog in dry-run mode, and rejection of publication outside authenticated
main push CI. They do not prove GitHub token permissions, hosted execution,
attestation, or a real release. A manual workflow run can only dry-run.

Release tooling tests are not patient qualification. Run the Hospital checks
and mock trial separately. A real provider trial needs a registered live
adapter, an isolated environment, and separate authorization.

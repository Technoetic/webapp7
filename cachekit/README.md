# webapp7 cache verification · v0.6.0

Check how a web app behaves when a user keeps a tab open during deployment. The CLI
compares two trusted previews, plays them back on one temporary browser origin and
tests the move from A to B and back. It never changes either server or deploys an app.

Download `webapp7-cachekit-0.6.0.zip` and `SHA256SUMS.txt` from the
[release](https://github.com/Technoetic/webapp7/releases/tag/v0.6.0). Check the ZIP
against its SHA-256 entry and extract it. Run commands from the directory **containing**
`cachekit/`. Python 3.12 uses only the standard library. Browser runs also need a trusted
native `aside` CLI on PATH and an available Aside desktop session. The guide plugin
installs separately and runs none of these commands.

## First run

```sh
python -I -B cachekit/gate.py demo --http-only
python -I -B cachekit/gate.py demo --fault version
python -I -B cachekit/gate.py demo --fault missing
python -I -B cachekit/gate.py demo
python -I -B cachekit/gate.py demo --worker
```

The two `--fault` commands deliberately exit 1. The first serves stale version JSON.
The second removes a previous asset. The last two open visible test tabs with
synthetic data, run 13 and 17 checks respectively and retire the test tabs.
Avoid interacting with the tabs during the rehearsal. The browser may show its own
session messages. The CLI emits one JSON report on stdout.

| Command | Use | Can return `releaseAllowed: true` |
|---|---|---|
| `pin` | Build a plan from local JS, CSS and a worker if present | No |
| `audit` | Check HTTP delivery for one preview without executing its scripts | No |
| `demo` | Exercise synthetic fixtures, including optional controlled failures | No |
| `verify` | Check both plans, old asset availability, HTTP validators and browser transitions | Yes, only for the tested scope |

Exit 0 means that the requested command succeeded. Only authorize the declared preview
checks on `verify` with exit 0, `status` equal to `passed` and `releaseAllowed` equal to
`true`. Any other status, failure, missing output or missing browser blocks promotion.
Usage errors exit 2. A demo report never approves an application.

## Prepare two trusted builds

Use a dedicated test environment and a dedicated browser profile or machine. Only use
**trusted app code, public test responses and synthetic records**. Aside executes
scripts from the selected previews in a visible session. A random loopback port isolates
the rehearsal from the preview's origin. It does not sandbox arbitrary scripts.
Do not use unreviewed pull requests, customer data, tokens, personalized URLs, signed
queries or an authenticated API. The local relay copies a subset of the headers and
restricts scripts and connections to the temporary origin. No external dependencies,
inline scripts, redirects, credentials, discovery or server-side writes are required.

1. Produce version A and version B from trusted build outputs. Publish them to
   separate authorized test origins. Keep A's versioned assets available at B.
2. Provide the test controls below in both builds and enumerate the complete JS/CSS
   graph from each build, including lazy routes. Host all tested assets on the same
   origin as the preview. Each plan covers one entry and a second route. Run a pair
   per route combination, delivery origin or independently built variant.
3. Write a template per build. The following `a.source.json` example uses a module
   worker. Use `null` for `worker` or `api` when absent, `false` for `draft` when the
   test route has no editable state, and `[]` for `storage` when there is no persistent
   schema. Declare every field. Keep the same scope for B.

```json
{
  "schema": 1,
  "origin": "https://a.example.invalid",
  "build": "r17",
  "entry": "/",
  "target": "/orders",
  "version": "/version.json",
  "assets": ["/assets/r17/app.mjs", "/assets/r17/screen.css"],
  "api": { "path": "/api/status", "apiVersion": "orders-v3" },
  "worker": { "path": "/sw.js", "cachePrefix": "orders" },
  "draft": true,
  "storage": ["localStorage", "indexedDB"]
}
```

Create `b.source.json` with B's origin, build, files and expected API version. Use
opaque public build and namespace IDs. `pin` hashes the bytes under the specified
root, writes asset paths mapped to lowercase SHA-256 digests and adds a worker
`sha256` when needed. It refuses to overwrite an existing output. Keep these plans
with their build artifacts. Never generate expected hashes from live responses.

```sh
python -I -B cachekit/gate.py pin a.source.json --root dist-a --out before.json
python -I -B cachekit/gate.py pin b.source.json --root dist-b --out after.json
python -I -B cachekit/gate.py audit after.json
python -I -B cachekit/gate.py verify before.json after.json
```

## HTTP checks

| Surface | Required behavior |
|---|---|
| Origin | Bare HTTPS origin, or HTTP on 127.0.0.1 or localhost. Root-relative ASCII paths. Only entry and target can include simple query strings. |
| HTML | UTF-8, `text/html`, `<meta name="webapp-build" content="r17">` and a declared external script. List all referenced JS, module preloads and styles. No base element or cross-origin assets. |
| HTML, version and worker | `Cache-Control: no-cache` with an ETag, or `no-store`. A changed representation must not reuse an old validator. A request with A's validator must return B's current bytes. |
| Version | `application/json` with `{"buildId":"r17"}` matching this build. Load the running build ID from the bundle or its HTML, never from this response. |
| JS and CSS | Match the expected MIME and SHA-256. Use a build directory, filename token or at least eight hex characters from the actual digest. Send an explicit cache policy. Never change bytes at an existing URL. |
| API | A public synthetic canary with `application/json`, `{"apiVersion":"orders-v3"}` and `Cache-Control: private, no-store` or `no-store`. Verify the loaded app observed that response. |
| Worker | A stable revalidated `.js` URL. Change worker bytes on every build. Declare only public assets with `public, max-age=31536000, immutable` or another positive lifetime for the worker cache. |

The HTTP client issues identity-encoded GETs to declared paths only, with certificate
checks for HTTPS. It checks the returned cache headers including visible CDN and
surrogate directives, conflicting freshness lifetimes and evidence of a cached
`no-store` result. It rejects redirects, non-200 status, bad bytes and wrong types.
Limits are 128 assets, 8 MiB per response and 48 MiB per preview. Upstream HTML and
JSON must be stable during the check. No cookies, proxy credentials or response bodies
are included in reports.

## Browser contract

The second phase serves checked response bytes from memory at one temporary
`127.0.0.1` origin. Switching releases changes only the in-memory route table.
The browser sees one origin and keeps its normal HTTP cache, storage and worker
lifecycle. Review [demo/app.mjs](demo/app.mjs) and [demo.py](demo.py) for a working
implementation. Add test controls only to the trusted preview.

- In both documents expose a `[data-webapp-next]` link or button. From the entry it
  navigates to the target. From the target it navigates back to the entry. Use the
  real router and a full document transition on a clean build change.
- Set `document.documentElement.dataset.webappBuild` from the **executing bundle**
  after startup and `webappApi` from the canary response. The runner compares these
  with the document meta tag, URL, loaded stylesheets and previous document identity.
  Set `webappState` from the guard's notifications. The required outcomes are
  `unavailable` on a failed lookup, `protected` on an unsafe transition and
  `stale-entry` on repeated stale HTML. Do not hardcode success markers.
- For `draft: true`, expose a blank `[data-webapp-draft]` input and a
  `[data-webapp-save-toggle]` test control that turns the saving flag on and off.
  Clearing the synthetic draft releases the guard. The runner holds another tab
  open, checks for lost edits during the version request and tests save protection.
- For `storage`, expose `webappLocal` and/or `webappIndexed` on the root dataset.
  Only set `seeded` after checking the original fixture in A, `migrated` after reading
  it under B's schema, and `preserved` after a rollback confirms newer data is safe.
  Use an explicit synthetic account and dispose of fixture records in your test
  environment. Schema compatibility and recovery for real users need separate tests.
- For workers, register the declared URL and use the cache namespace
  `webapp7:public:<cachePrefix>:<build>`. The test observes control, waiting,
  retention, activation and cleanup in both directions. Never force a takeover.
  No global browser or origin storage cleanup runs.

Seven checks are common to every pair. The runner observes A, forces a version lookup
failure, switches to B with an existing tab, opens a fresh B tab, checks an old asset's
bytes, rolls back to A and simulates sticky old HTML. Draft support adds four checks,
storage two and worker support four. Each declared check must pass. If a feature is
absent in A and newly added in B, test that transition separately. The paired gate
rejects scope changes to prevent silent omissions.

## Runtime integration

The modules in `runtime/` are optional source files. Copy or bundle them in a trusted
app build and give each emitted module a versioned URL. Keep existing application
authorization, router checks, confirmation prompts and account cleanup.

```js
import { createUpdateGuard } from './runtime/update.mjs';

const guard = createUpdateGuard({
  build: BUILD_ID,                    // embedded by the local build
  versionURL: '/version.json',
  isDirty: () => editor.hasChanges(), // synchronous booleans
  isSaving: () => editor.isSaving(),
  notify(state) {
    document.documentElement.dataset.webappState = state;
    showUpdateStatus(state);
  },
});

async function navigate(href) {
  const result = await guard.navigate(href);
  if (result === 'client') return router.navigateWithGuards(href);
  // For other outcomes, never run the client router or fall through to a link.
}
```

Prevent the default link action before awaiting the guard. Integrate real browser
history transitions too. For an already-changed history entry, use
`guard.navigate(location.href, { replace: true })` after your app's checks. Call
`guard.check()` at startup when needed. Focus, visibility and page restoration checks
notify only. Call `guard.dispose()` when the router is permanently unmounted. A dirty,
saving or unknown editor state protects the current document. A failed lookup reports
`unavailable`. Same-tab storage blocks another stale transition to the same build for
30 seconds. Offer a manual retry after recovery and never discard a draft. Provide
application-specific user feedback for `protected`, `stale-entry` and
`storage-unavailable`.

- [storage.mjs](runtime/storage.mjs) provides `localRecord` for synchronous JSON
  migrations and an optional `change` under a Web Lock, plus `openRecords` for
  IndexedDB upgrades. Supply an opaque app and account partition, a positive
  `version` and an `active()` function that returns the current partition. Every
  local writer must use the same lock. Initial values must already fit the current
  schema. Supply migrations keyed by their destination version. Validate your domain
  values and use only losslessly serializable JSON. Missing locks, malformed values,
  blocked connections and newer schemas need recovery UI. Authorize access before
  reading and close databases on sign-out. The modules handle neither authentication
  nor cross-account data transfer.
- [worker.mjs](runtime/worker.mjs) exports `installCacheWorker(self, options)`. Bundle
  this into a stable worker with `build`, a unique `cachePrefix`, the pinned public
  `assets` map and a `screens` array. Register a module worker with
  `updateViaCache: 'none'`. Only listed JS and CSS responses enter the public cache.
  Known screens have a generic offline 503 on transport failure. HTTP errors pass
  through. Applications needing a full offline shell, offline writes or account data
  must implement and verify those features separately.

## Rollback delivery and CI

For a full reverse HTTP check, stage A with B's versioned assets still available.
Use the same plan as A except for its origin. A baseline already retaining B can
use `before.json` again. The gate checks B's validators and assets against that
origin and replays its responses during rollback.

```sh
python -I -B cachekit/gate.py verify --rollback rollback.json before.json after.json
```

Without `--rollback` the browser still returns to A, but the report explicitly says
`rollbackHttp: untested`. No missing assets are manufactured. Require the rollback
plan whenever reverse delivery is part of the release criteria.

A trusted GitHub Actions job can use the composite action at the repository root.
Check out the consumer project and prepare its plans first. Replace the placeholder
with the full commit SHA for this release. Use a protected desktop runner with
Python 3.12, Bash, a native Aside CLI and a running test session. Do not run this job
on untrusted pull requests or attach production credentials. The job only needs read
access. Set the deployment job to depend on successful completion of this job.

```yaml
- name: Verify open tabs and rollback
  uses: Technoetic/webapp7@<reviewed-40-character-commit>
  with:
    before: plans/before.json
    after: plans/after.json
    rollback: plans/rollback.json
```

Public CI for this repository runs Python and Node tests, loopback HTTP fixtures and
reproducible builds. It has no desktop session. Run the two browser demos separately
when releasing the companion.

## Reading failures

| Report reason | Investigate |
|---|---|
| `version_mismatch`, `html_build_mismatch` or `api_version_mismatch` | Check which deployment supplied the wrong response. |
| `old_validator_response` or `reused_validator` | Compare A's ETag with the candidate response and edge revalidation. |
| `previous_asset_missing` or `asset_digest_mismatch` | Check retention and the exact deployed bytes against the build output. |
| `aside_required`, `browser_unavailable` or `browser_timeout` | Check the native CLI, desktop session, test tabs and startup time. |
| `browser_…` | The named step failed. Inspect the preview contract, console and app behavior in an approved test environment. |
| `missing_api_observations` | Check that the actual synthetic API was requested on A, B and rollback. |
| `missing_network_observations` or `incomplete_browser_checks` | Check that navigation reached the right screens and no checks were skipped. |

An HTTP audit observes one network location. Browser playback tests selected content
and a subset of headers locally. It cannot prove live CDN propagation, authentication,
all dynamic imports, every user's old cache, background synchronization or installed
iOS and Android sessions. Complete the applicable
[real-app acceptance checks](https://github.com/Technoetic/webapp7/blob/v0.6.0/plugins/webapp7/skills/webapp7/references/webapp-principles.md)
on the actual delivery path and devices. Report which build pair, storage types, data
routes, browsers, devices and edge locations were covered.

MIT licensed. See the included `LICENSE` in the release archive.

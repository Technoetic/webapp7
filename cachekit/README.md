# cachekit

`cachekit` answers one question before a deployment: **what happens to people who have the app open right now?**

It compares the build that is live with the build that comes next. Then it acts out the deployment and the way
back in a real browser, with tabs that stay open and half typed text in one of them. It changes no server and
deploys nothing. Exit code 0 means go, everything else means stop, with the reason.

It belongs to [webapp7](https://github.com/Technoetic/webapp7) but is not a part of the plugin. Get
`webapp7-cachekit-0.7.2.zip` from the [release](https://github.com/Technoetic/webapp7/releases/tag/v0.7.2), or
use the [GitHub Action](#github-actions).

## What it needs

Python 3.11 or newer, Node.js 22 or newer and one browser. No packages.

| `--browser` | Needs |
|---|---|
| `chrome`, `edge`, `firefox` | The browser and its driver on PATH: `chromedriver`, `msedgedriver` or `geckodriver`. You get them from the makers of [Chrome](https://googlechromelabs.github.io/chrome-for-testing/), [Edge](https://developer.microsoft.com/en-us/microsoft-edge/tools/webdriver/) and [Firefox](https://github.com/mozilla/geckodriver/releases). The driver of Chrome and Edge needs the version of the browser: the first three of its four numbers have to be the same. The runners of GitHub Actions have all of them. Each run gets an empty profile. |
| `safari` | macOS. Allow it once with `safaridriver --enable`. Each run gets a window of its own that starts empty, and only one can run at a time. |
| `aside` | [Aside](https://aside.com/), a desktop browser that a command line can drive. The tabs open in your own window. Leave them alone until the run is over, for about a minute. |

Without the option it takes Aside if the command is there, else Chrome.

## See it work

From the folder that contains `cachekit/`:

```sh
python -I -B cachekit/gate.py demo                       # a small app, deployed and rolled back: passed
python -I -B cachekit/gate.py demo --worker              # the same with a service worker: passed
python -I -B cachekit/gate.py demo --fault loses-draft   # the app forgets typed text: blocked, exit code 1
```

`demo --help` lists the faults: every browser check has one that it must notice. CI tries them all in Chrome,
Edge, Firefox and Safari.

**Does it also stop healthy apps?** Earlier versions did now and then. The
[changelog](https://github.com/Technoetic/webapp7/blob/v0.7.2/CHANGELOG.md) says how often, and what we know about the
causes. After the repairs we let the check run again and again on the runners of GitHub, and it did not stop the healthy
demo once:

| Healthy demo | Edge | Chrome | Firefox | Safari | Stopped |
|---|---:|---:|---:|---:|---:|
| with a service worker, 0.7.2 | 720 | 240 | 240 | 24 | 0 |
| without one, where 0.7.2 does the same as 0.7.1 | 120 | 60 | 60 | 12 | 0 |

Rare faults can still hide behind such numbers: 720 runs can miss one that comes once in 240 runs, and 24 runs one that
comes once in 8. And your app is not the demo. If a no does not come again in a second run, please
[report it](https://github.com/Technoetic/webapp7/issues).

## Check your app

To try these steps first, use [the starter app](#all-steps-with-the-starter-app).

**1. Start three test servers.**

| Server | What it has |
|---|---|
| before | The build that is live now |
| after | The next build, with the files of the live one still there |
| rollback | The live build again as it would be after going back, with the files of the next one still there |

**2. Describe the app** in `before.source.json`. For the second build write the same with its own origin.

```json
{
  "schema": 2,
  "origin": "http://127.0.0.1:4101",
  "entry": "/",
  "target": "/summary",
  "live": ["/api/"],
  "draft": { "page": "/tickets/T-1", "field": "textarea" },
  "save": { "button": "form button", "request": "/api/tickets/T-1/note", "answer": { "id": "T-1" } }
}
```

**3. Write the plans and run it.** `pin` reads the build folders and notes the hash of every script and style
sheet. It never takes them from a server. `--root` is the folder that your server delivers at `/`.

```sh
python -I -B cachekit/gate.py pin before.source.json --root dist-before --out before.json
python -I -B cachekit/gate.py pin after.source.json --root dist-after --out after.json
python -I -B cachekit/gate.py verify before.json after.json --rollback http://127.0.0.1:4103
```

`pin` never overwrites a plan. Delete the old ones before you repeat this step.

Deploy only if the exit code is 0 and the report says `"releaseAllowed": true`. `pin`, `audit` (one server,
no browser) and `demo` never say that.

### All steps with the starter app

In a clone of this repository, from its root, in `sh` (on Windows: Git Bash). It needs `npm`, which comes with Node.js,
and the ports 4101 to 4103.

```sh
# Version 1.0.0, then 1.1.0, then 1.0.0 again. Each build keeps the files of those before it.
mkdir preview && cp -r examples/starter preview/app && cd preview/app
node build.mjs && cp -r . ../before
npm version 1.1.0 --no-git-tag-version && node build.mjs && cp -r . ../after
npm version 1.0.0 --no-git-tag-version && node build.mjs && cp -r . ../rollback
cd ..

# Three servers. They go on running in the background.
(cd before && PORT=4101 exec node server.mjs) &
(cd after && PORT=4102 exec node server.mjs) &
(cd rollback && PORT=4103 exec node server.mjs) &

# The description of both builds, their plans, and the check
cp ../examples/starter.source.json before.source.json
sed 's/:4101/:4102/' before.source.json > after.source.json
python -I -B ../cachekit/gate.py pin before.source.json --root before/dist --out before.json
python -I -B ../cachekit/gate.py pin after.source.json --root after/dist --out after.json
python -I -B ../cachekit/gate.py verify before.json after.json --rollback http://127.0.0.1:4103
echo "Exit code $?"
```

Exit code 0 means go. The servers do not stop by themselves. Stop them in the same terminal with `kill %1 %2 %3`,
then delete the folder `preview`.

### Fields of a plan

| Field | Meaning |
|---|---|
| `origin` | Address of the test server: HTTPS, or HTTP on this computer |
| `entry`, `target` | Two screens that each show some text of their own, in both builds. Each needs a link to the other |
| `version` | Default `/version.json` with the key `buildId`. Elsewhere: `{ "path": "/_app/version.json", "key": "version" }`. The build has to write this file even if the app never asks for it |
| `build` | Default: read from the version file in the build folder |
| `assets` | Default: every `.js`, `.mjs` and `.css` file in the build folder, at most 1,000 |
| `live` | Beginnings of addresses that go to the test server of the current build, such as an API |
| `draft` | A screen and the CSS selector of a field to type in |
| `save` | Selector of the button that saves, the address of the request, and the answer to give. The request does not reach your server |
| `worker` | `{ "path": "/sw.js", "cachePrefix": "shop" }`. Its caches are named `webapp7:public:shop:<build>`, as in the [worker of this kit](#code-to-copy). Other workers, for example of Workbox, are not checked: leave `worker` out and name all other files in `assets` |
| `storage` | `localStorage`, `indexedDB` or both. The page then shows what became of old data in `data-webapp-local` and `data-webapp-indexed` on `<html>`: `seeded`, `migrated`, `preserved` |

## What it checks

**Over HTTP, on all three servers.** The page, the version file and a worker have to be asked for each time
(`no-cache` with an `ETag`, `max-age=0, must-revalidate` with an `ETag`, or `no-store`). Scripts and style sheets
have the bytes of your build. They may be cached without asking only if their name changes with the content:
the build ID, a hash, or what Vite, webpack, esbuild and Next.js write. An address never gets other bytes. The
files of the previous build are still there. An old `ETag` does not bring back an old page.

**In the browser,** at one local address that switches from build to build. The `Content-Security-Policy` that your
test servers send counts there too, and what allows your test server allows the local address. Addresses for reports,
`upgrade-insecure-requests` and policies that only report are left out:

| Check | Question |
|---|---|
| `opens`, `changes_screen` | Does the app start, and do its links work? A screen may take 8 seconds |
| `version_fails` | Does a screen still open if the version file answers with an error? |
| `version_late` | Does it open within a second more than usual if that answer takes three seconds? A screen that was late, but not as late as the answer, gets two more tries: perhaps only the computer was slow |
| `no_forced_reload` | Does a tab, with or without typed text, stay as it is when the person comes back to it after the deployment? |
| `open_tab_updates` | Does the next screen in an open tab come from the new build? |
| `new_tab_updates` | Does a new tab get the new build? Do both screens of that build show a text of their own? |
| `draft_kept` | Is typed text still there after the next screen, or does the app ask first? |
| `save_finishes` | Does a running save get its answer although the next screen is opened, or does the app ask first? Is it sent once? |
| `open_tab_rolls_back` | Does an open tab return to the old build, and does that show its text again? |
| `no_reload_loop` | Does it stay calm if a cache on the way still holds the old page? |
| `storage_…`, `worker_…` | Seven more, if the plan has `storage` or `worker`. The worker may need 20 seconds for its installation |

An app that never asks for a version file gets `version_fails` and `version_late` in `notCovered`, not in
`checks`. It has to pass the others all the same.

## GitHub Actions

Start your three servers as in step 1. Then these steps do the rest:

```yaml
- name: Get cachekit
  uses: actions/checkout@v7
  with: { repository: Technoetic/webapp7, ref: v0.7.2, path: webapp7 }
- name: Pin both builds
  run: |
    python3 -I -B webapp7/cachekit/gate.py pin before.source.json --root dist-before --out before.json
    python3 -I -B webapp7/cachekit/gate.py pin after.source.json --root dist-after --out after.json
- name: Deploy and roll back in Chrome
  uses: ./webapp7
  with:
    before: before.json
    after: after.json
    rollback: http://127.0.0.1:4103
```

`browser: edge` or `firefox` picks another one. Safari needs a macOS runner and `sudo safaridriver --enable`, as in
[macos.yml](https://github.com/Technoetic/webapp7/blob/v0.7.2/.github/workflows/macos.yml). The job `action` in
[ci.yml](https://github.com/Technoetic/webapp7/blob/v0.7.2/.github/workflows/ci.yml) does the same with the
starter app, servers included. Let your deployment job need this one. In a pull request of somebody you do not know,
plans and builds come from that person: [what to do then](https://github.com/Technoetic/webapp7/blob/v0.7.2/SECURITY.md#the-deployment-check-cachekit). A released tag of this repository cannot
be moved. If your rules ask for more, name the full commit.

## When it says no

The report names the reason, the server (`side`) and the address (`path`).

| Reason | Look at |
|---|---|
| `revalidation_required`, `positive_cache_lifetime`, `stale_policy` | The `Cache-Control` of the page or the version file, also the headers of your CDN. Next.js [sends](https://nextjs.org/docs/app/guides/cdn-caching) `s-maxage` for pages that it makes ahead of time, and also `stale-while-revalidate` for pages that it makes again from time to time: the check stops there, because a shared cache may then keep the old page |
| `invalid_cache_directives` | Two values in `Cache-Control` that contradict each other, often one from the app and one from the web server |
| `missing_asset_policy` | A script or style sheet whose `Cache-Control` has neither `no-cache`, `no-store` nor `max-age` |
| `unversioned_asset` | A file that may be cached although its name stays the same. Add a hash to the name. `no-cache` with an `ETag` is enough only for a file that never changes. If it is left over from an older build than these two, take it out of the folder that `pin` reads |
| `reused_asset_url` | The same address has other bytes in the next build. Add a hash to the name |
| `undeclared_asset` | The page names a script or style sheet that is not in the build folder, or not in `assets` |
| `previous_asset_missing` | The deployment removes the files of the build before. Open tabs still need them |
| `asset_digest_mismatch` | The server delivers something else than your build folder |
| `reused_validator`, `old_validator_response` | An `ETag` that does not change with the page |
| `version_mismatch`, `html_build_mismatch` | The wrong build on this server |
| `unexpected_status`, `request_failed` | The address does not answer with 200, or the server does not answer. It may be silent for 8 seconds at most, and a whole answer may take 30 |
| `invalid_plan_fields`, `incompatible_plans` | `fields` names them, ten at most: fields that are missing or unknown in a plan, or that differ between the two plans |
| `invalid_input_or_environment` | A file or a folder. `message` names it. It also comes if `pin` finds a plan with that name |
| `browser_<check>` | The check of this name. `because` says what was wrong. Do it by hand with the two builds. If a screen stays empty or shows an error, look at the console: perhaps the `Content-Security-Policy` of that build forbids its own scripts or data. On a test server it has to allow `'self'` or the address of that server |
| `build_not_recognisable` | The pages name no build. Add `<meta name="webapp-build" content="…">` |
| `browser_unavailable` | The browser or its driver. `message` says what, `during` names the running check |
| `browser_timeout` | The browser did not finish in time: a whole run may take 115 seconds in Aside and 180 in the others. `during` names the check if the driver gave up waiting. Try again. If it stops at the same check again, look at the app. Without `during` the report cannot say where: try again, or take another browser than Aside if every screen needs three seconds or more |

Most other reasons name a field of the plan or something it does not support: a `<base>` element, a page that names
no script file, scripts or style sheets from another address, compressed answers although none were asked for.

`unlisted` in the report names addresses that got a 404 in the browser because the plan does not mention them, such as
pictures, fonts or data outside of `live`. Most apps do well without them during the check.

## What it cannot see

- Caches of a CDN in other places, phones, installed apps, other browsers than the one you ran.
- Headers that only a CDN or a proxy in front of your app adds, such as a security policy. Let the test servers send them.
- Anything behind a sign-in. It sends no cookies and no passwords, and it leaves out `Set-Cookie`.
- Streams: live data over WebSocket or server-sent events is not passed on. The browser gets an error instead, also if
  an answer from `live` takes more than ten seconds or is larger than 8 MiB.
- More than two screens and one form per run. Run it again with other plans.
- What comes later: it looks for typed text after one change of the screen, not after the second.
- Whether a question comes in time: an app that asks before the page is left passes, even if its own screen has
  dropped the typed text by then.
- A save that the app gives up, if its code took its own reference to `fetch` when it was loaded.
- Whether a file name really changes with the content. `dashboard-v2.js`, `bootstrap5min.js` and `checkout2026.js` look
  like names with a hash. If their content changes in the next build, `reused_asset_url` says so.
- What a text says. An error message counts as a text of its own, and so does a “Loading…” that stands there for more
  than a second and a half after the last answer. A healthy app with such a “Loading…” can be stopped.
- An app whose security policy stands in a `<meta>` tag and forbids to ask its own server. It is stopped at `opens`,
  because the check does that from inside the page. Send the policy as a header, or allow `connect-src 'self'`.
- Compressed answers. It asks for plain ones, so an old `.gz` file beside a new script goes unnoticed.
- Links inside a web component with a shadow root. The two screens need a link outside of it.

**Only run code that you trust.** The browser runs the scripts of both builds at a local address. A second policy, beside
the one of your app, keeps them from loading anything from elsewhere, but that is no sandbox. A `preconnect` still opens
a connection there, without asking for anything. Use test data. In Aside the storage of that address stays in your
profile, so use a browser with a driver if that matters.

## Code to copy

The files in `runtime/` are small modules without dependencies.

| File | For |
|---|---|
| [`update.mjs`](runtime/update.mjs) | Rule 6 of the guide, the same file as in its starter app: asks for the version, waits 0.3 seconds at most, says when the next screen should load the page |
| [`storage.mjs`](runtime/storage.mjs) | Data in `localStorage` or IndexedDB that two builds share: one version number, steps from version to version, and an old build that does not touch newer data |
| [`worker.mjs`](runtime/worker.mjs) | A service worker that keeps public scripts and style sheets for work without a network and hides neither a deployment nor a `404` |

[`demo/app.mjs`](demo/app.mjs) uses all three.

## From 0.6

- Plans have `"schema": 2`. `api` became `live`, `draft: true` became a screen and a field, and `rollback` is the
  address of a server instead of a third plan. `verify` always needs it.
- The app needs no marks for the test any more: no `data-webapp-next`, `data-webapp-draft`, `data-webapp-state`.
- `max-age=0, must-revalidate` counts, as do the file names of common bundlers and inline scripts.
- `createUpdateGuard` is gone. The new `Update` class is shorter and keeps typed text instead of blocking the way.

MIT License.

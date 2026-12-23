# Checking two builds before a deployment

[cachekit](https://github.com/Technoetic/webapp7/blob/v0.7.0/cachekit/README.md) is a separate download
of the same release. It compares two test servers, the build that is live now and the build that comes
next, and then acts out the deployment in a real browser with tabs that stay open. It changes no
server and deploys nothing. It is optional: the [acceptance checks](webapp-principles.md#acceptance-checks)
by hand cover the same ground.

Use it when the project deploys often, or when a deployment should stop by itself if the update of
open tabs is broken. It needs Python 3.11 or newer, Node.js 22 or newer, and a browser: Aside, or
Chrome, Edge, Firefox or Safari with their WebDriver, as they are on the runners of GitHub Actions.

An app made with [starter.md](starter.md) needs no changes for it. It expects what rules 5 and 6 ask
for: real addresses, a version file, revalidated HTML, and the files of the previous build. A
framework that keeps its version elsewhere names the file and the key in the plan.

Start three test servers: the live build, the next one, and the live build once more as it would be
after a rollback, with the files of the next one still there. Then:

```sh
python -I -B cachekit/gate.py pin before.source.json --root dist-before --out before.json
python -I -B cachekit/gate.py pin after.source.json --root dist-after --out after.json
python -I -B cachekit/gate.py verify before.json after.json --rollback http://127.0.0.1:4103
```

`before.source.json` names the address of its test server, the first screen and a second one, the
addresses of the API, and a field to type in:

```json
{ "schema": 2, "origin": "http://127.0.0.1:4101", "entry": "/", "target": "/summary", "live": ["/api/"],
  "draft": { "page": "/tickets/T-1", "field": "textarea" } }
```

Only an output with `"releaseAllowed": true` and exit code 0 allows a deployment. `pin`, `audit` and
`demo` never do. A blocked run names the reason, the server and the file.

It cannot see the caches of a CDN in other places, the devices of your users, or apps installed on
phones. Say so in the report, and never run it with code or data that you do not trust.

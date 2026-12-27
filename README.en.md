# webapp7

**A skill that teaches coding agents to build web apps that stay right while people use them:** after a deployment, on a slow network, and with text half typed. For Claude Code, Codex and Antigravity CLI.

[한국어](README.md) · [Changelog](CHANGELOG.md) · [v0.7.2](https://github.com/Technoetic/webapp7/releases/tag/v0.7.2) · [MIT](LICENSE) · [![CI](https://github.com/Technoetic/webapp7/actions/workflows/ci.yml/badge.svg)](https://github.com/Technoetic/webapp7/actions/workflows/ci.yml)

<!-- md-viz:start:open-tab-demo -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/art/mdviz.en.open-tab-demo-dark.svg">
  <img src="docs/art/mdviz.en.open-tab-demo.svg" width="640" alt="How an open tab keeps typed T-1 text across a live deployment. In examples/starter, typing on /tickets/T-1 in v1.0.0 writes draft:ticket:T-1 to sessionStorage. When v1.1.0 ships, /version.json notices the build change within 300 ms without reloading; moving to /summary loads v1.1.0 and returning restores the draft">
</picture>
<!-- md-viz:end:open-tab-demo -->

[What changes](#what-changes) · [Install](#install) · [Use](#use) · [The seven rules](#the-seven-rules) · [Measured](#measured) · [Check before deploy](#check-a-deployment-before-it-goes-live) · [Alternatives](#when-to-use-something-else) · [Limits and safety](#limits-and-safety)

## What changes

One agent built two web apps from written requests, each three times with webapp7 and three times without. A program tried all twelve in a browser. Twelve more sessions of the same model reviewed the code and did not know which was which.

<!-- numbers: short -->
| Twelve apps, one agent | With webapp7 0.7.0 | Without |
|---|---:|---:|
| An open tab gets the new version at the next screen change | **6 of 6** | 3 of 6 |
| After a rollback it returns to the old version the same way | **6 of 6** | 2 of 6 |
| Typed text survives screen changes, a deployment and a failed save | **6 of 6** | 3 of 6 |
| After leaving during a save the app still gets the answer | **6 of 6** | 4 of 6 |
| A failed load offers “Try again” | **6 of 6** | 0 of 6 |
| Reviewers: overall, 1 to 5 points | **4.35** | 4.10 |
| Reviewers: no bigger than needed | 3.78 | **4.41** |
| Time the agent needed | 5.0–14.9 min | **3.3–8.4 min** |
<!-- /numbers -->

The apps hold up better. The price is time, and code that reviewers find less simple. All six made with 0.7.0 share a fault that no question had asked about: links to files, and forms that the browser sends, end in “no screen at this address”. 0.7.1 repairs the guide. Six more apps made with it get both right, and the first five rows too. They are about a fifth longer than those with 0.7.0, and nobody has scored them. [All results](#measured) · [How we measured, with the raw files](evals/README.md)

## Install

**Claude Code**
```sh
claude plugin marketplace add Technoetic/webapp7
claude plugin install webapp7@technoetic-webapp7
```

**Codex**
```sh
codex plugin marketplace add Technoetic/webapp7
codex plugin add webapp7@technoetic-webapp7
```

**Antigravity CLI**
```sh
agy plugin install https://github.com/Technoetic/webapp7/tree/v0.7.2/plugins/webapp7
```

To stay on this version in Claude Code or Codex, add `Technoetic/webapp7@v0.7.2` in the first line instead. The plugin is thirteen text files and an icon: no program, no package, no account, nothing is sent anywhere.

## Use

Ask for a web app as usual. The skill also starts by itself when a request is about building, changing or reviewing one. To be sure, call it by name:

| Agent | Example |
|---|---|
| Claude Code | `/webapp7:webapp7 Build a web app for our equipment checks` |
| Codex | `$webapp7:webapp7 Review the routing of this app and change nothing` |
| Antigravity CLI | `/webapp7 Make open tabs notice a new version` |

Small changes need only [one page](plugins/webapp7/skills/webapp7/SKILL.md). For a new app the agent copies from [working code](plugins/webapp7/skills/webapp7/references/starter.md), the main files of an app with three screens. [The whole app](examples/starter/) has about 500 lines and needs no package. In `examples/starter` run `node build.mjs`, then `node server.mjs`, and open http://127.0.0.1:3000.

## The seven rules

| | Rule | What people notice |
|---|---|---|
| 1 | JavaScript in modules by responsibility, HTML as a skeleton | Changes stay small |
| 2 | Style sheets in layers: tokens, base, components | One look on every screen |
| 3 | One class per screen, one for the server API | A new screen does not break an old one |
| 4 | Every load shows loading, content, nothing found, or an error with “Try again” | No empty page, no spinner without an end |
| 5 | Every screen has an address | Links, refresh and Back work |
| 6 | A deployment reaches the tabs that are already open | Nobody works in an old version, nobody loses text |
| 7 | Optional: installable on iPhone and Android | An icon on the home screen that hides no update |

The rules follow the project: with a framework the agent keeps its router, components and styles, and [uses what the framework already does](plugins/webapp7/skills/webapp7/references/frameworks.md).

### How an open tab gets the new version

<img src="docs/art/open-tab.en.gif" width="440" alt="Four pictures of the example app. 1: someone is typing a note in version 1.0.0. 2: version 1.1.0 goes live, the tab stays as it is and says that a new version is ready. 3: the next screen, Summary, comes from version 1.1.0. 4: back at the ticket, still version 1.1.0, the unsaved text is still there.">

```mermaid
flowchart TD
    A[Someone opens another screen] --> B[Load its data and ask the server for its version]
    B -- another version, and no save is running --> C[Load the address as a page]
    B -- same version, no answer in 0.3 seconds, or a save is running --> D[Show the screen, ask again at the next one]
    C --> E[Put typed text back where it was]
```

An older version counts as another one, so a rollback works the same way. No forced reload, no “please press F5”: the example app writes one line at the bottom. The [acceptance checks](plugins/webapp7/skills/webapp7/references/webapp-principles.md#acceptance-checks) say how to try it by hand.

## Measured

Scores of the reviewers, who could give 1 to 5 points:

<!-- numbers: scores -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/art/scores-dark.en.svg">
  <img src="docs/art/scores-light.en.svg" width="560" alt="Scores of 12 reviewers, with webapp7 / without: Handles trouble 4.48 / 3.88; Easy to extend 4.45 / 3.86; Meets the request 4.66 / 4.65; Easy to read 4.19 / 4.23; No bigger than needed 3.78 / 4.41; Overall 4.35 / 4.10.">
</picture>

Overall, webapp7 is ahead by 0.12 to 0.36 points. In “no bigger than needed” it is behind by 0.51 to 0.75.
Both are 95% intervals over the 12 reviewers.
<!-- /numbers -->

<!-- md-viz:start:eval-pass -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/art/mdviz.en.eval-pass-dark.svg">
  <img src="docs/art/mdviz.en.eval-pass.svg" width="640" alt="0.7.1 passes base, file-link and form checks. Pass rate (%), longer is better · 6 apps each (18 total). 10 base checks: 0.7.1 60/60, 0.7.0 60/60, Without 22/60; File links open: 0.7.1 6/6, 0.7.0 0/6, Without 1/6; Browser form POST: 0.7.1 6/6, 0.7.0 0/6, Without 6/6">
</picture>
<!-- md-viz:end:eval-pass -->

<details>
<summary>Server checks, lines of code and token cost (twelve apps)</summary>

<!-- numbers: full -->
| Twelve apps, one agent | With webapp7 0.7.0 | Without |
|---|---:|---:|
| An unknown address answers with status 404 | **6 of 6** | 0 of 6 |
| The page has an `ETag` | **6 of 6** | 0 of 6 |
| Files of the previous build stay after a deployment | **6 of 6** | 3 of 6 |
| A body of 5 MB is refused with 413 | **6 of 6** | 5 of 6 |
| Brings a check of its own | **6 of 6** | 2 of 6 |
| Slowest screen change while the version file takes 3 seconds | 0.33 s | never asks |
| Small app: time, tokens at list price | 5.0–5.7 min, $0.72–0.79 | 3.3–3.4 min, $0.79–0.86 |
| Small app: lines of code without tests | 499–526 | 473–565 |
| Larger app: time, tokens at list price | 9.1–14.9 min, $1.44–1.69 | 7.5–8.4 min, $1.37–1.77 |
| Larger app: lines of code without tests | 922–1,077 | 1,022–1,161 |
<!-- /numbers -->

</details>

Every app, with or without the skill, opened each screen by its address, dropped late answers, saved once on a double click, answered 404 for missing files, and kept saved data over a restart.

**What this does not show.** Twelve apps, one model (Claude Opus 5.6), one language, no framework. The questions of the program come from the rules of this skill. The reviewers were sessions of the same model, not people, and ten of the twelve saw that two of their four apps were alike. The intervals say how much they differ, not what more apps would bring. It was the second try, the first missed our limit for simplicity. [Both, and every weakness we know](evals/README.md).

## Check a deployment before it goes live

[`cachekit`](cachekit/README.md) is a separate program for your own pipeline. It compares the live build with the next one on test servers. Then it acts out the deployment and the way back in a real browser, with tabs that stay open: does the open tab update, is typed text kept, does a running save finish? Its answer is exit code 0 or a reason.

<!-- md-viz:start:cachekit-flow -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/art/mdviz.en.cachekit-flow-dark.svg">
  <img src="docs/art/mdviz.en.cachekit-flow.svg" width="640" alt="cachekit four-step pre-deploy check. gate.py pin: Hashes local JS/CSS builds, up to 1,000; HTTP policy check: no-cache, ETag, old files kept, 3 servers; Browser rehearsal: Update, rollback, draft, save, 3 s, 11 + 7 checks; gate.py verify">
</picture>
<!-- md-viz:end:cachekit-flow -->

```yaml
- uses: Technoetic/webapp7@v0.7.2
  with:
    before: before.json
    after: after.json
    rollback: http://127.0.0.1:4103
```

It needs Python 3.11, Node.js 22 and Chrome, Edge, Firefox or Safari, as they are on the runners of GitHub Actions. Apps made with the starter pass without changes. [All steps with it](cachekit/README.md#all-steps-with-the-starter-app)

## When to use something else

| You want | Better |
|---|---|
| Updates in SvelteKit, Nuxt or Next.js | Switch on what they have. [The notes](plugins/webapp7/skills/webapp7/references/frameworks.md) name the setting and the gap that stays |
| Old files kept for open tabs on Vercel or Netlify | Their skew protection (on Vercel in paid plans), together with rule 6 |
| An app that works offline | [Workbox](https://developer.chrome.com/docs/workbox) or the PWA plugin of your bundler, with rule 7 as the check |
| Good looks | A design skill. webapp7 says nothing about taste |
| General tests in a browser | [Playwright](https://playwright.dev/). `cachekit` only knows deployments |

## Limits and safety

- A skill is advice. The agent can still overlook a rule, so let it run the acceptance checks and read its report.
- Apps made from the starter need Chrome or Edge 123, Firefox 124 or Safari 17.5, or newer. It has no sign-in. If two people change one record, the later save wins and nobody is told. You see both texts only if you open it again with yours unsaved.
- Notes on frameworks and hosts were checked on 2026-12-23 and will age.
- `cachekit` cannot see a CDN in other places, phones, or a signed-in session. It starts code of your app, so run it only with code you trust. [More](SECURITY.md)

## Develop

CI runs the tests on Linux, Windows and macOS with Python 3.11 to 3.15 and Node.js 22 to 26, and the deployments in Chrome, Edge, Firefox and Safari. On Linux it also breaks the programs on purpose, more than 250 times, and looks whether the tests notice. [The commands](CONTRIBUTING.md#checks) · [Code of conduct](CODE_OF_CONDUCT.md)

| Folder | Content |
|---|---|
| [`plugins/webapp7`](plugins/webapp7/) | The plugin, one folder for all three agents |
| [`examples/starter`](examples/starter/) | The app that the guide shows |
| [`cachekit`](cachekit/) | The deployment check |
| [`evals`](evals/) | The comparison: requests, programs, raw files |

`tools/build_cache_release.py` makes the release files with the same bytes on every computer. To check a download: `gh release verify-asset v0.7.2 FILE --repo Technoetic/webapp7` and `gh attestation verify FILE --repo Technoetic/webapp7 --source-ref refs/tags/v0.7.2`.

## Origin and license

Rules 1 to 6 come from [Technoetic/agentic-vault](https://github.com/Technoetic/agentic-vault) v0.56.0 (MIT). Rule 7 came with v0.3.0, and the name webapp7 with v0.4.0. [MIT](LICENSE).

<h1 align="center">⚡ webapp7</h1>

<p align="center">
  <b>Seven web-app principles — six core rules plus an optional installable-PWA rule for iOS and Android — packaged as one skill for Antigravity CLI (<code>agy</code>), Claude Code, and Codex.</b><br>
  Use it when an AI coding agent builds, changes, or reviews a web app. Also includes optional count-up and scroll-animation rules.
</p>

<div align="center">

<a href="https://github.com/Technoetic/webapp7/releases/tag/v0.6.0"><img src="docs/art/badges/release.svg" alt="Release v0.6.0"></a>
<a href="LICENSE"><img src="docs/art/badges/license.svg" alt="License MIT"></a>
<a href="https://github.com/Technoetic/webapp7/actions/workflows/ci.yml"><img src="https://github.com/Technoetic/webapp7/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
<a href="#-install"><img src="docs/art/badges/hosts.svg" alt="Hosts: agy, Claude, Codex"></a>
<br>
<a href="#-the-seven-principles"><img src="docs/art/badges/principles.svg" alt="Principles: 7 (6 + PWA)"></a>
<a href="#-rule-7-installable-pwa-ios--android"><img src="docs/art/mdviz/badge-pwa.svg" alt="Rule 7: iOS & Android PWA"></a>
<a href="#-real-app-acceptance-checks"><img src="docs/art/badges/checks.svg" alt="Real-app checks: 20"></a>
<a href="tests/"><img src="docs/art/badges/tests.svg" alt="Tests: 89"></a>
<a href="#-what-the-plugin-does-and-does-not-do"><img src="docs/art/badges/payload.svg" alt="Plugin payload: 10 files · 49 KiB"></a>

</div>

<p align="center">
  <img src="docs/art/mdviz/hero.svg" width="880" alt="webapp7 v0.6.0 hero banner: 7 Web-App Principles — six core rules plus optional iOS and Android PWA, 20 real-app checks, 3 AI hosts, 89 automated tests, MIT.">
</p>

<div align="center">

[한국어 README](README.ko.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE) · **v0.6.0**

</div>

<p align="center">
  <kbd>agy</kbd> <kbd>/webapp7</kbd> &nbsp;·&nbsp; <kbd>Claude Code</kbd> <kbd>/webapp7:webapp7</kbd> &nbsp;·&nbsp; <kbd>Codex</kbd> <kbd>&#36;webapp7:webapp7</kbd> &nbsp;·&nbsp; <kbd>plugin · 0 external deps</kbd>
</p>

<p align="center">
  <img src="docs/art/mdviz/kpi.svg" width="880" alt="webapp7 v0.6.0 snapshot KPI strip: 7 principles (+1 PWA), 20 real-app acceptance checks (5 PWA), 3 AI hosts from one folder, and 10 plugin files (~49 KiB, text + icon only).">
</p>

## 🧭 At a glance

**New in v0.6.0** · [Rehearse a deployment and rollback in a browser](cachekit/README.md) with the optional companion.

One lightweight plugin folder (`plugins/webapp7/`) carries a manifest for each host and a single skill.
All three hosts receive the same English canonical `SKILL.md` and two reference guides (`references/motion.md`
is read only when count-up or scroll animations are in scope).

```mermaid
%%{init: {'layout': 'dagre', 'theme': 'base', 'themeVariables': {'lineColor': '#8B93A7', 'edgeLabelBackground': '#131621', 'fontSize': '14px'}}}%%
flowchart LR
    accTitle: One plugin folder, three hosts
    accDescr: plugins/webapp7 holds manifests for Antigravity CLI, Claude Code, and Codex. All three load skills/webapp7/SKILL.md, which points to references/webapp-principles.md (rules 1-7 and 20 checks) and optionally references/motion.md.
    SRC["📁 plugins/webapp7<br/>9 text files + 1 icon"]:::src
    SRC --> AGM["plugin.json"]:::cyan --> AG["🪐 Antigravity CLI<br/>/webapp7"]:::cyan
    SRC --> CCM[".claude-plugin/plugin.json"]:::amber --> CC["🤖 Claude Code<br/>/webapp7:webapp7"]:::amber
    SRC --> CXM[".codex-plugin/plugin.json"]:::violet --> CX["🧠 Codex<br/>$webapp7:webapp7"]:::violet
    AG & CC & CX --> SK["📘 SKILL.md"]:::lime
    SK --> GUIDE["references/webapp-principles.md<br/>rules 1–7 + 20 checks"]:::lime
    SK -. "when motion applies" .-> MOTION["references/motion.md<br/>count-up + scroll rules"]:::magenta

    classDef src fill:#131621,stroke:#94A3B8,color:#F8FAFC,stroke-width:2px
    classDef cyan fill:#062F33,stroke:#00F5D4,color:#CCFBF1,stroke-width:2px
    classDef amber fill:#3A2306,stroke:#FF9E00,color:#FEF3C7,stroke-width:2px
    classDef violet fill:#1E1650,stroke:#7B61FF,color:#EDE9FE,stroke-width:2px
    classDef lime fill:#1A2E05,stroke:#C8FF00,color:#ECFCCB,stroke-width:2px
    classDef magenta fill:#4A0D2C,stroke:#FF2E93,color:#FCE7F3,stroke-width:2px
```

> [!NOTE]
> CI regenerates the badges, diagrams, count-up and two [md-viz](https://github.com/Technoetic/md-viz) banners
> from repository data and compares the bytes. The remaining md-viz illustrations are maintained separately.

## 🧱 The seven principles

| # | Principle | Scope | Required outcome |
|:---:|---|---|---|
| **1** | **Responsibility-based JS** | Core | Split entry, screens, services, and shared utilities in source. Bundled single-HTML output stays valid. |
| **2** | **Layered CSS** | Core | Separate design tokens, base styles, and components in source. Preserve existing CSS systems that do this. |
| **3** | **Screen/service boundaries** | Core | Use classes per responsibility in new code without conventions; keep framework hooks or composables. |
| **4** | **Async loading & rendering** | Core | Use `async`/`await`; render loading, empty, success, and error states; cancel or guard stale races. |
| **5** | **Single entry & screen URLs** | Core | Give screens shareable URLs; deep links, refresh, and Back/Forward work; missing assets/APIs return real `404`. |
| **6** | **Safe deployment updates** | Core | Open tabs detect a changed build (including rollback) and full-load the target URL on the next clean navigation. |
| **7** | **Installable PWA (iOS & Android)** | Optional | Stable manifest `id` + 192/512 icons, versioned service worker that preserves real `404`s and never hides a deploy. Verify on real iOS and Android devices. |

Full canonical guide (English): [`references/webapp-principles.md`](plugins/webapp7/skills/webapp7/references/webapp-principles.md).

> [!IMPORTANT]
> Rule 7 applies **only** when the product ships an installable web app. Rules 1–6 always govern the app,
> and an ordinary website does not need to satisfy Rule 7.

## 🚀 Rule 6: Safe deployment updates

Rule 6 accounts for **10 of the 20** real-app acceptance checks. An already-open tab detects a changed build
without forcing a background reload, and automatically loads the target URL as a full document on the next
clean navigation.

```mermaid
%%{init: {'layout': 'dagre', 'theme': 'base', 'themeVariables': {'lineColor': '#8B93A7', 'edgeLabelBackground': '#131621', 'fontSize': '13px'}}}%%
flowchart LR
    accTitle: Rule 6 decision flow
    accDescr: On navigation, tab return, or BFCache restore, request a fresh same-origin version. On failure keep running; on equal IDs navigate normally; on different IDs recheck dirty or saving right before leaving, protecting work or loading the target URL as a full document.
    EV["🧭 Nav / Tab Return /<br/>BFCache Restore"]:::cyan --> VER{"Fresh version<br/>response?"}:::amber
    VER -- "fail / timeout" --> KEEP["Keep app &amp; drafts usable;<br/>retry later"]:::lime
    VER -- "ok" --> CMP{"serverBuild !=<br/>loadedBuild?"}:::amber
    CMP -- "equal" --> SAME["Navigate normally"]:::lime
    CMP -- "diff / rollback" --> DIRTY{"Recheck:<br/>dirty or saving?"}:::magenta
    DIRTY -- "yes" --> PROTECT["Notify &amp; protect;<br/>no background reload"]:::magenta
    DIRTY -- "no" --> FULL["🚀 Full-document load<br/>of target URL"]:::violet

    classDef cyan fill:#062F33,stroke:#00F5D4,color:#CCFBF1,stroke-width:2px
    classDef amber fill:#3A2306,stroke:#FF9E00,color:#FEF3C7,stroke-width:2px
    classDef violet fill:#1E1650,stroke:#7B61FF,color:#EDE9FE,stroke-width:2px
    classDef lime fill:#1A2E05,stroke:#C8FF00,color:#ECFCCB,stroke-width:2px
    classDef magenta fill:#4A0D2C,stroke:#FF2E93,color:#FCE7F3,stroke-width:2px
```

Full-document transition condition for target URL `u`:

```math
\mathrm{fullLoad}(u) \Leftarrow \mathrm{id}_{\mathrm{loaded}} \neq \mathrm{id}_{\mathrm{fresh}} \;\land\; \lnot\,\mathrm{dirty} \;\land\; \lnot\,\mathrm{saving}
```

> [!WARNING]
> A manual reload banner, an accept-update button, or telling users to press F5 do **not** satisfy Rule 6.
> The next clean navigation must load the target URL as a full document automatically.

> [!CAUTION]
> Never force a background reload. Recheck both dirty input and saves in flight immediately before leaving,
> and protect work until saved, cancelled, or explicitly discarded.

<p align="center">
  <img src="docs/art/rule6-sequence.svg" width="840" alt="Sequence diagram of Rule 6 showing open tab build A checking a fresh same-origin version endpoint after build B deploys, with three branches: clean full-document reload, dirty/saving protection, and graceful network failure fallback.">
</p>

### Check a deployment before promotion

Use the [cache verification companion](cachekit/README.md) for an executable check.
It compares the A/B previews with your build outputs and tests a clean transition,
a new tab, failed version checks, retained assets, rollback and repeated stale HTML
in a real browser. Declare editing, storage or worker support to exercise draft and
save protection, schema migrations and worker handover in both directions.

Download the [separate companion ZIP](https://github.com/Technoetic/webapp7/releases/download/v0.6.0/webapp7-cachekit-0.6.0.zip),
check its SHA-256 against the release and extract it. Run from the directory containing
`cachekit/`. The first command needs Python 3.12. The other two also require an available
Aside desktop session with the native CLI on PATH.

```sh
python -I -B cachekit/gate.py demo --http-only
python -I -B cachekit/gate.py demo --worker
python -I -B cachekit/gate.py verify --rollback rollback.json before.json after.json
```

The last command needs [your own plans and instrumented test builds](cachekit/README.md).
Only a complete `verify` result can report `releaseAllowed: true`. The [GitHub Action](action.yml)
lets an authorized runner block promotion on failure. Use trusted public previews and
synthetic records. Browser checks replay the inspected responses locally. Check private
flows, live CDN locations and installed mobile sessions independently. A plugin install
alone does not enable the runtime or change any deployment job.

## 📲 Rule 7: Installable PWA (iOS & Android)

| Area | Requirement |
|---|---|
| **Manifest** | `name`, `short_name`, `start_url`, `scope`, `display`, `theme_color`, `background_color`, 192 & 512 PNG icons, and a **stable `id`** (changing `id` duplicates installed apps). |
| **Service worker** | HTTPS required. Cache the app shell for offline use without **hiding a deploy**; return HTML for screen routes only and send missing assets/APIs to the network so they stay real `404`s. |
| **Deploy updates** | Check every tab before forcing `skipWaiting` or `clients.claim`. Keep old assets for existing clients. Apply Rule 6 to each clean navigation even while a worker waits. |
| **iOS** | Explain Safari’s *Add to Home Screen*. Test standalone sessions, cold starts, safe areas and Back independently of the browser tab. |
| **Android** | Before installation, capture `beforeinstallprompt` if available. Prompt once on a user gesture. Test dismissal and [no event](https://web.dev/articles/install-criteria) separately. After installation, hide install UI and check launcher, system Back and resume. |
| **Storage** | Cache only public shell resources. Switch accounts offline and confirm drafts and queued writes stay with the original account. Confirm each save before reporting success. |

<p align="center">
  <img src="docs/art/mdviz/pwa-timeline.svg" width="840" alt="Rule 7 installable PWA lifecycle timeline across 5 tracks: Manifest, SW Shell, Real 404, Deploy R6, and iOS/Android verification.">
</p>

## 🧪 Real-app acceptance checks

Run the rows matching your change scope in a real app environment and report observed results separately
from `untested` or `unsupported` rows.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'xyChart': {'backgroundColor': '#131621', 'titleColor': '#E8ECF5', 'xAxisLabelColor': '#E8ECF5', 'yAxisLabelColor': '#E8ECF5', 'xAxisTitleColor': '#A7B0C4', 'yAxisTitleColor': '#A7B0C4', 'xAxisLineColor': '#8B93A7', 'yAxisLineColor': '#8B93A7', 'xAxisTickColor': '#8B93A7', 'yAxisTickColor': '#8B93A7', 'plotColorPalette': '#00F5D4'}}}}%%
xychart-beta
    title "20 real-app acceptance checks by rule section"
    x-axis ["Rules 1-3 structure", "Rule 4 async", "Rule 5 routing", "Rule 6 updates", "Rule 7 PWA"]
    y-axis "checks" 0 --> 10
    bar [2, 1, 2, 10, 5]
```

<details open>
<summary><strong>📊 Verification Visuals (zero-install Python stdlib)</strong></summary>

| 🍩 Acceptance check share (`20` total) | 🎬 Agent verification loop (`READ → APPLY → VERIFY`) |
|:---:|:---:|
| ![20 real-app acceptance checks share donut](docs/art/mdviz/checks-donut.svg) | <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/art/mdviz/loop.png"><img src="docs/art/mdviz/loop.gif" width="420" alt="Animated 16-step verification loop across 3 tracks: Cyan = Read spec, Lime = Apply 7 rules, Magenta = Verify 20 checks."></picture><br><sub>Cyan: Read spec · Lime: Apply 7 rules · Magenta: Verify 20 checks</sub> |

</details>

<details>
<summary><b>View all 20 acceptance checks</b> (Rules 1–3: 2 · Rule 4: 1 · Rule 5: 2 · Rule 6: 10 · Rule 7: 5)</summary>

| Section | Checks |
|---|---|
| **1–3 structure** | JS and CSS sources · Project conventions |
| **4 async** | Async errors and races |
| **5 routing** | Direct links and refresh · Back/Forward and `404` |
| **6 deployment updates** | Fresh entry A → B · Already-open A tab · Startup race · Tab return and history restore · Dirty input · Editing while saving or checking · Rollback B → A · Version check failure · Data-only update · Asset and auth cache |
| **7 installable PWA** | Installability · Offline shell · Deploy with service worker · iOS installed context · Android integration |

</details>

## ✨ Optional: Count-up & scroll animations

Apply **only** for landing, portfolio, and introduction pages, KPI summaries, or on explicit request.
See [`references/motion.md`](plugins/webapp7/skills/webapp7/references/motion.md).

> [!IMPORTANT]
> Never add motion to data-entry screens, tables, or live operational values. If any motion rule conflicts
> with the seven principles, the principles win.

- **Content first:** Final numbers and text live in HTML; initial states apply only via a script-added class.
- **Accessibility & print:** Respect `prefers-reduced-motion: reduce`; mark moving digits `aria-hidden="true"` with `.sr-only` final text (no `aria-live`); override hidden states in `@media print` or `beforeprint`.
- **Compositor & lifecycle:** Animate `transform` and `opacity` only; clean up `requestAnimationFrame`/observers on unmount and restore cleanly across BFCache (`pagehide`/`pageshow`).
- **Formatting & API metrics:** Use `Intl.NumberFormat` (keep non-CLDR units such as Korean `건·명·개` outside `style: 'unit'`); never show `0` as a loading placeholder for API-fed values.
- **Scroll:** Subtle reveals and `@supports (animation-timeline: scroll())` progress indicators only; no scroll hijacking.

Illustrative ease-out curve matching the rule (`1 s <= T <= 2 s`, landing exactly on `V`):

$$
v(t) = V\left(1-\left(1-\frac{t}{T}\right)^{3}\right), \qquad 1\text{ s} \le T \le 2\text{ s}, \qquad v(T) = V
$$

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/art/hero.png">
    <img src="docs/art/hero.gif" width="840" alt="Live demonstration of the play-once cubic ease-out count-up rule showing webapp7 v0.6.0 metrics: 7 principles, 3 hosts, 2 PWA platforms, 20 real-app checks, 89 automated tests, and 2 CI platforms.">
  </picture>
</p>

<p align="center">
  <img src="docs/art/motion-curve.svg" width="840" alt="Two-panel vector diagram showing the cubic ease-out count-up curve over 1.2 seconds compared with a linear reference on the left, and six staggered play-once tile timelines on the right.">
</p>

## 🔌 Install

### 🪐 Antigravity CLI (`agy`)

```sh
agy plugin install https://github.com/Technoetic/webapp7/tree/main/plugins/webapp7
```

> [!TIP]
> Pin to this immutable release: `https://github.com/Technoetic/webapp7/tree/v0.6.0/plugins/webapp7`
> (the slim plugin ZIP, optional cache tool ZIP and `SHA256SUMS.txt` are attached to [Release v0.6.0](https://github.com/Technoetic/webapp7/releases/tag/v0.6.0)).

### 🤖 Claude Code

```sh
claude plugin marketplace add Technoetic/webapp7
claude plugin install webapp7@technoetic-webapp7
```

On Claude Code 2.1.275 or later, you can also install in one step inside a session:
`/plugin install webapp7 --marketplace Technoetic/webapp7`

### 🧠 Codex

```sh
codex plugin marketplace add Technoetic/webapp7
codex plugin add webapp7@technoetic-webapp7
```

## 🎯 Use

| Host | Invocation |
|---|---|
| **Claude Code** | `/webapp7:webapp7 review the checkout page` (or let it trigger on web-app work) |
| **Codex** | `$webapp7:webapp7 review the checkout page` |
| **Antigravity CLI** | `/webapp7 review the checkout page` (or let it trigger on web-app work) |

With no target, the skill applies the rules to the web-app work in the current conversation; if there is
none, it explains the rules and invocation without creating an app.

## 🔒 What the plugin does and does not do

- **Text + icon only:** Apart from `assets/icon.png` (`1024×1024`), `plugins/webapp7/` ships only text
  (`SKILL.md`, two English canonical reference docs, `agents/openai.yaml`, three host manifests, `README.md`,
  and `LICENSE`). Zero scripts, hooks, MCP servers, or network calls.
- **Respects host approvals:** The skill instructs agents not to install, deploy, or change host settings
  without explicit user direction; your host's permissions always apply.
- **Honest verification boundaries:** The skill requires reporting verified vs untested items separately.
  Skill discovery proves delivery, not guaranteed agent compliance.

> [!CAUTION]
> The plugin ZIP contains **nine text files and one PNG icon**. Both build modes reject extra,
> missing or linked files. Keep developer tools outside `plugins/webapp7/`.

## 🧪 Verify a checkout

Run these checks from the repository root with Python 3.12 and Node.js 22 or 24. The suite checks the instructions,
release files and tools. The 20 app scenarios still require testing against an actual app.

```sh
python -m unittest discover -s tests -v
python tools/generate_art.py --check
python tools/build_release_zip.py --check-temp
python tools/build_cache_release.py --check-temp
node --test tests/runtime.test.mjs
```

With trusted CLIs installed, `python tools/verify_hosts.py` installs a temporary local copy for
each host. It checks the version, enabled status and bytes of all ten files. Use `--codex`,
`--claude` or `--agy` to select hosts. See [Contributing](CONTRIBUTING.md) for details.

## 📁 Repository layout

<!-- md-viz:start:repo-tree -->
```text
webapp7/                          ← Repository root
├── .agents/                      ← Codex marketplace metadata
│   └── plugins/                  ← Codex marketplace catalog directory
│       └── marketplace.json      ← Codex plugin marketplace manifest
├── .claude-plugin/               ← Claude Code marketplace metadata
│   └── marketplace.json          ← Claude Code plugin marketplace manifest
├── .github/                      ← GitHub templates & CI automation
│   ├── ISSUE_TEMPLATE/           ← Issue report & rule proposal forms
│   │   ├── bug_report.md         ← Bug report issue template
│   │   └── rule_proposal.md      ← Principle change proposal template
│   ├── workflows/                ← Continuous integration workflows
│   │   └── ci.yml                ← Ubuntu & Windows tests, art drift & ZIP determinism CI
│   └── pull_request_template.md  ← Pull request checklist template
├── docs/                         ← Generated README visuals (Python stdlib only)
│   └── art/                      ← Reproducible badges, play-once count-up hero & vector SVGs
│       ├── badges/               ← 7 WCAG-contrasted two-tone SVG badges
│       ├── mdviz/                ← md-viz pure-SVG banner, KPI, donut, timeline & loop GIF/PNG
│       ├── hero.gif              ← Play-once 1.2s cubic ease-out count-up animation
│       ├── hero.png              ← Static final-frame PNG for prefers-reduced-motion
│       ├── motion-curve.svg      ← Ease-out timing curve & staggered tile diagram
│       └── rule6-sequence.svg    ← Rule 6 open-tab deployment update sequence diagram
├── action.yml                    ← Optional deployment check for trusted runners
├── cachekit/                     ← Separate CLI, browser rehearsal and runtime modules
├── plugins/                      ← Installable plugin packages
│   └── webapp7/                  ← 3-host plugin payload (10 files: text + 1024x1024 icon)
│       ├── .claude-plugin/       ← Claude Code manifest directory
│       ├── .codex-plugin/        ← Codex manifest directory
│       ├── assets/               ← Plugin icon asset (1024x1024 PNG)
│       ├── skills/               ← Single canonical webapp7 skill & references
│       ├── LICENSE               ← Bundled MIT license copy
│       ├── plugin.json           ← Antigravity CLI plugin manifest
│       └── README.md             ← Standalone plugin-folder guide
├── tests/                        ← Automated verification suite
│   ├── test_contracts.py         ← Acceptance rows and critical instructions
│   ├── runtime.test.mjs          ← Navigation, storage and worker tests
│   ├── test_cache_*.py           ← Preview, browser report and release checks
│   ├── test_plugin.py            ← Manifests, installation docs, links, art and ZIP
│   ├── test_release_policy.py    ← Standalone package checks
│   └── test_verify_hosts.py      ← CLI failure cases using simulated hosts
├── tools/                        ← Python standard library only
│   ├── templates/                ← README banner and snapshot SVG sources
│   ├── build_cache_release.py    ← Both ZIPs with one checksum list
│   ├── build_release_zip.py      ← Deterministic plugin ZIP and SHA256SUMS
│   ├── generate_art.py           ← Generate and compare README assets
│   └── verify_hosts.py           ← Local CLI registration and file checks

├── .gitattributes                ← LF line-ending enforcement rules
├── .gitignore                    ← Ignored local build & cache artifacts
├── CHANGELOG.md                  ← Versioned release history (v0.1.0–v0.6.0)
├── CODE_OF_CONDUCT.md            ← Community participation standards
├── CONTRIBUTING.md               ← Contribution workflow & verification commands
├── LICENSE                       ← MIT License
├── README.ko.md                  ← Korean README (full structure parity)
├── README.md                     ← Primary English README (visualized with md-viz)
└── SECURITY.md                   ← Security scope & verification boundaries
```
<!-- md-viz:end:repo-tree -->

## 🧬 Origin & License

Rules 1–6 are adapted from `docs/webapp-principles.md` in
[Technoetic/agentic-vault](https://github.com/Technoetic/agentic-vault) (`v0.56.0`, MIT) for standalone
installation. Rule 7 first shipped in v0.3.0. The project became `webapp7` in v0.4.0. Visuals are generated by
[md-viz](https://github.com/Technoetic/md-viz) (MIT) and this repository's own Python stdlib scripts. Released under
the [MIT License](LICENSE).

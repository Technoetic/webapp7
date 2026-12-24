# Changelog

## 0.7.2 — 2026-12-24

One repair of `cachekit`, and three sentences of 0.7.1 that said too much. The guide and the starter app are those of
0.7.1. If your plan has no `worker`, nothing changes for you.

- **The check now waits until the service worker is installed, 20 seconds at most.** Before, it opened the page again as
  soon as the worker had its cache. The cache is there from the beginning of the installation, and a page that is loaded
  before the end stays without the worker of this kit. So a healthy app was sometimes stopped with
  `browser_worker_controls`: the demo with a worker in 2 of 360 runs in Edge. After the repair it passed 720 of 720 runs
  there. [How often we tried](cachekit/README.md#see-it-work)
- Corrected: we said of 0.7.1 that it no longer stops healthy apps. The first point shows that it still did.
- Corrected: we said that all three stops of the healthy demo with 0.7.0 in Edge came from looking too early. Two did. In
  the third, the service worker of the old build did not come back within 8 seconds after the rollback, and we do not
  know why. Since 0.7.1 it may take 20. 0.7.0 also stopped the demo once in Safari, because the worker had stored nothing.
  Probably the check had disturbed it: it first deleted old data of the demo. Since 0.7.1 it does that only in Aside.
- Corrected: we said that the starter app shows both texts if somebody else has saved the same record. It does so only if
  you open the record again while yours is not saved. If two people have it open, the later save wins and nobody is told.

## 0.7.1 — 2026-12-24

Repairs, after one more review of 0.7.0 and after its deployment check had run hundreds of times.

**The guide and the starter app**

- **Links to files and forms that the browser sends work again.** The router of the starter took them all, and they
  ended in “There is no screen at this address”. All six measured apps made with 0.7.0 have this fault. If yours was
  made with it, tell your agent: “Take over `opensScreen` in `router.js` from the starter app of webapp7 0.7.1.”
- If somebody else has saved the same record in the meantime, the app shows both texts when a record with unsaved text
  is opened again. The guide has a new part about two people with one record, and about a save that is sent twice.
- A failed search shows the error and “Try again” instead of the old rows.
- A browser that refuses `sessionStorage` can still open and save. The guide names the oldest browsers that work.
- The check that comes with the starter ends if the server does not start.

**`cachekit`**

- **The security policy of your app counts.** 0.7.0 left the `Content-Security-Policy` of the test servers out and did not
  say so. If the policy of a build forbids its own scripts, people see an empty page, and the check still said yes.
- It stops healthy apps less often. 0.7.0 did in 3 of 120 runs in Edge, in two of them because it looked before
  everything was on the screen. Now it waits until the screen has its text, and a computer that stops for a second is not
  taken for a slow app. [How often we tried](cachekit/README.md#see-it-work)
- An app that draws its data up to a second and a half after the answer is recognised by the data and not by its
  “Loading…”. So a next build whose first screen stays empty is stopped there as well.
- Aside keeps its cache from run to run. A run at the same port as an earlier one could take scripts from there, and a
  broken build could pass. We saw that once, with the demo. File names with a hash were safe.
- A clock that every screen shows no longer hides an empty first screen.
- A tab that reloads by itself is noticed too if it asks the server something first, or if another window covers it.
- A browser that hangs is called `browser_timeout`, with the check that was running, and not a fault of the app.
- Wrong fields of a plan are named. A whole answer may take 30 seconds. A terminal shows letters and not their codes.
- The manual has all steps with the starter app, says where the drivers come from, and what Next.js sends.

**Evidence**

- Six more apps, made with the repaired guide, open files, send forms and do everything that the READMEs count. They are
  about a fifth longer than those made with 0.7.0. [Details](evals/README.md#what-the-questions-had-missed)
- A film of an open tab during a deployment. The faults that CI plants are 279 instead of 218.

## 0.7.0 — 2026-12-23

A guide that fits the size of the app, a deployment check that agrees with it, and a comparison with all raw files.

**The guide**

- A small change needs only `SKILL.md`. A new app starts from working code (`starter.md`). `frameworks.md` says what
  SvelteKit, Nuxt, Next.js and the usual hosts already do. Rule 7 has a page of its own.
- Typed text no longer holds an update back. It is kept and put back into its field.
- A screen waits for the version file 0.3 seconds at most. Apps made with 0.6.0 waited for the answer: 2 to 4 seconds
  when it took 3.
- New: unknown addresses, open tabs of an old build that call a changed API, and files that fail to load later.
- The plugin has thirteen text files and an icon. The calls stay `/webapp7:webapp7` in Claude Code,
  `$webapp7:webapp7` in Codex and `/webapp7` in Antigravity CLI.

**`cachekit`**

- It accepts what the guide recommends. An app made with the starter passes without changes and without marks for the
  test.
- It runs in Chrome, Edge, Firefox and Safari, on your computer or in GitHub Actions, and no longer only in Aside.
- It accepts the file names of Vite, webpack, esbuild and Next.js, and `max-age=0, must-revalidate`, the default of
  several hosts.
- It always checks the way back. The report names the server, the file and what was wrong.
- **Plans have a new format.** [What to change](cachekit/README.md#from-06)

**Evidence**

- Twelve apps, scored by twelve more sessions of the same model, with requests, programs and raw files, also where the
  skill is behind: [evals](evals/README.md).
- `tools/planted_faults.py` breaks the programs in more than 200 ways and looks whether the tests notice.
- CI runs on Linux, Windows and macOS, with Python 3.11 to 3.15, Node.js 22 to 26 and four browsers. CodeQL looks for
  security problems. Release files have the same bytes on every computer and a signed record of their commit.
- The READMEs are shorter. The large pictures are gone.

Two entries below were wrong and are corrected: the first release was called `webapp6`, and the GIF of 0.4.0 never
stopped.

## 0.6.0 — 2026-12-19

- Rules 6 and 7 now specify cache verification across A → B → A, failed updates,
  versioned storage, old-client protection and service worker cleanup.
- A separate `webapp7-cachekit-0.6.0.zip` contains a Python CLI, the Aside browser
  rehearsal, synthetic previews and JavaScript modules for update checks, storage
  migration and public worker caches. The repository also provides an opt-in GitHub
  Action. Only a complete `verify` run can approve the declared preview scope.
- One checksum list covers both reproducible ZIPs. The installed plugin still contains
  nine text files and one PNG icon, without scripts, hooks or background network access.
  Host prompts remain `/webapp7:webapp7`, `$webapp7:webapp7` and `/webapp7`.
- Use separate live tests for private data, CDN locations and installed mobile sessions.
  Passing a rehearsal cannot guarantee the absence of all cache issues.

## 0.5.0 — 2026-12-12

- Test Android install prompts before installation. Cover dismissal, missing events,
  installed launch, Back and resume. Check account changes offline and updates across tabs.
- Keep keyboard focus and printed content visible when motion effects are enabled.
- Reject extra, missing or linked entries in both release builds and reproducibility checks.
  The plugin still contains nine text files and one PNG icon.
- Check the acceptance matrix and key instructions for regressions. Include the README banner
  and snapshot in the generated asset checks. Align all host descriptions and both guides.
- Add `tools/verify_hosts.py` for local installation checks in disposable CLI profiles.
  The tool and tests stay outside the plugin.

Use `/webapp7:webapp7` in Claude Code, `$webapp7:webapp7` in Codex or `/webapp7` in Antigravity CLI.
Rule 7 first shipped in v0.3.0. The project took the name `webapp7` in v0.4.0.

## 0.4.0 — 2026-12-06

- **Repository, plugin, and skill renamed `webapp7`:** The project outgrew its name once Rule 7 made
  seven principles, so the repository, the installable folder (`plugins/webapp7/`), the skill
  (`/webapp7`, `$webapp7:webapp7`, `/webapp7:webapp7`), the marketplace id (`webapp7@technoetic-webapp7`),
  and every manifest, doc, and test now say `webapp7`. Existing links to `Technoetic/webapp6` redirect.
- **md-viz visuals for both READMEs:** Added stdlib-generated `docs/art/mdviz/` (pure-SVG hero, KPI strip,
  rule-mix bar, endless loop GIF + PNG, ASCII-aligned repo tree), a gallery, a `<kbd>` capability row, and
  `<!-- md-viz:start:repo-tree -->` slot markers; `tools/generate_art.py` leaves `docs/art/mdviz` to the
  md-viz generators in both `--check` and generation.
- **Install command change:** hosts must be re-added from `Technoetic/webapp7`
  (`claude plugin marketplace add Technoetic/webapp7`, `agy plugin install …/webapp7/tree/v0.4.0/plugins/webapp7`).

## 0.3.0 — 2026-12-06

- **New optional Rule 7 — installable web app on iOS and Android:** Added a PWA baseline to
  `references/webapp-principles.md`, `SKILL.md`, and both READMEs: one manifest with a stable `id` and
  192/512 icons, HTTPS and a versioned service worker that keeps genuine 404s and never hides a deploy,
  the Rule 6 build-ID update path applied to installed apps, iOS *Add to Home Screen* with no
  `beforeinstallprompt` and its separate data store, Android install prompt and back-gesture history, and
  honest device-only storage disclosure. The six principles keep governing the same app.
- **Five installable acceptance checks:** The real-app matrix grows from 15 to 20 rows (both-platform
  install, offline shell, service-worker deploy update, iOS installed context, Android integration).
- **Manifests, art, and tests aligned:** Version bumped to `0.3.0` across all host manifests and
  marketplaces; the hero and motion artwork now report the PWA platforms instead of the skill count, and
  the packaging tests check Rule 7 coverage and the 20-row matrix.

## 0.2.0 — 2026-11-23

- **English canonical references and aligned Codex metadata:** Rewrote `references/webapp-principles.md`
  and `references/motion.md` as full English canonical guides (preserving all six principles, all 15
  real-app acceptance checks, the six-field handoff, and every motion rule), pinned upstream provenance
  to `Technoetic/agentic-vault` `v0.56.0` (MIT), and aligned `agents/openai.yaml` with the English
  manifests.
- **Slim, 100% reproducible README art:** Replaced the prior `docs/art/` assets (`1.68 MiB`, 95.4% of the
  repository, including 25 external static PNG cards at `1.32 MiB`) with a zero-dependency Python 3
  standard-library generator (`tools/generate_art.py`) that deterministically generates the badges,
  play-once count-up `hero.gif` / reduced-motion `hero.png`, and two purposeful vector diagrams
  (`docs/art/rule6-sequence.svg`, `docs/art/motion-curve.svg`), shrinking `docs/art/` to `~99 KiB`.
- **Synchronized bilingual READMEs:** Streamlined `README.md` (compact Rule 6 flowchart, focused visual
  hierarchy) and synchronized `README.ko.md` with matching live Mermaid diagrams, math, alerts, hero,
  badges, and vector diagrams.
- **Deterministic slim release packaging and expanded checks:** Added `tools/build_release_zip.py`
  (UTC deterministic slim plugin ZIP + `SHA256SUMS.txt`), expanded `tests/test_plugin.py` to check HTML
  image/link targets, internal heading anchors, `.svg`/`.gitattributes` hygiene, `agents/openai.yaml`
  structure, art zero-drift reproducibility, and ZIP determinism, and added `CONTRIBUTING.md`,
  `CODE_OF_CONDUCT.md`, and issue/PR templates.

## 0.1.0 — 2026-11-23

- First release: the `webapp6` skill for Antigravity CLI, Claude Code, and Codex from one plugin folder.
- Six web-app principles and the real-app acceptance matrix, adapted from Technoetic/agentic-vault (MIT).
- Optional count-up and scroll-animation rules with their own verification steps.
- Packaging tests and CI on Ubuntu and Windows.

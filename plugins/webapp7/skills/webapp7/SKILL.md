---
name: webapp7
description: "Use when creating, changing, or reviewing a web app, including JavaScript/CSS structure, screen and service boundaries, async data loading, routing, deep links, deployment updates in open tabs, or caching. Seven principles cover six core rules and optional Rule 7 for installable PWA work on iOS and Android, manifests, service worker updates and offline behavior. Optional count-ups and scroll animations apply to landing, portfolio and introduction pages, KPI summaries, or on request. Skip general explanations and documents that merely mention websites. 웹앱 개발·수정·검토에 핵심 6원칙을 적용한다. iOS·Android PWA 설치, 매니페스트, 서비스 워커 업데이트, 오프라인 동작을 다룰 때는 7번째 원칙을 추가한다. 카운트업과 스크롤 애니메이션은 선택 사항이다. 개념 설명이나 웹사이트를 언급한 일반 문서에는 적용하지 않는다."
---

# webapp7 — Seven web-app principles

Apply six core rules to web apps and optional Rule 7 to installable PWAs. The current user's
instructions and project policies take priority. Follow the workflow and framework already
chosen, and keep an existing structure when it meets the same responsibility. Reading this
skill grants no permission to install, deploy, rewrite a project, change host settings, or
save documents.

**Required reading:** before implementing or reviewing, read the canonical
[seven-principle guide and real-app acceptance matrix](references/webapp-principles.md).
When the page calls for count-up numbers or scroll animations, also read the
[optional motion rules](references/motion.md). This checklist does not replace them.

## How to run

1. Read the guide from this skill's folder (and the motion rules when they apply).
   Do not substitute an earlier conversation summary for the files. If
   `references/webapp-principles.md` (or `references/motion.md` when it applies) cannot be
   read, say so and do not claim the rules were applied.
2. Apply it to the request that came with the invocation. A review request is read-only:
   report findings with evidence.
3. This skill alone never starts another workflow, installs packages, or deploys. Deploy
   only to the platform the user names and within the approval the user gives.
4. Report what you actually verified separately from what is untested.

If the invocation names no target, apply the rules to the web-app work in the current
conversation. If there is none, explain the seven principles, the optional motion rules,
and how to invoke this skill. Do not create an app.

Invocation: Claude Code `/webapp7:webapp7 <request>`, Codex `$webapp7:webapp7 <request>`,
Antigravity CLI `/webapp7 <request>` (per the Antigravity docs). Hosts may also select the
skill on their own for web-app work.

## Scope

Use for app creation, changes, and reviews, including stale code after deployment or
broken deep links. Ordinary documents that mention websites, or explanations of web
concepts, do not start app work.

## Seven principles (six core rules and optional Rule 7)

| Rule | Required outcome |
|---|---|
| 1. JavaScript | Develop modules by responsibility: entry, screens, services, shared utilities. A bundled single-HTML deliverable remains valid. |
| 2. CSS | Separate tokens, base styles, and components in source; preserve the project's styling system. |
| 3. Screen/service boundaries | Use classes for distinct responsibilities by default; retain project/framework equivalents when its conventions or user instructions differ. |
| 4. Async loading | Use async/await for I/O and dependent rendering; handle loading, HTTP/errors, cancellation, and stale-response races. |
| 5. Single entry | Give screens URLs; support direct deep links, refresh, Back/Forward, and genuine asset/API 404s. |
| 6. Deployment updates | Detect changed app code in already-open tabs; automatically load the intended target as a full document on the next clean navigation, protecting edits and saves. |
| 7. Installable PWA (optional) | Use one manifest with a stable `id` and 192/512 PNG icons. Keep real 404s and deployments visible through a versioned service worker. Verify iOS *Add to Home Screen* and Android installation on real devices. |

## Rule 6 must remain explicit

Compare a build identity embedded in the loaded HTML/build with a fresh same-origin
version response or framework equivalent. Do not initialize the loaded identity from a
startup fetch of the latest server version. Any unequal identity, including rollback,
means changed code.

Check on navigation, tab return, and relevant history/BFCache restoration. After
detecting a change, a clean next navigation automatically loads its target URL as a full
document. A notice offering manual reload, an accept-update button, or instructions to
press F5 do not fulfill this requirement. Recheck both dirty state and saves in flight
immediately before transition. Protect and notify until saved, cancelled, or explicitly
discarded; never force a background reload. Version/network failures keep the current app
and drafts usable.

Use entry-HTML revalidation or appropriate private no-store, build-specific asset
identities, and fresh data requests as separate concerns. A query parameter on HTML alone
does not invalidate imported assets. Do not add a service worker or polling dependency
solely for this rule.

### Cache verification before promotion

When update behavior is in scope, inventory the entry documents, version signal, JS/CSS
including lazy chunks, API caching, persistent data and any worker. Reuse existing guards
and tests where they cover the same risks. For authorized deployments, require evidence
from both HTTP delivery and an existing tab across A → B → A. Treat missing observations
as unverified. Do not approve a release from static checks or a sample run alone.

The [v0.6.0 cache companion](https://github.com/Technoetic/webapp7/blob/v0.6.0/cachekit/README.md)
is a separate download. In an approved environment with trusted public test builds, run
`python -I -B cachekit/gate.py verify before.json after.json`. Require a successful exit
and `releaseAllowed: true` for the declared scope. Report each uncovered route, origin,
device and authenticated flow separately. Never install or run tools on a review-only
request without authorization.

## Optional: count-up and scroll animations

Only for landing, portfolio, and introduction pages, KPI summaries, or when the user asks;
never for data-entry screens, tables, or live values. Content must be complete without
motion, `prefers-reduced-motion` shows the final state at once, only `transform` and
`opacity` move, printing and BFCache restoration must not leave content hidden, and
API-fed numbers never use `0` as a placeholder. The full rules and their extra checks are in
[motion.md](references/motion.md).

## Installable web app (iOS and Android PWA)

Apply Rule 7 when installation is requested or intended. Use HTTPS, one manifest and
a versioned service worker. Isolate offline data by account and protect drafts across
open tabs during updates. Verify on real iOS and Android devices.

- **Before installation** on iOS, explain *Add to Home Screen*. On Android, offer an
  install button only when `beforeinstallprompt` is available. Prompt on user action
  and give browser-menu guidance where supported if no event arrives.
- **After installation** suppress install prompts. Check standalone launch, Back,
  offline use and the Rule 6 update path. Verify the installed session independently
  of any browser tab.

## Verify and report

Use the acceptance matrix for affected behavior. Record actual commands and results,
exceptions, and untested cases; distinguish agent-plan evaluations, package delivery, and
application tests. Use the guide's six-field handoff and an independent `verified_by` for
important artifacts. Skill discovery alone proves neither agent adherence nor app behavior.

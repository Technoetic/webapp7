---
name: webapp7
description: "Use when creating, changing, or reviewing a web app, including JavaScript/CSS structure, screen and service boundaries, async data loading, routing, deep links, deployment updates in open tabs, or caching. Seven principles cover six core rules and optional Rule 7 for installable PWA work on iOS and Android, manifests, service worker updates and offline behavior. Optional count-ups and scroll animations apply to landing, portfolio and introduction pages, KPI summaries, or on request. Skip general explanations and documents that merely mention websites. 웹앱 개발·수정·검토에 핵심 6원칙을 적용한다. iOS·Android PWA 설치, 매니페스트, 서비스 워커 업데이트, 오프라인 동작을 다룰 때는 7번째 원칙을 추가한다. 카운트업과 스크롤 애니메이션은 선택 사항이다. 개념 설명이나 웹사이트를 언급한 일반 문서에는 적용하지 않는다."
---

# webapp7

Six core rules, and an optional Rule 7, for web apps that stay right while people use them:
after a deployment, on a slow network, with text half typed.

## First

1. The user's request and the project's own rules come first. Keep the framework, router,
   styling system and file layout that are already there. This skill gives no permission to
   install packages, rewrite a project or change settings. Deploy only to the platform the
   user names, and only when asked.
2. A review request is read-only. Report findings with file and line.
3. If neither the request nor the conversation names an app, explain these rules and how to
   call the skill (Claude Code `/webapp7:webapp7`, Codex `$webapp7:webapp7`, Antigravity
   `/webapp7`). Do not create an app. Documents that only mention websites do not start app work.
4. Open only what the work needs. If a file you need cannot be read, say so and do not claim
   that its rules were applied.

| Work | Read |
|---|---|
| A small change to an existing app | this page is enough |
| A new app without a framework | [starter.md](references/starter.md): working code to copy |
| A new app or update handling with a framework or a static host | [frameworks.md](references/frameworks.md): what it already does for you |
| Routing, caching, updates in open tabs, or a review | [webapp-principles.md](references/webapp-principles.md): reasons, difficult cases, acceptance checks |
| An app that people install | [pwa.md](references/pwa.md) |
| Count-up numbers or scroll effects: landing pages, KPI summaries or on request, never data entry or tables | [motion.md](references/motion.md) |
| Checking two builds before a deployment | [cache-gate.md](references/cache-gate.md) |

## Keep it as small as the app

- Write the least code that meets the rules. Up to about five screens that means one entry, one
  router, one API class, one class per screen and three short style sheets. Leave out base
  classes, event buses, stores, lazy loading and bookkeeping of history entries. One short script
  that checks the app over HTTP is enough, unless the project has a test suite.
- As a measure: the starter serves three screens with 305 lines of browser code, 120 for build and
  server and 45 for its check. Go far beyond that only for something the request asks for.
- Give every function one job, so that a newcomer can read it from top to bottom.
- Keep what people type instead of stopping them from leaving. Stopping needs dialogs and code
  that puts the address back, and that is what makes routers heavy.
- Add a layer when a second place needs it, not before.

## The rules

**1. JavaScript in modules.** Split it by responsibility: start, router, server API, one file per
screen. The HTML page is a skeleton without inline script or style. The build may bundle all of it.

**2. Style sheets in layers.** Tokens (colors, spacing, type), base elements, components. Keep the
project's own styling system if it does the same.

**3. One class per responsibility.** A screen class loads and renders. The API class talks to the
server and knows no screen. In a project with function components or hooks keep the same
boundaries in that style, and do not rewrite it into classes.

**4. Every load has four faces.** Loading, content, nothing found, and an error with "Try again".
A failed search shows the error in place of the old rows. Give every request a time limit. Drop an
answer once a newer request has started or the screen is gone. Block the save button while saving.
A failed save says so and keeps the text.

**5. Every screen has an address.** Opening it directly, refresh, Back and Forward show that
screen. An unknown address shows the app's own "not found" screen. A missing file or API route is
a real `404` and never the HTML page. On each change set the title, move focus to the main area
and start at the top. Without a router of its own a project can use the Navigation API: it reports
links, Back and Forward and restores the scroll position. Take only the addresses of your own
screens from it, so that files and posted forms stay with the browser. Firefox before 147 and
Safari before 26.2 do not have it. There the links simply load the page.

**6. A deployment reaches the tabs that are already open.**

- The page carries its build ID, for example in `<meta name="webapp-build">`. The server answers
  `/version.json` with the ID it serves now. Make the ID a hash of everything that ships.
- Ask at every screen change, when the tab becomes visible, and on `pageshow`. If the two IDs
  differ, newer or older, load the target address as a document. Never reload the page on your
  own, and do not ask people to refresh.
- Ask while the data of the new screen is loading, and wait for the answer 0.3 seconds at most. If
  it is late or fails, show the screen anyway. The next change catches up.
- Write typed text to `sessionStorage` under the ID of its record from the first letter, restore
  it when the screen opens again, and remove it when it is saved. If the server has another text by
  then, show both. If it cannot or must not be stored (files, secrets), ask before leaving.
- While a save is on its way, change the screen without loading the document. The next change
  catches up.
- HTML and `/version.json`: `Cache-Control: no-cache` with an `ETag`. Files under an address with a
  hash: `public, max-age=31536000, immutable`. Private data: `no-store`. Never change the bytes
  behind an address, and keep the files of the previous build.
- Change the server API in two steps: add first, remove later. A tab from yesterday still calls
  the old one.

**7. Installable (optional).** Only for an app that people install: one manifest with a stable
`id`, a service worker that hides neither a deployment nor a `404`, and tests on real iOS and
Android devices.

## Check and report

Run the app and try what you changed. For a new app, and for every change to loading, routing or
updates: open a tab on build A, deploy B and change the screen, so that B appears. Return to A the
same way. Repeat with unsaved text, and with a version answer that takes three seconds. The
[acceptance checks](references/webapp-principles.md#acceptance-checks) list the rest.

Report what you ran with its result, and separately what you did not run. Never present a plan or
an unexecuted check as a result.

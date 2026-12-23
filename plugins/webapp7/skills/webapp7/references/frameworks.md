# What frameworks and hosts already do

Use what the framework and the host offer before you write rule 6 by hand. Read their current
documentation too: these notes were checked on 2026-12-23 and defaults change between major versions.
What stays your part in every case: keep typed text, check that an open tab really changes, and try
the way back to the older build.

## Frameworks: a new build and an open tab

| Framework | By itself | What you add |
|---|---|---|
| [SvelteKit 3](https://svelte.dev/docs/kit/@sveltejs-kit-vite) | Learns of a new build from its data responses, when the tab gets the focus, and by asking once an hour. Loads the page if the next screen cannot be loaded any more. Otherwise it only sets `updated.current`. | The `beforeNavigate` callback below. Set `version.name` to the commit. In SvelteKit 2 the checks are fewer, so set `version.pollInterval`. |
| [Next.js](https://nextjs.org/docs/app/api-reference/config/next-config-js/deploymentId) | The App Router compares the build with each answer and loads the page if they differ. State in `useState` is lost then, the address and `sessionStorage` stay. | Your own server: `deploymentId`, the same for all instances of one deployment, and `generateBuildId` if each stage builds again. Keep the old files. |
| [Nuxt](https://nuxt.com/docs/guide/going-further/experimental-features) | Asks for the latest build in intervals. After it has found one, the next change of the route loads the page. Does the same if a file of the next route is missing. | `experimental.checkOutdatedBuildInterval` for the interval. `emitRouteChunkError: 'automatic-immediate'` only if a reload on the spot cannot lose text. |
| [React Router, framework mode](https://reactrouter.com/start/framework/deploying) | Sends its manifest version when it looks up routes that it does not know yet, and loads the destination as a page if the versions differ. Tries that once per version. | Routes that are known already are not looked up again: compare the build ID yourself. |
| [TanStack Router for React](https://tanstack.com/router) | Reloads once if the file of a lazy route is missing. | Compare the build ID yourself. |
| [Vue Router](https://router.vuejs.org/) | Nothing. `router.onError()` also reports lazy routes that cannot be loaded. | Compare the build ID in `router.beforeEach()`, and set `location.href` if it differs. |
| [Angular](https://angular.dev/ecosystem/service-workers) | With its service worker: `SwUpdate.versionUpdates` reports a ready version, `UnrecoverableStateEvent` a missing file. The worker looks for a new version at the start and when the page is opened, not on route changes. | Load the page after `VersionReadyEvent` on the next change of the route. Without the service worker compare the build ID yourself. |
| [Vite](https://vite.dev/guide/build.html#load-error-handling) without a framework | Sends the window event `vite:preloadError` if an `import()` fails. It does not reload. | Rule 6. In the handler load the target address, once. |

```js
// SvelteKit: open the next screen as a page after a deployment
beforeNavigate(({ willUnload, to }) => {
  if (updated.current && !willUnload && to?.url) location.href = to.url.href;
});
```

**Your own build ID with a bundler.** Names such as `index-BRBmoGS9.js` (Vite), `main.<20 hex>.js`
(webpack) or `chunk-DEFJT7KY.js` (esbuild) change with the content, so they may be cached for a year.
Only the page and `/version.json` need to be asked for every time. Let the build write one ID into
both, for example the commit, or a hash of the file list.

**Keep the old files.** Many bundlers empty the output folder. Copy the hashed files of the previous
build back into it, or upload without deleting. Otherwise a tab that is still open asks for files
that no longer exist.

## Hosts: caching and unknown addresses

| Host | Without settings | Settings for a single-page app |
|---|---|---|
| [Vercel](https://vercel.com/docs/frameworks/frontend/vite) | `public, max-age=0, must-revalidate` | A rewrite of `/(.*)` to `/index.html` in `vercel.json`. `immutable` for hashed files, if the framework does not set it. |
| [Netlify](https://docs.netlify.com/build/caching/caching-overview/) | `public, max-age=0, must-revalidate`. Every deployment empties the CDN cache. | `/* /index.html 200`. Existing files are served first. |
| [Cloudflare Pages](https://developers.cloudflare.com/pages/configuration/serving-pages/) | `public, max-age=0, must-revalidate` with an `ETag`. Unknown addresses get the app page with status 200, **missing scripts too**. | Put a `404.html` into the folder of the hashed files: then missing files are a real `404`. |
| [Cloudflare Workers](https://developers.cloudflare.com/workers/static-assets/routing/single-page-application/) | `public, max-age=0, must-revalidate` | `not_found_handling = "single-page-application"` |
| [Firebase Hosting](https://firebase.google.com/docs/hosting/full-config) | The browser may use every file for one hour without asking. | A `headers` rule with `no-cache` for HTML and `/version.json`, and a rewrite to `/index.html`. |
| [GitHub Pages](https://docs.github.com/en/pages) | Every file may be used for ten minutes without asking (`max-age=600`, measured). There is no setting for headers ([requested since 2021](https://github.com/orgs/community/discussions/4444)). | A copy of the app page as `404.html`; deep addresses then answer with status 404. Ask for `/version.json` with `cache: 'no-store'`, and open a new build with `location.reload()`: it asks the server again, while `location.assign()` may take the page from the cache. |
| [AWS Amplify, new](https://docs.aws.amazon.com/amplify/latest/userguide/skew-protection.html) | Requests of an open page stay on the deployment it came from, by a cookie, for a day | `"spa_fallback": "/index.html"`. Do not use a rewrite of `/*`: it also answers the scripts with the page. |

A rewrite to the page, also `single-page-application`, answers missing scripts with the page and status 200. Leave
the folder of the hashed files out of it where the host allows that.

**Skew protection** ([Vercel](https://vercel.com/docs/skew-protection) on paid plans, AWS Amplify, and
Netlify for some frameworks) sends the requests of an open tab to the deployment it came from. Old
files and old server functions keep working. It does not move the tab to the new build: that still
happens when a page is loaded. On Vercel an old deployment is reachable for 12 hours by default (Pro).
Use it together with rule 6, not instead of it.

# Rule 7: an app that people install

Apply this only on request, or when the product is meant to be installed. A normal website does not
need it. Rules 1–6 apply as well.

## What installation needs

| Platform | Needed | How people install |
|---|---|---|
| Chrome and Edge | HTTPS and a manifest with `name` or `short_name`, icons of 192 and 512 pixels, `start_url` and `display`. A service worker is **not** needed. | A button of the browser, or your own button after `beforeinstallprompt` |
| iPhone and iPad | Nothing. Since iOS 26 every site that is added to the Home Screen opens as an app unless the person turns that off. Before iOS 26 the manifest had to say so with `display`. | *Share* → *Add to Home Screen*. There is no install event. Since iOS 16.4 this also works from Chrome, Edge and Firefox. |

- Serve one manifest with `name`, `short_name`, `start_url`, `scope`, `display: "standalone"`,
  `theme_color`, `background_color`, both icon sizes and an `id` that never changes. Avoid
  `minimal-ui` if iPhones matter: Safari has not supported it.
- Chrome shows its offer only after the person has tapped the page once and looked at it for 30
  seconds. Call `preventDefault()` on `beforeinstallprompt`, keep the event and show your button only
  then. Call `prompt()` once, from a tap. If no event comes, the app may be installed already or the
  browser does not offer it. Do not show a dead button.
- On an iPhone explain *Add to Home Screen* in the page, and only while the app is not running from
  the Home Screen (`matchMedia('(display-mode: standalone)')`, `navigator.standalone`).
- After the start from the icon check the start address, the sign-in, Back, the areas around the
  camera (`viewport-fit=cover`, `env(safe-area-inset-*)`) and what happens after a long pause. On
  iOS the installed app has its own storage, so people sign in again.

## Service worker: only for work without a network

- Register it after the first screen is drawn. Give its cache a name with the build ID.
- It may answer known screen addresses with an offline page when the network fails. It must not
  answer `/version.json` from its cache, and must not turn a real `404` into a page.
- Put only public files on its list. Pages and API answers of a signed-in person do not belong in
  Cache Storage, whatever their headers say. On sign-out or a change of account remove what belongs
  to that account, and check the account again before a draft or a waiting request is used.
- Say whether data is stored here, waiting, or confirmed by the server. When the network returns,
  send each waiting request once and under the account that wrote it.

### Deployments with a service worker

- Rule 6 stays as it is. A waiting worker (`registration.waiting`) means that new files are ready. It
  is no reason to reload a page.
- Do not call `skipWaiting()` or `clients.claim()` while any tab has unsaved text or a save on its
  way. The simplest safe choice is to call neither and to let the new worker start after the old
  tabs are closed.
- While the old worker is active it must fetch new pages and new files from the network. Remove only
  caches of your own app, and only those of builds that no tab uses any more.
- A worker that fails to install must leave the old one in place. Try the way back to the older build
  too.

## Acceptance checks

Use real devices. Mark what you did not run as `untested`.

| Check | What to do | What must happen |
|---|---|---|
| Installing | Start uninstalled on an iPhone and on an Android phone, install, start from the icon | The right icon, name and first screen, in a window of its own. |
| Offer on Android | Dismiss it once, and try a browser that sends no event | The button works once, and there is no dead button. |
| Without a network | Store a draft, open a deep address offline, connect again, change the account | The page says that it is offline. The draft returns to its owner and nobody else sees it. |
| Deployment | Two tabs on build A, one with a draft. Deploy B and change the screen in the other | The free tab gets B. The other one keeps its draft and its files. |
| Way back | Return to A after the new worker has taken over | A runs, and nothing of B stays in the way. |

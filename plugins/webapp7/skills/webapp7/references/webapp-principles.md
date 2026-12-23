# Reasons, difficult cases and acceptance checks

> Rules 1–6 are adapted from `docs/webapp-principles.md` in [Technoetic/agentic-vault](https://github.com/Technoetic/agentic-vault) (`v0.56.0`, MIT).

[SKILL.md](../SKILL.md) states the rules. This page says why, and what goes wrong. Read the section
you need. Rule 7 is in [pwa.md](pwa.md), and working code is in [starter.md](starter.md).

## 1–3. Structure

- Split sources are independent of the package. Bundling them, even into one HTML file, is fine.
  Do not add a build tool only for these rules.
- Dependencies point one way. Screens use the API class. The API class knows no DOM and no router.
- Pass every dependency to the constructor by name. An options object that is copied onto the
  instance hides what the class needs.
- A screen owns its requests. Hand it an `AbortSignal` and abort that when the person leaves.
- In a review, look for clear owners of state and side effects. Accept the conventions of the
  project and mention the exceptions.

Grow only for a reason:

| Sign | Step |
|---|---|
| Two screens repeat the same lines | One function in a shared module |
| The API class covers a second domain | One class per domain, one shared request function |
| A large screen is rarely opened | Load it with `import()` and handle a missing file (rule 6) |
| The router learns about single screens | Move that condition into the screen |

## 4. Loading

- One place should draw loading, error and "Try again" for all screens, usually the router.
- Give each screen one `AbortController`, and each request a limit such as `AbortSignal.timeout(10000)`.
- In a search field every letter cancels the request before it. Comparing "is mine the latest
  request" works too. Drop the older answer as soon as a newer request has *started*. Waiting until
  the newer one has finished shows old results in between.
- Run independent requests in parallel and dependent ones in order.
- Check the HTTP status before reading the body. Say what failed in the words of the user.

## 5. Addresses

Server order: an existing file, then `/api/` and any address with a file extension (real `404` if
missing), then the app page for everything else. If the server knows the list of screens, send the
app page with status `404` for an address outside it. Many static hosts can only send `200`; the
"not found" screen of the app matters more than the status.

- Links are `<a href>`. Leave clicks with a modifier key, downloads, new windows and other origins
  to the browser, and everything that is no screen of the app. A router that takes every address of
  the site answers a link to `/files/prices.csv` with "not found", and throws away what a form with
  `method="post"` sends (`event.formData` in the Navigation API).
- The [Navigation API](https://developer.mozilla.org/docs/Web/API/Navigation_API) is in Chrome and
  Edge since 102, in Safari since 26.2 and in Firefox since 147 (January 2026). One listener covers
  links, Back and Forward, and the browser restores the scroll position after the screen is drawn.
  `history.replaceState()` reports there too, so leave navigations within the same document alone,
  except when `navigationType` is `traverse`. Where the API is missing, do nothing: a link then loads
  its address as a document, and the app still works. If older browsers matter for speed, use the
  router of the project, or `click` and `popstate`.
- Request data with an absolute path (`/api/orders`). From `/orders/7` a relative one would ask for
  `/orders/api/…`. Respect the base path if the app does not live at the root.
- Put filters that a shared link should reproduce into the query with `history.replaceState`.
- A screen reader does not notice that a script changed the screen. Set `document.title` and move
  focus to the main area or its heading. Start at the top, except on Back and Forward.
- **Back and Forward change the address before your code runs.** If the app then refuses to leave,
  the address belongs to one screen and the content to another. Keeping typed text avoids this,
  because nothing has to be refused. If you must refuse, store a running number in `history.state`,
  return with `history.go(difference)` and ignore the event that this causes.

## 6. Deployments and open tabs

Headers decide what the browser fetches next. They do not replace the code that already runs in an
open tab. Both parts are needed.

### Build ID

- Take the running ID from the page that was loaded. If you ask the server at startup instead, a
  deployment between the page and that request makes the old tab believe it is the new build.
- Compare for equality. A rollback is a change as well, and versions do not always grow.
- Hash all shipped files together with the version. Then a deployment without a new version number
  is noticed too.
- Without a build step the server can do this at start: hash the files once, serve them under
  `/assets/<hash>/` and write that path into the page. Imports with relative paths inherit it.
  `app.js?v=2` does not reach the modules that `app.js` imports.

### Changing the screen

- Send the question together with the request for the data of the screen. When the data is there,
  the answer usually is as well, and the first screen change opens the new build. Give the answer
  0.3 seconds at most. On a slow network nobody waits, and the late answer counts for the next
  change.
- If the address has changed already, `location.reload()` opens the new build at the right place, for
  a link as well as for Back.
- If every screen loads data from your own server, the answer may carry the ID in a header such as
  `X-App-Build`. Compare it after the data has arrived and *before* you draw. No extra request is
  needed. An app that only looks at it on the next click is one screen late.
- Never let the comparison itself reload the page. A cached old page would then reload for ever.
  When only screen changes load documents, the worst case is one document per click.
- Someone may stay on one screen for hours. A quiet line such as "A new version opens with the next
  screen" is enough. A banner that asks for a refresh is not a substitute.

### Typed text

- `sessionStorage` survives a reload and another document in the same tab, and it ends with the
  tab. Use one key per account and record, and one JSON object for a form with several fields.
- Read the draft before you request the record. A save that ends in between removes the draft, while
  the answer may still hold the old text.
- After a successful save remove the draft only if it still equals what was sent. The person may
  have typed on.
- Somebody else may have changed the record in the meantime. Store what the server had when the
  typing began next to the draft. If it has another text when the screen opens again, show both.
- Say that text was restored. In a longer form offer to discard it. Remove drafts on sign-out.
- To warn before the tab is closed, handle `beforeunload`, but switch it off for your own document
  load. Otherwise the browser asks at every update.
- If text cannot be stored, ask before leaving, and look at the field again right before you leave.
  It may have been typed while the version answer was under way.
- Count running saves. While one is on its way, change the screen without loading a document.

### Two people, or the same save twice

- If two people may edit the same record, the later save wins and the other one is lost without a
  word. Send along what the person saw, as a version number of the record or as `If-Match`. If the
  server has something newer it answers `409` or `412`, and the screen shows both texts.
- When the answer to a save is lost, nobody knows whether it arrived. Sending the same text again
  does no harm. A new booking or order would be stored twice: give it an ID in the browser, send
  that along, and let the server ignore an ID that it has already.

### Headers

| What | `Cache-Control` |
|---|---|
| HTML, `/version.json`, service worker | `no-cache` with an `ETag`. `max-age=0, must-revalidate` with an `ETag`, the default of several hosts, does the same. |
| Files under an address with a hash or a build ID | `public, max-age=31536000, immutable` |
| Files under a fixed address | Like HTML. Only for files that hardly ever change, such as an icon. A changed script would also reach tabs of the old build. |
| Personal data | `private, no-store` |

Do not send `Last-Modified` alone: browsers derive a lifetime from it and keep old files. Keep the
files of earlier builds for as long as tabs stay open, in both directions, so that a rollback also
leaves the newer files in place.

### Old tabs and a changed API

For a while tabs of the old build call the new server. Add new fields and routes first, keep
accepting the old requests, and remove them in a later deployment. If an old request really cannot
be served, answer with an error status. The old tab then shows its error, keeps the text and gets
the new build with the next screen.

### Files that are loaded later

`import()` fails when the file is gone. Catch the error and load the target address as a document,
once. Remember the attempt in `sessionStorage`, so that a file that is really missing ends in an
error message and not in a loop.

### Data is not code

New data is no reason to load the document again. Fetch it on screen changes, on request or on a
timer, and tell the person whether data or the app failed.

### Stored data across versions

Give stored records a schema number. Migrate a copy step by step and replace the record once at the
end. If a step fails, the number is unknown or newer, or the account differs, keep the old record
untouched. Never clear the whole storage to fix an update. For IndexedDB do all steps in one
version-change transaction and close connections that block it. Think of the way back: after a
rollback the older app meets newer data.

## Acceptance checks

Run the rows that match your change in the real app. Give builds A and B a visible difference. Mark
what you did not run as `untested`.

| Check | What to do | What must happen |
|---|---|---|
| Sources | Read the modules and style sheets, run the build | Each file has one responsibility, and there is no layer that only one place uses. |
| Conventions | Change an app with its own framework or rules | The rules are met in the style of the project. |
| Errors and slow answers | Make a request fail, then answer an older request after a newer one | Error and "Try again" work. The older answer is dropped. |
| Direct address | Open a screen in a new tab and refresh | The same screen with its data. |
| Back, Forward, title, focus | Walk through three screens and back | Address, title and content belong together, focus is in the main area. |
| Missing things | Open an unknown screen, a missing file and a missing API route | The app's "not found" screen, and a real `404` twice. |
| Not a screen | Follow a link to a file, send a form with `method="post"` | The file opens. What the form holds reaches the server. |
| Fresh tab | Open A, deploy B, open a new tab | B, without a hard refresh. |
| Open tab | Keep A open, deploy B, change the screen once | The target opens as a document and runs B. |
| Way back | Keep B open, return the server to A, change the screen once | A runs. |
| Race at startup | Deploy B right after the page of A was sent | The tab knows that it is A. |
| Return to the tab | Leave A, deploy B, come back, restore a page with Back | No reload by itself. The next screen change opens B. |
| Unsaved text | Type in A, deploy B, change the screen, return to the record | The text is still there. It was not sent twice. |
| Changed by somebody else | Type, save another text from a second tab, return to the record | Both texts are shown. |
| Save under way | Save slowly, change the screen meanwhile, let a save fail | The save arrives once. A failure is reported and the text is kept. |
| Slow version answer | Delay it by 3 seconds and change the screen | The screen changes within half a second. The next change opens B. |
| No version answer | Answer with an error, or go offline | The app stays usable and does not reload in a loop. |
| Old tab, new API | Use A against the server of B | It works, or it reports an error and keeps the text. |
| Late file | Remove a file that A loads later | One document load, then the new build or an error message. |
| New data only | Change data, not the build | New data without loading the document. |
| Headers | Look at HTML, version, a file and an API answer | As in the table above. Personal data never reaches a shared cache. |

Headers, screenshots or keywords do not prove that an open tab changes. Look at the running build,
the address, the text and the data together.

## Handoff

For larger work leave these six fields where the project keeps its records: `task_id`,
`artifact_paths`, `verification_commands_and_results`, `assumptions`, `unresolved`,
`next_safe_action`. If someone else repeated the checks, add `verified_by`.

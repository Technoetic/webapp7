"""Two made-up builds of a small app, and the ways to break it that the gate has to notice."""
from contextlib import contextmanager
import json
from pathlib import Path
import time

from .policy import Response, sha
from .rehearsal import MISSING, serve

ROOT = Path(__file__).resolve().parent
ASSET = "public, max-age=31536000, immutable"
# name: (reason that the report must give, file, text in it, text that replaces it). Every browser check has one.
FAULTS = {
    "version": ("version_mismatch", None, "", ""),
    "missing": ("previous_asset_missing", None, "", ""),
    "redirects": ("browser_opens", "demo/app.mjs", "\nshow();\n", "\nhistory.replaceState(null, '', '/orders');\nshow();\n"),
    "stuck": ("browser_changes_screen", "demo/app.mjs", "    await show();\n", ""),
    "blocks": ("browser_version_fails", "demo/app.mjs", "    if (await update.due())",
               "    if (!(await fetch('/version.json')).ok) return;\n    if (await update.due())"),
    "waits": ("browser_version_late", "runtime/update.mjs",  # only for the first late answer
              "    await Promise.race([this.ask(), new Promise(done => setTimeout(done, 300))]);\n",
              "    const start = Date.now();\n    await Promise.race([this.ask(), new Promise(done => setTimeout(done, this.waited ? 300 : 5000))]);\n"
              "    this.waited ||= Date.now() - start > 300;\n"),
    "shows-no-data": ("browser_storage_seeded", "demo/app.mjs", "\ncheckStorage();\n", "\n"),
    "worker-fails": ("browser_worker_controls", "runtime/worker.mjs", "digest !== expected", "digest === expected"),
    "reloads": ("browser_no_forced_reload", "demo/app.mjs", "new Update(api, () => {", "new Update(api, () => { location.reload();"),
    "reloads-when-idle": ("browser_no_forced_reload", "demo/app.mjs", "new Update(api, () => {",
                          "new Update(api, () => { if (!sessionStorage.getItem('draft:note')) location.reload();"),
    "reloads-later": ("browser_no_forced_reload", "demo/app.mjs", "const update = new Update(api, () => {",
                      "Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });\n"  # behind another window
                      "const update = new Update(api, async () => { await fetch('/api/orders?slow'); location.reload();"),
    "never-updates": ("browser_open_tab_updates", "runtime/update.mjs", "return this.latest !== build", "return false"),
    "blank": ("browser_new_tab_updates", "demo/app.mjs", "\nshow();\n", "\nif (build === 'B') throw new Error('broken');\nshow();\n"),
    "stays-empty": ("browser_new_tab_updates", "demo/app.mjs", "\nshow();\n",
                    "\nif (build === 'B' && location.pathname === '/') {\n  main.textContent = 'Loading…';\n"
                    "  setTimeout(() => fetch('/api/orders?slow').then(() => main.replaceChildren()), 700);\n} else show();\n"),
    "loses-draft": ("browser_draft_kept", "demo/app.mjs", "sessionStorage.setItem('draft:note', field.value)", "{}"),
    "cuts-save": ("browser_save_finishes", "runtime/update.mjs", " && !this.api.saving", ""),
    "gives-up-save": ("browser_save_finishes", "demo/app.mjs", "    const answer = await fetch('/api/note', { method: 'PUT', body: field.value })",
                      "    const left = new AbortController();\n    new MutationObserver(() => left.abort()).observe(main, { childList: true });\n"
                      "    const answer = await fetch('/api/note', { method: 'PUT', body: field.value, signal: left.signal })"),
    "loses-records": ("browser_storage_migrated", "demo/app.mjs", "({ ...value, upgraded: true })", "({ upgraded: true })"),
    "stores-pages": ("browser_new_tab_updates", "runtime/worker.mjs", "event.respondWith(scope.fetch(r).catch(",
                     "event.respondWith(scope.caches.open(name).then(async cache =>\n"
                     "        (await cache.match(r)) || (await cache.add(r.url), cache.match(r))).catch("),
    "takes-over": ("browser_worker_waits", "runtime/worker.mjs", "      await storePublicAssets();\n",
                   "      await storePublicAssets();\n      await scope.skipWaiting();\n"),
    "keeps-files": ("browser_worker_cleanup", "runtime/worker.mjs", "k.startsWith(base) && k !== name", "false"),
    "one-way": ("browser_open_tab_rolls_back", "runtime/update.mjs", "return this.latest !== build", "return this.latest > build"),
    "blank-again": ("browser_open_tab_rolls_back", "demo/app.mjs", "\nshow();\n",
                    "\nif (build === 'A' && localStorage.getItem('webapp7:demo:demo:record:settings')?.includes('\"version\":2')) throw new Error('newer data');\nshow();\n"),
    "reads-newer": ("browser_storage_preserved", "runtime/storage.mjs", "row.version > version", "false"),
    "keeps-newer-files": ("browser_worker_rollback", "runtime/worker.mjs", "k.startsWith(base) && k !== name", "k.startsWith(base) && k < name"),
    "loops": ("browser_no_reload_loop", "demo/app.mjs", "\nshow();\n", "\nif (await update.due()) location.reload();\nshow();\n"),
}


def reply(body, mime="application/json", cache="no-store"):
    data = body.encode("utf-8")
    headers = {"cache-control": cache, "content-type": mime}
    if cache == "no-cache":
        headers["etag"] = '"' + sha(data) + '"'
    return Response(200, headers, data)


def preview(build, worker=False, fault=None):
    """Plan and answers of one build."""
    _, broken, old, new = FAULTS.get(fault, (None,) * 4)

    def source(path):
        text = (ROOT / path).read_text(encoding="utf-8")
        if path != broken:
            return text
        if text.count(old) != 1:
            raise ValueError("The fault does not fit the source any more: " + fault)
        return text.replace(old, new)

    folder = "/assets/" + build + "/"
    files = {folder + Path(path).name: reply(source(path), "text/javascript", ASSET)
             for path in ("demo/app.mjs", "runtime/update.mjs", "runtime/storage.mjs")}
    color = "#0F5260" if build == "A" else "#4B337D"
    files[folder + "app.css"] = reply(f"body {{ margin: 3rem auto; max-width: 36rem; font: 18px system-ui; color: {color}; }}", "text/css", ASSET)
    assets = {path: sha(answer.body) for path, answer in files.items()}
    mark = ' data-worker="yes"' if worker else ""
    page = reply(f"""<!doctype html>
<html lang="en"{mark}><head><meta charset="utf-8"><meta name="webapp-build" content="{build}"><title>Demo</title>
<link rel="stylesheet" href="{folder}app.css"><script type="module" src="{folder}app.mjs"></script></head>
<body><nav><a href="/">Note</a> <a href="/orders">Orders</a></nav><main></main><p>Build {build}</p><output></output></body></html>
""", "text/html", "no-cache")
    files.update({"/": page, "/orders": page, "/version.json": reply(json.dumps({"buildId": build})),
                  "/api/orders": reply(json.dumps({"orders": ["Pump", "Valve"]}))})
    plan = {"schema": 2, "origin": "http://127.0.0.1:1", "build": build, "entry": "/", "target": "/orders",
            "version": "/version.json", "assets": assets, "live": ["/api/"], "draft": {"page": "/", "field": "input"},
            "save": {"button": "button", "request": "/api/note", "answer": {}},
            "storage": ["localStorage", "indexedDB"], "worker": None}
    if worker:
        options = {"build": build, "cachePrefix": "demo", "assets": assets, "screens": ["/", "/orders"]}
        code = source("runtime/worker.mjs") + "\ninstallCacheWorker(self, " + json.dumps(options) + ");\n"
        files["/sw.js"] = reply(code, "text/javascript", "no-cache")
        plan["worker"] = {"path": "/sw.js", "sha256": sha(files["/sw.js"].body), "cachePrefix": "demo"}
    return plan, files


@contextmanager
def servers(worker=False, fault=None):
    """The test servers of both builds. The first one also has the files of the second, so it is the way back too."""
    worker = worker or FAULTS.get(fault, (None, None))[1] == "runtime/worker.mjs"
    a, first = preview("A", worker, fault)
    b, second = preview("B", worker, fault)
    second.update({path: first[path] for path in a["assets"]})
    first.update({path: second[path] for path in b["assets"]})
    if fault == "version":
        second["/version.json"] = first["/version.json"]
    if fault == "missing":
        del second[next(iter(a["assets"]))]

    def answers(files):
        def answer(handler, method, path):
            address, _, query = path.partition("?")
            time.sleep(2.5 if query == "slow" else 0)
            return files.get(address, MISSING)
        return answer

    with serve(answers(first)) as (one, _), serve(answers(second)) as (two, _):
        yield {**a, "origin": one}, {**b, "origin": two}, one

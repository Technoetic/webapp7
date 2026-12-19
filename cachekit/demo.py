"""Two public, synthetic preview builds for local verification."""
import json
from pathlib import Path

from .policy import Response, sha

ROOT = Path(__file__).resolve().parent
PUBLIC = "public, max-age=31536000, immutable"
DYNAMIC = "no-cache, must-revalidate"


def reply(body, mime="application/json", cache="no-store", status=200):
    data = body.encode("utf-8")
    headers = {"cache-control": cache, "content-type": mime}
    if "no-cache" in cache:
        headers["etag"] = '"' + sha(data) + '"'
    return Response(status, headers, data)


def preview(build, worker):
    def source(path):
        return (ROOT / path).read_text(encoding="utf-8")

    directory = "/assets/" + build + "/"
    code = source("demo/app.mjs").replace("__BUILD__", build).replace("__WORKER__", json.dumps(worker))
    files = {directory + "app.mjs": reply(code, "text/javascript", PUBLIC)}
    for script in ("update.mjs", "storage.mjs"):
        files[directory + script] = reply(source("runtime/" + script), "text/javascript", PUBLIC)
    background = "#0F5260" if build == "A" else "#4B337D"
    css = (f':root {{ --release: "{build}"; color: {background}; font: 18px system-ui; }}'
           'body { margin: 12vh auto; max-width: 36rem; padding: 1.5rem; }'
           'input,button,a { display:block; margin:1rem 0; font:inherit; padding:.5rem; }')
    files[directory + "screen.css"] = reply(css, "text/css", PUBLIC)
    assets = {path: sha(value.body) for path, value in files.items()}
    api = {"path": "/api/status", "apiVersion": "api-" + build}
    plan = {"schema": 1, "origin": "", "build": build, "entry": "/", "target": "/orders",
            "version": "/version.json", "assets": assets, "api": api, "draft": True,
            "storage": ["localStorage", "indexedDB"], "worker": None}
    files["/version.json"] = reply(json.dumps({"buildId": build}))
    files[api["path"]] = reply(json.dumps({"apiVersion": api["apiVersion"]}), cache="private, no-store")
    for route, dest in [("/", "/orders"), ("/orders", "/")]:
        html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="webapp-build" content="{build}">
<title>webapp7 · Build {build}</title><link rel="stylesheet" href="{directory}screen.css">
<script type="module" src="{directory}app.mjs"></script></head>
<body><main><h1>Build {build}</h1><label>Draft<input data-webapp-draft autocomplete="off"></label>
<button data-webapp-save-toggle>Toggle simulated save</button><a data-webapp-next href="{dest}">Go to {dest}</a>
<output aria-live="polite">Starting</output></main></body></html>"""
        files[route] = reply(html, "text/html", DYNAMIC)
    if worker:
        options = dict(build=build, cachePrefix="demo", assets=assets, screens=["/", "/orders"])
        script = source("runtime/worker.mjs") + "\ninstallCacheWorker(self, " + json.dumps(options) + ");\n"
        files["/sw.js"] = reply(script, "text/javascript", DYNAMIC)
        plan["worker"] = dict(path="/sw.js", sha256=sha(files["/sw.js"].body), cachePrefix="demo")
    return plan, files

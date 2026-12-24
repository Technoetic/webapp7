"""The starter app of the guide, built twice, deployed and rolled back in a real browser. Every planted fault is stopped.

Set WEBAPP7_BROWSER to aside, chrome, edge, firefox or safari. Without it these tests are skipped.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
STARTER = ROOT / "examples/starter"
GATE = [sys.executable, "-X", "utf8", "-I", "-B", str(ROOT / "cachekit/gate.py")]
BROWSER = os.environ.get("WEBAPP7_BROWSER")
JOBS = int(os.environ.get("WEBAPP7_JOBS", "3"))

PLAN = {
    "schema": 2, "entry": "/", "target": "/summary", "live": ["/api/"],
    "draft": {"page": "/tickets/T-1", "field": "textarea"},
    "save": {"button": "form button", "request": "/api/tickets/T-1/note", "answer": {"id": "T-1"}},
}
# Healthy as well: every screen shows its data a second after the answer, as on a busy computer.
# (file, text in it, text that replaces it)
LATE = ("src/js/api.js", "      if (response.ok) return await response.json();\n",
        "      const answer = await response.json();\n      await new Promise(done => setTimeout(done, 1000));\n      if (response.ok) return answer;\n")
# A healthy app that is harder to judge: a slow start page, the time behind the address of the version file, and a
# question to the address of the save that is given up when the screen is left.
HARDER = [
    ("server.mjs", "name === 'tickets' && !id) {\n", "name === 'tickets' && !id) {\n    await new Promise(done => setTimeout(done, 1500));\n"),
    ("src/js/update.js", "fetch('/version.json',", "fetch('/version.json?t=' + Date.now(),"),
    ("src/js/screens/ticket.js", "  load(signal) {\n",
     "  load(signal) {\n    signal.addEventListener('abort', () => fetch('/api/tickets/' + this.id + '/note', { signal }).catch(() => {}));\n"),
]
# Healthy as well: a screen stays until the next one is ready, and the first summary that a tab shows takes six seconds.
COLD = [
    ("src/js/router.js", "    this.outlet.replaceChildren(h('p', {}, 'Loading…'));\n", ""),
    ("src/js/api.js", "    return this.request('/api/summary', { signal });\n",
     "    return this.request('/api/summary', { signal }).then(async answer => {\n"
     "      if (!sessionStorage.getItem('asked')) await new Promise(done => setTimeout(done, 6000));\n"
     "      sessionStorage.setItem('asked', 'yes');\n      return answer;\n    });\n"),
]
# Healthy as well: a clock below every screen. The text of the page never rests.
CLOCK = ("src/js/main.js", "'), update).start();\n",
         "'), update).start();\nconst clock = document.body.appendChild(document.createElement('p'));\n"
         "setInterval(() => { clock.textContent = new Date().toLocaleTimeString(); }, 1000);\n")
# Healthy as well: the computer stops for a second and a half while the first late answer about the version is on its way.
WAIT = "    await Promise.race([this.ask(), new Promise(done => setTimeout(done, 300))]);\n"
STOPS = ("src/js/update.js", WAIT, "    const start = Date.now();\n" + WAIT + "    if (!window.stopped && Date.now() - start > 290) {\n"
         "      window.stopped = true;\n      while (Date.now() - start < 1800);\n    }\n")
EMPTY = "if (document.querySelector('footer').textContent.includes('1.1.0')) return [];"
ANSWER = "http.createServer(async (request, response) => {\n"
# Healthy as well: a server with a security policy that allows no more than the app needs, and names its own address.
GUARDED = [("server.mjs", ANSWER, ANSWER + "  response.setHeader('Content-Security-Policy', `default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src http://127.0.0.1:${PORT}; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; require-trusted-types-for 'script'; "
            "upgrade-insecure-requests; report-uri https://example.invalid/csp`);\n")]
# name: (reason in the report, server that it belongs to, file, text in it, text that replaces it)
FAULTS = {
    "the page may be used without asking": ("positive_cache_lifetime", "before", "static.mjs", ": 'no-cache'", ": 'max-age=600'"),
    "a screen waits for the version": ("browser_version_late", None, "src/js/update.js", "setTimeout(done, 300)", "setTimeout(done, 5000)"),
    "a screen waits for the first late version": ("browser_version_late", None, "src/js/update.js", WAIT, "    const start = Date.now();\n"
                                                 + WAIT.replace("300", "this.waited ? 300 : 5000") + "    this.waited ||= Date.now() - start > 290;\n"),
    "a screen waits two seconds for the version": ("browser_version_late", None, "src/js/update.js", "setTimeout(done, 300)", "setTimeout(done, 2000)"),
    "an open tab never updates": ("browser_open_tab_updates", None, "src/js/update.js", "return this.latest !== build", "return false"),
    "a tab reloads by itself": ("browser_no_forced_reload", None, "src/js/main.js", "new Update(api, () => {", "new Update(api, () => { location.reload();"),
    "typed text is lost": ("browser_draft_kept", None, "src/js/draft.js", "      sessionStorage.setItem(this.key, JSON.stringify({ text, seen }));\n", ""),
    "an update cuts off a save": ("browser_save_finishes", None, "src/js/update.js", " && !this.api.saving", ""),
    "the first screen of the next build is empty": ("browser_new_tab_updates", None, "src/js/screens/list.js", "left) {\n    this.draw(items);\n", f"left) {{\n    {EMPTY}\n    this.draw(items);\n"),
    "the policy of the next build forbids its scripts": ("browser_new_tab_updates", None, "server.mjs", ANSWER,
                                                         ANSWER + "  if (fs.readFileSync('package.json', 'utf8').includes('1.1.0')) "
                                                         "response.setHeader('Content-Security-Policy', \"script-src 'none'\");\n"),
    "the second screen of the next build is empty": ("browser_new_tab_updates", None, "src/js/screens/summary.js", "  render({ counts }) {\n", f"  render({{ counts }}) {{\n    {EMPTY}\n"),
}


def free_ports(count):
    """From below the ports that the systems hand out themselves: no other program gets one by chance before its server starts."""
    found = []
    for port in random.sample(range(20000, 32000), 100):
        with suppress(OSError), socket.create_server(("127.0.0.1", port)):
            found.append(port)
        if len(found) == count:
            return found
    raise RuntimeError("no free ports")


@contextmanager
def deployments(changes=(), drop=()):
    """Folders and addresses of three servers: the live build, the next one, and the old one after a rollback."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        app = folder / "app"
        shutil.copytree(STARTER, app, ignore=shutil.ignore_patterns("dist"))
        for file, old, new in changes:
            text = (app / file).read_text(encoding="utf-8")
            assert text.count(old) == 1, (file, old)
            (app / file).write_text(text.replace(old, new), encoding="utf-8")
        package = json.loads((app / "package.json").read_text(encoding="utf-8"))
        servers, addresses, builds = [], [], []
        try:
            for name, version, port in zip(("before", "after", "rollback"), ("1.0.0", "1.1.0", "1.0.0"), free_ports(3)):
                (app / "package.json").write_text(json.dumps({**package, "version": version}), encoding="utf-8")
                subprocess.run(["node", "build.mjs"], cwd=app, check=True, capture_output=True)
                shutil.copytree(app, folder / name)
                builds.append(json.loads((folder / name / "dist/version.json").read_text(encoding="utf-8"))["buildId"])
                if name in drop:  # a deployment that throws the files of the other build away
                    shutil.rmtree(folder / name / "dist/assets" / builds[-2])
                servers.append(subprocess.Popen(["node", "server.mjs"], cwd=folder / name, env={**os.environ, "PORT": str(port)}))
                addresses.append(f"http://127.0.0.1:{port}")
            for address in addresses:
                for _ in range(200):
                    try:
                        urllib.request.urlopen(address + "/version.json", timeout=2).close()
                        break
                    except OSError:
                        time.sleep(0.05)
            yield folder, addresses
        finally:
            for server in servers:
                server.kill()
                server.wait()


def gate(*arguments):
    done = subprocess.run([*GATE, *map(str, arguments)], capture_output=True, text=True, encoding="utf-8", timeout=240)
    return done.returncode, json.loads(done.stdout)


def verify(changes=(), drop=(), plan=PLAN):
    """Pin both builds from their folders and run the gate as a user would."""
    with deployments(changes, drop) as (folder, addresses):
        for name, address in zip(("before", "after"), addresses):
            (folder / f"{name}.source.json").write_text(json.dumps({**plan, "origin": address}), encoding="utf-8")
            code, report = gate("pin", folder / f"{name}.source.json", "--root", folder / name / "dist", "--out", folder / f"{name}.json")
            assert code == 0, report
        return gate("verify", folder / "before.json", folder / "after.json", "--rollback", addresses[2], "--browser", BROWSER)


@unittest.skipUnless(BROWSER, "WEBAPP7_BROWSER is not set")
class BrowserTests(unittest.TestCase):
    maxDiff = None

    def test_the_starter_app_passes(self):
        code, report = verify()
        self.assertEqual((code, report["status"], report["releaseAllowed"]), (0, "passed", True), report)
        self.assertEqual(report["checks"], ["opens", "changes_screen", "version_fails", "version_late", "no_forced_reload", "open_tab_updates",
                                            "new_tab_updates", "draft_kept", "save_finishes", "open_tab_rolls_back", "no_reload_loop"])
        self.assertEqual(report["notCovered"], [])
        self.assertLess(report["milliseconds"]["versionLate"], 1000)

    def test_healthy_apps_that_are_harder_to_judge_pass_too(self):
        apps = (HARDER, [LATE], COLD, GUARDED, [CLOCK], [STOPS])
        with ThreadPoolExecutor(JOBS) as pool:
            for changes, (code, report) in zip(apps, pool.map(verify, apps)):
                self.assertEqual((code, report["status"], report.get("notCovered")), (0, "passed", []), (changes, report))
                if changes in (HARDER, [LATE]):
                    self.assertGreater(report["milliseconds"]["usual"], 1000)
                if changes == [LATE]:  # That screen was not recognised by its "Loading…".
                    self.assertGreater(report["milliseconds"]["versionLate"], 1000)

    def test_planted_faults_are_stopped(self):
        with ThreadPoolExecutor(JOBS) as pool:
            runs = {name: pool.submit(verify, [fault[2:]]) for name, fault in FAULTS.items()}
            runs["the next build lacks the old files"] = pool.submit(verify, (), ("after",))
            runs["the way back lacks the files of the next build"] = pool.submit(verify, (), ("rollback",))
            wanted = {name: fault[:2] for name, fault in FAULTS.items()}
            for screen in ("first", "second"):  # Neither "Loading…" for a second nor a clock is a text of the screen.
                name = f"the {screen} screen of the next build is empty"
                for what, change in ((" and slow to draw", LATE), (" below a clock", CLOCK)):
                    runs[name + what] = pool.submit(verify, [change, FAULTS[name][2:]])
                    wanted[name + what] = wanted[name]
            wanted["the next build lacks the old files"] = ("previous_asset_missing", "after")
            wanted["the way back lacks the files of the next build"] = ("previous_asset_missing", "rollback")
            for name, run in runs.items():
                with self.subTest(name):
                    code, report = run.result()
                    self.assertEqual((code, report["status"], report["releaseAllowed"]), (1, "blocked", False), report)
                    self.assertEqual((report["reason"], report.get("side")), wanted[name], report)

    def test_the_demo_and_its_faults(self):
        self.demo((), lambda file: file != "runtime/worker.mjs")

    def test_the_demo_with_a_worker_and_its_faults(self):
        self.demo(("--worker",), lambda file: file == "runtime/worker.mjs")

    def test_a_worker_may_need_long_for_its_installation(self):
        """In Edge it was not ready at the second visit in 9 of 720 runs. The page that was loaded then did not belong to it."""
        sys.path.insert(0, str(ROOT))
        from cachekit import demo, gate as kit
        from cachekit.policy import Blocked
        stored = "      await storePublicAssets();\n"
        slow = "      if (!scope.registration.active) await new Promise(done => setTimeout(done, 13000));\n"
        with patch.dict(demo.FAULTS, {"slow": (None, "runtime/worker.mjs", stored, stored + slow)}), demo.servers(fault="slow") as builds:
            try:
                report = kit.verify(*builds, browser=BROWSER, sample=True)
            except Blocked as error:
                self.fail((error.code, error.details))
        self.assertEqual((report["status"], report["notCovered"]), ("passed", []), report)

    def demo(self, extra, wanted):
        sys.path.insert(0, str(ROOT))
        from cachekit.demo import FAULTS as demo_faults
        with ThreadPoolExecutor(JOBS) as pool:
            good = pool.submit(gate, "demo", "--browser", BROWSER, *extra)
            bad = {name: pool.submit(gate, "demo", "--browser", BROWSER, "--fault", name) for name, (_, file, *_) in demo_faults.items() if wanted(file)}
            code, report = good.result()
            self.assertEqual((code, report["status"], report["releaseAllowed"]), (0, "passed", False), report)
            for name, run in bad.items():
                with self.subTest(name):
                    code, report = run.result()
                    self.assertEqual(code, 1, report)
                    if report["reason"] == "browser_unavailable":  # The driver of Edge stops when a page reloads without an end.
                        self.assertEqual("browser_" + report["during"], demo_faults[name][0], report)
                    elif name == "takes-over" and report["reason"] != demo_faults[name][0]:
                        # A page that is loaded while a worker takes over sometimes does not appear in time. Seen twice in Chrome:
                        # once until the time of the driver was up, once until that of the check.
                        self.assertIn((report["reason"], report.get("during")), [("browser_timeout", "new_tab_updates"), ("browser_open_tab_updates", None)], report)
                    else:
                        self.assertEqual(report["reason"], demo_faults[name][0], report)


if __name__ == "__main__":
    unittest.main()

"""The guide, the starter app and the deployment check have to say the same thing."""
import contextlib
import http.client
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cachekit import rehearsal  # noqa: E402
from tools import sync_starter  # noqa: E402

FOLDER = ROOT / "plugins/webapp7/skills/webapp7"
STARTER = ROOT / "examples/starter"
SKILL = (FOLDER / "SKILL.md").read_text(encoding="utf-8")
PAGES = {file.stem: file.read_text(encoding="utf-8") for file in sorted((FOLDER / "references").glob("*.md"))}


def flat(text):
    """Without line breaks and emphasis, so that a new line width changes nothing."""
    return " ".join(text.replace("**", "").split())


def section(text, heading):
    """One section with its subheadings."""
    level = re.match("#+ ", heading)[0]
    found = [part for part in re.split(rf"(?m)^(?={level}\S)", text) if part.startswith(heading)]
    assert len(found) == 1, (heading, len(found))
    return re.split(rf"(?m)^#{{1,{len(level) - 2}}} ", found[0])[0] if len(level) > 2 else found[0]


def source(name):
    return (STARTER / name).read_text(encoding="utf-8")


class Rules(unittest.TestCase):
    def has(self, text, *phrases):
        """The phrases, in this order."""
        rest = flat(text)
        for phrase in phrases:
            _, found, rest = rest.partition(phrase)
            self.assertTrue(found, f"missing or out of order: {phrase!r}")

    def test_seven_rules_and_the_way_to_every_page(self):
        rules = re.findall(r"(?m)^\*\*(\d)\. (.+?)\*\*", SKILL)
        self.assertEqual([number for number, _ in rules], list("1234567"))
        self.assertIn("(optional)", rules[6][1])
        links = set(re.findall(r"\]\(references/([\w-]+)\.md", SKILL))
        self.assertEqual(links, set(PAGES))
        self.assertLess(len(SKILL.split()), 1250, "SKILL.md is read for every small change")
        for name, text in {"SKILL": SKILL, **PAGES}.items():
            self.assertLessEqual(len(re.findall("[가-힣]", text.partition("\n# ")[2])), 5, f"{name}: the guide is English")

    def test_the_description_names_both_languages_and_the_limits(self):
        description = re.search('(?m)^description: "(.+)"$', SKILL)[1]
        self.assertLessEqual(len(description), 1024)
        english, korean = re.split("(?=[가-힣])", description, maxsplit=1)
        for term in ("iOS", "Android", "PWA"):
            self.assertIn(term, english)
            self.assertIn(term, korean)
        self.assertIn("Skip general explanations", english)
        self.assertIn("적용하지 않는다", korean)

    def test_what_the_skill_may_not_do(self):
        self.has(section(SKILL, "## First"), "The user's request and the project's own rules come first", "gives no permission to install packages, rewrite a project or change settings",
                 "Deploy only to the platform the user names, and only when asked", "A review request is read-only", "Do not create an app",
                 "say so and do not claim that its rules were applied")
        self.has(section(SKILL, "## Check and report"), "Report what you ran with its result, and separately what you did not run")

    def test_an_update_never_costs_work(self):
        self.has(section(SKILL, "## The rules"), "Never reload the page on your own", "wait for the answer 0.3 seconds at most", "The next change catches up",
                 "Write typed text to `sessionStorage`", "If it cannot or must not be stored (files, secrets), ask before leaving",
                 "While a save is on its way, change the screen without loading the document", "keep the files of the previous build")
        updates = section(PAGES["webapp-principles"], "## 6. Deployments and open tabs")
        self.has(updates, "Take the running ID from the page that was loaded", "Compare for equality. A rollback is a change as well",
                 "Read the draft before you request the record", "remove the draft only if it still equals what was sent", "Remove drafts on sign-out",
                 "Never clear the whole storage to fix an update")

    def test_a_number_is_the_same_everywhere(self):
        code = {name: source(f"src/js/{name}.js") for name in ("update", "api")}
        documents = {name: (ROOT / name).read_text(encoding="utf-8") for name in ("README.md", "README.en.md", "cachekit/README.md", "evals/README.md", "evals/probe.js")}
        wait = int(re.search(r"setTimeout\(done, (\d+)\)", code["update"])[1])
        for name, text in {"SKILL": SKILL, "principles": PAGES["webapp-principles"], "update.js": code["update"], "README.en": documents["README.en.md"],
                           "cachekit": documents["cachekit/README.md"]}.items():
            with self.subTest(f"wait for the version: {name}"):
                self.assertEqual([float(number) * 1000 for number in re.findall(r"(\d+\.\d+) seconds", flat(text))], [wait])
        self.assertEqual([float(n) * 1000 for n in re.findall(r"(\d+\.\d+)초 안에", documents["README.md"])], [wait])
        for name, text in {"principles": PAGES["webapp-principles"], "api.js": code["api"]}.items():
            with self.subTest(f"limit of a request: {name}"):
                self.assertEqual(re.findall(r"AbortSignal\.timeout\((\d+)\)", text), ["10000"])
        row = next(line for line in PAGES["webapp-principles"].splitlines() if line.startswith("| Slow version answer |"))
        self.has(row, "Delay it by 3 seconds", "within half a second")
        self.has(section(SKILL, "## Check and report"), "a version answer that takes three seconds")
        self.has(documents["cachekit/README.md"], "if that answer takes three seconds")
        self.has(documents["evals/README.md"], "The version file takes 3 seconds: every app still changes the screen within 0.5")
        self.has(documents["evals/probe.js"], "match: only, delay: 3000")
        self.assertEqual((wait, rehearsal.SLOW), (300, 3))

    def test_installed_apps_keep_updates_and_accounts_apart(self):
        text = PAGES["pwa"]
        for term in ("beforeinstallprompt", "Add to Home Screen", "skipWaiting", "404", "offline"):
            self.assertIn(term, text)
        self.has(text, "an `id` that never changes")

    def test_what_frameworks_hosts_and_the_deployment_check_leave_open(self):
        self.has(PAGES["frameworks"], "keep typed text, check that an open tab really changes, and try the way back", "Keep the old files",
                 "Do not use a rewrite of `/*`: it also answers the scripts with the page", "It does not move the tab to the new build",
                 "Use it together with rule 6, not instead of it")
        self.has(PAGES["cache-gate"], "--rollback", 'Only an output with `"releaseAllowed": true` and exit code 0 allows a deployment', "Say so in the report")

    def test_motion_keeps_values_and_access(self):
        text = PAGES["motion"]
        for term in ("prefers-reduced-motion", "@media print", "beforeprint", "pageshow", 'aria-hidden="true"', "aria-live", ":focus-within", "Intl.NumberFormat"):
            self.assertIn(term, text)
        self.has(text, "Animate only `transform` and `opacity`. Never animate layout-triggering properties")

    def test_the_acceptance_checks_are_a_complete_table(self):
        lines = [line for line in section(PAGES["webapp-principles"], "## Acceptance checks").splitlines() if line.startswith("|")]
        rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
        self.assertEqual(rows[0], ["Check", "What to do", "What must happen"])
        self.assertEqual(len(rows) - 2, 21)
        self.assertEqual(len({row[0] for row in rows}), len(rows))
        for row in rows:
            self.assertEqual((len(row), all(row)), (3, True), row)
        # The deployment check runs these by itself. The names are those of cachekit/browser.js.
        program = (ROOT / "cachekit/browser.js").read_text(encoding="utf-8")
        for row, check in {"Fresh tab": "new_tab_updates", "Open tab": "open_tab_updates", "Way back": "open_tab_rolls_back", "Return to the tab": "no_forced_reload",
                           "Unsaved text": "draft_kept", "Save under way": "save_finishes", "Slow version answer": "version_late",
                           "No version answer": "version_fails"}.items():
            self.assertIn(row, {r[0] for r in rows})
            self.assertIn(f"check('{check}'", program)


class Starter(unittest.TestCase):
    """What the guide says about its example is true."""

    def test_the_code_in_the_guide_is_the_code_of_the_app(self):
        done = subprocess.run([sys.executable, str(ROOT / "tools/sync_starter.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("13 blocks", done.stdout)
        self.assertEqual(source("src/js/update.js"), (ROOT / "cachekit/runtime/update.mjs").read_text(encoding="utf-8"))

    def test_a_difference_is_reported_and_repaired(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
            page = Path(folder) / "starter.md"
            changed = PAGES["starter"].replace("setTimeout(done, 300)", "setTimeout(done, 9000)")
            self.assertNotEqual(changed, PAGES["starter"])
            page.write_text(changed, encoding="utf-8", newline="\n")
            with patch.object(sync_starter, "GUIDE", page):
                self.assertEqual(sync_starter.main(["--check"]), 1)
                self.assertIn("differs", said.getvalue())
                self.assertEqual(page.read_text(encoding="utf-8"), changed)
                self.assertEqual(sync_starter.main([]), 0)
            self.assertEqual(page.read_text(encoding="utf-8"), PAGES["starter"])

    def test_the_sizes_are_right(self):
        def count(*names):
            return sum(len(source(name).splitlines()) for name in names)

        browser = count(*(file.relative_to(STARTER).as_posix() for file in (STARTER / "src/js").rglob("*.js")))
        stated = re.search(r"with (\d+) lines of browser code, (\d+) for build and server and (\d+) for its check", flat(SKILL))
        for real, text in zip((browser, count("build.mjs", "server.mjs", "static.mjs"), count("check.mjs")), stated.groups()):
            self.assertAlmostEqual(real, int(text), delta=5)

    def test_the_rules_are_in_the_code(self):
        update, static, page = source("src/js/update.js"), source("static.mjs"), source("src/index.html")
        self.assertIn("setTimeout(done, 300)", update)
        self.assertIn("this.latest !== build && !this.api.saving", update)
        self.assertNotRegex(re.sub("//.*", "", update), "reload|location")  # The router decides when to load the page.
        self.assertIn('<meta name="webapp-build"', page)
        self.assertNotIn("<style", page)
        self.assertNotRegex(page, r"<script(?![^>]*\bsrc=)")
        self.assertIn("'public, max-age=31536000, immutable' : 'no-cache'", static)
        self.assertIn("sessionStorage", source("src/js/draft.js"))
        self.assertIn("AbortSignal.timeout(10000)", source("src/js/api.js"))
        self.assertIn("const PORT = Number(process.env.PORT || 3000);", source("server.mjs"))
        self.assertIn(".listen(PORT, '127.0.0.1',", source("server.mjs"))  # for this computer only

    def test_file_names_are_plain(self):
        for file in STARTER.rglob("*"):
            if "dist" not in file.parts:
                self.assertRegex(file.name, r"^[a-z0-9.-]+$")


def free_port():
    """From below the ports that the systems hand out themselves: no other program gets this one by chance before the server starts."""
    for port in random.sample(range(20000, 32000), 100):
        with contextlib.suppress(OSError), socket.create_server(("127.0.0.1", port)):
            return port
    raise RuntimeError("no free port")


class Behaviour(unittest.TestCase):
    """The starter app, built and served as the guide says."""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(folder.cleanup)
        cls.app = Path(folder.name) / "app"
        shutil.copytree(STARTER, cls.app, ignore=shutil.ignore_patterns("dist"))
        cls.first = cls.build()
        cls.port = free_port()
        server = subprocess.Popen(["node", "server.mjs"], cwd=cls.app, env={**os.environ, "PORT": str(cls.port)})
        cls.addClassCleanup(server.wait)
        cls.addClassCleanup(server.kill)
        for _ in range(200):
            with contextlib.suppress(OSError):
                socket.create_connection(("127.0.0.1", cls.port), 1).close()
                return
            time.sleep(0.05)
        raise RuntimeError("the starter server does not start")

    @classmethod
    def build(cls):
        subprocess.run(["node", "build.mjs"], cwd=cls.app, check=True, capture_output=True)
        return json.loads((cls.app / "dist/version.json").read_text(encoding="utf-8"))["buildId"]

    def ask(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            connection.request(method, path, body, {key.replace("_", "-"): value for key, value in headers.items()})
            answer = connection.getresponse()
            return answer.status, answer.headers, answer.read()
        finally:
            connection.close()

    def test_its_own_check_passes_and_ends(self):
        """Also with a server that stops at once: then it says so and does not wait for ever."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            broken = Path(folder) / "app"
            shutil.copytree(STARTER, broken, ignore=shutil.ignore_patterns("dist"))
            (broken / "server.mjs").write_text("process.exit(1);\n", encoding="utf-8")
            runs = [subprocess.Popen(["node", "check.mjs"], cwd=app, env={**os.environ, "PORT": str(free_port())}, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, encoding="utf-8") for app in (STARTER, broken)]
            (said, problem), (_, reason) = (run.communicate(timeout=120) for run in runs)
        self.assertEqual((runs[0].returncode, said.strip()), (0, "All checks passed."), problem)
        self.assertEqual(runs[1].returncode, 1)
        self.assertIn("The server does not answer on port", reason)

    def test_pages_are_asked_for_and_not_loaded_twice(self):
        for path in ("/", "/tickets/T-1", "/summary", "/version.json"):
            with self.subTest(path):
                status, headers, body = self.ask("GET", path)
                self.assertEqual((status, headers["Cache-Control"]), (200, "no-cache"))
                self.assertTrue(body)
                again, headers, body = self.ask("GET", path, If_None_Match=headers["ETag"])
                self.assertEqual((again, body), (304, b""))
                self.assertEqual(self.ask("GET", path, If_None_Match='"another"')[0], 200)
        status, headers, _ = self.ask("GET", f"/assets/{self.first}/js/main.js")
        self.assertEqual((status, headers["Cache-Control"]), (200, "public, max-age=31536000, immutable"))

    def test_the_skill_the_table_and_the_server_name_the_same_headers(self):
        """What each group of files gets. "private" is only in the table: no-store alone already keeps every cache out."""
        asked, kept, private = "no-cache", "public, max-age=31536000, immutable", "no-store"
        rule = flat(SKILL).partition("- HTML and `/version.json`: ")[2].partition(" Never change the bytes")[0]
        self.assertEqual(re.findall("`([^`]+)`", rule), [f"Cache-Control: {asked}", "ETag", kept, private])
        rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in section(PAGES["webapp-principles"], "### Headers").splitlines() if line.startswith("|")]
        self.assertEqual(rows[0], ["What", "`Cache-Control`"])
        (page, revalidate), (hashed, immutable), (fixed, like), (personal, secret) = rows[2:]
        self.assertEqual((page, hashed, fixed, personal), ("HTML, `/version.json`, service worker", "Files under an address with a hash or a build ID",
                                                           "Files under a fixed address", "Personal data"))
        self.assertEqual(re.findall("`([^`]+)`", revalidate), [asked, "ETag", "max-age=0, must-revalidate", "ETag"])  # The second pair does the same.
        self.assertEqual(immutable, f"`{kept}`")
        self.assertTrue(like.startswith("Like HTML"), like)
        self.assertEqual(secret, f"`private, {private}`")
        for path, value in {"/": asked, "/tickets/T-1": asked, "/no-such-screen": asked, "/index.html": asked, "/version.json": asked,
                            f"/assets/{self.first}/js/main.js": kept, f"/assets/{self.first}/css/base.css": kept,
                            "/api/tickets": private, "/api/tickets/T-1": private, "/api/summary": private, "/api/none": private}.items():
            with self.subTest(path):
                headers = self.ask("GET", path)[1]
                self.assertEqual(headers["Cache-Control"], value)
                self.assertEqual("ETag" in headers, value != private)

    def test_an_unknown_address_is_404_and_nothing_outside_is_served(self):
        status, headers, body = self.ask("GET", "/no-such-screen")
        self.assertEqual((status, headers["Content-Type"]), (404, "text/html; charset=utf-8"))
        self.assertIn(b"webapp-build", body)  # The app then says that there is no such screen.
        for path in ("/assets/none.js", "/server.mjs", "/../server.mjs", "/..%2fserver.mjs", "/assets/..%2f..%2fserver.mjs", "/assets/../../server.mjs"):
            with self.subTest(path):
                status, headers, body = self.ask("GET", path)
                self.assertEqual((status, body), (404, b"Not found"))
                self.assertEqual(headers["Cache-Control"], "no-store")

    def test_a_strange_address_does_not_stop_the_server(self):
        for path in ("//", "///", "/\\", "//:80", "//[", "*"):
            with self.subTest(path):
                self.assertIn(self.ask("GET", path)[0], (200, 404, 500))
                self.assertEqual(self.ask("GET", "/summary")[0], 200)

    def test_only_a_proper_note_is_saved(self):
        before = self.ask("GET", "/api/tickets/T-1")[2]
        for method, path, body, status in [
            ("PUT", "/api/tickets/T-1/note", json.dumps({"note": "x" * 200_000}), 413), ("PUT", "/api/tickets/T-1/note", "{", 400),
            ("PUT", "/api/tickets/T-1/note", '{"note": 5}', 400), ("PUT", "/api/tickets/T-1/note", "{}", 400), ("PUT", "/api/tickets/T-1/note", "null", 400),
            ("PUT", "/api/tickets/none/note", '{"note": "x"}', 404), ("DELETE", "/api/tickets/T-1", None, 405), ("POST", "/api/tickets/T-1/note", "{}", 405),
        ]:
            with self.subTest(f"{method} {path} {(body or '')[:20]}"):
                answer = self.ask(method, path, body)
                self.assertEqual((answer[0], answer[1]["Content-Type"]), (status, "application/json"))
        self.assertEqual(self.ask("GET", "/api/tickets/T-1")[2], before)
        self.assertEqual(self.ask("PUT", "/api/tickets/T-1/note", '{"note": "a line"}')[0], 200)
        self.assertEqual(json.loads(self.ask("GET", "/api/tickets/T-1")[2])["note"], "a line")
        self.assertEqual(json.loads((self.app / "data/tickets.json").read_text(encoding="utf-8"))[0]["note"], "a line")

    def test_an_error_of_the_server_is_an_answer_too(self):
        folder = self.app / "data"
        away = folder.rename(self.app / "away")
        try:
            status, headers, _ = self.ask("PUT", "/api/tickets/T-2/note", '{"note": "a line"}')
            self.assertEqual((status, headers["Content-Type"]), (500, "application/json"))
        finally:
            away.rename(folder)
        self.assertEqual(self.ask("GET", "/summary")[0], 200)

    def test_every_change_is_a_new_build(self):
        style = self.app / "src/css/base.css"
        original = style.read_bytes()
        try:
            style.write_bytes(original + b"/* changed */\n")
            second = self.build()  # The number in package.json is still the same.
            self.assertNotEqual(second, self.first)
            self.assertTrue((self.app / "dist/assets" / self.first).is_dir())
        finally:
            style.write_bytes(original)
        self.assertEqual(self.build(), self.first)


if __name__ == "__main__":
    unittest.main()

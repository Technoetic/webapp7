"""Act out a deployment in a real browser: one local address, the checked bytes of both builds, a tab that stays."""
from __future__ import annotations

from contextlib import contextmanager, suppress
from dataclasses import replace
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import select
import shutil
import subprocess
import tempfile
import threading
from urllib.parse import unquote, urlsplit

from .policy import (
    MAX_FILE, MIMES, Blocked, Response, connect, documents, json_object, read_page, references, require, valid_path, version_of,
)

HERE = Path(__file__).resolve().parent
BROWSERS = ("auto", "aside", "chrome", "edge", "firefox", "safari")
MISSING = Response(404, {"cache-control": "no-store", "content-type": "text/plain"}, b"Missing")
SLOW = 3.0  # seconds that a late version answer takes
PATIENCE = 10.0  # seconds that a test server may be silent, and that one of its answers may take
# A page may do with its own code what it likes, as frameworks and template engines do. Nothing may leave this computer.
CSP = "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; object-src 'none'; frame-src 'none'; form-action 'self'"
# The policy of the app counts too, but not these parts: they send reports away or ask for HTTPS.
LEFT_OUT = {"report-uri", "report-to", "upgrade-insecure-requests", "block-all-mixed-content"}
HOP = {"connection", "keep-alive", "transfer-encoding", "content-length", "content-security-policy",
       "content-security-policy-report-only", "strict-transport-security", "set-cookie", "date", "server", "alt-svc",
       "report-to", "reporting-endpoints", "nel"}


def allows(source, server):
    """Whether a source in a security policy means this test server. Its path does not matter here."""
    source, parts = source.lower(), urlsplit(server)
    if source in ("*", "http:", "https:"):
        return True
    scheme, _, rest = source.rpartition("://")
    host, _, port = rest.partition("/")[0].partition(":")
    usual = {"http": 80, "https": 443}.get(parts.scheme)
    ports = ("*", str(parts.port)) if parts.port not in (None, usual) else ("*", str(usual), "")
    return (scheme in ("", "http", parts.scheme) and port in ports
            and (host == parts.hostname or (host[:1] == "*" and str(parts.hostname).endswith(host[1:]))))


def own_policy(value, server, control):
    """The security policy of a test server as it reads at the local address: what allows the server allows this address.

    The program in the page asks `control`. It must be able to do that in an app that asks for nothing as well.
    """
    policies = []
    for policy in value.split(","):
        rules = {}
        for rule in filter(None, map(str.split, policy.split(";"))):
            rules.setdefault(rule[0].lower(), rule[1:])  # A browser takes the first of two as well.
        rules = {name: sources for name, sources in rules.items() if name not in LEFT_OUT}
        for name, sources in rules.items():
            if name != "trusted-types":
                paths = [source.rpartition("://")[2].partition("/")[2] for source in sources if allows(source, server)]
                rules[name] = [*sources, *(control[:control.rindex("/") + 1] + path if path else "'self'" for path in dict.fromkeys(paths))]
        asked = rules.get("connect-src", rules.get("default-src"))
        if asked is not None:
            rules["connect-src"] = [source for source in asked if source.lower() != "'none'"] + [control]
        policies.append("; ".join(" ".join([name, *sources]) for name, sources in rules.items()))
    return ", ".join(filter(None, policies))


class Stage:
    """What the local address answers. The browser program switches it."""

    CHOICES = {"build": ("A", "B", "R"), "version": ("ok", "fail", "late"), "page": ("ok", "stale"), "save": ("ok", "hold")}

    def __init__(self, before, after, rollback, snapshots, keeps_cache=False):
        self.origins = dict(zip("ABR", (before["origin"], after["origin"], rollback["origin"])))
        self.files = dict(zip("ABR", snapshots))
        self.assets = {*before["assets"], *after["assets"]} if keeps_cache else ()
        # A page may write the folder [id] of a plan as %5Bid%5D.
        self.plain = {build: {unquote(path): path for path in files} for build, files in self.files.items()}
        self.version, _ = version_of(before)
        self.pages = documents(before)
        self.live = tuple(before["live"])
        self.save = before["save"]
        self.state = {name: values[0] for name, values in self.CHOICES.items()}
        self.log = []
        self.open = 0
        self.over = threading.Event()  # lets go of the requests that still wait
        self.seen = set()
        self.unlisted = set()
        self.lock = threading.Lock()

    def switch(self, state):
        require(isinstance(state, dict) and all(v in self.CHOICES.get(k, ()) for k, v in state.items()), "invalid_switch")
        with self.lock:
            self.state = {**self.state, **state}
            return {"log": [dict(entry) for entry in self.log], "open": self.open}

    def answer(self, handler, method, path):
        entry = {"kind": "other"}
        with self.lock:
            self.log.append(entry)
            self.open += 1
        try:
            return self.find(handler.headers, method, path, entry, self.state)
        finally:
            with self.lock:
                self.open -= 1

    def file(self, build, path, headers):
        """A later run can get the same port, and its browser must not find a file of this run in its cache. A request that goes
        past the cache gets the header of the test server: a worker looks there how long its files may be kept."""
        answer = self.files[build][path]
        if path in self.assets and headers.get("Cache-Control") != "no-cache":
            return replace(answer, headers={**answer.headers, "cache-control": "no-cache"})
        return answer

    def find(self, headers, method, path, entry, state):
        name = path.partition("?")[0]
        if method not in ("GET", "HEAD"):
            if not self.save or path != self.save["request"]:
                return Response(405, MISSING.headers, b"Only the save of the plan is answered")
            entry["kind"] = "save"
            # Nothing is sent on to the test server. The answer comes from the plan.
            while self.state["save"] == "hold" and not self.over.wait(0.05):
                pass
            return Response(200, {"content-type": "application/json", "cache-control": "no-store"},
                            json.dumps(self.save["answer"]).encode("utf-8"))
        files = self.files[state["build"]]
        if name == self.version:  # Many apps ask for /version.json?t=<time>.
            entry["kind"] = "version"
            if state["version"] == "fail":
                return Response(503, MISSING.headers, b"")
            if state["version"] == "late":
                self.over.wait(SLOW)
            return files[name]
        if path in self.pages:
            # Only this is a visit: not a question for the ETag, and not a page that is fetched in advance.
            if method == "GET" and not headers.get("Sec-Purpose", "").startswith("prefetch"):
                entry["kind"] = "page"
            self.seen.add((state["build"], path))
            # A cache on the way may still hold the page of the build before.
            return (self.files["A"] if state["page"] == "stale" else files)[path]
        if path in files:
            return self.file(state["build"], path, headers)
        same = self.plain[state["build"]].get(unquote(name))
        if same and Path(same).suffix in MIMES:  # /assets/app.js?dpl=…
            return self.file(state["build"], same, headers)
        if self.live and path.startswith(self.live):
            return self.forward(self.origins[state["build"]], path, headers)
        if valid_path(name) and len(self.unlisted) < 20:
            self.unlisted.add(name)
        return MISSING

    @staticmethod
    def forward(origin, path, headers):
        """Ask the test server of the current build, without cookies."""
        connection = connect(origin, PATIENCE, PATIENCE)
        try:
            passed = {k: headers[k] for k in ("Accept", "If-None-Match", "RSC", "Next-Url", "X-Requested-With") if k in headers}
            connection.request("GET", path, headers={**passed, "Accept-Encoding": "identity"})
            answer = connection.getresponse()
            if answer.headers.get_content_type() == "text/event-stream":
                return Response(502, MISSING.headers, b"Streams are not passed on")
            body = answer.read(MAX_FILE + 1)
            require(len(body) <= MAX_FILE, "response_too_large")
            return Response(answer.status, {k.lower(): v for k, v in answer.getheaders()}, body, origin)
        except (OSError, http.client.HTTPException, ValueError):
            return Response(502, MISSING.headers, b"The test server does not answer")
        finally:
            connection.close()

    def confirm(self):
        """The browser program cannot have passed without these pages."""
        entry, target = self.pages[:2]
        require({("A", entry), ("B", target), ("B", entry), ("R", entry)} <= self.seen, "missing_network_observations")


@contextmanager
def serve(resolve, control=None):
    """A server on this computer. `resolve(handler, method, path)` answers, `control(json)` switches."""
    token = "/__webapp7_" + secrets.token_hex(16)
    ended = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def log_message(self, *args):
            pass

        def handle(self):
            """Browsers keep connections open. None of them may outlive this server."""
            self.close_connection = False
            with suppress(ConnectionError, TimeoutError):  # The browser has left.
                while not self.close_connection and not ended.is_set():
                    if select.select([self.connection], [], [], 0.1)[0]:
                        self.handle_one_request()

        def reply(self, result):
            self.send_response(result.status)
            for key, value in result.headers.items():
                if key not in HOP:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(result.body)))
            own = own_policy(result.headers.get("content-security-policy", ""), result.origin, origin + token)
            for policy in filter(None, (own, CSP)):  # A browser obeys both.
                self.send_header("Content-Security-Policy", policy)
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(result.body)

        def handle_any(self):
            length = self.headers.get("Content-Length") or "0"
            body = self.rfile.read(int(length)) if length.isdecimal() else b""  # All of it: the next request follows.
            if self.headers.get("Host") != host:
                self.close_connection = True
                return self.reply(MISSING)
            if self.path == token and control and self.command == "POST" and self.headers.get("Origin") == origin:
                try:
                    answer = control(json.loads(body))
                except (ValueError, Blocked):
                    return self.reply(MISSING)
                return self.reply(Response(200, {"cache-control": "no-store", "content-type": "application/json"},
                                           json.dumps(answer).encode("utf-8")))
            self.reply(resolve(self, self.command, self.path))

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = handle_any

    class Server(ThreadingHTTPServer):
        daemon_threads = False  # Closing the server waits for them. A thread that is left over can crash Python at its end.
        request_queue_size = 64  # With the usual 5, Windows refuses connections while the computer is busy.

    with Server(("127.0.0.1", 0), Handler) as server:
        host = "127.0.0.1:" + str(server.server_port)
        origin = "http://" + host
        runner = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        runner.start()
        try:
            yield origin, token
        finally:
            ended.set()
            server.shutdown()
            runner.join()


def scenarios(plan):
    """Checks of one run, in their order. The names are the reasons in the report."""
    names = ["opens", "changes_screen", "version_fails", "version_late"]
    names += ["worker_controls"] if plan["worker"] else []
    names += ["storage_seeded"] if plan["storage"] else []
    names += ["no_forced_reload", "open_tab_updates", "new_tab_updates"]
    names += ["draft_kept"] if plan["draft"] else []
    names += ["save_finishes"] if plan["save"] else []
    names += ["storage_migrated"] if plan["storage"] else []
    names += ["worker_waits", "worker_cleanup"] if plan["worker"] else []
    names += ["open_tab_rolls_back"]
    names += ["storage_preserved"] if plan["storage"] else []
    names += ["worker_rollback"] if plan["worker"] else []
    return names + ["no_reload_loop"]


NEVER_ASKED = {"version_fails", "version_late"}  # An app may learn of a new build in another way.


def answer(output, nonce):
    """What the browser program said about this run."""
    rows = [line for line in output.splitlines() if line.startswith('{"webapp7":')]
    require(len(rows) == 1, "missing_browser_result")
    report = json_object(rows[0].encode("utf-8"))
    require(report.get("webapp7") == nonce, "unexpected_run")
    return report


def consume(output, nonce, expected):
    report = answer(output, nonce)
    if report.get("failed") in expected:
        because = str(report.get("because"))
        # The driver says "timeout" when the browser does not answer it for 30 seconds. That is no answer about the app.
        hung = re.match("(script )?timeout: |connect E|read E|socket hang up", because)
        error = Blocked("browser_timeout" if hung else "browser_" + report["failed"])
        error.details.update({"because": because}, **({"during": report["failed"]} if hung else {}))
        raise error
    require(set(report) == {"webapp7", "passed", "skipped", "failed", "because", "milliseconds"} and report["failed"] is None,
            "incomplete_browser_checks")
    passed, skipped, times = report["passed"], report["skipped"], report["milliseconds"]
    require(isinstance(passed, list) and isinstance(skipped, list) and isinstance(times, dict)
            and all(isinstance(k, str) for k in passed + skipped)
            and set(skipped) <= NEVER_ASKED and sorted(passed + skipped) == sorted(expected)
            and all(type(v) is int for v in times.values()), "incomplete_browser_checks")
    return passed, skipped, times


def choose(browser):
    if browser != "auto":
        return browser
    return "aside" if shutil.which("aside") else "chrome"


def run_browser(browser, config, expected):
    """Run browser.js in Aside, or through the WebDriver of another browser."""
    program = (HERE / "browser.js").read_text(encoding="utf-8").replace(
        "__CONFIG__", json.dumps(config, ensure_ascii=True, separators=(",", ":")))
    require(len(program) < 30000, "browser_plan_too_large")
    name = "aside" if browser == "aside" else "node"
    executable = shutil.which(name)
    # A wrapper script would pass the program through a shell.
    require(executable and Path(executable).suffix.lower() not in {".cmd", ".bat"}, name + "_required")
    with tempfile.TemporaryDirectory() as folder:
        if browser == "aside":
            command, limit = [executable, "repl", program], 115
        else:
            file = Path(folder) / "program.js"
            file.write_text(program, encoding="utf-8")
            command, limit = [executable, str(HERE / "webdriver.mjs"), browser, str(file)], 180
        try:
            done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=limit, check=False)
        except subprocess.TimeoutExpired as error:
            raise Blocked("browser_timeout") from error
    output = done.stdout.decode("utf-8", "replace")
    if done.returncode:
        error = Blocked("browser_unavailable")
        error.details["message"] = " ".join(done.stderr.decode("utf-8", "replace").split())[-300:]
        with suppress(Blocked):  # A page that reloads without an end can also bring the driver down.
            error.details["during"] = answer(output, config["nonce"]).get("failed")
        raise error
    return consume(output, config["nonce"], expected)


def rehearse(before, after, rollback, snapshots, browser="auto", demo=False):
    browser = choose(browser)
    stage = Stage(before, after, rollback, snapshots, keeps_cache=browser == "aside")
    pages = documents(before)
    named = [set().union(*(references(files[path], path) for path in pages)) for files in snapshots[:2]]
    only = [sorted(named[0] - named[1])[:20], sorted(named[1] - named[0])[:20]]
    marked = all(read_page(files[path], path).ids for files in snapshots[:2] for path in pages)
    require(marked or all(only), "build_not_recognisable")
    worker = before["worker"] or {"path": None, "cachePrefix": None}
    try:
        with serve(stage.answer, stage.switch) as (origin, token):
            config = {"base": origin, "control": token, "nonce": secrets.token_hex(12), "late": int(SLOW * 1000),
                      "entry": before["entry"], "target": before["target"], "a": before["build"], "b": after["build"],
                      "onlyA": only[0], "onlyB": only[1], "draft": before["draft"],
                      "save": before["save"] and {k: before["save"][k] for k in ("button", "request")}, "storage": before["storage"],
                      "worker": worker["path"], "prefix": worker["cachePrefix"],
                      "demo": demo and browser == "aside"}  # The others begin with an empty profile, and cleaning can meet a worker that is being installed.
            try:
                passed, skipped, times = run_browser(browser, config, scenarios(before))
            finally:
                stage.over.set()
            stage.confirm()
    except Blocked as error:
        error.details = {**error.details, "browser": browser, "unlisted": sorted(stage.unlisted)}
        raise
    return {"browser": browser, "checks": passed, "notCovered": skipped, "milliseconds": times,
            "unlisted": sorted(stage.unlisted)}

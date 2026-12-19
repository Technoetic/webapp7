"""Loopback rehearsal with in-memory copies of explicitly selected public previews."""
from __future__ import annotations

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .policy import Blocked, Response, json_object, require

MISSING = Response(404, {"cache-control": "no-store", "content-type": "text/plain"}, b"Missing")
CSP = ("default-src 'self'; connect-src 'self'; img-src 'self' data:; "
       "object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'")


@contextmanager
def serve(resolve, change=None):
    token = "/__webapp7_" + secrets.token_hex(16)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, result):
            self.send_response(result.status)
            for key, value in result.headers.items():
                if key in {"cache-control", "content-type", "etag", "age"}:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(result.body)))
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            try:
                self.wfile.write(result.body)
            except (ConnectionError, TimeoutError):
                pass  # Browser cancellation during navigation.

        def do_GET(self):
            if self.headers.get("Host") != host:
                self.send(MISSING)
                return
            self.send(resolve(self.path))

        def do_POST(self):
            if (not change or self.headers.get("Host") != host or self.headers.get("Origin") != origin
                    or self.path != token or self.headers.get("Content-Length") != "1"):
                self.send(MISSING)
                return
            phase = self.rfile.read(1).decode("ascii", "ignore")
            if phase not in ("A", "B", "F", "L", "S"):
                self.send(MISSING)
                return
            change(phase)
            self.send(Response(204, {"cache-control": "no-store"}, b""))

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        host = "127.0.0.1:" + str(server.server_port)
        origin = "http://" + host
        runner = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        runner.start()
        try:
            yield origin, token
        finally:
            server.shutdown()
            runner.join()


class Playback:
    def __init__(self, plans, snapshots):
        self.before, self.after = plans
        self.a, self.b = snapshots[:2]
        self.rollback = snapshots[2] if len(snapshots) == 3 else self.a
        self.phase = "A"
        self.switches = []
        self.seen = set()
        self.requests = []

    def switch(self, phase):
        self.phase = phase
        self.switches.append(phase)

    def read(self, path):
        phase = self.phase
        self.seen.add((phase, path))
        self.requests.append((len(self.switches), path))
        if path == self.before["version"]:
            if phase == "F":
                return Response(503, {"cache-control": "no-store"}, b"")
            if phase == "L":
                time.sleep(0.4)
            return (self.rollback if self.switches else self.a)[path] if phase == "A" else self.b[path]
        if phase in ("B", "L"):
            return self.b.get(path, MISSING)
        # Never invent retention. Only a supplied rollback preview can prove
        # availability of all B assets after the server changes back to A.
        if phase in ("S", "A") and self.switches:
            return self.rollback.get(path, MISSING)
        return self.a.get(path, MISSING)

    def check(self):
        needed = {("A", self.before["entry"]), ("B", self.before["target"]), ("B", self.before["entry"])}
        phases = ["F", "B", "L", "B", "A", "S", "A"] if self.before["draft"] else ["F", "B", "A", "S", "A"]
        needed.update((phase, self.before["version"]) for phase in set(phases))
        require(needed <= self.seen and self.switches == phases, "missing_network_observations")
        on_b = len(phases) - 3
        rollback = on_b + 1
        required = {(0, self.before["entry"]), (on_b, self.after["target"]),
                    (on_b, self.after["entry"]), (rollback, self.before["entry"])}
        required.update((index, self.before["version"]) for index in range(1, len(phases)))
        require(required <= set(self.requests), "missing_network_observations")
        if self.before["api"]:
            path = self.before["api"]["path"]
            require(all((stage, path) in self.requests for stage in (0, on_b, rollback)),
                    "missing_api_observations")


def scenarios(plan):
    names = ["loaded_a", "version_failure", "new_tab_b", "open_tab_b", "old_asset_available",
             "rollback_a", "loop_stopped"]
    if plan["draft"]:
        names += ["draft_protected", "draft_released", "saving_protected", "late_edit_protected"]
    if plan["worker"]:
        names += ["worker_controls", "worker_waits", "worker_cleanup", "worker_rollback"]
    if plan["storage"]:
        names += ["storage_migrated", "downgrade_protected"]
    return names


def consume(output, nonce, expected):
    rows = [line for line in output.splitlines() if line.startswith('{"webapp7":')]
    require(len(rows) == 1, "missing_browser_result")
    report = json_object(rows[0].encode("utf-8"))
    require(report.get("webapp7") == nonce, "unexpected_run")
    actual = report.get("passed")
    require(isinstance(actual, list) and all(isinstance(k, str) for k in actual), "invalid_browser_result")
    failed = report.get("failed")
    if failed in expected:
        raise Blocked("browser_" + failed)
    require(set(report) == {"webapp7", "passed", "failed"} and failed is None
            and sorted(actual) == sorted(expected),
            "incomplete_browser_checks")
    return actual


def run_aside(config, expected):
    executable = shutil.which("aside")
    require(executable and Path(executable).suffix.lower() not in {".cmd", ".bat"}, "aside_required")
    script = Path(__file__).with_name("browser.js").read_text(encoding="utf-8")
    # Use a single argument with no shell. Do not place source, response bodies,
    # credentials or preview origins in the script.
    program = script.replace("__CONFIG__", json.dumps(config, ensure_ascii=True, separators=(",", ":")))
    require(len(program) < 30000, "browser_plan_too_large")
    try:
        proc = subprocess.run([executable, "repl", program], stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=115, check=False)
    except subprocess.TimeoutExpired as error:
        raise Blocked("browser_timeout") from error
    require(proc.returncode == 0, "browser_unavailable")
    return consume(proc.stdout.decode("utf-8", "replace"), config["nonce"], expected)


def rehearse(before, after, snapshots, *, demo=False):
    playback = Playback((before, after), snapshots)
    expected = scenarios(before)
    with serve(playback.read, playback.switch) as (origin, token):
        config = {"base": origin, "phase": token, "nonce": secrets.token_hex(12),
                  "entry": before["entry"], "target": before["target"],
                  "a": before["build"], "b": after["build"], "demo": demo, "draft": before["draft"],
                  "apiA": (before["api"] or {}).get("apiVersion"), "apiB": (after["api"] or {}).get("apiVersion"),
                  "worker": (before["worker"] or {}).get("path"),
                  "prefix": (before["worker"] or {}).get("cachePrefix"),
                  "storage": before["storage"], "oldAsset": next(iter(before["assets"])),
                  "oldDigest": next(iter(before["assets"].values()))}
        passed = run_aside(config, expected)
        playback.check()
    return passed

"""The local server of the rehearsal and the command line. Only a complete run of `verify` may allow a release."""
import contextlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import itertools
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from cachekit import demo, gate, rehearsal
from cachekit.policy import Blocked, Response

ROOT = Path(__file__).resolve().parents[1]
TIMES = {"usual": 50, "versionFails": 50, "versionLate": 320, "update": 60, "rollback": 60}


def cli(*arguments):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = gate.main([str(a) for a in arguments])
    return code, json.loads(out.getvalue())


def ask(origin, path, method="GET", body=None, **headers):
    """A request with exactly these headers."""
    connection = http.client.HTTPConnection(origin.removeprefix("http://"), timeout=10)
    try:
        connection.request(method, path, body, {key.replace("_", "-"): value for key, value in headers.items()})
        answer = connection.getresponse()
        return answer.status, {k.lower(): v for k, v in answer.getheaders()}, answer.read()
    finally:
        connection.close()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.a, self.first = demo.preview("A", True)
        self.b, self.second = demo.preview("B", True)
        self.second.update({path: self.first[path] for path in self.a["assets"]})
        self.back = {**self.first, **{path: self.second[path] for path in self.b["assets"]}}
        self.names = rehearsal.scenarios(self.a)

    def blocked(self, code, run, *args, **options):
        with self.assertRaises(Blocked) as caught:
            run(*args, **options)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def stage(self, **origins):
        plans = [{**plan, "origin": origins.get(name, "http://127.0.0.1:1")} for name, plan in zip("ABR", (self.a, self.b, self.a))]
        return rehearsal.Stage(*plans, (self.first, self.second, self.back))


class Server(Fixture):
    """The browser meets both builds at one address."""

    def test_the_build_is_switched_without_a_new_address(self):
        stage = self.stage()
        with rehearsal.serve(stage.answer, stage.switch) as (origin, _):
            for state, build in [("A", b'"A"'), ("B", b'"B"'), ("R", b'"A"')]:
                stage.switch({"build": state})
                self.assertIn(b"content=" + build, ask(origin, "/")[2])
                self.assertIn(b"content=" + build, ask(origin, "/orders")[2])
                self.assertEqual(json.loads(ask(origin, "/version.json")[2]), {"buildId": build.decode().strip('"')})
            stage.switch({"build": "B", "page": "stale"})  # the old page together with the new version file
            self.assertIn(b'content="A"', ask(origin, "/")[2])
            self.assertEqual(json.loads(ask(origin, "/version.json")[2]), {"buildId": "B"})
            self.assertEqual(ask(origin, "/assets/A/app.mjs?dpl=1")[2], self.first["/assets/A/app.mjs"].body)
            self.assertEqual(ask(origin, "/orders?x=1")[0], 404)
            self.assertEqual(ask(origin, "/favicon.ico")[0], 404)
        self.assertEqual(stage.unlisted, {"/orders", "/favicon.ico"})
        self.assertEqual([e["kind"] for e in stage.log[:3]], ["page", "page", "version"])
        self.assertEqual(stage.open, 0)

    def test_only_a_visit_counts_as_a_page_load(self):
        """Not a question for the ETag, and not a page that the browser fetches in advance. A service worker visits too."""
        stage = self.stage()
        with rehearsal.serve(stage.answer, stage.switch) as (origin, _):
            connection = http.client.HTTPConnection(origin[7:], timeout=10)
            self.addCleanup(connection.close)
            for method, headers in [("HEAD", {}), ("GET", {"Sec-Purpose": "prefetch;prerender"}), ("GET", {"Sec-Fetch-Dest": "empty"})]:
                connection.request(method, "/", headers=headers)
                answer = connection.getresponse()
                self.assertEqual((answer.status, answer.headers["ETag"]), (200, self.first["/"].headers["etag"]))
                self.assertEqual(answer.read(), b"" if method == "HEAD" else self.first["/"].body)
            self.assertEqual(ask(origin, "/api/orders?q=1", "HEAD")[0], 502)  # to the test server, and there is none
        self.assertEqual([e["kind"] for e in stage.log], ["other", "other", "page", "other"])

    def test_the_answer_to_head_is_only_a_header(self):
        """A body after it would be taken for the next answer. `http.client` hides one, so this reads what is sent."""
        with rehearsal.serve(self.stage().answer) as (origin, _):
            host = origin.removeprefix("http://")
            with socket.create_connection(host.split(":"), timeout=10) as connection:
                connection.sendall(f"HEAD / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                sent = b"".join(iter(lambda: connection.recv(65536), b""))
            self.assertTrue(sent.startswith(b"HTTP/1.1 200 "), sent)
            self.assertEqual(sent.partition(b"\r\n\r\n")[2], b"")

    def test_an_address_may_be_written_in_two_ways(self):
        name = "/assets/A/[id]/page.js"
        self.first[name] = demo.reply("1", "text/javascript", demo.ASSET)
        stage = self.stage()
        with rehearsal.serve(stage.answer, stage.switch) as (origin, _):
            for written in (name, "/assets/A/%5Bid%5D/page.js", "/assets/A/%5bid%5d/page.js?dpl=1"):
                self.assertEqual(ask(origin, written)[::2], (200, b"1"), written)
            self.assertEqual(ask(origin, "/assets/A/%5Bno%5D/page.js")[0], 404)

    def test_only_known_switches_are_accepted(self):
        stage = self.stage()
        for state in ([], {"build": "C"}, {"other": "ok"}, {"save": None}):
            with self.subTest(state=state):
                self.blocked("invalid_switch", stage.switch, state)
        self.assertEqual(stage.switch({}), {"log": [], "open": 0})
        self.assertEqual(stage.state, {"build": "A", "version": "ok", "page": "ok", "save": "ok"})

    def test_the_version_file_fails_or_is_late(self):
        """Many apps write the time behind its address, to get past caches."""
        for address in ("/version.json", "/version.json?t=1798000000000"):
            stage = self.stage()
            with self.subTest(address), rehearsal.serve(stage.answer, stage.switch) as (origin, _), patch.object(stage.over, "wait") as wait:
                for build in "ABR":
                    stage.switch({"build": build})
                    self.assertEqual(json.loads(ask(origin, address)[2]), {"buildId": "A" if build == "R" else build})
                stage.switch({"version": "fail"})
                self.assertEqual(ask(origin, address)[0], 503)
                stage.switch({"version": "late"})
                self.assertEqual(ask(origin, "/orders")[0], 200)
                wait.assert_not_called()
                self.assertEqual(ask(origin, address)[0], 200)
                wait.assert_called_once_with(3.0)
                self.assertEqual(ask(origin, address.replace(".json", ".jsonx"))[0], 404)
                self.assertEqual([e["kind"] for e in stage.log], ["version"] * 4 + ["page", "version", "other"])
                self.assertEqual(stage.unlisted, {"/version.jsonx"})

    def test_a_save_is_answered_from_the_plan_and_nothing_is_written(self):
        self.a["save"] = {"button": "button", "request": "/api/note", "answer": {"id": 7}}
        stage = self.stage()
        with rehearsal.serve(stage.answer, stage.switch) as (origin, _):
            self.assertEqual(ask(origin, "/api/note", "PUT", b"x")[::2], (200, b'{"id": 7}'))
            connection = http.client.HTTPConnection(origin[7:], timeout=10)
            self.addCleanup(connection.close)
            for method, path, body in [("PUT", "/api/note", b"x" * 3_000_000), ("GET", "/", None)]:  # A large save does not spoil what follows.
                connection.request(method, path, body)
                answer = connection.getresponse()
                self.assertEqual((answer.status, bool(answer.read())), (200, True))
            for method, path in [("PUT", "/api/other"), ("POST", "/"), ("DELETE", "/api/orders")]:
                self.assertEqual(ask(origin, path, method, b"x")[0], 405)
            stage.switch({"save": "hold"})
            answers = []
            waiting = threading.Thread(target=lambda: answers.append(ask(origin, "/api/note", "PUT", b"x")[0]))
            waiting.start()
            for _ in range(600):  # until the request has arrived
                if stage.open:
                    break
                time.sleep(0.05)
            time.sleep(0.2)
            self.assertEqual((answers, stage.open), ([], 1))
            stage.switch({"save": "ok"})
            waiting.join(30)
            self.assertEqual(answers, [200])
            stage.switch({"save": "hold"})
            stage.over.set()  # the end of a run lets go of everything
            self.assertEqual(ask(origin, "/api/note", "PUT", b"x")[0], 200)
        self.assertEqual([e["kind"] for e in stage.log], ["save", "save", "page", "other", "other", "other", "save", "save"])
        self.a["save"] = None
        self.assertEqual(self.stage().answer(type("Request", (), {"headers": {}}), "PUT", "/api/note").status, 405)

    def test_no_thread_is_left_over(self):
        """A browser keeps connections open, also in the middle of an answer. Python can crash if such a thread outlives the program."""
        stage = self.stage()
        before = threading.active_count()
        idle = []
        with rehearsal.serve(stage.answer, stage.switch) as (origin, _):
            stage.switch({"version": "late"})
            for path in ("/", "/version.json"):
                connection = socket.create_connection(("127.0.0.1", int(origin.rpartition(":")[2])))
                connection.sendall(f"GET {path} HTTP/1.1\r\nHost: {origin[7:]}\r\n\r\n".encode())
                idle.append(connection)
            for _ in range(600):
                if len(stage.log) == 2 and stage.open == 1:
                    break
                time.sleep(0.05)
            started = time.monotonic()
            stage.over.set()
        self.assertLess(time.monotonic() - started, 2.5)
        self.assertEqual(threading.active_count(), before)
        for connection in idle:
            connection.close()

    def test_live_requests_go_to_the_server_of_the_build_without_cookies(self):
        seen = []

        def api(name):
            def answer(handler, method, path):
                seen.append((name, path, dict(handler.headers)))
                return Response(200, {"content-type": "application/json", "set-cookie": "a=b", "x-api": name}, name.encode())
            return answer

        with rehearsal.serve(api("A")) as (one, _), rehearsal.serve(api("B")) as (two, _), rehearsal.serve(api("R")) as (three, _):
            stage = self.stage(A=one, B=two, R=three)
            with rehearsal.serve(stage.answer, stage.switch) as (origin, _):
                for build in "ABR":
                    stage.switch({"build": build})
                    status, headers, body = ask(origin, "/api/orders?q=1", Cookie="secret=1", Authorization="Bearer secret", Accept="application/json")
                    self.assertEqual((status, body, headers["x-api"]), (200, build.encode(), build))
                    self.assertNotIn("set-cookie", headers)
        self.assertEqual([(name, path) for name, path, _ in seen], [(build, "/api/orders?q=1") for build in "ABR"])
        for _, _, headers in seen:
            self.assertEqual(headers["Accept"], "application/json")
            self.assertNotIn("secret", str(headers))
        self.assertEqual(self.stage().answer(type("Request", (), {"headers": {}}), "GET", "/api/orders?q=1").status, 502)

    def test_no_answer_of_a_test_server_is_endless(self):
        """The end of a run waits for all answers. So a stream is refused, and everything else has to end in time."""
        def chunk(part):
            return b"%x\r\n%s\r\n" % (len(part), part)

        large, silent = b"x" * 3_000_000, (502, b"The test server does not answer")
        answers = {  # address: headers, parts, what the browser gets
            "/api/events": ("Content-Type: text/event-stream; charset=utf-8\r\nConnection: close", itertools.repeat(b"data: 1\n\n", 100), (502, b"Streams are not passed on")),
            "/api/lines": ("Content-Type: application/x-ndjson\r\nConnection: close", itertools.repeat(b"{}\n", 100), silent),
            "/api/too-large": ("Content-Length: 8400000", [b"x" * 8_400_000], silent),
            "/api/cut": ("Transfer-Encoding: chunked\r\nConnection: close", [chunk(b"one"), b"9\r\ntwo"], silent),
            "/api/parts": ("Transfer-Encoding: chunked", [chunk(b"one"), chunk(b"two"), b"0\r\n\r\n"], (200, b"onetwo")),
            "/api/large": ("Content-Length: 3000000", [large], (200, large)),
            "/api/old": ("Connection: close", [b"one", b"two"], (200, b"onetwo")),
            "/api/header": (None, itertools.repeat(b"X-Slow: yes\r\n", 60), silent),
        }

        class Live(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"  # The connection stays open, also after a complete answer.

            def log_message(self, *args):
                pass

            def do_GET(self):
                headers, parts, _ = answers[self.path]
                self.close_connection = "close" in (headers or "close")
                with contextlib.suppress(OSError):  # The other side has seen enough.
                    self.wfile.write(b"HTTP/1.1 200 OK\r\n" + (f"{headers}\r\n\r\n".encode() if headers else b""))
                    for part in parts:
                        self.wfile.write(part)
                        time.sleep(0.05)

        class Servers(ThreadingHTTPServer):
            daemon_threads = False  # Leaving the block waits for their answers. Another test counts threads.

        with Servers(("127.0.0.1", 0), Live) as live, patch.object(rehearsal, "PATIENCE", 1.5):
            threading.Thread(target=live.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            stage = self.stage(A=f"http://127.0.0.1:{live.server_port}")
            with rehearsal.serve(stage.answer, stage.switch) as (origin, _):
                for address, (_, _, wanted) in answers.items():
                    with self.subTest(address):
                        self.assertEqual(ask(origin, address)[::2], wanted)
            live.shutdown()

    def test_nothing_leaves_this_computer_and_strangers_get_no_answer(self):
        stage = self.stage()
        with rehearsal.serve(stage.answer, stage.switch) as (origin, token):
            headers = ask(origin, "/")[1]
            policy = headers["content-security-policy"]
            self.assertTrue(policy.startswith("default-src 'self' 'unsafe-inline' 'unsafe-eval' "))  # what frameworks and templates need
            self.assertNotIn("http", policy)
            self.assertNotIn("*", policy)
            self.assertEqual(headers["referrer-policy"], "no-referrer")
            self.assertEqual(headers["etag"], self.first["/"].headers["etag"])
            self.assertEqual(ask(origin, "/", Host="example.invalid")[0], 404)
            state = json.dumps({"build": "B"})
            for method, options in [("POST", {}), ("POST", {"Origin": "https://example.invalid"}), ("GET", {"Origin": origin})]:
                self.assertNotEqual(ask(origin, token, method, state, **options)[0], 200)
            self.assertEqual(ask(origin, token, "POST", "{", Origin=origin)[0], 404)
            self.assertEqual(ask(origin, token, "POST", '{"build": "C"}', Origin=origin)[0], 404)
            self.assertEqual(stage.state["build"], "A")
            self.assertEqual(ask(origin, token, "POST", state, Origin=origin)[0], 200)
            self.assertEqual(stage.state["build"], "B")
            with rehearsal.serve(stage.answer, stage.switch) as (_, other):
                self.assertNotEqual(token, other)

    def test_the_security_policy_of_the_app_counts_as_well(self):
        """A build whose policy forbids its own scripts shows an empty page. The browser has to meet that policy here too."""
        server, ask_here = "https://app.example.com", " http://127.0.0.1:1/control"
        for sent, read in [
            ("default-src 'self'", "default-src 'self'; connect-src 'self'" + ask_here),
            ("default-src 'none'; script-src 'nonce-aB+/=' 'strict-dynamic'", "default-src 'none'; script-src 'nonce-aB+/=' 'strict-dynamic'; connect-src" + ask_here),
            ("Script-Src https://APP.example.com/;script-src *", "script-src https://APP.example.com/ 'self'"),
            ("script-src https://app.example.com/js/ app.example.com/a.js; img-src app.example.com https://app.example.com/i/",  # only these paths
             "script-src https://app.example.com/js/ app.example.com/a.js http://127.0.0.1:1/js/ http://127.0.0.1:1/a.js; "
             "img-src app.example.com https://app.example.com/i/ 'self' http://127.0.0.1:1/i/"),
            ("connect-src 'none'; img-src data:", "connect-src" + ask_here + "; img-src data:"),
            ("script-src https://cdn.example.com", "script-src https://cdn.example.com"),
            ("default-src 'self', default-src https:; form-action app.example.com:443",  # two policies, for example of the app and of nginx
             f"default-src 'self'; connect-src 'self'{ask_here}, default-src https: 'self'; form-action app.example.com:443 'self'; connect-src https: 'self'{ask_here}"),
            ("img-src 'self'; report-uri /csp; report-to csp; upgrade-insecure-requests; block-all-mixed-content", "img-src 'self'"),
            ("trusted-types *; require-trusted-types-for 'script'; sandbox allow-scripts", "trusted-types *; require-trusted-types-for 'script'; sandbox allow-scripts"),
            ("upgrade-insecure-requests;", ""), ("", ""),
        ]:
            with self.subTest(sent):
                self.assertEqual(rehearsal.own_policy(sent, server, ask_here.strip()), read)
        yes = ["*", "https:", "http:", "https://app.example.com", "https://app.example.com:443/x", "http://app.example.com", "*.example.com", "https://*:*"]
        no = ["'self'", "'none'", "data:", "app.example.com:8443", "https://example.com", "*.app.example.com", "wss://app.example.com", "https://app.example.com.net"]
        self.assertEqual([source for source in yes + no if rehearsal.allows(source, server)], yes)
        local = "http://127.0.0.1:4101"
        self.assertEqual([s for s in (local, "127.0.0.1:*", "127.0.0.1", "http://127.0.0.1:4102", "https://127.0.0.1:4101") if rehearsal.allows(s, local)],
                         [local, "127.0.0.1:*"])

    def test_the_browser_gets_both_policies_and_sends_no_reports_away(self):
        sent = {"content-security-policy": "script-src 'none'; connect-src http://127.0.0.1:7", "content-security-policy-report-only": "default-src 'none'",
                "report-to": "{}", "reporting-endpoints": 'default="https://example.invalid/"', "nel": "{}"}
        self.first["/"] = Response(200, {**self.first["/"].headers, **sent}, self.first["/"].body, "http://127.0.0.1:7")
        stage = self.stage()
        with rehearsal.serve(stage.answer, stage.switch) as (origin, token):
            connection = http.client.HTTPConnection(origin.removeprefix("http://"), timeout=10)
            self.addCleanup(connection.close)
            connection.request("GET", "/")
            headers = connection.getresponse().headers
            self.assertEqual(headers.get_all("Content-Security-Policy"),
                             [f"script-src 'none'; connect-src http://127.0.0.1:7 'self' {origin}{token}", rehearsal.CSP])
            self.assertFalse(set(sent) - {"content-security-policy"} & {name.lower() for name in headers})

    def test_a_browser_that_keeps_its_cache_asks_for_every_file_of_a_run(self):
        """Aside keeps its profile. At the same port a later run would get the scripts of this one from there."""
        snapshots = (self.first, self.second, self.back)
        for keeps in (True, False):
            stage = rehearsal.Stage(self.a, self.b, self.a, snapshots, keeps)
            for build, files in zip("ABR", snapshots):
                stage.switch({"build": build})
                for path, sent in files.items():
                    lifetime = sent.headers["cache-control"]
                    for name in (path, path + "?dpl=1") if lifetime == demo.ASSET else (path,):
                        for headers in ({}, {"Cache-Control": "no-cache"}):  # The second is how a worker asks: past the cache.
                            answer = stage.answer(type("Request", (), {"headers": headers}), "GET", name)
                            wanted = "no-cache" if keeps and not headers and lifetime == demo.ASSET else lifetime
                            self.assertEqual((answer.headers["cache-control"], answer.body), (wanted, sent.body), (keeps, build, name, headers))

    def test_a_run_counts_only_if_the_browser_asked_for_the_pages(self):
        stage = self.stage()
        needed = [("A", "/"), ("B", "/orders"), ("B", "/"), ("R", "/")]
        for build, path in needed:
            self.blocked("missing_network_observations", stage.confirm)
            stage.switch({"build": build})
            stage.answer(type("Request", (), {"headers": {}}), "GET", path)
        stage.confirm()


class Browser(Fixture):
    """What is accepted as the answer of the browser program."""

    def row(self, **change):
        return json.dumps({"webapp7": "run", "passed": self.names, "skipped": [], "failed": None, "because": None, "milliseconds": TIMES, **change})

    def test_the_checks_follow_the_plan(self):
        for worker, draft, save, storage, count in [(1, 1, 1, 1, 18), (0, 1, 1, 1, 14), (0, 1, 1, 0, 11), (0, 1, 0, 0, 10), (0, 0, 0, 0, 9)]:
            plan = {**self.a, "worker": worker and self.a["worker"], "draft": draft and self.a["draft"], "save": save and self.a["save"],
                    "storage": self.a["storage"] if storage else []}
            names = rehearsal.scenarios(plan)
            self.assertEqual((len(names), len(set(names))), (count, count))
            self.assertEqual(names[:4], ["opens", "changes_screen", "version_fails", "version_late"])
            self.assertEqual(names[-1], "no_reload_loop")
            for name, wanted in [("worker_waits", worker), ("draft_kept", draft), ("save_finishes", save), ("storage_preserved", storage),
                                 ("open_tab_updates", 1), ("no_forced_reload", 1), ("new_tab_updates", 1), ("open_tab_rolls_back", 1)]:
                self.assertEqual(name in names, bool(wanted), name)
        program = (ROOT / "cachekit/browser.js").read_text(encoding="utf-8")
        for name in self.names:
            self.assertEqual(program.count("check('" + name + "'"), 1, name)

    def test_one_complete_answer_of_this_run_is_needed(self):
        def check(output):
            return rehearsal.consume(output, "run", self.names)

        self.assertEqual(check("other output\n" + self.row() + "\n"), (self.names, [], TIMES))
        late = [n for n in self.names if n not in ("version_fails", "version_late")]
        self.assertEqual(check(self.row(passed=late, skipped=["version_fails", "version_late"]))[1], ["version_fails", "version_late"])
        for output, code in [
            ("", "missing_browser_result"), (self.row() + "\n" + self.row(), "missing_browser_result"), (self.row(webapp7="old"), "unexpected_run"),
            (self.row(failed="worker_waits"), "browser_worker_waits"), (self.row(failed="unknown"), "incomplete_browser_checks"),
            (self.row(failed=False), "incomplete_browser_checks"), (self.row(extra=1), "incomplete_browser_checks"),
            (self.row(passed=self.names[:-1]), "incomplete_browser_checks"), (self.row(passed=self.names * 2), "incomplete_browser_checks"),
            (self.row(passed=[1]), "incomplete_browser_checks"), (self.row(passed=None), "incomplete_browser_checks"),
            (self.row(passed=self.names[1:], skipped=self.names[:1]), "incomplete_browser_checks"), (self.row(milliseconds={"usual": "1"}), "incomplete_browser_checks"),
            (self.row(milliseconds=[]), "incomplete_browser_checks"), (self.row().replace('"failed": null, ', ""), "incomplete_browser_checks"),
            (self.row().replace('"failed": null', '"failed": "opens", "failed": null'), "duplicate_json_key"),
        ]:
            with self.subTest(code=code, output=output[-80:]):
                self.blocked(code, check, output)
        error = self.blocked("browser_opens", check, self.row(failed="opens", because="build A does not appear at /"))
        self.assertEqual(error.details, {"because": "build A does not appear at /"})
        for hang in ("timeout: Timed out receiving message from renderer", "script timeout: 30 s", "connect ECONNREFUSED 127.0.0.1:9515", "read ECONNRESET", "socket hang up"):
            error = self.blocked("browser_timeout", check, self.row(failed="opens", because=hang))  # The browser hangs, not the app.
            self.assertEqual(error.details, {"because": hang, "during": "opens"})
        self.blocked("browser_opens", check, self.row(failed="opens", because="there was no timeout: the page is empty"))

    def test_programs_are_started_without_a_shell(self):
        config = {"nonce": "run"}
        good = subprocess.CompletedProcess([], 0, self.row().encode())
        for browser, name in [("aside", "aside"), ("firefox", "node")]:
            for executable in [None, "C:/tools/" + name + ".cmd", name + ".BAT"]:
                with patch.object(rehearsal.shutil, "which", return_value=executable):
                    self.blocked(name + "_required", rehearsal.run_browser, browser, config, self.names)
            with patch.object(rehearsal.shutil, "which", return_value=name), patch.object(rehearsal.subprocess, "run", return_value=good) as run:
                self.assertEqual(rehearsal.run_browser(browser, config, self.names), (self.names, [], TIMES))
                command, options = run.call_args.args[0], run.call_args.kwargs
                self.assertEqual(command[:2] if browser == "aside" else command[2:3], ["aside", "repl"] if browser == "aside" else ["firefox"])
                self.assertNotIn("shell", options)
                for output, details in [(b"", {}), (self.row(failed="opens").encode(), {"during": "opens"})]:
                    run.return_value = subprocess.CompletedProcess([], 1, output, b"The driver\r\n has stopped\n")
                    error = self.blocked("browser_unavailable", rehearsal.run_browser, browser, config, self.names)
                    self.assertEqual(error.details, {"message": "The driver has stopped", **details})
                run.side_effect = subprocess.TimeoutExpired(name, 1)
                self.blocked("browser_timeout", rehearsal.run_browser, browser, config, self.names)
        with patch.object(rehearsal.shutil, "which", return_value="aside"):
            self.assertEqual(rehearsal.choose("auto"), "aside")
            self.blocked("browser_plan_too_large", rehearsal.run_browser, "aside", {"nonce": "x" * 30000}, self.names)
        with patch.object(rehearsal.shutil, "which", return_value=None):
            self.assertEqual((rehearsal.choose("auto"), rehearsal.choose("firefox")), ("chrome", "firefox"))

    def test_a_missing_driver_is_named(self):
        with tempfile.TemporaryDirectory() as folder:  # There is no driver in it.
            done = subprocess.run(["node", str(ROOT / "cachekit/webdriver.mjs"), "chrome", str(Path(folder) / "program.js")],
                                  env={**os.environ, "CHROMEWEBDRIVER": folder}, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr.strip()), (1, "chromedriver does not start. Is it installed and on PATH?"))

    def test_a_made_up_success_is_not_enough(self):
        plans = [{**plan, "origin": "http://127.0.0.1:1"} for plan in (self.a, self.b, self.a)]
        with patch.object(rehearsal, "run_browser", return_value=(self.names, [], TIMES)):
            error = self.blocked("missing_network_observations", rehearsal.rehearse, *plans, (self.first, self.second, self.back), "chrome")
        self.assertEqual(error.details, {"browser": "chrome", "unlisted": []})

    def test_the_program_learns_how_to_tell_the_builds_apart(self):
        def configuration(first, second):
            seen = []

            def run(browser, config, expected):
                seen.append(config)
                raise Blocked("stop")

            plans = [{**plan, "origin": "http://127.0.0.1:1"} for plan in (self.a, self.b, self.a)]
            with patch.object(rehearsal, "run_browser", run):
                code = self.blocked_code(rehearsal.rehearse, *plans, (first, second, first), "chrome")
            return code, seen

        code, [config] = configuration(self.first, self.second)
        self.assertEqual((code, config["onlyA"], config["onlyB"]), ("stop", ["/assets/A/app.css", "/assets/A/app.mjs"], ["/assets/B/app.css", "/assets/B/app.mjs"]))
        self.assertEqual((config["a"], config["b"], config["worker"], config["prefix"]), ("A", "B", "/sw.js", "demo"))
        self.assertEqual(config["save"], {"button": "button", "request": "/api/note"})

        def without(files, *texts):
            page = files["/"].body
            for text in texts:
                page = page.replace(text, b"")
            return {**files, **{path: Response(200, files["/"].headers, page) for path in ("/", "/orders")}}

        marks = [b'<meta name="webapp-build" content="A">', b'<meta name="webapp-build" content="B">']
        code, [config] = configuration(without(self.first, *marks), without(self.second, *marks))
        self.assertEqual((code, config["onlyA"]), ("stop", ["/assets/A/app.css", "/assets/A/app.mjs"]))
        same = {**self.first, "/": without(self.first, *marks)["/"], "/orders": without(self.first, *marks)["/"]}
        self.assertEqual(configuration(same, same), ("build_not_recognisable", []))
        for quote in ('"', "'", ""):  # A minifier may leave the quotes out.
            page = Response(200, same["/"].headers, same["/"].body.replace(b"<title>", f"<meta name={quote}webapp-build{quote} content={quote}A{quote}><title>".encode()))
            self.assertEqual(configuration({**same, "/": page, "/orders": page}, {**same, "/": page, "/orders": page})[0], "stop", quote)

    def test_only_the_profile_that_stays_is_cleaned(self):
        plans = [{**plan, "origin": "http://127.0.0.1:1"} for plan in (self.a, self.b, self.a)]
        for browser, demo, cleaned in (("aside", True, True), ("aside", False, False), ("chrome", True, False), ("safari", True, False)):
            with patch.object(rehearsal, "run_browser", side_effect=Blocked("stop")) as run, \
                    patch.object(rehearsal, "Stage", wraps=rehearsal.Stage) as stage:
                self.blocked("stop", rehearsal.rehearse, *plans, (self.first, self.second, self.first), browser, demo)
            self.assertEqual((run.call_args.args[1]["demo"], stage.call_args.kwargs), (cleaned, {"keeps_cache": browser == "aside"}), (browser, demo))

    def blocked_code(self, run, *args):
        with self.assertRaises(Blocked) as caught:
            run(*args)
        return caught.exception.code


class CommandLine(Fixture):
    @contextlib.contextmanager
    def deployed(self):
        """The three servers and the two plan files."""
        def files(table):
            return lambda handler, method, path: table.get(path, rehearsal.MISSING)

        with tempfile.TemporaryDirectory() as folder, rehearsal.serve(files(self.first)) as (one, _), \
                rehearsal.serve(files(self.second)) as (two, _), rehearsal.serve(files(self.back)) as (three, _):
            paths = []
            for plan, origin in [(self.a, one), (self.b, two)]:
                paths.append(Path(folder) / (plan["build"] + ".json"))
                paths[-1].write_text(json.dumps({**plan, "origin": origin}), encoding="utf-8")
            yield *paths, three

    def test_only_a_complete_verify_allows_a_release(self):
        with self.deployed() as (before, after, back):
            code, report = cli("audit", after)
            self.assertEqual((code, report["status"], report["build"], report["releaseAllowed"]), (0, "http-only", "B", False))
            done = {"browser": "chrome", "checks": self.names, "notCovered": [], "milliseconds": TIMES, "unlisted": []}
            with patch.object(gate, "rehearse", return_value=done) as run:
                code, report = cli("verify", before, after, "--rollback", back, "--browser", "chrome")
                self.assertEqual((code, report["status"], report["releaseAllowed"], report["builds"]), (0, "passed", True, ["A", "B"]))
                self.assertEqual({key: report[key] for key in done}, done)
                self.assertEqual((run.call_args.args[4:], run.call_args.args[2]["origin"]), (("chrome", False), back))
                self.assertEqual(cli("demo")[1]["releaseAllowed"], False)
                run.side_effect = Blocked("browser_opens")
                code, report = cli("verify", before, after, "--rollback", back)
                self.assertEqual((code, report["status"], report["reason"], report["releaseAllowed"]), (1, "blocked", "browser_opens", False))
            with patch.object(rehearsal.shutil, "which", return_value=None):
                code, report = cli("verify", before, after, "--rollback", back, "--browser", "aside")
                self.assertEqual((code, report["reason"], report["browser"], report["releaseAllowed"]), (1, "aside_required", "aside", False))

    def test_a_reason_names_the_server_and_the_address(self):
        path = next(iter(self.b["assets"]))
        del self.back[path]
        with self.deployed() as (before, after, back):
            code, report = cli("verify", before, after, "--rollback", back)
            self.assertEqual((code, report["reason"], report["side"], report["path"]), (1, "previous_asset_missing", "rollback", path))
            self.assertNotIn("127.0.0.1", json.dumps(report))
            code, report = cli("verify", after, before, "--rollback", back)
            self.assertEqual((code, report["side"]), (1, "rollback"))
            before.write_text('{"private": "never-print-this"}', encoding="utf-8")
            code, report = cli("verify", before, after, "--rollback", back)
            self.assertEqual((code, report["reason"], report["side"]), (1, "unsupported_plan", "before"))
            self.assertNotIn("never-print-this", json.dumps(report))
            code, report = cli("audit", before.with_name("missing.json"))
            self.assertEqual((code, report["reason"], report["releaseAllowed"]), (1, "invalid_plan_file", False))

    def test_a_wrong_field_is_named(self):
        with self.deployed() as (before, after, back):
            plan = json.loads(after.read_text(encoding="utf-8"))
            for change, reason, side, fields in [({"api": ["never-print-this"]}, "invalid_plan_fields", "after", ["api"]),
                                                 ({"live": []}, "incompatible_plans", None, ["live"])]:
                after.write_text(json.dumps({**plan, **change}), encoding="utf-8")
                code, report = cli("verify", before, after, "--rollback", back)
                self.assertEqual((code, report["reason"], report.get("side"), report["fields"]), (1, reason, side, fields))
                self.assertNotIn("never-print-this", json.dumps(report))

    def test_a_terminal_shows_letters_and_a_program_gets_ascii(self):
        class Terminal(io.StringIO):
            encoding = "utf-8"
            isatty = Mock(return_value=True)

        printed = []
        for out in (io.StringIO(), Terminal()):
            with contextlib.redirect_stdout(out):
                self.assertEqual(gate.main(["pin", "없는 파일.json", "--root", ".", "--out", "out.json"]), 1)
            printed.append(out.getvalue())
        self.assertEqual(json.loads(printed[0]), json.loads(printed[1]))
        self.assertEqual([text.isascii() for text in printed], [True, False])
        self.assertIn("없는 파일.json", printed[1])
        odd = {"fields": ["한\x9b\u202e\ud800é\n\"\\"]}  # Control characters would change the terminal.
        for encoding, last in (("utf-8", "é"), ("cp949", r"\u00e9")):  # A Korean Windows may use cp949, which has no é.
            with patch.object(Terminal, "encoding", encoding):
                self.assertEqual(gate.line(odd, Terminal()), r'{"fields": ["한\u009b\u202e\ud800' + last + r'\n\"\\"]}')
                self.assertEqual(json.loads(gate.line(odd, Terminal())), odd)

    def test_wrong_use_is_not_a_result(self):
        for arguments in [("verify", "a.json", "b.json"), ("verify", "--http-only", "a.json", "b.json", "--rollback", "http://localhost"),
                          ("demo", "--fault", "other"), ("verify", "a.json", "b.json", "--rollback", "http://localhost", "--browser", "other"), ()]:
            with self.subTest(arguments=arguments):
                done = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "cachekit/gate.py"), *arguments], capture_output=True)
                self.assertEqual((done.returncode, done.stdout), (2, b""))

    def test_pin_writes_a_plan_that_audit_accepts(self):
        with self.deployed() as (before, after, _), tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for path in [*self.b["assets"], "/sw.js", "/version.json"]:
                file = folder / "dist" / path[1:]
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(self.second[path].body)
            plan = json.loads(after.read_text(encoding="utf-8"))
            source = {key: value for key, value in plan.items() if key not in ("assets", "build", "version")}
            source["worker"] = {"path": "/sw.js", "cachePrefix": "demo"}
            (folder / "b.source.json").write_text(json.dumps(source), encoding="utf-8")
            code, report = cli("pin", folder / "b.source.json", "--root", folder / "dist", "--out", folder / "b.json")
            self.assertEqual((code, report["status"], report["build"], report["assets"], report["releaseAllowed"]), (0, "pinned", "B", 4, False))
            self.assertEqual(json.loads((folder / "b.json").read_text(encoding="utf-8")), plan)
            self.assertEqual(cli("audit", folder / "b.json")[0], 0)
            code, report = cli("pin", folder / "b.source.json", "--root", folder / "dist", "--out", folder / "b.json")
            self.assertEqual((code, report["reason"]), (1, "invalid_input_or_environment"))
            self.assertIn("b.json", report["message"])  # A plan that exists is never replaced.


class Demo(unittest.TestCase):
    def test_the_http_part_with_real_servers(self):
        for extra in ((), ("--worker",)):
            code, report = cli("demo", "--http-only", *extra)
            self.assertEqual((code, report["status"], report["http"], report["releaseAllowed"]), (0, "http-only", "passed", False))
        for fault, side in [("version", "after"), ("missing", "after")]:
            code, report = cli("demo", "--fault", fault)
            self.assertEqual((code, report["reason"], report["expected"], report["side"], report["releaseAllowed"]),
                             (1, demo.FAULTS[fault][0], demo.FAULTS[fault][0], side, False))

    def test_every_fault_still_fits_the_source(self):
        for fault, (_, file, _, _) in demo.FAULTS.items():
            with self.subTest(fault), demo.servers(fault=fault) as (before, _, _):
                self.assertEqual(demo.preview("A", True, fault)[1] != demo.preview("A", True)[1], bool(file))
                self.assertEqual(bool(before["worker"]), file == "runtime/worker.mjs")
        checks = {"browser_" + name for name in rehearsal.scenarios(demo.preview("A", True)[0])}
        self.assertEqual({fault[0] for fault in demo.FAULTS.values()}, checks | {"version_mismatch", "previous_asset_missing"})
        with patch.dict(demo.FAULTS, {"waits": ("browser_version_late", "runtime/update.mjs", "not there", "")}):
            with self.assertRaisesRegex(ValueError, "does not fit"):
                demo.preview("A", fault="waits")


class Action(unittest.TestCase):
    def test_inputs_are_data_and_verify_decides(self):
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        script = action.split("run: |", 1)[1]
        # At the very end: nothing after it may change the exit code.
        self.assertTrue(script.endswith('gate.py" verify --browser="$WEBAPP7_BROWSER" --rollback="$WEBAPP7_ROLLBACK" -- "$WEBAPP7_BEFORE" "$WEBAPP7_AFTER"\n'))
        self.assertIn("set -euo pipefail", script)
        self.assertNotIn("${{", script)
        self.assertNotIn("continue-on-error", action)
        self.assertNotIn("demo", script)
        for name in ("before", "after", "rollback"):
            self.assertRegex(action, rf"(?m)^  {name}:\n    description: .+\n    required: true$")


if __name__ == "__main__":
    unittest.main()

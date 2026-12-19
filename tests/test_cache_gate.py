"""The real verify command may never turn HTTP-only or incomplete evidence into a pass."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cachekit import demo, gate, rehearsal
from cachekit.policy import Blocked

ROOT = Path(__file__).resolve().parents[1]


def cli(*args):
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        code = gate.main(args)
    return code, json.loads(stdout.getvalue())


class CacheGate(unittest.TestCase):
    def setUp(self):
        self.a, self.first = demo.preview("A", True)
        self.b, self.second = demo.preview("B", True)
        self.second.update({p: self.first[p] for p in self.a["assets"]})
        self.names = rehearsal.scenarios(self.a)

    def test_all_browser_configurations_require_rollback_and_failure_recovery(self):
        for worker, draft, storage, count in [
            (True, True, True, 17), (False, True, True, 13), (False, False, False, 7),
        ]:
            plan = dict(self.a, draft=draft, worker=self.a["worker"] if worker else None,
                        storage=self.a["storage"] if storage else [])
            expected = rehearsal.scenarios(plan)
            self.assertEqual(len(set(expected)), count)
            for key in ["open_tab_b", "rollback_a", "new_tab_b", "version_failure", "loop_stopped"]:
                self.assertIn(key, expected)
            self.assertEqual("worker_rollback" in expected, worker)
            self.assertEqual("late_edit_protected" in expected, draft)
            self.assertEqual("downgrade_protected" in expected, storage)
            script = (ROOT / "cachekit/browser.js").read_text(encoding="utf-8")
            for name in expected:
                self.assertIn("'" + name + "'", script)

    def test_only_a_single_complete_fresh_browser_result_is_valid(self):
        def row(**extra):
            data = {"webapp7": "run", "passed": self.names, "failed": None}
            return json.dumps({**data, **extra})

        check = lambda output: rehearsal.consume(output, "run", self.names)
        self.assertEqual(check("other output\n" + row()), self.names)
        for invalid in ["", row(webapp7="old"), row(passed=self.names[:-1]), row(failed=False),
                        row(passed=[1]), row(passed=self.names * 2), row(extra="untrusted"),
                        row() + "\n" + row(), row().replace(', "failed": null', ''),
                        row().replace('"failed": null', '"failed": "rollback_a", "failed": null')]:
            with self.assertRaises(Blocked):
                check(invalid)
        with self.assertRaisesRegex(Blocked, "browser_worker_waits"):
            check(row(failed="worker_waits"))

    def test_forged_success_without_observed_network_requests_fails(self):
        with patch.object(rehearsal, "run_aside", return_value=self.names):
            with self.assertRaisesRegex(Blocked, "missing_network_observations"):
                rehearsal.rehearse(self.a, self.b, (self.first, self.second))

    def test_shell_free_invocation_rejects_wrappers_nonzero_and_timeouts(self):
        for executable in [None, "aside.cmd", "aside.bat"]:
            with patch("cachekit.rehearsal.shutil.which", return_value=executable):
                with self.assertRaisesRegex(Blocked, "aside_required"):
                    rehearsal.run_aside({}, [])
        with patch("cachekit.rehearsal.shutil.which", return_value="aside"):
            with patch("cachekit.rehearsal.subprocess.run",
                       return_value=subprocess.CompletedProcess([], 1)) as call:
                with self.assertRaisesRegex(Blocked, "browser_unavailable"):
                    rehearsal.run_aside({"nonce": "test"}, self.names)
                self.assertEqual(call.call_args.args[0][:2], ["aside", "repl"])
                self.assertFalse(call.call_args.kwargs.get("shell"))
            with patch("cachekit.rehearsal.subprocess.run", side_effect=subprocess.TimeoutExpired("aside", 1)):
                with self.assertRaisesRegex(Blocked, "browser_timeout"):
                    rehearsal.run_aside({"nonce": "test"}, self.names)

    def test_preview_has_no_browser_bypass_or_ambient_secrets(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "invalid.json"
            p.write_text('{"private": "never-print-this"}', encoding="utf-8")
            code, result = cli("verify", str(p), str(p))
            self.assertEqual(code, 1)
            self.assertFalse(result["releaseAllowed"])
            self.assertNotIn("never-print-this", str(result))
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(ROOT / "cachekit/gate.py"), "verify",
                 "--http-only", str(p), str(p)], cwd=temp, capture_output=True)
            self.assertEqual(proc.returncode, 2)

    def test_real_local_http_preflight_cannot_approve_a_deployment(self):
        code, report = cli("demo", "--http-only", "--worker")
        self.assertEqual((code, report["status"], report["releaseAllowed"]), (0, "http-only", False))
        for fault, reason in [("version", "version_mismatch"), ("missing", "previous_asset_missing")]:
            code, report = cli("demo", "--fault", fault)
            self.assertEqual((code, report["reason"], report["releaseAllowed"]), (1, reason, False))
        with patch("cachekit.gate.rehearse", return_value=self.names):
            code, report = cli("demo", "--worker")
            self.assertEqual((code, report["status"], report["releaseAllowed"]), (0, "passed", False))

    def test_real_verify_blocks_without_browser_and_summarizes_scope(self):
        def handler(table):
            return lambda path: table.get(path, rehearsal.MISSING)

        with tempfile.TemporaryDirectory() as td, \
                rehearsal.serve(handler(self.first)) as (self.a["origin"], _), \
                rehearsal.serve(handler(self.second)) as (self.b["origin"], _):
            files = []
            for plan in [self.a, self.b]:
                path = Path(td) / (plan["build"] + ".json")
                path.write_text(json.dumps(plan), encoding="utf-8")
                files.append(str(path))
            self.assertFalse(cli("audit", files[1])[1]["releaseAllowed"])
            with patch("cachekit.rehearsal.shutil.which", return_value=None):
                code, report = cli("verify", "--", *files)
                self.assertEqual((code, report["reason"], report["releaseAllowed"]), (1, "aside_required", False))
            with patch("cachekit.gate.rehearse", return_value=self.names[:-1]):
                code, report = cli("verify", *files)
                self.assertEqual((code, report["reason"], report["releaseAllowed"]), (1, "incomplete_gate", False))
            with patch("cachekit.gate.rehearse", return_value=self.names):
                code, report = cli("verify", "--", *files)
                self.assertEqual((code, report["checks"], report["releaseAllowed"]), (0, self.names, True))
                self.assertNotIn("127.0.0.1", str(report))

    def test_api_must_be_observed_on_a_b_and_after_rollback(self):
        play = rehearsal.Playback((self.a, self.b), (self.first, self.second))
        play.read("/")
        play.read("/api/status")
        for phase in ["F", "B", "L", "B", "A", "S", "A"]:
            play.switch(phase)
            if len(play.switches) != 7:
                play.read("/version.json")
            if len(play.switches) == 4:
                play.read("/orders")
                play.read("/")
                play.read("/api/status")
            if len(play.switches) == 5:
                play.read("/")
                self.assertEqual(play.read("/assets/B/app.mjs").status, 404)
        with self.assertRaisesRegex(Blocked, "missing_api_observations"):
            play.check()
        play.requests.append((5, "/api/status"))
        play.check()
        for index in (0, 4, 5):
            other = play.requests.copy()
            play.requests.remove((index, "/api/status"))
            with self.assertRaisesRegex(Blocked, "missing_api_observations"):
                play.check()
            play.requests = other

    def test_prepared_rollback_requires_real_retained_assets(self):
        with rehearsal.serve(lambda p: self.first.get(p, rehearsal.MISSING)) as (self.a["origin"], _), \
                rehearsal.serve(lambda p: self.second.get(p, rehearsal.MISSING)) as (self.b["origin"], _):
            preview = gate.verify(self.a, self.b, http_only=True)
            self.assertEqual(preview["rollbackHttp"], "untested")
            with self.assertRaisesRegex(Blocked, "rollback_plan_mismatch"):
                gate.verify(self.a, self.b, rollback=self.b, http_only=True)
            with self.assertRaisesRegex(Blocked, "previous_asset_missing"):
                gate.verify(self.a, self.b, rollback=self.a, http_only=True)
            self.first.update({p: self.second[p] for p in self.b["assets"]})
            report = gate.verify(self.a, self.b, rollback=self.a, http_only=True)
            self.assertEqual(report["rollbackHttp"], "passed")

    def test_action_requires_verify_and_passes_inputs_as_data(self):
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn('verify -- "$WEBAPP7_BEFORE" "$WEBAPP7_AFTER"', action)
        self.assertIn("set -euo pipefail", action)
        self.assertNotIn("continue-on-error", action)
        self.assertNotIn("${{", action.split("run: |", 1)[1])
        self.assertNotIn("demo", action)

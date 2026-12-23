"""Exercise local registration checks without invoking any host executable."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import verify_hosts


class HostVerificationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name).resolve()
        self.version = json.loads((verify_hosts.ROOT / "plugins/webapp7/plugin.json").read_bytes())["version"]
        self.fault = None
        self.broken = set(verify_hosts.HOSTS)
        self.homes = set()
        self.checked = []
        for mock in (
            patch.object(tempfile, "tempdir", str(self.base)),
            patch.dict(os.environ, PRIVATE_TEST_VALUE="not inherited", CODEX_HOME="original"),
            patch.object(shutil, "which", side_effect=lambda name: name),
            patch.object(subprocess, "run", side_effect=self.host_command),
        ):
            mock.start()
            self.addCleanup(mock.stop)

    def host_command(self, args, *, env, cwd, stdin, **kwargs):
        home = Path(env["HOME"])
        self.assertIn(self.base, home.parents)
        self.assertTrue(Path(cwd).is_relative_to(home.parent))
        self.assertNotIn("PRIVATE_TEST_VALUE", env)
        self.assertEqual(stdin, subprocess.DEVNULL)
        for key in ("USERPROFILE", "CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "TMPDIR"):
            self.assertTrue(Path(env[key]).is_relative_to(home))
        self.homes.add(home)
        if args[1:] == ["--version"]:
            return subprocess.CompletedProcess(args, 0, stdout=b"host 1.2.3")
        self.assertEqual(args[1], "plugin")
        host, action = Path(args[0]).name, args[2]
        fault = self.fault if host in self.broken else None
        source = home.parent / "repo/plugins/webapp7"
        target = home / "installed"
        response = {}
        if action == "validate":
            self.checked.append((host, Path(cwd).name, *args[3:]))
            response = {"components": {"skills": 1}}
        elif action in ("install", "add"):
            if fault == "failure":
                raise subprocess.CalledProcessError(7, args, stderr=b"private diagnostic")
            shutil.copytree(source, target)
            if fault == "content":
                (target / "README.md").write_bytes(b"changed")
            response = {"installedPath": str(target)}
        elif action == "list":
            entry = {"enabled": fault != "disabled",
                     "version": "stale" if fault == "version" else self.version}
            if host == "claude":
                response = [dict(entry, id=verify_hosts.IDENTITY, installPath=str(target))]
            elif host == "codex":
                response = {"installed": [dict(entry, pluginId=verify_hosts.IDENTITY, installed=True)]}
            else:
                response = [dict(entry, name="webapp7", path=str(source if fault == "outside" else target))]
        else:
            self.assertEqual(action, "marketplace")
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(response).encode())

    def test_default_hosts_use_distinct_disposable_profiles(self):
        with redirect_stdout(io.StringIO()) as report:
            self.assertEqual(verify_hosts.main([]), 0)
        results = json.loads(report.getvalue())
        self.assertEqual(set(results), {"claude", "codex", "agy"})
        self.assertEqual(self.checked, [("claude", "webapp7", "."), ("claude", "repo", "."), ("agy", "webapp7", "--strict", "--json", ".")])
        self.assertEqual(len(self.homes), 3)
        self.assertFalse(any(home.exists() for home in self.homes))
        for result in results.values():
            self.assertTrue(result["ok"])
            self.assertEqual(result["plugin"], self.version)
            self.assertEqual(result["matched"], result["total"])
            self.assertGreater(result["matched"], 0)

    def test_one_failure_among_three_is_enough(self):
        self.fault, self.broken = "content", {"codex"}
        with redirect_stdout(io.StringIO()) as report:
            self.assertEqual(verify_hosts.main([]), 1)
        self.assertEqual({host: result["ok"] for host, result in json.loads(report.getvalue()).items()}, {"claude": True, "codex": False, "agy": True})

    def test_disabled_or_stale_registration_fails(self):
        for fault in ("disabled", "version"):
            with self.subTest(fault=fault):
                self.fault = fault
                result = verify_hosts.verify("claude", "claude")
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"], "registration_mismatch")

    def test_altered_installed_bytes_fail(self):
        self.fault = "content"
        result = verify_hosts.verify("codex", "codex")
        self.assertEqual(result["error"], "file_mismatch")
        self.assertEqual(result["matched"], result["total"] - 1)

    def test_matching_files_outside_profile_are_rejected(self):
        self.fault = "outside"
        self.assertEqual(verify_hosts.verify("agy", "agy")["error"], "outside_profile")

    def test_selected_host_failure_exits_nonzero_without_diagnostics(self):
        self.fault = "failure"
        with redirect_stdout(io.StringIO()) as report:
            self.assertEqual(verify_hosts.main(["--claude"]), 1)
        self.assertNotIn("private diagnostic", report.getvalue())
        results = json.loads(report.getvalue())
        self.assertEqual(set(results), {"claude"})
        self.assertEqual(results["claude"]["error"], "cli_failed")
        self.assertEqual(results["claude"]["exit_code"], 7)

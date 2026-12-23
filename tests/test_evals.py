"""The numbers in the documents follow from the raw files of the comparison, and a browser finds the same again.

Set WEBAPP7_BROWSER to aside, chrome, edge or firefox to measure two of the recorded apps once more.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals import judge_apps, measure, summarize  # noqa: E402
from tools import show_results  # noqa: E402

BROWSER = os.environ.get("WEBAPP7_BROWSER")
AGAIN = "0.7.0/round-2/small"
APPS = ("r1", "r5")  # one with the skill and one without it


def run(*command):
    return subprocess.run([sys.executable, "-X", "utf8", "-B", *command], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")


class EvaluationTests(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.results = json.loads((ROOT / "evals/results.json").read_text(encoding="utf-8"))

    def test_results_follow_from_the_raw_files(self):
        done = run("evals/summarize.py", "--check")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_documents_and_charts_follow_from_the_results(self):
        done = run("tools/show_results.py", "--check")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_old_numbers_are_reported_and_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
            old = Path(folder) / "results.json"
            old.write_text("{}", encoding="utf-8")
            with patch.object(summarize, "RESULTS", old), patch.object(summarize, "summarize", return_value={"comparisons": {}}):
                self.assertEqual(summarize.main(["--check"]), 1)
            self.assertEqual(old.read_text(encoding="utf-8"), "{}")
            with patch.object(show_results, "ROOT", Path(folder)), patch.object(show_results, "build", return_value={"README.md": "new"}):
                self.assertEqual(show_results.main(["--check"]), 1)
            self.assertEqual([file.name for file in Path(folder).iterdir()], ["results.json"])
            self.assertIn("README.md differs", said.getvalue())

    def test_a_changed_result_changes_the_documents(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        facts = show_results.Facts(self.results)
        self.assertIn(show_results.short(facts, "en"), text)
        self.results["comparisons"][AGAIN]["apps"][0]["browser"]["keepsTypedText"] = False
        self.assertNotIn(show_results.short(facts, "en"), text)

    def test_sentences_with_numbers_in_the_report(self):
        text = (ROOT / "evals/README.md").read_text(encoding="utf-8")
        parts = self.results["comparisons"].values()
        without = [part["scores"]["overall"]["without"] for part in parts]
        self.assertIn(f"The apps without the skill got {min(without):.2f} to {max(without):.2f} points overall", text)
        with zipfile.ZipFile(ROOT / "evals/raw.zip") as archive:
            reviews = [json.loads(archive.read(name))["reviews"] for name in archive.namelist() if name.startswith("0.7.0/") and name.endswith("/scores.json")]
        again = sum(review.get("attempt") == 2 for part in reviews for review in part)
        self.assertEqual(again, 4)
        self.assertIn("Four answers of reviewers had no scores in them", text)
        published = [app for name, part in self.results["comparisons"].items() if name.startswith(show_results.COMPARISON) for app in part["apps"]]
        self.assertEqual(len(published), 12)
        self.assertFalse(any(app["browser"]["staysOnTheScreenInstead"] for app in published))

    def test_a_step_that_went_wrong_is_no_answer(self):
        parts = {"basics": {"name": "r1", "step": {"error": "gone"}, "direct": {}}, "network": {"name": "r1"},
                 "deployments": {"name": "r1", "update": {"error": "the page was replaced"}}}
        with self.assertRaisesRegex(ValueError, "^r1: the step update ended with an error: the page was replaced$"):
            summarize.measured(parts)
        with self.assertRaisesRegex(ValueError, "^r1: the measurement is not complete: no driver$"):
            summarize.measured({**parts, "network": {"name": "r1", "fatal": "no driver"}})
        with zipfile.ZipFile(ROOT / "evals/raw.zip") as archive:
            whole = json.loads(archive.read(f"{AGAIN}/measures.json"))["r1"]
        summarize.measured(whole)
        for part, step in [("network", "version_request"), ("network", "slow_version"), ("basics", "leave_note"), ("deployments", "deploy_note")]:
            with self.subTest(step), self.assertRaisesRegex(ValueError, f"^r1: the step {step} ended with an error: gone$"):
                summarize.measured({**whole, part: {**whole[part], step: {"error": "gone"}}})

    def test_a_lost_step_is_tried_once_more(self):
        """A driver can lose a step when the page changes at that moment, and an app can start too slowly. That says nothing about the app."""
        tries = []

        class Relay:
            def __init__(self, command, **options):
                tries.append((Path(command[3]).name, *command[4:]))
                self.stdout = ["r1 failed to start\n" if tries[-1][0] == "network" else "r1 ready 1\n", "all ready\n"]

            def __enter__(self):
                return self

            def __exit__(self, *error):
                pass

        def run(browser, program):
            app = json.loads(re.search("const cfg = (.+);", program)[1])
            lost = app["name"] == "r5" and tries[-1][0] == "deployments"
            return {"name": app["name"], "port": app["port"], "step": {"error": "gone"} if lost else {"ok": True}}

        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said, \
                patch.object(measure.subprocess, "Popen", Relay), patch.object(measure, "run", run):
            out = Path(folder) / "measures"
            measure.main(["--settings", str(ROOT / "evals/specs/small.json"), "--apps", folder, "--out", str(out), "--names", "r1,r5"])
            found = json.loads((out / "measures.json").read_text(encoding="utf-8"))
        self.assertEqual(tries, [("basics", "4500", "r1,r5"), ("deployments", "4700", "r1,r5"), ("deployments-2", "5300", "r5"),
                                 ("network", "4900", "r1,r5"), ("network-2", "5500", "r1")])
        self.assertEqual(found["r5"]["deployments"], {"name": "r5", "port": 5305, "step": {"ok": True}})
        self.assertEqual(found["r1"]["network"], {"name": "r1", "port": 5501, "step": {"ok": True}})
        self.assertIn("once more: deployments r5 (step)", said.getvalue())
        self.assertIn("once more: network r1 (fatal)", said.getvalue())

    def test_every_reviewer_read_two_apps_of_each_side(self):
        for name, part in self.results["comparisons"].items():
            skill = {app["app"]: app["skill"] for app in part["apps"]}
            for review in part["reviews"]:
                self.assertEqual(sorted(skill[app] for app in review["apps"].values()), [False, False, True, True], name)

    def test_the_interval_is_the_one_of_student(self):
        mean, low, high = judge_apps.interval([1.0, 2.0, 3.0, 4.0])
        self.assertAlmostEqual(mean, 2.5)
        self.assertAlmostEqual(high - mean, 3.182 * 1.2909944 / 2, places=4)
        self.assertAlmostEqual(mean - low, high - mean)

    def test_the_raw_files_name_nobody(self):
        private = re.compile(r"(?i)[A-Z]:[\\/]+users|/users/|/home/|appdata|[\w.+-]+@[\w-]+\.[a-z]{2,}")
        with zipfile.ZipFile(ROOT / "evals/raw.zip") as archive:
            for name in archive.namelist():
                self.assertIsNone(private.search(archive.read(name).decode("utf-8", "replace")), name)

    @unittest.skipUnless(BROWSER, "WEBAPP7_BROWSER is not set")
    def test_a_browser_finds_the_same_again(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            folder = Path(folder)
            with zipfile.ZipFile(ROOT / "evals/raw.zip") as archive:
                archive.extractall(folder, [name for name in archive.namelist() if name.startswith(tuple(f"{AGAIN}/apps/{app}/" for app in APPS))])
            measure.main(["--settings", str(ROOT / "evals/specs/small.json"), "--apps", str(folder / AGAIN / "apps"), "--out", str(folder / "again"),
                          "--names", ",".join(APPS), "--browser", BROWSER, "--jobs", "2"])
            found = json.loads((folder / "again/measures.json").read_text(encoding="utf-8"))
        recorded = {app["app"]: app["browser"] for app in self.results["comparisons"][AGAIN]["apps"]}
        for app in APPS:
            with self.subTest(app):
                again = summarize.measured(found[app])
                times = {key: again.pop(key) for key in list(again) if key.startswith("ms")}
                self.assertEqual(again, {key: value for key, value in recorded[app].items() if not key.startswith("ms")}, found[app])
                self.assertTrue(all(time < 1000 for time in times["msSlowVersion"]), times)


if __name__ == "__main__":
    unittest.main()

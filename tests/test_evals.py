"""The numbers in the documents follow from the raw files of the comparison, and a browser finds the same again.

Set WEBAPP7_BROWSER to aside, chrome, edge or firefox to measure three of the recorded apps once more.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import statistics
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
        facts = show_results.Facts(self.results)
        tables = {lang: show_results.short(facts, lang) for lang in show_results.READMES}
        self.results["comparisons"][AGAIN]["apps"][0]["browser"]["keepsTypedText"] = False
        for lang, name in show_results.READMES.items():
            with self.subTest(readme=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                self.assertIn(tables[lang], text)
                self.assertNotIn(show_results.short(facts, lang), text)

    def test_sentences_with_numbers_in_the_report(self):
        text = (ROOT / "evals/README.md").read_text(encoding="utf-8")
        parts = self.results["comparisons"]
        self.assertEqual([name for name, part in parts.items() if "scores" not in part], ["0.7.1/round-1/large", "0.7.1/round-1/small"])
        without = [part["scores"]["overall"]["without"] for part in parts.values() if "scores" in part]
        self.assertIn(f"The apps without the skill got {min(without):.2f} to {max(without):.2f} points overall", text)
        with zipfile.ZipFile(ROOT / "evals/raw.zip") as archive:
            reviews = [json.loads(archive.read(name))["reviews"] for name in archive.namelist() if name.startswith("0.7.0/") and name.endswith("/scores.json")]
        again = sum(review.get("attempt") == 2 for part in reviews for review in part)
        self.assertEqual(again, 4)
        self.assertIn("Four answers of reviewers had no scores in them", text)
        published = [app for name, part in self.results["comparisons"].items() if name.startswith(show_results.COMPARISON) for app in part["apps"]]
        self.assertEqual(len(published), 12)
        self.assertFalse(any(app["browser"]["staysOnTheScreenInstead"] for app in published))
        self.assertIn("the new apps are about a fifth longer than those of 0.7.0", " ".join(text.split()))
        for size in show_results.SIZES:
            before, after = (statistics.mean(app["lines"]["browser"] + app["lines"]["server"] for app in parts[f"{name}/{size}"]["apps"] if app["skill"])
                             for name in (show_results.COMPARISON, show_results.REPAIRED))
            self.assertAlmostEqual(after / before, 1.2, delta=0.05)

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
        for part, step in [("network", "version_request"), ("network", "slow_version"), ("basics", "leave_note"), ("deployments", "deploy_note"), ("others", "file"), ("others", "failed_search")]:
            with self.subTest(step), self.assertRaisesRegex(ValueError, f"^r1: the step {step} ended with an error: gone$"):
                summarize.measured({**whole, part: {**whole[part], step: {"error": "gone"}}})

    def test_a_save_has_to_arrive_once_and_with_its_answer(self):
        with zipfile.ZipFile(ROOT / "evals/raw.zip") as archive:
            whole = json.loads(archive.read(f"{AGAIN}/measures.json"))["r1"]
        self.assertTrue(summarize.measured(whole)["waitsForARunningSave"])
        for change in ({"saved": False}, {"requests": 0}, {"requests": 2}, {"cut": True}):
            save = {**whole["deployments"]["save_and_leave"], **change}
            with self.subTest(change):
                self.assertFalse(summarize.measured({**whole, "deployments": {**whole["deployments"], "save_and_leave": save}})["waitsForARunningSave"])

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
        self.assertEqual(tries, [("basics", "4500", "r1,r5"), ("deployments", "4700", "r1,r5"), ("deployments-2", "5500", "r5"),
                                 ("network", "4900", "r1,r5"), ("network-2", "5700", "r1"), ("others", "5100", "r1,r5")])
        self.assertEqual(found["r5"]["deployments"], {"name": "r5", "port": 5505, "step": {"ok": True}})
        self.assertEqual(found["r1"]["network"], {"name": "r1", "port": 5701, "step": {"ok": True}})
        self.assertIn("once more: deployments r5 (step)", said.getvalue())
        self.assertIn("once more: network r1 (fatal)", said.getvalue())

    def test_every_reviewer_read_two_apps_of_each_side(self):
        for name, part in self.results["comparisons"].items():
            skill = {app["app"]: app["skill"] for app in part["apps"]}
            for review in part.get("reviews", []):
                self.assertEqual(sorted(skill[app] for app in review["apps"].values()), [False, False, True, True], name)

    def test_reviewers_cannot_see_how_an_app_was_made(self):
        """The function that asks Claude Code is replaced. It scores an app by its text, so a mix-up of letters shows as well."""
        def judge(seed):
            seen = []

            def ask(claude, model, folder, prompt, limit):
                names = [file.relative_to(folder).as_posix() for file in folder.rglob("*") if file.is_file()]
                self.assertEqual(sorted(names), [f"{letter}/server.mjs" for letter in "abcd"])
                self.assertNotRegex(prompt, "(?i)skill|webapp7|__")
                apps = [(folder / letter / "server.mjs").read_text(encoding="utf-8") for letter in "abcd"]
                seen.append((folder.name, apps))
                scores = {letter: dict.fromkeys(judge_apps.FIELDS, int(app[1:])) for letter, app in zip("abcd", apps)}
                return json.dumps({"scores": scores}), 1

            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()), \
                    patch.object(judge_apps, "ask", ask), patch.object(judge_apps.shutil, "which", lambda name: name):
                apps, out = Path(folder) / "apps", Path(folder) / "review"
                for name in ("r1", "r2", "r3", "r4", "r5", "r6"):
                    for file in ("server.mjs", ".claude/skills/webapp7/SKILL.md", "dist/index.html", "node_modules/some/index.js"):
                        (apps / name / file).parent.mkdir(parents=True, exist_ok=True)
                        (apps / name / file).write_text(name, encoding="utf-8")
                (apps / "sessions-1.json").write_text(json.dumps([{"app": f"r{i}", "skill": i < 4} for i in range(1, 7)]), encoding="utf-8")
                judge_apps.main(["--spec", str(ROOT / "evals/specs/small.md"), "--apps", str(apps), "--out", str(out), "--seed", str(seed)])
                reviews = json.loads((out / "scores.json").read_text(encoding="utf-8"))["reviews"]
            for review, (_, texts) in zip(reviews, sorted(seen)):
                self.assertEqual([app["app"] for app in review["apps"].values()], texts)
                self.assertEqual([score["overall"] for score in review["answer"]["scores"].values()], [int(text[1:]) for text in texts])
            return [list(review["apps"].values()) for review in reviews]

        first, second = judge(1), judge(2)
        self.assertGreater(len({tuple(app["skill"] for app in apps) for apps in first}), 2, "the skill is always behind the same letters")
        self.assertNotEqual(*([{app["app"] for app in apps} for apps in reviews] for reviews in (first, second)), "the same four apps meet for every seed")

    def test_the_interval_is_the_one_of_student(self):
        mean, low, high = judge_apps.interval([1.0, 2.0, 3.0, 4.0])
        self.assertAlmostEqual(mean, 2.5)
        self.assertAlmostEqual(high - mean, 3.182 * 1.2909944 / 2, places=4)
        self.assertAlmostEqual(mean - low, high - mean)

    def test_the_difference_with_the_app_as_the_unit(self):
        """Reviewers who read the same four apps are not independent. Three apps against three are."""
        def rounded(*names):
            return [round(value, 2) for value in summarize.by_app([self.results["comparisons"][f"0.7.0/round-2/{name}"] for name in names])]

        self.assertEqual(rounded("small"), [0.25, 0.11, 0.39])
        self.assertEqual(rounded("large"), [0.23, -0.04, 0.51])
        self.assertEqual(rounded("small", "large"), [0.24, 0.11, 0.37])
        # By hand: means 2 and 5, variances 1 and 1, so 3 -+ 2.776 * sqrt(1 * (1/3 + 1/3)). A second review of an app adds no app.
        part = {"apps": [{"app": f"r{i}", "skill": i > 3} for i in range(1, 7)],
                "reviews": [{"apps": {str(i): f"r{i}" for i in range(1, 7)}, "scores": {str(i): {"overall": i + shift} for i in range(1, 7)}} for shift in (-1, 1)]}
        mean, low, high = summarize.by_app([part])
        self.assertAlmostEqual(mean, 3)
        self.assertAlmostEqual(high - mean, 2.776 * (2 / 3) ** 0.5)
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

    @unittest.skipUnless(BROWSER, "WEBAPP7_BROWSER is not set")
    def test_a_browser_finds_lost_text_again(self):
        """The two apps above keep typed text. This one loses it whenever the screen changes. Only the first part is measured."""
        name = "0.7.0/round-2/large"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            folder = Path(folder)
            with zipfile.ZipFile(ROOT / "evals/raw.zip") as archive:
                archive.extractall(folder, [file for file in archive.namelist() if file.startswith(f"{name}/apps/r14/")])
                recorded = json.loads(archive.read(f"{name}/measures.json"))["r14"]
            measure.main(["--settings", str(ROOT / "evals/specs/large.json"), "--apps", str(folder / name / "apps"), "--out", str(folder / "again"),
                          "--names", "r14", "--parts", "basics", "--browser", BROWSER])
            found = json.loads((folder / "again/measures.json").read_text(encoding="utf-8"))["r14"]["basics"]
        kept = {step: answer["kept"] for step, answer in found.items() if isinstance(answer, dict) and "kept" in answer}
        self.assertEqual(kept, {"failed_save": True, "leave_note": False, "leave_edit": False, "leave_new": False, "leave_move": False}, found)
        self.assertEqual(summarize.measured({**recorded, "basics": found}), summarize.measured(recorded), found)


if __name__ == "__main__":
    unittest.main()

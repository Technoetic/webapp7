"""The guide, the starter app and the deployment check have to say the same thing."""
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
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
        self.assertLess(len(SKILL.split()), 1200, "SKILL.md is read for every small change")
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

    def test_installed_apps_keep_updates_and_accounts_apart(self):
        text = PAGES["pwa"]
        for term in ("`id`", "beforeinstallprompt", "Add to Home Screen", "skipWaiting", "404", "offline"):
            self.assertIn(term, text)

    def test_motion_keeps_values_and_access(self):
        text = PAGES["motion"]
        for term in ("prefers-reduced-motion", "@media print", "beforeprint", "pageshow", 'aria-hidden="true"', "aria-live", ":focus-within", "Intl.NumberFormat"):
            self.assertIn(term, text)

    def test_the_acceptance_checks_are_a_complete_table(self):
        lines = [line for line in section(PAGES["webapp-principles"], "## Acceptance checks").splitlines() if line.startswith("|")]
        rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
        self.assertEqual(rows[0], ["Check", "What to do", "What must happen"])
        self.assertEqual(len(rows) - 2, 19)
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
        self.assertIn("12 blocks", done.stdout)
        self.assertEqual(source("src/js/update.js"), (ROOT / "cachekit/runtime/update.mjs").read_text(encoding="utf-8"))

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
        self.assertIn("sessionStorage", source("src/js/screens/ticket.js"))
        self.assertIn("AbortSignal.timeout(10000)", source("src/js/api.js"))
        table = section(PAGES["webapp-principles"], "### Headers")
        self.assertIn("`public, max-age=31536000, immutable`", table)
        self.assertIn("`no-cache` with an `ETag`", table)

    def test_its_own_check_passes(self):
        done = subprocess.run(["node", "check.mjs"], cwd=STARTER, capture_output=True, text=True, timeout=120)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "All checks passed."), done.stderr)

    def test_file_names_are_plain(self):
        for file in STARTER.rglob("*"):
            if "dist" not in file.parts:
                self.assertRegex(file.name, r"^[a-z0-9.-]+$")


if __name__ == "__main__":
    unittest.main()

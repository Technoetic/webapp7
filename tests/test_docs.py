"""What a program can check in the documents: links, commands, version numbers, and whether both READMEs say the same."""
import json
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cachekit import demo, rehearsal  # noqa: E402
from tools import planted_faults  # noqa: E402

PLUGIN = ROOT / "plugins/webapp7"
VERSION = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))["version"]
HOME = "https://github.com/Technoetic/webapp7/"
SKIP = {".git", "__pycache__", "node_modules", "dist"}
FILES = [file for file in sorted(ROOT.rglob("*")) if file.is_file() and not SKIP & set(file.relative_to(ROOT).parts)]
PAGES = {file.relative_to(ROOT).as_posix(): file.read_text(encoding="utf-8") for file in FILES if file.suffix == ".md"}
READMES = ("README.md", "README.en.md")
INSTALL = """claude plugin marketplace add Technoetic/webapp7
claude plugin install webapp7@technoetic-webapp7
codex plugin marketplace add Technoetic/webapp7
codex plugin add webapp7@technoetic-webapp7
agy plugin install https://github.com/Technoetic/webapp7/tree/v{}/plugins/webapp7""".format(VERSION).splitlines()
INVISIBLE = re.compile("[\u00ad\u034f\u061c\u200b-\u200f\u202a-\u202e\u2060-\u2069\u3164\ufeff\uffa0]")
PRIVATE = re.compile(r"[\\/]Users[\\/]\w|AppData[\\/]|/home/[a-z]|[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b")


def without_code(text):
    return re.sub(r"`[^`\n]*`", "", re.sub(r"(?ms)^```.*?^```$", "", text))


def links(text):
    text = without_code(text)
    return [found[0] or found[1] for found in re.findall(r'\]\(([^)\s]+)\)|(?:src|href|srcset)="([^"]+)"', text)]


def anchors(text):
    """The addresses that GitHub gives to the headings."""
    seen = {}
    for heading in re.findall(r"(?m)^#{1,6} +(.+?) *$", re.sub(r"(?ms)^```.*?^```$", "", text)):
        heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).lower()
        name = re.sub(r"[^\w\- ]", "", heading).replace(" ", "-")
        seen[name] = seen.get(name, 0) + 1
        yield name if seen[name] == 1 else f"{name}-{seen[name] - 1}"


class Pages(unittest.TestCase):
    def test_every_link_leads_somewhere(self):
        count = 0
        for name, text in PAGES.items():
            for link in links(text):
                with self.subTest(page=name, link=link):
                    here = link
                    if link.startswith(HOME) and re.match(r"(blob|tree)/", link.removeprefix(HOME)):
                        kind, tag, here = link.removeprefix(HOME).split("/", 2)
                        self.assertEqual(tag, "v" + VERSION)
                        start = ROOT
                    elif urlsplit(link).scheme:
                        self.assertEqual(urlsplit(link).scheme, "https")
                        continue
                    else:
                        start = (ROOT / name).parent
                    count += 1
                    path, _, anchor = here.partition("#")
                    target = (start / unquote(path)).resolve() if path else ROOT / name
                    self.assertTrue(target.exists() and target.is_relative_to(ROOT))
                    for folder in (PLUGIN, ROOT / "cachekit"):
                        if (ROOT / name).is_relative_to(folder) and start != ROOT:
                            self.assertTrue(target.is_relative_to(folder), "this folder is also delivered without the rest")
                    if anchor:
                        self.assertIn(unquote(anchor), list(anchors(target.read_text(encoding="utf-8"))))
        self.assertGreater(count, 80)

    def test_no_text_is_crossed_out(self):
        for name, text in PAGES.items():  # GitHub draws a line through everything between two tildes, as in "1~2 and 3~4".
            self.assertNotIn("~", without_code(text), name)

    def test_only_this_version_is_named(self):
        named = re.compile(r"webapp7/(?:tree|blob|releases/tag)/v([\d.]*\d)|webapp7@v([\d.]*\d)|ref: v([\d.]*\d)|verify-asset v([\d.]*\d)|"
                           r"(?:cachekit|plugin)-([\d.]*\d)\.zip")
        found = 0
        for name, text in PAGES.items():
            if name != "CHANGELOG.md":
                for match in named.finditer(text):
                    found += 1
                    self.assertEqual("".join(filter(None, match.groups())), VERSION, name)
        self.assertGreater(found, 10)

    def test_the_changes_begin_with_this_version(self):
        versions = re.findall(r"(?m)^## (\S+) — \d{4}-\d\d-\d\d$", PAGES["CHANGELOG.md"])
        self.assertEqual(versions[0], VERSION)
        self.assertEqual(versions, sorted(versions, key=lambda v: [int(n) for n in v.split(".")], reverse=True))
        self.assertEqual(len(versions), len(re.findall("(?m)^## ", PAGES["CHANGELOG.md"])))


class Readmes(unittest.TestCase):
    def test_default_readme_and_language_links(self):
        self.assertIn("[English](README.en.md)", PAGES["README.md"])
        self.assertIn("[한국어](README.md)", PAGES["README.en.md"])
        index = PAGES["README.ko.md"]
        self.assertIn("](README.md)", index)
        self.assertEqual(index.splitlines()[0], PAGES["README.md"].splitlines()[0])

    def test_installing_comes_early_and_works(self):
        for name in READMES:
            lines = PAGES[name].splitlines()
            self.assertLessEqual(len(lines), 200, name)
            self.assertEqual([line for line in lines[:60] if line in INSTALL], INSTALL, name)
        self.assertEqual([line for line in PAGES["plugins/webapp7/README.md"].splitlines() if line in INSTALL], INSTALL)

    def test_the_skill_is_called_by_its_name(self):
        for name in (*READMES, "plugins/webapp7/README.md"):
            for call in ("/webapp7:webapp7 ", "$webapp7:webapp7 ", "/webapp7 "):
                self.assertIn("`" + call, PAGES[name], name)

    def test_the_number_of_files_is_right(self):
        files = [file for file in FILES if file.is_relative_to(PLUGIN)]
        self.assertEqual(len(files), 14)
        self.assertIn("thirteen text files and an icon", PAGES["README.en.md"])
        self.assertIn("텍스트 파일 13개와 아이콘 1개", PAGES["README.md"])

    def test_both_languages_have_the_same_parts(self):
        def parts(text):
            blocks = [re.sub(r"(?m) *#.*$", "", block) for block in re.findall(r"(?ms)^```(?:sh|yaml)\n(.*?)^```$", text)]
            tables = [len(table.splitlines()) for table in re.findall(r"(?m)(?:^\|.*\n)+", text)]
            targets = sorted("page" if link in READMES or link.startswith("#") else link.replace(".ko.", ".en.") for link in links(text))
            levels = re.findall(r"(?m)^(#+) ", re.sub(r"(?ms)^```.*?^```$", "", text))
            return {"headings": levels, "tables": tables, "commands": blocks, "links": targets, "blocks": re.findall("<!-- numbers: .+ -->", text),
                    "diagram": [re.sub(r"\[[^]]*\]|\{[^}]*\}|-- .*? -->", "", d) for d in re.findall(r"(?ms)^```mermaid\n(.*?)^```$", text)]}

        self.maxDiff = None
        self.assertEqual(parts(PAGES["README.en.md"]), parts(PAGES["README.md"]))

    def test_what_ci_runs_is_what_the_readme_says(self):
        flows = "".join((ROOT / ".github/workflows" / name).read_text(encoding="utf-8") for name in ("ci.yml", "macos.yml"))
        python = sorted(int(minor) for minor in set(re.findall(r"python: '3\.(\d+)'", flows)))
        node = sorted(int(major) for major in set(re.findall(r"node: '(\d+)'", flows)))
        self.assertEqual({*re.findall(r"(?:runs-on|os): ([a-z]+)-", flows)}, {"ubuntu", "windows", "macos"})
        self.assertIn(f"Python 3.{python[0]} to 3.{python[-1]} and Node.js {node[0]} to {node[-1]}", " ".join(PAGES["README.en.md"].split()))
        self.assertIn(f"Python 3.{python[0]}–3.{python[-1]}, Node.js {node[0]}–{node[-1]}", " ".join(PAGES["README.md"].split()))
        for browser in ("chrome", "edge", "firefox"):
            self.assertIn(f"browser: {browser} }}", flows)
        self.assertIn("WEBAPP7_BROWSER: safari\n", flows)


class Manual(unittest.TestCase):
    """cachekit/README.md and the program."""

    def test_every_check_is_explained(self):
        text = PAGES["cachekit/README.md"]
        checks = rehearsal.scenarios(demo.preview("A", True)[0])
        table = text.partition("## What it checks")[2].partition("## GitHub Actions")[0]
        groups = [name for name in checks if name.startswith(("storage_", "worker_"))]
        for name in set(checks) - set(groups):
            self.assertIn(f"`{name}`", table)
        self.assertIn("| `storage_…`, `worker_…` | %s more" % {7: "Seven"}[len(groups)], table)

    def test_every_reason_and_field_exists(self):
        text = PAGES["cachekit/README.md"]
        code = "".join((ROOT / "cachekit" / name).read_text(encoding="utf-8") for name in ("policy.py", "pin.py", "gate.py", "rehearsal.py"))
        reasons = re.findall("`([a-z_]+)`", "".join(re.findall(r"(?m)^\| (`[a-z_`, ]+`) \|", text.partition("## When it says no")[2].partition("## What it cannot see")[0])))
        self.assertGreater(len(reasons), 17)
        for reason in reasons:
            self.assertIn(f'"{reason}"', code)
        fields = re.findall("`([a-z]+)`", "".join(re.findall(r"(?m)^\| (`.+?`) \|", text.partition("### Fields of a plan")[2].partition("## What it checks")[0])))
        self.assertEqual(set(fields) | {"schema"}, set(demo.preview("A", True)[0]))


class Repository(unittest.TestCase):
    def test_text_files_are_plain(self):
        texts = 0
        for file in FILES:
            if file.suffix in {".png", ".gif", ".zip"}:
                continue
            with self.subTest(file.relative_to(ROOT).as_posix()):
                data = file.read_bytes()
                text = data.decode("utf-8")
                self.assertNotIn(b"\r", data)
                self.assertTrue(text.endswith("\n") and not text.endswith("\n\n"))
                self.assertIsNone(INVISIBLE.search(text))
                self.assertIsNone(PRIVATE.search(text))
                texts += 1
        self.assertGreater(texts, 60)

    def test_pictures_are_used_and_harmless(self):
        used = {(ROOT / name).parent.joinpath(link).resolve() for name, text in PAGES.items() for link in links(text)
                if link.endswith((".svg", ".png", ".gif")) and not urlsplit(link).scheme}
        there = {file for file in FILES if file.is_relative_to(ROOT / "docs")}
        self.assertEqual({file.relative_to(ROOT).as_posix() for file in there}, {file.relative_to(ROOT).as_posix() for file in used})
        for file in there:
            if file.suffix == ".gif":
                self.assertEqual(file.read_bytes()[:6], b"GIF89a")
                continue
            text = file.read_text(encoding="utf-8")
            ET.fromstring(text)
            self.assertNotRegex(text, r"(?i)<script|\son[a-z]+\s*=|https?://(?!www\.w3\.org/)")

    def test_workflows_use_fixed_versions_and_few_rights(self):
        flows = sorted((ROOT / ".github/workflows").glob("*.yml"))
        self.assertEqual([file.stem for file in flows], ["ci", "codeql", "macos"])
        for file in flows:
            text = file.read_text(encoding="utf-8")
            for action in re.findall(r"uses: (\S+)", text):
                self.assertRegex(action, r"^(\./|[\w./-]+@[0-9a-f]{40}$)")
            self.assertIn("\npermissions:\n  contents: read\n", text)
            self.assertEqual(text.count("actions/checkout@"), text.count("persist-credentials: false"))
            self.assertNotIn("pull_request_target", text)
            self.assertNotIn("secrets.", text)
        ci = flows[0].read_text(encoding="utf-8")
        self.assertIn("name: Verify plugin packaging (${{ matrix.os }})", ci)  # The branch protection requires these two names.
        self.assertIn("os: [ubuntu-latest, windows-latest]", ci)
        jobs = re.findall(r"(?m)^  ([a-z]+):\n    name:", ci)
        needed = re.search(r"needs: \[(.+)\]\n    if: always", ci)[1].split(", ")
        self.assertEqual(set(jobs) - set(needed), {"verify", "provenance"})
        self.assertIn('= "' + " ".join(["success"] * len(needed)) + '"', ci)

    def test_safari_leaves_no_browser_test_out(self):
        """Its two jobs name the tests one by one."""
        flow = (ROOT / ".github/workflows/macos.yml").read_text(encoding="utf-8")
        named = re.findall(r"\btest_\w+", flow.partition("  safari:\n")[2].partition("    steps:\n")[0].partition("include:")[2])
        self.assertEqual(sorted(named), sorted(re.findall(r"(?m)^    def (test_\w+)", (ROOT / "tests/test_browser.py").read_text(encoding="utf-8"))))

    def test_every_planted_fault_still_fits(self):
        faults = planted_faults.load()
        self.assertGreater(len(faults), 250)
        self.assertIn("more than 250 times", PAGES["README.en.md"])
        self.assertIn("250번 넘게", PAGES["README.md"])
        broken = {fault["file"] for fault in faults}
        programs = {file.relative_to(ROOT).as_posix() for folder in ("cachekit", "tools", "plugins/webapp7/skills/webapp7/references")
                    for file in (ROOT / folder).rglob("*") if file.suffix in {".py", ".mjs", ".js", ".md"} and file in FILES}
        without = {"cachekit/__init__.py", "cachekit/demo.py", "cachekit/demo/app.mjs", "cachekit/webdriver.mjs", "tools/planted_faults.py", "tools/film_open_tab.py"}
        self.assertEqual(programs - broken - without, set())


if __name__ == "__main__":
    unittest.main()

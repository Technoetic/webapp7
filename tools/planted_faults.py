#!/usr/bin/env python3
"""Break the programs, the guide and the manifests on purpose, one small fault at a time. Do the tests notice?

    python tools/planted_faults.py                      faults that tests without a browser have to notice
    python tools/planted_faults.py --browser chrome     also faults in the browser checks of cachekit
    python tools/planted_faults.py --only p01 --list    only some of them, or just the list

The faults are in tests/planted_faults.json. All work happens in copies in a temporary folder.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
FAULTS = ROOT / "tests/planted_faults.json"
# The tests that have to notice a fault, by the beginning of its file. The first match counts.
NOTICED_BY = {
    "cachekit/README.md": ("test_docs",),
    "cachekit/runtime/": ("node",),
    "cachekit/policy.py": ("test_cache_policy", "test_cache_gate"),
    "cachekit/pin.py": ("test_cache_policy", "test_cache_gate"),
    "cachekit/": ("test_cache_gate",),
    "action.yml": ("test_cache_gate",),
    "tools/build_": ("test_cache_release", "test_release_policy"),
    "tools/verify_hosts.py": ("test_verify_hosts",),
    "tools/sync_starter.py": ("test_guide.Starter",),
    "tools/show_results.py": ("test_evals",),
    "evals/README.md": ("test_evals", "test_docs"),
    "evals/": ("test_evals",),
    "examples/starter/src/": ("node", "test_guide"),
    "examples/starter/": ("test_guide",),
    "plugins/webapp7/skills/webapp7/agents/": ("test_plugin",),
    "plugins/webapp7/skills/": ("test_guide",),
    "": ("test_plugin", "test_docs"),
}
TIME_LIMIT = 240  # Seconds for one run. A fault that makes the tests hang counts as noticed.


def noticed_by(file):
    return next(tests for start, tests in NOTICED_BY.items() if file.startswith(start))


def load(root=ROOT):
    """The faults, after a look whether each one still fits its file."""
    faults = json.loads(FAULTS.read_text(encoding="utf-8"))
    names = [fault["id"] for fault in faults]
    for fault in faults:
        times = (root / fault["file"]).read_text(encoding="utf-8").count(fault["old"])
        if times != 1 or fault["old"] == fault["new"] or names.count(fault["id"]) != 1:
            raise ValueError(f"the fault {fault['id']} does not fit: its text is {times} times in {fault['file']}")
    return faults


def run(command, copy):
    try:
        return subprocess.run(command, cwd=copy, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIME_LIMIT,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "WEBAPP7_BROWSER": ""})
    except subprocess.TimeoutExpired:
        return None


def tested(copy, tests):
    """The name of the first test that fails and what it said, or None."""
    for name in tests:
        command = ["node", "--test", "tests/*.test.mjs"] if name == "node" else [
            sys.executable, "-X", "utf8", "-B", "-m", "unittest", "-f", "tests." + name]
        done = run(command, copy)
        if done is None:
            return "time limit of " + name, ""
        if done.returncode:
            text = (done.stdout + done.stderr).decode("utf-8", "replace")
            found = re.search(r"(?m)^(?:FAIL|ERROR): (\S+)|^\s*✖ (.+?) \(\d", text)
            return (found and (found[1] or found[2])) or name, text
    return None


def acted(copy, browser, arguments):
    """What the demo of cachekit says in a real browser."""
    done = run([sys.executable, "-X", "utf8", "-I", "-B", "cachekit/gate.py", "demo", "--browser", browser, *arguments], copy)
    if done is None:
        return "time limit"
    report = json.loads(done.stdout)
    # The driver of Edge stops when a page reloads without an end. The check that ran then is named as well.
    return "browser_" + report["during"] if report.get("during") else report.get("reason", report["status"])


class Copies:
    """One copy of the repository for each worker."""

    def __init__(self, folder, count):
        self.free = queue.Queue()
        for number in range(count):
            copy = folder / str(number)
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "node_modules", "dist", "__pycache__"))
            self.free.put(copy)

    def use(self, work, *values):
        copy = self.free.get()
        try:
            return work(copy, *values)
        finally:
            self.free.put(copy)

    def plant(self, fault, work, *values):
        def broken(copy):
            file = copy / fault["file"]
            original = file.read_bytes()
            text = original.decode("utf-8").replace("\r\n", "\n")
            file.write_bytes(text.replace(fault["old"], fault["new"]).encode("utf-8"))
            try:
                return work(copy, *values)
            finally:
                file.write_bytes(original)
        return self.use(broken)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--browser", help="aside, chrome, edge or firefox: also plant the faults that only a browser shows.")
    parser.add_argument("--only", action="append", default=[], metavar="ID")
    parser.add_argument("--list", action="store_true", help="List the faults and run nothing.")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), help="Runs at the same time. Default: %(default)s")
    parser.add_argument("--verbose", action="store_true", help="Also say which test noticed a fault.")
    options = parser.parse_args(argv)
    faults = [fault for fault in load() if not options.only or fault["id"] in options.only]
    if options.list:
        for fault in faults:
            print(f"{fault['id']}  {fault['file']}  {fault['what']}")
        return 0
    started = time.monotonic()
    quiet = [fault for fault in faults if "demo" not in fault]
    seen = [fault for fault in faults if "demo" in fault and options.browser in fault.get("browsers", [options.browser])] if options.browser else []
    missed = []
    with tempfile.TemporaryDirectory(prefix="webapp7-faults-", ignore_cleanup_errors=True) as folder, ThreadPoolExecutor(options.jobs) as pool:
        copies = Copies(Path(folder), options.jobs)
        needed = sorted({name for fault in quiet for name in noticed_by(fault["file"])})
        red = [failed for failed in pool.map(lambda name: copies.use(tested, (name,)), needed) if failed]
        demos = sorted({tuple(fault["demo"]) for fault in seen})
        usual = dict(zip(demos, pool.map(lambda demo: copies.use(acted, options.browser, demo), demos)))
        for demo, answer in usual.items():
            print("without a planted fault:", " ".join(("demo", *demo)), "->", answer)
            red += [(answer, "")] if answer in ("time limit", "browser_unavailable") else []
        if red:
            print("These have to pass first:", ", ".join(name for name, _ in red))
            print(*(said[-4000:] for _, said in red if said), sep="\n")
            return 1

        def noticed(fault):
            if "demo" not in fault:
                return (copies.plant(fault, tested, noticed_by(fault["file"])) or [None])[0]
            answer = copies.plant(fault, acted, options.browser, fault["demo"])
            return answer if answer != usual[tuple(fault["demo"])] else None

        for fault, answer in zip(quiet + seen, pool.map(noticed, quiet + seen)):
            if not answer:
                missed.append(fault)
                print(f"NOT NOTICED: {fault['id']} ({fault['file']}): {fault['what']}", flush=True)
            elif options.verbose:
                print(f"noticed: {fault['id']} by {answer}", flush=True)
    total = len(quiet) + len(seen)
    print(f"{total - len(missed)} of {total} faults noticed in {time.monotonic() - started:.0f} s")
    if len(faults) > total:
        print(f"{len(faults) - total} more need a browser, or another one: --browser chrome")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Try the finished apps in a browser: direct addresses, failures, unsaved text, deployments, slow answers.

    python evals/measure.py --settings evals/specs/small.json --apps ../apps --out ../measures

It starts relay.mjs in front of copies of the apps and runs probe.js in the Aside browser, or in another one
through its driver with --browser chrome, edge or firefox (see cachekit/README.md). A driver can lose a step when
the page changes at that moment. That says nothing about the app, so such a part is tried once more.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PARTS = ("basics", "deployments", "network", "others")


def run(browser, program):
    """Returns the answer of one browser program."""
    if browser == "aside":
        command = [shutil.which("aside"), "repl", program]
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=118)
    else:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "program.js"
            file.write_text(program, encoding="utf-8")
            command = ["node", str(HERE.parent / "cachekit/webdriver.mjs"), browser, str(file)]
            done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=240)
    text = done.stdout.decode("utf-8", "replace")
    rows = [line for line in text.splitlines() if line.startswith("MEASURED ")]
    if not rows:
        return {"fatal": (text + done.stderr.decode("utf-8", "replace"))[-400:]}
    return json.loads(rows[-1][len("MEASURED "):])


def lost(answer):
    """The steps that ended with an error of the browser program."""
    return ["fatal"] if "fatal" in answer else [name for name, value in answer.items() if isinstance(value, dict) and "error" in value]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", type=Path, required=True)
    parser.add_argument("--apps", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="A folder that does not exist yet.")
    parser.add_argument("--names", help="For example r1,r4. Default: all.")
    parser.add_argument("--parts", default=",".join(PARTS))
    parser.add_argument("--port", type=int, default=4500)
    parser.add_argument("--browser", default="aside")
    parser.add_argument("--jobs", type=int, default=3, help="Browser programs at the same time.")
    options = parser.parse_args(argv)
    app = json.loads(options.settings.read_text(encoding="utf-8"))
    names = options.names.split(",") if options.names else sorted(
        (f.name for f in options.apps.glob("r[0-9]*") if f.is_dir()), key=lambda name: int(name[1:]))
    options.out.mkdir(parents=True)
    text = (HERE / "probe.js").read_text(encoding="utf-8")
    parts = options.parts.split(",")

    def measure(part, names, folder, port):
        """The answers for one part. Every try starts with its own copy of the apps."""
        answers = {}
        # Leaving the block closes the input of relay.mjs, and with that it stops the apps and itself.
        with subprocess.Popen(["node", str(HERE / "relay.mjs"), str(options.apps), str(options.out / folder), str(port), ",".join(names)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8") as relay:
            for line in relay.stdout:
                if " failed " in line:
                    print(line.strip())
                    answers[line.split()[0]] = {"name": line.split()[0], "fatal": line.strip()}
                if line.startswith("all ready"):
                    break

            def one(name):
                settings = {"name": name, "part": part, "port": port + int(name[1:]), "app": app}
                return name, run(options.browser, text.replace("__SETTINGS__", json.dumps(settings, ensure_ascii=True)))

            with ThreadPoolExecutor(options.jobs) as pool:
                return {**answers, **dict(pool.map(one, [n for n in names if n not in answers]))}

    result = {name: {} for name in names}
    for index, part in enumerate(parts):
        answers = measure(part, names, part, options.port + 200 * index)
        again = [name for name in names if lost(answers[name])]
        if again:
            print("once more:", part, ", ".join(f"{name} ({', '.join(lost(answers[name]))})" for name in again))
            answers.update(measure(part, again, part + "-2", options.port + 200 * (index + len(parts))))
        for name in names:
            result[name][part] = answers[name]
    (options.out / "measures.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote", options.out / "measures.json")


if __name__ == "__main__":
    main()

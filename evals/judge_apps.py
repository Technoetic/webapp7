#!/usr/bin/env python3
"""Let reviewers in clean sessions of Claude Code score apps without knowing how they were made.

Every reviewer reads four apps: two that were built with the skill and two that were built without it, in
random order and named a to d. The text for the reviewers is judge.md. Read the apps of make_apps.py:

    python evals/judge_apps.py --spec evals/specs/small.md --apps ../apps --out ../review --judges 6
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import statistics
import subprocess
import time

HERE = Path(__file__).resolve().parent
FIELDS = ("meets", "robust", "readable", "maintain", "simple", "overall")
# 97.5% point of Student's t for 1 to 30 degrees of freedom
T = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120,
     2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def pairs(names, count):
    """Pairs of apps, so that every app is read about equally often."""
    every = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
    return [every[i % len(every)] for i in range(count)]


def interval(values):
    """Mean and 95% interval of one number per reviewer."""
    mean = statistics.mean(values)
    if len(values) < 2:
        return mean, None, None
    half = T[min(len(values) - 1, 30) - 1] * statistics.stdev(values) / math.sqrt(len(values))
    return mean, mean - half, mean + half


def review(claude, model, folder, prompt, limit):
    """Ask one reviewer. An answer without scores is asked for once more, in a new session."""
    for attempt in (1, 2):
        text, seconds = ask(claude, model, folder, prompt, limit)
        found = re.search(r"\{.*\}", text, re.S)
        try:
            answer = json.loads(found.group(0)) if found else {}
        except json.JSONDecodeError:
            answer = {}
        folder.with_suffix(f".{attempt}.json").write_text(json.dumps({"text": text, "seconds": seconds}, ensure_ascii=False), encoding="utf-8")
        if set(answer.get("scores", ())) == set("abcd"):
            return answer, seconds, attempt
    raise SystemExit(f"{folder.name} gave no scores")


def ask(claude, model, folder, prompt, limit):
    command = [claude, "-p", "--model", model, "--setting-sources", "project", "--strict-mcp-config", "--mcp-config",
               '{"mcpServers":{}}', "--no-session-persistence", "--permission-mode", "acceptEdits",
               "--allowedTools", "Read,Glob,Grep,Bash,PowerShell",
               "--disallowedTools", "Write,Edit,WebFetch,WebSearch,Agent,Task,Skill", "--output-format", "json"]
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    start = time.monotonic()
    run = subprocess.run(command, cwd=folder, env=env, input=prompt.encode("utf-8"), capture_output=True, timeout=limit)
    answer = json.loads(run.stdout.decode("utf-8"))
    answer = answer if isinstance(answer, dict) else answer[-1]
    return answer.get("result") or "", round(time.monotonic() - start)


def summary(reviews):
    """Scores per side, and the difference with minus without of each reviewer."""
    result = {}
    for field in FIELDS:
        sides = {True: [], False: []}
        differences = []
        for one in reviews:
            mine = {True: [], False: []}
            for letter, app in one["apps"].items():
                mine[app["skill"]].append(float(one["answer"]["scores"][letter][field]))
            differences.append(statistics.mean(mine[True]) - statistics.mean(mine[False]))
            for side in sides:
                sides[side] += mine[side]
        mean, low, high = interval(differences)
        result[field] = {"with": round(statistics.mean(sides[True]), 2), "without": round(statistics.mean(sides[False]), 2),
                         "difference": round(mean, 2), "interval95": [round(low, 2), round(high, 2)] if low is not None else None,
                         "perReviewer": [round(d, 2) for d in differences]}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--apps", type=Path, required=True, help="Folder with r1, r2, … and sessions-*.json.")
    parser.add_argument("--out", type=Path, required=True, help="A folder that does not exist yet.")
    parser.add_argument("--judges", type=int, default=6)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--minutes", type=int, default=6, help="Time that the text allows a reviewer.")
    parser.add_argument("--port", type=int, default=4800)
    parser.add_argument("--model", default="claude-opus-5-6")
    parser.add_argument("--claude", default="claude")
    options = parser.parse_args(argv)
    claude = shutil.which(options.claude) or parser.error("Claude Code was not found")
    sides = {True: [], False: []}
    for file in sorted(options.apps.glob("sessions-*.json")):
        for row in json.loads(file.read_text(encoding="utf-8")):
            sides[row["skill"]].append(row["app"])
    chance = random.Random(options.seed)
    spec = options.spec.read_text(encoding="utf-8").split("## 진행 조건")[0]
    spec = spec[spec.index("# "):]
    text = (HERE / "judge.md").read_text(encoding="utf-8").replace("__MINUTES__", str(options.minutes))
    for names in sides.values():
        chance.shuffle(names)
    jobs = []
    for index, (yes, no) in enumerate(zip(pairs(sides[True], options.judges), reversed(pairs(sides[False], options.judges)))):
        apps = [{"app": a, "skill": True} for a in yes] + [{"app": a, "skill": False} for a in no]
        chance.shuffle(apps)
        folder = (options.out / f"reviewer-{index + 1}").resolve()
        for letter, app in zip("abcd", apps):
            shutil.copytree(options.apps / app["app"], folder / letter, ignore=shutil.ignore_patterns("dist", "node_modules", ".claude"))
        jobs.append((folder, dict(zip("abcd", apps)), text.replace("__PORT__", str(options.port + index * 10)) + "\n" + spec))
    with ThreadPoolExecutor(len(jobs)) as pool:
        answers = list(pool.map(lambda job: review(claude, options.model, job[0], job[2], options.minutes * 60 + 900), jobs))
    reviews = [{"apps": job[1], "seconds": seconds, "attempt": attempt, "answer": answer}
               for job, (answer, seconds, attempt) in zip(jobs, answers)]
    result = {"spec": options.spec.name, "model": options.model, "reviewers": len(reviews), "summary": summary(reviews), "reviews": reviews}
    (options.out / "scores.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=1))


if __name__ == "__main__":
    main()

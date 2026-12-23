#!/usr/bin/env python3
"""Let Claude Code build the app of one specification several times, with and without the skill.

Each session starts in an empty folder with the settings of nobody: no personal rules, no memory, no MCP
servers. The sessions with the skill get the plugin folder of this repository. Every session costs tokens
of the account that is signed in, and it runs commands in its folder. Use a machine that you can spare.

    python evals/make_apps.py --spec evals/specs/small.md --out ../apps --with 3 --without 3
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
TOOLS = "Read,Write,Edit,Glob,Grep,Bash,PowerShell,Skill,TodoWrite"


def session(claude, model, folder, prompt, plugin, limit):
    """One session. Returns what happened, without the answer of the model."""
    folder.mkdir(parents=True)
    command = [claude, "-p", "--model", model, "--setting-sources", "project", "--strict-mcp-config",
               "--mcp-config", '{"mcpServers":{}}', "--no-session-persistence", "--permission-mode", "acceptEdits",
               "--allowedTools", TOOLS, "--disallowedTools", "WebFetch,WebSearch,Agent,Task",
               "--output-format", "stream-json", "--verbose"]
    if plugin:
        command += ["--plugin-dir", str(plugin)]
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    started = time.time()
    try:
        run = subprocess.run(command, cwd=folder, env=env, input=prompt.encode("utf-8"), capture_output=True, timeout=limit)
        code, output = run.returncode, run.stdout
    except subprocess.TimeoutExpired as error:
        code, output = "timeout", error.stdout or b""
    log = folder.parent / "logs"
    log.mkdir(exist_ok=True)
    (log / (folder.name + ".jsonl")).write_bytes(output)
    skills, read, result = [], [], {}
    for line in output.decode("utf-8", "replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("type") == "result":
            result = {"subtype": row.get("subtype"), "num_turns": row.get("num_turns"), "usd": round(row.get("total_cost_usd") or 0, 2)}
        for part in (row.get("message") or {}).get("content") or [] if row.get("type") == "assistant" else []:
            if part.get("type") == "tool_use" and part["name"] == "Skill":
                skills.append(part["input"].get("skill"))
            if part.get("type") == "tool_use":  # with a tool for files or with a command such as cat
                read += re.findall(r"references[\\/]+([\w.-]+\.md)", json.dumps(part["input"]))
    return {"app": folder.name, "exit": code, "seconds": round(time.time() - started), "skills": skills,
            "references": sorted(set(read)), **result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="A folder that does not exist yet. Keep it outside this repository.")
    parser.add_argument("--with", dest="with_skill", type=int, default=3)
    parser.add_argument("--without", type=int, default=3)
    parser.add_argument("--first", type=int, default=1, help="Number of the first app, also used for its port.")
    parser.add_argument("--plugin", type=Path, default=ROOT / "plugins/webapp7")
    parser.add_argument("--model", default="claude-opus-5-6")
    parser.add_argument("--claude", default="claude", help="Executable of Claude Code.")
    parser.add_argument("--limit", type=int, default=1500, help="Seconds per session.")
    options = parser.parse_args(argv)
    claude = shutil.which(options.claude) or parser.error("Claude Code was not found")
    options.out.mkdir(parents=True, exist_ok=True)
    spec = options.spec.read_text(encoding="utf-8")
    jobs, called = [], []
    for index in range(options.with_skill + options.without):
        number = options.first + index
        plugin = options.plugin.resolve() if index < options.with_skill else None
        prompt = spec.replace("__PORT__", str(4100 + number))
        # The installed skill also starts by itself. The first sessions call it by name to be sure.
        by_name = plugin and index % 2 == 0
        if by_name:
            prompt = "/webapp7:webapp7 " + prompt
        jobs.append((claude, options.model, (options.out / f"r{number}").resolve(), prompt, plugin, options.limit))
        called.append("by name" if by_name else "found by itself" if plugin else None)
    with ThreadPoolExecutor(len(jobs)) as pool:
        rows = list(pool.map(lambda job: session(*job), jobs))
    for row, job, how in zip(rows, jobs, called):
        row.update(skill=bool(job[4]), called=how)
    file = options.out / f"sessions-{options.first}.json"
    file.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()

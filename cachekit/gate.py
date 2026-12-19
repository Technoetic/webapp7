#!/usr/bin/env python3
"""Audit one preview or block promotion unless both the HTTP and browser checks pass."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "cachekit"

from . import demo
from .pin import pin
from .policy import Blocked, audit, pair, read_plan, require
from .rehearsal import MISSING, rehearse, scenarios, serve


def verify(before, after, *, rollback=None, sample=False, http_only=False):
    if rollback is not None:
        require(dict(rollback, origin=before["origin"]) == before, "rollback_plan_mismatch")
    snapshots = pair(before, after)
    if rollback is not None:
        _, restored = pair(after, rollback)
        snapshots += (restored,)
    report = {"builds": [before["build"], after["build"]], "draft": before["draft"],
              "storage": before["storage"], "worker": bool(before["worker"]), "api": bool(before["api"]),
              "assets": [len(before["assets"]), len(after["assets"])],
              "scope": "example" if sample else "preview", "http": "passed",
              "rollbackHttp": "passed" if rollback is not None else "untested"}
    if http_only:
        return {**report, "status": "http-only"}
    passed = rehearse(before, after, snapshots, demo=sample)
    if sorted(passed) != sorted(scenarios(before)):
        raise Blocked("incomplete_gate")
    return {**report, "status": "passed", "checks": passed}


def sample_run(worker=False, http_only=False, fault=None):
    a, first = demo.preview("A", worker)
    b, second = demo.preview("B", worker)
    second.update({p: first[p] for p in a["assets"]})
    first.update({p: second[p] for p in b["assets"]})
    if fault == "version":
        second[b["version"]] = first[a["version"]]
    if fault == "missing":
        del second[next(iter(a["assets"]))]
    with serve(lambda p: first.get(p, MISSING)) as (a["origin"], _), \
            serve(lambda p: second.get(p, MISSING)) as (b["origin"], _):
        return verify(a, b, rollback=a, sample=True, http_only=http_only)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    local = commands.add_parser("pin", help="Hash enumerated files from a trusted local build.")
    local.add_argument("template")
    local.add_argument("--root", required=True)
    local.add_argument("--out", required=True)
    single = commands.add_parser("audit", help="HTTP preflight only. No browser or deployment approval.")
    single.add_argument("plan")
    gate = commands.add_parser("verify", help="Audit both previews and run the required Aside rehearsal.")
    gate.add_argument("before")
    gate.add_argument("after")
    gate.add_argument("--rollback", help="Also require B's assets and validators at a prepared rollback origin.")
    example = commands.add_parser("demo", help="Exercise the checks with local synthetic builds.")
    example.add_argument("--worker", action="store_true")
    example.add_argument("--http-only", action="store_true", help="Skip the browser in the demo only.")
    example.add_argument("--fault", choices=["version", "missing"], help="Intentionally fail the example preflight.")
    options = parser.parse_args(argv)
    result = {"schema": 1, "command": options.mode, "releaseAllowed": False}
    try:
        if options.mode == "pin":
            plan = pin(options.template, options.root, options.out)
            result.update(status="pinned", build=plan["build"], assets=len(plan["assets"]))
        elif options.mode == "audit":
            plan = read_plan(options.plan)
            audit(plan)
            result.update(status="http-only", build=plan["build"], assets=len(plan["assets"]))
        elif options.mode == "verify":
            rollback = read_plan(options.rollback) if options.rollback is not None else None
            result.update(verify(read_plan(options.before), read_plan(options.after), rollback=rollback))
            if result.get("status") != "passed" or not result.get("checks") or result.get("scope") != "preview":
                raise Blocked("incomplete_gate")
            result["releaseAllowed"] = True
        else:
            result.update(sample_run(options.worker, options.http_only, options.fault))
    except Blocked as error:
        result.update(status="blocked", reason=str(error))
    except (OSError, ValueError, RecursionError, TimeoutError):
        result.update(status="blocked", reason="invalid_input_or_environment")
    print(json.dumps(result, ensure_ascii=True))
    return 1 if result["status"] == "blocked" else 0


if __name__ == "__main__":
    sys.exit(main())

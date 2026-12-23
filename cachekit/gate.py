#!/usr/bin/env python3
"""Compare two builds on test servers and act out the deployment in a browser. Only `verify` can allow a release."""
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
from .policy import Blocked, audit, compare, on, read_plan
from .rehearsal import BROWSERS, rehearse


def verify(before, after, rollback, *, browser="auto", http_only=False, sample=False):
    """`rollback` is the address of a third server: the old build again, with the files of the new one still there."""
    back, snapshots = compare(before, after, rollback)
    report = {"builds": [before["build"], after["build"]], "assets": [len(before["assets"]), len(after["assets"])],
              "http": "passed"}
    if http_only:
        return {**report, "status": "http-only"}
    return {**report, **rehearse(before, after, back, snapshots, browser, sample), "status": "passed"}


def line(report, out):
    """The report as JSON. A program gets ASCII, a terminal gets every letter that it can show."""
    if not out.isatty():
        return json.dumps(report, ensure_ascii=True)
    return "".join(char if char.isprintable() and char.encode(out.encoding, "ignore") else json.dumps(char)[1:-1]
                   for char in json.dumps(report, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    local = commands.add_parser("pin", help="Write a plan with the hashes of a local build.")
    local.add_argument("template")
    local.add_argument("--root", required=True, help="Folder that is delivered at /")
    local.add_argument("--out", required=True)
    single = commands.add_parser("audit", help="Check what one test server delivers. No browser, no release.")
    single.add_argument("plan")
    gate = commands.add_parser("verify", help="Check both builds and the way back, then act out the deployment.")
    gate.add_argument("before")
    gate.add_argument("after")
    gate.add_argument("--rollback", required=True, metavar="ORIGIN",
                      help="Address of a server with the old build that still has the files of the new one.")
    example = commands.add_parser("demo", help="Try the checks with two made-up builds.")
    example.add_argument("--worker", action="store_true", help="With a service worker.")
    example.add_argument("--http-only", action="store_true", help="Leave out the browser.")
    example.add_argument("--fault", choices=sorted(demo.FAULTS), help="Break the app on purpose. The demo must then be blocked.")
    for command in (gate, example):
        command.add_argument("--browser", choices=BROWSERS, default="auto", help="auto: Aside if it is installed, else Chrome.")
    options = parser.parse_args(argv)
    result = {"schema": 2, "command": options.mode, "releaseAllowed": False}
    try:
        if options.mode == "pin":
            plan = pin(options.template, options.root, options.out)
            result.update(status="pinned", build=plan["build"], assets=len(plan["assets"]))
        elif options.mode == "audit":
            plan = read_plan(options.plan)
            audit(plan)
            result.update(status="http-only", build=plan["build"], assets=len(plan["assets"]))
        elif options.mode == "verify":
            before, after = on("before", read_plan, options.before), on("after", read_plan, options.after)
            result.update(verify(before, after, options.rollback, browser=options.browser))
            result["releaseAllowed"] = result["status"] == "passed"
        else:
            if options.fault:
                result["expected"] = demo.FAULTS[options.fault][0]
            with demo.servers(options.worker, options.fault) as (before, after, rollback):
                result.update(verify(before, after, rollback, browser=options.browser, http_only=options.http_only, sample=True))
    except Blocked as error:
        result.update(status="blocked", reason=error.code)
        result.update({key: value for key, value in (("side", error.side), ("path", error.path)) if value}, **error.details)
    except (OSError, ValueError, RecursionError) as error:
        result.update(status="blocked", reason="invalid_input_or_environment", message=str(error)[:300])
    print(line(result, sys.stdout))
    return 1 if result["status"] == "blocked" else 0


if __name__ == "__main__":
    sys.exit(main())

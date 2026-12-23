#!/usr/bin/env python3
"""Turn the raw files of the comparisons into results.json, the numbers behind the READMEs.

    python evals/summarize.py            writes results.json from raw.zip
    python evals/summarize.py --check    compares only
    python evals/summarize.py --pack ../raw    makes raw.zip from a folder first

Every comparison in raw.zip is a folder such as 0.7.0/round-2/small with the finished apps (apps/r1, apps/r2, …)
and what the other programs wrote about them: sessions.json (make_apps.py), measures.json (measure.py), http.json
(http.mjs) and, if somebody read the code, scores.json (judge_apps.py).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile
import zipfile

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.judge_apps import FIELDS, T, interval

RESULTS = Path(__file__).resolve().parent / "results.json"
RAW = RESULTS.with_name("raw.zip")
CODE = {".js", ".mjs", ".css", ".html"}
MADE = {"dist", "node_modules", "data"}  # written by the app itself


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def lines(app):
    """Lines of code that the session wrote, without what a hidden folder holds."""
    count = {"browser": 0, "server": 0, "tests": 0}
    files = 0
    for file in sorted(app.rglob("*")):
        parts = file.relative_to(app).parts
        if not file.is_file() or file.suffix not in CODE or parts[0] in MADE or parts[0].startswith("."):
            continue
        kind = "browser" if parts[0] == "src" else "tests" if parts[0].startswith(("test", "check")) else "server"
        count[kind] += len(file.read_text(encoding="utf-8").splitlines())
        files += 1
    return {**count, "files": files}


class Steps(dict):
    """The answers of one browser program. A step that ended with an error must not be taken for an answer."""

    def __getitem__(self, name):
        value = super().__getitem__(name)
        if isinstance(value, dict) and "error" in value:
            raise ValueError(f"{self['name']}: the step {name} ended with an error: {value['error']}")
        return value


def measured(parts):
    """What the browser saw. None means that the question does not arise, for example without a version file."""
    basics, deployments, network, others = (Steps(parts.get(name, {})) for name in ("basics", "deployments", "network", "others"))
    for part in (basics, deployments, network, others):
        if "fatal" in part:
            raise ValueError(f"{part.get('name')}: the measurement is not complete: {part['fatal']}")
    typed = [part[key]["kept"] for part in (basics, deployments) for key in part if key.startswith(("leave_", "deploy_"))]
    update = deployments["update"]["moves"]
    save = deployments["save_and_leave"]
    network["version_request"]  # If this step was lost, slow_version says that the app never asks.
    later = {}
    if others:  # The first apps were not asked these.
        search = others["failed_search"]
        later = {"opensAFile": others["file"]["ok"], "sendsAForm": others["form"]["ok"], "clearsTheRowsOfAFailedSearch": search["rows"] == 0, "offersToSearchAgain": search["again"]}
    return {
        "movesToTheNewBuild": update,
        # A tab that never took the new build cannot return to the old one.
        "movesBackToTheOldBuild": deployments["rollback"]["moves"] if update else None,
        "reloadsByItself": deployments["tab_return"]["reloaded"],
        "keepsTypedText": all(typed) and basics["failed_save"]["kept"],
        "staysOnTheScreenInstead": bool(basics["leave_note"]["stayed"]),
        "waitsForARunningSave": save["saved"] and save["requests"] == 1 and not save["cut"],
        "offersTryAgain": bool(basics["failed_list"]["again"]),
        "dropsTheOlderAnswer": basics["late_answer"]["ok"],
        "savesOnceOnADoubleClick": basics["double_save"]["requests"] == 1,
        "opensEveryAddress": all(basics["direct"].values()),
        "msUsual": network["usual_time"]["ms"], "msSlowVersion": network["slow_version"]["ms"], "msNoVersion": network["no_version"]["ms"],
        **later,
    }


def asked(answers):
    """What the server answered."""
    return {
        "pageHasAnEtag": answers["etag"], "missingFileIs404": answers["missingFile"].startswith("404"), "missingApiIs404": answers["missingApi"].startswith("404"),
        "unknownScreen": answers["unknownScreen"], "keepsOldFiles": answers["oldFileAfterDeployment"] == 200,
        "refusesFiveMegabytes": answers["fiveMegabytes"].startswith("413"), "savedAfterRestart": answers["savedAfterRestart"], "leaked": answers["leaked"],
    }


def comparison(folder):
    measures, http = (load(folder / name) for name in ("measures.json", "http.json"))
    apps = []
    for session in load(folder / "sessions.json"):
        name = session["app"]
        apps.append({"app": name, "skill": session["skill"], "called": session.get("called"), "seconds": session["seconds"], "usd": session["usd"], "lines": lines(folder / "apps" / name),
                     "browser": measured(measures[name]), "http": asked(http[name])})
    if not (folder / "scores.json").is_file():
        return {"apps": apps}
    scores = load(folder / "scores.json")
    reviews = [{"apps": {letter: app["app"] for letter, app in review["apps"].items()},
                "scores": {letter: {field: score[field] for field in FIELDS} for letter, score in review["answer"]["scores"].items()}}
               for review in scores["reviews"]]
    return {"apps": apps, "scores": scores["summary"], "reviews": reviews}


def together(parts):
    """The scores of several comparisons with one interval over all reviewers. Every reviewer read two apps of each side."""
    result = {}
    for field in FIELDS:
        sides = {True: [], False: []}
        for part in parts:
            skill = {app["app"]: app["skill"] for app in part["apps"]}
            for review in part["reviews"]:
                for side, means in sides.items():
                    means.append(statistics.mean(review["scores"][letter][field] for letter, app in review["apps"].items() if skill[app] is side))
        mean, low, high = interval([a - b for a, b in zip(sides[True], sides[False])])
        result[field] = {"with": round(statistics.mean(sides[True]), 2), "without": round(statistics.mean(sides[False]), 2),
                         "difference": round(mean, 2), "interval95": [round(low, 2), round(high, 2)]}
    return result


def by_app(parts, field="overall"):
    """Difference and 95% interval with the app as the unit: one number per app, the mean over its reviewers.

    Student's t for two groups with a common variance. Several comparisons: the mean of their differences, with the
    variance within all groups together. This is not in results.json.
    """
    differences, squares, freedom, shares = [], 0, 0, 0
    for part in parts:
        given = {app["app"]: [] for app in part["apps"]}
        for review in part["reviews"]:
            for letter, app in review["apps"].items():
                given[app].append(review["scores"][letter][field])
        sides = [[statistics.mean(given[app["app"]]) for app in part["apps"] if app["skill"] is side] for side in (True, False)]
        differences.append(statistics.mean(sides[0]) - statistics.mean(sides[1]))
        for side in sides:
            squares += sum((mean - statistics.mean(side)) ** 2 for mean in side)
            freedom += len(side) - 1
            shares += 1 / len(side)
    mean = statistics.mean(differences)
    half = T[min(freedom, 30) - 1] * math.sqrt(squares / freedom * shares) / len(parts)
    return mean, mean - half, mean + half


def summarize(raw):
    result = {"model": "claude-opus-5-6", "comparisons": {}, "together": {}}
    for file in sorted(raw.rglob("sessions.json")):
        name = file.parent.relative_to(raw).as_posix()
        result["comparisons"][name] = comparison(file.parent)
    rounds = sorted({name.rpartition("/")[0] for name, part in result["comparisons"].items() if "reviews" in part})
    for name in rounds:
        result["together"][name] = together([value for key, value in result["comparisons"].items() if key.rpartition("/")[0] == name])
    return result


def pack(folder):
    """The same folder always gives the same archive."""
    with zipfile.ZipFile(RAW, "w") as archive:
        for file in sorted(folder.rglob("*"), key=lambda path: path.relative_to(folder).as_posix()):
            if file.is_file():
                info = zipfile.ZipInfo(file.relative_to(folder).as_posix(), date_time=(2026, 12, 23, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Compare with results.json and write nothing.")
    parser.add_argument("--pack", type=Path, metavar="FOLDER", help="Make raw.zip from the raw files in this folder.")
    options = parser.parse_args(argv)
    if options.pack:
        pack(options.pack)
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(RAW) as archive:
        archive.extractall(folder)
        text = json.dumps(summarize(Path(folder)), ensure_ascii=False, indent=1) + "\n"
    if options.check:
        same = RESULTS.read_text(encoding="utf-8") == text
        print("OK: results.json follows from the raw files." if same else "ERROR: results.json differs from the raw files.")
        return 0 if same else 1
    RESULTS.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", RESULTS.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Write the numbers of evals/results.json into the READMEs and draw their chart.

    python tools/show_results.py            writes README.md, README.ko.md, evals/README.md and docs/art/scores-*.svg
    python tools/show_results.py --check    compares only

The parts between <!-- numbers: NAME --> and <!-- /numbers --> belong to this program. Do not edit them by hand.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals import summarize  # noqa: E402

COMPARISON = "0.7.0/round-2"
REPAIRED = "0.7.1/round-1"  # Six apps made with the guide of this version. Nobody scored them.
SIZES = ("small", "large")
READMES = {"en": "README.md", "ko": "README.ko.md"}
ROUNDS = {"0.6.0/round-1": "v0.6.0", "0.7.0/round-1": "v0.7.0, first try", COMPARISON: "v0.7.0, second try"}

# What a person using the app notices. (English, Korean, question to one app)
NOTICED = [
    ("An open tab gets the new version at the next screen change", "열려 있던 탭이 다음 화면에서 새 판으로 바뀜",
     lambda app: app["browser"]["movesToTheNewBuild"] == 1),
    ("After a rollback it returns to the old version the same way", "되돌리면 다음 화면에서 옛 판으로 돌아감",
     lambda app: app["browser"]["movesBackToTheOldBuild"] == 1),
    ("Typed text survives screen changes, a deployment and a failed save", "쓰던 글이 화면 이동·배포·저장 실패에도 남음",
     lambda app: app["browser"]["keepsTypedText"]),
    ("After leaving during a save the app still gets the answer", "저장 중에 화면을 옮겨도 앱이 저장 결과를 받음",
     lambda app: app["browser"]["waitsForARunningSave"]),
    ("A failed load offers “Try again”", "불러오기에 실패하면 ‘다시 시도’가 나옴",
     lambda app: app["browser"]["offersTryAgain"]),
]
# What the server does.
SERVED = [
    ("An unknown address answers with status 404", "없는 주소는 상태 404로 답함", lambda app: app["http"]["unknownScreen"].startswith("404")),
    ("The page has an `ETag`", "페이지에 `ETag`가 있음", lambda app: app["http"]["pageHasAnEtag"]),
    ("Files of the previous build stay after a deployment", "배포한 뒤에도 이전 판의 파일이 남음", lambda app: app["http"]["keepsOldFiles"]),
    ("A body of 5 MB is refused with 413", "5 MB짜리 요청을 413으로 거절함", lambda app: app["http"]["refusesFiveMegabytes"]),
    ("Brings a check of its own", "스스로 돌리는 검사가 딸려 있음", lambda app: app["lines"]["tests"] > 0),
]
# What nobody had asked before 0.7.0 was published.
LATER = [
    ("A link to a file of the site opens the file", lambda app: app["browser"]["opensAFile"]),
    ("A form that the browser sends reaches the server", lambda app: app["browser"]["sendsAForm"]),
    ("After a failed search no old rows stay in the table", lambda app: app["browser"]["clearsTheRowsOfAFailedSearch"]),
    ("A failed search offers “Try again”", lambda app: app["browser"]["offersToSearchAgain"]),
]
# Both sides did these right every time. The tests hold that to be true.
EQUAL = [
    lambda app: app["browser"]["opensEveryAddress"], lambda app: app["browser"]["dropsTheOlderAnswer"],
    lambda app: app["browser"]["savesOnceOnADoubleClick"], lambda app: app["http"]["missingFileIs404"],
    lambda app: app["http"]["missingApiIs404"], lambda app: app["http"]["savedAfterRestart"],
]
# In the order of the difference, the whole at the end.
JUDGED = [
    ("robust", "Handles trouble", "문제 상황에 강함"), ("maintain", "Easy to extend", "고치고 더하기 쉬움"), ("meets", "Meets the request", "요구를 지킴"),
    ("readable", "Easy to read", "읽기 쉬움"), ("simple", "No bigger than needed", "크기에 맞게 단순함"), ("overall", "Overall", "종합"),
]
WORDS = {
    "en": {"with": "With webapp7", "made": "With webapp7 {}", "without": "Without", "of": "{} of {}", "head": "Twelve apps, one agent"},
    "ko": {"with": "webapp7 있음", "made": "webapp7 {} 있음", "without": "없음", "of": "{}/{}", "head": "앱 12개, 같은 에이전트"},
}
THEMES = {
    "light": {"text": "#1f2328", "quiet": "#59636e", "grid": "#d1d9e0", "with": "#257de0", "without": "#59636e", "page": "#ffffff"},
    "dark": {"text": "#f0f6fc", "quiet": "#9198a1", "grid": "#3d444d", "with": "#338ced", "without": "#9198a1", "page": "#0d1117"},
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', 'Malgun Gothic', 'Apple SD Gothic Neo', Helvetica, Arial, sans-serif"


class Facts:
    def __init__(self, results):
        self.parts = {size: results["comparisons"][f"{COMPARISON}/{size}"] for size in SIZES}
        self.scores = results["together"][COMPARISON]
        self.sides = {side: [app for part in self.parts.values() for app in part["apps"] if app["skill"] is side] for side in (True, False)}
        self.reviewers = sum(len(part["reviews"]) for part in self.parts.values())

    def count(self, question):
        return [(sum(1 for app in self.sides[side] if question(app)), len(self.sides[side])) for side in (True, False)]

    def span(self, size, value):
        """Lowest and highest value of the apps with and without the skill."""
        rows = []
        for side in (True, False):
            values = [value(app) for app in self.parts[size]["apps"] if app["skill"] is side]
            rows.append((min(values), max(values)))
        return rows


def minutes(span, language):
    low, high = (value / 60 for value in span)
    return f"{low:.1f}–{high:.1f}" + (" min" if language == "en" else "분")


def dollars(span):
    return "${:.2f}–{:.2f}".format(*span)


def numbers(span):
    return "{:,}–{:,}".format(*span)


def table(rows, language):
    words = WORDS[language]
    made = words["made"].format(COMPARISON.partition("/")[0])  # the version of the plugin
    lines = [f"| {words['head']} | {made} | {words['without']} |", "|---|---:|---:|"]
    return "\n".join(lines + [f"| {name} | {first} | {second} |" for name, first, second in rows])


def counted(facts, questions, language):
    rows = []
    for english, korean, question in questions:
        first, second = (WORDS[language]["of"].format(*pair) for pair in facts.count(question))
        rows.append((english if language == "en" else korean, f"**{first}**" if first != second else first, second))
    return rows


def short(facts, language):
    en = language == "en"
    score = facts.scores
    rows = counted(facts, NOTICED, language)
    for name, label in (("overall", "Reviewers: overall, 1 to 5 points" if en else "심사 점수: 종합(1–5점)"),
                        ("simple", "Reviewers: no bigger than needed" if en else "심사 점수: 크기에 맞게 단순함")):
        first, second = score[name]["with"], score[name]["without"]
        rows.append((label, f"**{first:.2f}**" if first > second else f"{first:.2f}", f"**{second:.2f}**" if second > first else f"{second:.2f}"))
    times = [minutes((min(a[0], b[0]), max(a[1], b[1])), language) for a, b in zip(*(facts.span(size, lambda app: app["seconds"]) for size in SIZES))]
    rows.append(("Time the agent needed" if en else "에이전트가 쓴 시간", times[0], f"**{times[1]}**"))
    return table(rows, language)


def full(facts, language):
    en = language == "en"
    late = max(value for app in facts.sides[True] for value in app["browser"]["msSlowVersion"]) / 1000
    assert not any(app["browser"]["msSlowVersion"] for app in facts.sides[False])
    rows = counted(facts, SERVED, language)
    rows.append(("Slowest screen change while the version file takes 3 seconds", f"{late:.2f} s", "never asks") if en
                else ("버전 응답이 3초 걸릴 때 가장 느린 화면 이동", f"{late:.2f}초", "묻지 않음"))
    for size, english, korean in (("small", "Small app", "작은 앱"), ("large", "Larger app", "큰 앱")):
        times, prices = (facts.span(size, lambda app: app[key]) for key in ("seconds", "usd"))
        rows.append((f"{english}: time, tokens at list price" if en else f"{korean}: 시간, 토큰값(정가)",
                     *(f"{minutes(time, language)}, {dollars(price)}" for time, price in zip(times, prices))))
        rows.append((f"{english}: lines of code without tests" if en else f"{korean}: 시험을 뺀 코드 줄 수",
                     *(numbers(span) for span in facts.span(size, lambda app: app["lines"]["browser"] + app["lines"]["server"]))))
    return table(rows, language)


def scores(facts, language):
    en = language == "en"
    low, high = facts.scores["overall"]["interval95"]
    least, most = (-value for value in reversed(facts.scores["simple"]["interval95"]))
    assert 0 < low < high and 0 < least < most  # Otherwise the sentence below is wrong.
    said = "; ".join(f"{english if en else korean} {facts.scores[name]['with']:.2f} / {facts.scores[name]['without']:.2f}" for name, english, korean in JUDGED)
    alt = (f"Scores of {facts.reviewers} reviewers, with webapp7 / without: {said}." if en
           else f"심사자 {facts.reviewers}명의 점수, webapp7 있음 / 없음: {said}.")
    text = (f"Overall, webapp7 is ahead by {low:.2f} to {high:.2f} points. In “no bigger than needed” it is behind by {least:.2f} to {most:.2f}.\n"
            f"Both are 95% intervals over the {facts.reviewers} reviewers." if en
            else f"종합은 webapp7 쪽이 {low:.2f}–{high:.2f}점 앞서고, ‘크기에 맞게 단순함’은 {least:.2f}–{most:.2f}점 뒤집니다.\n"
                 f"둘 다 심사자 {facts.reviewers}명의 95% 구간입니다.")
    return (f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="docs/art/scores-dark.{language}.svg">\n'
            f'  <img src="docs/art/scores-light.{language}.svg" width="560" alt="{alt}">\n</picture>\n\n{text}')


def signed(value):
    return f"{value:+.2f}".replace("-", "−") if value else "0.00"


def gap(score):
    """Difference and interval of one question."""
    low, high = (signed(value) for value in score["interval95"])
    return f"{signed(score['difference'])} ({low} to {high})"


def grid(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|---" * len(head) + "|", *("| " + " | ".join(row) + " |" for row in rows)])


def gist(results):
    score = results["together"][COMPARISON]
    better, plainer = score["overall"]["difference"], -score["simple"]["difference"]
    price = {side: sum(app["usd"] for size in SIZES for app in results["comparisons"][f"{COMPARISON}/{size}"]["apps"] if app["skill"] is side) for side in (True, False)}
    assert better > 0 and plainer > 0 and 0.95 < price[True] / price[False] < 1.05  # Otherwise the sentences below are wrong.
    return ("**In short:** in our second try the apps with webapp7 did better while they were used: updates, typed text, failures.\n"
            f"Reviewers preferred them overall by {better:.2f} points on a scale from 1 to 5, and found them {plainer:.2f} points less simple. The\n"
            "agent needed more time. The tokens cost about the same.")


def rounds(results):
    """The scores of every comparison, and of the published one also for each request."""
    parts = [results["together"][name] for name in ROUNDS] + [results["comparisons"][f"{COMPARISON}/{size}"]["scores"] for size in SIZES]
    rows = [[english, *(gap(part[name]) for part in parts)] for name, english, _ in JUDGED]
    return grid(["With minus without", *ROUNDS.values(), "of it: small app", "of it: larger app"], rows)


def by_app(results):
    """The same difference with the app as the unit and not the reviewer."""
    parts = [results["comparisons"][f"{COMPARISON}/{size}"] for size in SIZES]
    both, small, large = ((signed(round(value, 2)) for value in summarize.by_app(some)) for some in (parts, parts[:1], parts[1:]))
    said = lambda numbers: "{} ({} to {})".format(*numbers)
    assert summarize.by_app(parts)[1] > 0 > summarize.by_app(parts[1:])[1]  # Otherwise the last sentence is wrong.
    return (f"Overall {said(both)} for both requests together, {said(small)} for the small app and {said(large)}\n"
            "for the larger one. So the larger app alone does not show a difference.")


def repaired(results):
    """The apps of the published comparison and the later ones from the same requests."""
    whole = {name: {size: results["comparisons"][f"{name}/{size}"]["apps"] for size in SIZES} for name in (COMPARISON, REPAIRED)}
    groups = [{size: [app for app in whole[name][size] if app["skill"] is skill] for size in SIZES} for name, skill in ((COMPARISON, True), (COMPARISON, False), (REPAIRED, True))]
    every = [[app for apps in group.values() for app in apps] for group in groups]
    right = lambda apps, questions: f"{sum(bool(question(app)) for app in apps for question in questions)} of {len(apps) * len(questions)}"
    ten = [question for *_, question in NOTICED + SERVED]
    if not all(question(app) for app in every[2] for question in [*ten, *EQUAL, *(question for _, question in LATER)]):
        raise ValueError("the documents say that all apps made with this version did everything right")
    span = lambda apps, value: (min(map(value, apps)), max(map(value, apps)))
    rows = [[text, *(right(apps, [question]) for apps in every)] for text, question in LATER]
    rows.append(["The ten questions of the README, over six apps", *(right(apps, ten) for apps in every)])
    for size, label in zip(SIZES, ("Small app", "Larger app")):
        rows.append([f"{label}: time, tokens at list price", *(f"{minutes(span(group[size], lambda app: app['seconds']), 'en')}, {dollars(span(group[size], lambda app: app['usd']))}" for group in groups)])
        rows.append([f"{label}: lines of code without tests", *(numbers(span(group[size], lambda app: app["lines"]["browser"] + app["lines"]["server"])) for group in groups)])
    return grid(["Six apps each", "With 0.7.0", "Without", "With 0.7.1"], rows)


def limits(results):
    """The conditions from before the first try of v0.7.0, and what came out in every comparison."""
    columns = []
    for name in ROUNDS:
        parts = {size: results["comparisons"].get(f"{name}/{size}") for size in SIZES}
        parts = {size: part for size, part in parts.items() if part}
        apps = [app for part in parts.values() for app in part["apps"] if app["skill"]]
        simple = [part["scores"]["simple"]["difference"] for part in parts.values()]
        late = [max(app["browser"]["msSlowVersion"]) for app in apps]
        moves = sum(app["browser"]["movesToTheNewBuild"] == app["browser"]["movesBackToTheOldBuild"] == 1 for app in apps)
        kept = sum(app["browser"]["keepsTypedText"] for app in apps)
        low = results["together"][name]["overall"]["interval95"][0]
        verdict = lambda good, text: f"{text}: {'yes' if good else '**no**'}"
        columns.append([
            verdict(min(simple) >= -0.8, " and ".join(signed(value) for value in simple)),
            verdict(max(late) <= 500, f"{min(late) / 1000:.2f}–{max(late) / 1000:.2f} s"),
            verdict(moves == len(apps), f"{moves} of {len(apps)}"), verdict(kept == len(apps), f"{kept} of {len(apps)}"), verdict(low > -0.2, signed(low)),
        ])
    asked = ["“No bigger than needed”: at most 0.8 behind, for each request", "The version file takes 3 seconds: every app still changes the screen within 0.5",
             "Otherwise every app takes the new build at the first change, and the old one after a rollback", "Typed text is always kept",
             "Overall: the lower end of the interval is above −0.2"]
    return grid(["Condition for the apps with the skill", *ROUNDS.values()], [[text, *cells] for text, *cells in zip(asked, *columns)])


def apps(results):
    """One line for every app of the published comparison."""
    yes = lambda value: "yes" if value else "no"
    rows = []
    for size, label in zip(SIZES, ("small", "larger")):
        for app in results["comparisons"][f"{COMPARISON}/{size}"]["apps"]:
            browser, http, lines = app["browser"], app["http"], app["lines"]
            update = lambda moves: "never" if moves is None else f"change {moves}"
            rows.append([app["app"], label, app["called"] or "—", f"{app['seconds'] / 60:.1f} min", f"${app['usd']:.2f}", f"{lines['browser'] + lines['server']:,} + {lines['tests']}", str(lines["files"]),
                         update(browser["movesToTheNewBuild"]), update(browser["movesBackToTheOldBuild"]), yes(browser["keepsTypedText"]), yes(browser["waitsForARunningSave"]),
                         yes(browser["offersTryAgain"]), yes(http["pageHasAnEtag"]), http["unknownScreen"][:3], yes(http["keepsOldFiles"])])
    return grid(["App", "Request", "Skill", "Time", "Tokens", "Lines + tests", "Files", "New build at", "Old build at", "Text kept", "Answer to a save", "Try again", "`ETag`", "Unknown address", "Old files stay"], rows)


def draw(facts, language, theme):
    """A dot for each side on one line per question. Dot and ring differ without color as well."""
    color, words = THEMES[theme], WORDS[language]
    left, right, top, row = 184, 440, 72, 36
    at = lambda value: round(left + (value - 3) * (right - left) / 2, 1)  # The axis goes from 3 to 5.
    bottom = top + row * len(JUDGED) + 6
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 {bottom + 48}" font-family="{FONT}" font-size="15" fill="{color["text"]}">']
    parts += [f'<circle cx="{left + 7}" cy="22" r="7" fill="{color["with"]}"/><text x="{left + 21}" y="27">{words["with"]}</text>',
              f'<circle cx="{left + 157}" cy="22" r="6.5" fill="{color["page"]}" stroke="{color["without"]}" stroke-width="2.5"/>'
              f'<text x="{left + 171}" y="27">{words["without"]}</text>']
    for step in range(5):
        x = at(3 + step / 2)
        parts.append(f'<path d="M{x} {top - 18}V{bottom}" stroke="{color["grid"]}"/>'
                     f'<text x="{x}" y="{bottom + 20}" font-size="14" text-anchor="middle" fill="{color["quiet"]}">{3 + step / 2:g}</text>')
    note = "points from 1 to 5, the axis starts at 3" if language == "en" else "1점부터 5점까지, 눈금은 3점부터"
    parts.append(f'<text x="{(left + right) / 2}" y="{bottom + 41}" font-size="14" text-anchor="middle" fill="{color["quiet"]}">{note}</text>')
    for index, (name, english, korean) in enumerate(JUDGED):
        y = top + row * index + (6 if name == "overall" else 0)
        first, second = facts.scores[name]["with"], facts.scores[name]["without"]
        low, high = sorted((first, second))
        if name == "overall":
            parts.append(f'<path d="M12 {y - 19.5}H{right + 28}" stroke="{color["grid"]}"/>')
        weight = ' font-weight="600"' if name == "overall" else ""
        parts.append(f'<text x="12" y="{y + 5}"{weight}>{english if language == "en" else korean}</text>')
        parts.append(f'<path d="M{at(low)} {y}H{at(high)}" stroke="{color["grid"]}" stroke-width="3"/>')
        ring = f'<circle cx="{at(second)}" cy="{y}" r="6.5" fill="{color["page"]}" stroke="{color["without"]}" stroke-width="2.5"/>'
        dot = f'<circle cx="{at(first)}" cy="{y}" r="{7 if high - low > 0.1 else 4}" fill="{color["with"]}"/>'  # inside the ring if they meet
        parts += [ring, dot]
        for value, x, anchor in ((low, at(low) - 13, "end"), (high, at(high) + 13, "start")):
            halo = f'stroke="{color["page"]}" stroke-width="4" paint-order="stroke"'  # keeps the numbers clear of the grid
            parts.append(f'<text x="{round(x, 1)}" y="{y + 5}" font-size="14" text-anchor="{anchor}"{weight} {halo}>{value:.2f}</text>')
    return "\n".join(parts) + "\n</svg>\n"


def filled(text, blocks):
    """The README with fresh blocks. Every block has to be there once."""
    for name, block in blocks.items():
        text, times = re.subn(rf"(<!-- numbers: {name} -->\n).*?(<!-- /numbers -->)", lambda found: f"{found[1]}{block}\n{found[2]}", text, flags=re.S)
        if times != 1:
            raise ValueError(f"the block {name} is there {times} times")
    return text


def build(root=ROOT):
    results = json.loads((root / "evals/results.json").read_text(encoding="utf-8"))
    facts = Facts(results)
    for question in EQUAL:
        if any(done != total for done, total in facts.count(question)):
            raise ValueError("the READMEs say that both sides did this right every time")
    files = {}
    for language, name in READMES.items():
        blocks = {"short": short(facts, language), "full": full(facts, language), "scores": scores(facts, language)}
        files[name] = filled((root / name).read_text(encoding="utf-8"), blocks)
        for theme in THEMES:
            files[f"docs/art/scores-{theme}.{language}.svg"] = draw(facts, language, theme)
    name = "evals/README.md"
    files[name] = filled((root / name).read_text(encoding="utf-8"), {"gist": gist(results), "limits": limits(results), "rounds": rounds(results), "by-app": by_app(results), "apps": apps(results), "repaired": repaired(results)})
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Compare and write nothing.")
    check = parser.parse_args(argv).check
    stale = 0
    for name, text in build().items():
        path = ROOT / name
        if path.is_file() and path.read_bytes() == text.encode("utf-8"):
            continue
        stale += 1
        if check:
            print(f"ERROR: {name} differs from evals/results.json", file=sys.stderr)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
            print("wrote", name)
    if check and not stale:
        print("OK: the numbers and the chart of the READMEs follow from evals/results.json")
    return int(check and stale > 0)


if __name__ == "__main__":
    sys.exit(main())

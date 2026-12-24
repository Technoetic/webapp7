# How webapp7 was measured

Does an agent build better web apps with this skill than without it? This folder has everything needed to check
the answer: both requests, the programs, and the raw files with every app that came out.

<!-- numbers: gist -->
**In short:** in our second try the apps with webapp7 did better while they were used: updates, typed text, failures.
Reviewers preferred them overall by 0.24 points on a scale from 1 to 5, and found them 0.63 points less simple. The
agent needed more time. The tokens cost about the same.
<!-- /numbers -->

## How it was done

1. **Two requests.** [A small one](specs/small.md) with three screens (equipment checks) and
   [a larger one](specs/large.md) with nine (a store of materials). They say what the app does, how it is built and
   deployed, and that ten or twenty minutes have to be enough. They do not mention caches or open tabs. The larger one
   wants a refused form to keep what was typed. Apart from that they are silent about text that is not saved yet.
2. **Twelve sessions.** [`make_apps.py`](make_apps.py) starts Claude Code in an empty folder for each app: no
   personal rules, no memory, no web tools. Three of each request have the plugin, three do not. Two of the three get
   its name in the request, the third has to find the skill by itself. It did so every time.
3. **A browser.** [`measure.py`](measure.py) tries every app with [`probe.js`](probe.js): it opens each address,
   fails and delays answers, types without saving, deploys a new version and goes back. [`relay.mjs`](relay.mjs)
   stands between the browser and the app for that.
4. **Requests without a browser.** [`http.mjs`](http.mjs) asks for headers, missing files, unknown addresses and a
   body of 5 MB, and looks whether saved data and old files survive a deployment.
5. **Twelve reviewers.** [`judge_apps.py`](judge_apps.py) gives each reviewer, again a clean session, four apps
   named a to d: two with the skill and two without, in random order. [`judge.md`](judge.md) is all that they are told. They
   read the code and score it.
6. **Numbers.** [`summarize.py`](summarize.py) turns the raw files into [`results.json`](results.json), and
   `tools/show_results.py` puts them into the tables here and in the READMEs. CI repeats both and compares.

Both requests and the text for the reviewers are in Korean, as they were used. Model: Claude Opus 5.6, 2026-12-23.

## Two tries, and the version before

Version 0.6.0 was measured with the small request only: six apps with the skill and three without. They were safe but
heavy, and a slow version file held up every screen. So we wrote down five conditions for 0.7.0 before we
changed anything. If a try missed one, the guide would be changed and all twelve apps built anew, three times at most.

<!-- numbers: limits -->
| Condition for the apps with the skill | v0.6.0 | v0.7.0, first try | v0.7.0, second try |
|---|---|---|---|
| “No bigger than needed”: at most 0.8 behind, for each request | −1.57: **no** | −0.83 and −0.55: **no** | −0.66 and −0.60: yes |
| The version file takes 3 seconds: every app still changes the screen within 0.5 | 2.03–3.74 s: **no** | 0.32–0.47 s: yes | 0.32–0.33 s: yes |
| Otherwise every app takes the new build at the first change, and the old one after a rollback | 6 of 6: yes | 6 of 6: yes | 6 of 6: yes |
| Typed text is always kept | 6 of 6: yes | 6 of 6: yes | 6 of 6: yes |
| Overall: the lower end of the interval is above −0.2 | −0.15: yes | +0.27: yes | +0.12: yes |
<!-- /numbers -->

The first try narrowly missed the first condition, so the guide became shorter. It was also more expensive: the
tokens cost 22% more than without the skill, and the small app took three times as long. **The second try is the one
in the README.** Its sessions read the pages of 0.7.0. What 0.7.1 changes in them, and six more apps, are
[further down](#what-the-questions-had-missed). 0.7.2 changes only the version number in these pages.

The conditions came into this repository together with the results, so you have to take our word for the order.

Differences between the scores with and without the skill, with 95% intervals over the reviewers:

<!-- numbers: rounds -->
| With minus without | v0.6.0 | v0.7.0, first try | v0.7.0, second try | of it: small app | of it: larger app |
|---|---|---|---|---|---|
| Handles trouble | +1.06 (+0.68 to +1.44) | +0.94 (+0.82 to +1.05) | +0.60 (+0.43 to +0.78) | +0.43 (+0.16 to +0.69) | +0.78 (+0.62 to +0.95) |
| Easy to extend | +0.47 (+0.16 to +0.77) | +0.60 (+0.36 to +0.83) | +0.59 (+0.42 to +0.76) | +0.79 (+0.63 to +0.95) | +0.38 (+0.20 to +0.57) |
| Meets the request | +0.08 (−0.01 to +0.18) | +0.05 (−0.01 to +0.10) | +0.01 (−0.04 to +0.05) | +0.03 (−0.05 to +0.10) | −0.01 (−0.09 to +0.07) |
| Easy to read | −0.61 (−0.75 to −0.47) | −0.05 (−0.20 to +0.10) | −0.05 (−0.14 to +0.04) | 0.00 (−0.14 to +0.14) | −0.09 (−0.25 to +0.06) |
| No bigger than needed | −1.57 (−1.74 to −1.40) | −0.69 (−0.84 to −0.54) | −0.63 (−0.75 to −0.51) | −0.66 (−0.84 to −0.48) | −0.60 (−0.83 to −0.37) |
| Overall | +0.15 (−0.15 to +0.45) | +0.40 (+0.27 to +0.54) | +0.24 (+0.12 to +0.36) | +0.25 (+0.03 to +0.47) | +0.23 (+0.04 to +0.43) |
<!-- /numbers -->

In every comparison the skill is ahead where something goes wrong or has to be extended, and behind where code should be
short.

These intervals only say how much the reviewers differ. Those who read the same four apps are not independent, and more
apps could come out differently. With the app as the unit, three against three for each request:

<!-- numbers: by-app -->
Overall +0.24 (+0.11 to +0.37) for both requests together, +0.25 (+0.11 to +0.39) for the small app and +0.23 (−0.04 to +0.51)
for the larger one. So the larger app alone does not show a difference.
<!-- /numbers -->

## Every app of the second try

<!-- numbers: apps -->
| App | Request | Skill | Time | Tokens | Lines + tests | Files | New build at | Old build at | Text kept | Answer to a save | Try again | `ETag` | Unknown address | Old files stay |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| r1 | small | by name | 5.7 min | $0.79 | 516 + 72 | 17 | change 1 | change 1 | yes | yes | yes | yes | 404 | yes |
| r2 | small | found by itself | 5.0 min | $0.76 | 526 + 74 | 18 | change 1 | change 1 | yes | yes | yes | yes | 404 | yes |
| r3 | small | by name | 5.5 min | $0.72 | 499 + 78 | 18 | change 1 | change 1 | yes | yes | yes | yes | 404 | yes |
| r4 | small | — | 3.4 min | $0.81 | 473 + 0 | 5 | never | never | yes | yes | no | no | 200 | yes |
| r5 | small | — | 3.4 min | $0.86 | 565 + 0 | 5 | change 2 | change 2 | yes | yes | no | no | 200 | yes |
| r6 | small | — | 3.3 min | $0.79 | 509 + 0 | 5 | change 2 | change 2 | yes | yes | no | no | 200 | yes |
| r11 | larger | by name | 9.1 min | $1.44 | 922 + 108 | 26 | change 1 | change 1 | yes | yes | yes | yes | 404 | yes |
| r12 | larger | found by itself | 14.9 min | $1.51 | 1,077 + 125 | 31 | change 1 | change 1 | yes | yes | yes | yes | 404 | yes |
| r13 | larger | by name | 13.2 min | $1.69 | 935 + 107 | 26 | change 1 | change 1 | yes | yes | yes | yes | 404 | yes |
| r14 | larger | — | 7.5 min | $1.40 | 1,161 + 153 | 9 | change 1 | change 2 | no | yes | no | no | 200 | no |
| r15 | larger | — | 7.9 min | $1.77 | 1,030 + 0 | 10 | change 1 | change 1 | no | no | no | no | 200 | no |
| r16 | larger | — | 8.4 min | $1.37 | 1,022 + 124 | 12 | change 1 | change 1 | no | no | no | no | 200 | no |
<!-- /numbers -->

“Tokens” is the list price of the session. “Change 1” means at the first change of the screen after the deployment,
“never” that the app only shows a notice with a button and loads nothing by itself. An app that asks “Leave without
saving?” would count as keeping the text. None of these twelve did that. “Answer to a save” is about somebody who
opens another screen while a save is running: does the app still get the answer? The save itself arrived in all
twelve apps, once.

What the reviewers wrote as the worst point of each app is in `scores.json` of the raw files. The usual ones:

- **With webapp7:** many small files and classes for an app of this size. Saving renames a file once and does not
  try again if Windows has it locked for a moment. Except for 404 the screen shows a general text and not the reason
  that the server gave. In one app (r3) the old rows stay in the table when a search fails. That comes from the
  starter app of 0.7.0. The other five had repaired it. Who sends a booking again because the answer was
  lost can book it twice (r11 and r13, and all three larger apps without the skill). Three apps answer a wrong
  method with 404 and not with 405 (r2, r12, r13), and only r12 brings a README. Of the apps without the skill all
  answer 405, and five bring a README.
- **Without:** no time limit for requests, so a silent server blocks the save button for good. If a save fails
  after the person has left the screen, nobody is told. The small apps have no tests.

We found three more in the starter app of 0.7.0:

- Its check waits for ever if the server does not start. All six apps with the skill had repaired that.
- If the browser refuses `sessionStorage`, a ticket cannot be opened or saved.
- It needs `AbortSignal.any`: Chrome or Edge 116, Firefox 124, Safari 17.4. An older browser shows “The server does not
  answer”. Its colours also need `light-dark()`: Chrome or Edge 123, Safari 17.5. The guide did not say so.

## What the questions had missed

After 0.7.0 was out, we had the whole repository reviewed once more, again by sessions of the same model. They found a
fault that no question had asked about, in all six apps with the skill: the router takes every link and every form of
the site for itself. A link to a file, or a form that the browser sends, ends in “There is no screen at this address”.
The starter app did that, and the agents had copied it.

Version 0.7.1 repairs the starter app and the guide. That also ends the three faults of the starter app above and the
old rows after a failed search. Its server still renames a saved file only once. Then the program asked the twelve apps
of the second try what it had not asked before. And the agent made six more apps from the same two requests, with the
repaired guide:

<!-- numbers: repaired -->
| Six apps each | With 0.7.0 | Without | With 0.7.1 |
|---|---|---|---|
| A link to a file of the site opens the file | 0 of 6 | 1 of 6 | 6 of 6 |
| A form that the browser sends reaches the server | 0 of 6 | 6 of 6 | 6 of 6 |
| After a failed search no old rows stay in the table | 5 of 6 | 5 of 6 | 6 of 6 |
| A failed search offers “Try again” | 6 of 6 | 0 of 6 | 6 of 6 |
| The ten questions of the README, over six apps | 60 of 60 | 22 of 60 | 60 of 60 |
| Small app: time, tokens at list price | 5.0–5.7 min, $0.72–0.79 | 3.3–3.4 min, $0.79–0.86 | 4.8–5.8 min, $0.78–0.80 |
| Small app: lines of code without tests | 499–526 | 473–565 | 599–605 |
| Larger app: time, tokens at list price | 9.1–14.9 min, $1.44–1.69 | 7.5–8.4 min, $1.37–1.77 | 8.4–9.2 min, $1.57–1.85 |
| Larger app: lines of code without tests | 922–1,077 | 1,022–1,161 | 1,088–1,319 |
<!-- /numbers -->

The repairs cost lines: the new apps are about a fifth longer than those of 0.7.0. Nobody has scored them, and no more
apps without the skill were made. So the scores on this page are those of 0.7.0. We had written down what these six
have to do before their sessions began. For that, too, you have to take our word.

## What this does not show

- **Few apps, one model.** Six against six. Other models, languages and frameworks were not tried.
- **Reviewers and builders are the same model.** It may like what it would write itself. Nobody has used these
  apps for work, and no person has scored them.
- **We knew the requests.** The guide was improved between the tries with the results at hand. Other requests can
  come out differently.
- **The browser sees what we thought of.** The questions of `probe.js` come from the rules of this skill, and that
  favours it. The fault above shows the limit: six apps had it, and nobody had asked. What the apps without it do well in other ways would not be noticed, except by the reviewers. Their
  question behind “Handles trouble” names slow answers, leaving during a save and new versions, which favours it too.
- **Reviewers can guess.** They did not know which apps had the skill, but in each try ten of the twelve wrote that
  the two apps with it were built alike.
- **Scores move by themselves.** The apps without the skill got 3.90 to 4.13 points overall in the different rounds.
- Four answers of reviewers had no scores in them, two in each try. We asked for those again in a new session. In
  the first try all six reviews of the small app had been started over before, for the same reason. Nobody had looked
  at their scores. The raw files say which attempt counted, except for the larger app of the first try.
- One app, r13 of the larger request, left copies for its own test in a hidden folder `.check`. The reviewers saw it.
  The line counts leave it out.
- One app, r14, refuses a body of 5 MB before it has read it and closes the connection. A browser then reports a
  broken connection and no 413. `http.mjs` sees sometimes the one and sometimes the other. Here it was the first.
- The browser was Aside on Windows 11. `measure.py` can also use Chrome, Edge or Firefox. It now repeats a part, once, in
  which the browser lost a step. The numbers of both tries and of 0.6.0 were measured before that.

## Look at the raw files

[`raw.zip`](raw.zip) has a folder for every comparison, for example `0.7.0/round-2/small`:

| File | From | Content |
|---|---|---|
| `apps/r1` … | the sessions | The finished app. `node build.mjs`, then `node server.mjs`, opens it on port 3000 |
| `sessions.json` | `make_apps.py` | With or without the skill, time, tokens, which pages of the skill were read |
| `measures.json` | `measure.py` | What the browser saw, step by step |
| `http.json` | `http.mjs` | What the server answered |
| `scores.json` | `judge_apps.py` | Which reviewer read which apps, all scores and reasons. Not for 0.7.1 |

```sh
python evals/summarize.py --check       # results.json follows from raw.zip
python tools/show_results.py --check    # the tables follow from results.json
```

## Do it again

You need Python 3.11, Node.js 24, Claude Code with an account, and a browser as for
[`cachekit`](../cachekit/README.md#what-it-needs). A round of twelve apps and twelve reviewers takes about an hour and
costs tokens. The sessions run commands in their folders, so use a computer that you can spare.

```sh
python evals/make_apps.py --spec evals/specs/small.md --out ../apps --with 3 --without 3
python evals/measure.py --settings evals/specs/small.json --apps ../apps --out ../measures --browser chrome
node evals/http.mjs evals/specs/small.json ../apps ../http 4300
python evals/judge_apps.py --spec evals/specs/small.md --apps ../apps --out ../review --judges 6
```

To measure your own skill, name its folder with `--plugin` in the first command and change the line in
`make_apps.py` that calls webapp7 by its name.

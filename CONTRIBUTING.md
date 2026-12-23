# Contributing

Reports of apps that went wrong although the rules were followed help most. So do frameworks and hosts whose
behavior has changed, and wrong or unclear sentences. Open an [issue](https://github.com/Technoetic/webapp7/issues)
first if you want to add a rule: the guide should not grow.

## What to know before a change

- **One rule, one place.** The rules are in `SKILL.md`, reasons and checks in `references/webapp-principles.md`.
- **The code in `references/starter.md` comes from `examples/starter/`.** Change it there, then run
  `python tools/sync_starter.py`. `cachekit/runtime/update.mjs` is the same file as the `update.js` of the starter.
- **The plugin stays text and an icon.** Programs belong into `cachekit/`, `evals/` or `tools/`.
- **Numbers come from raw files.** Never edit a table between `<!-- numbers: … -->` marks. Run
  `python tools/show_results.py`.
- **A change of the guide makes the published comparison old.** Say so, or [repeat it](evals/README.md#do-it-again).
- Both READMEs have the same parts and numbers. Text files are UTF-8 with LF. No paths of your computer, no
  addresses of persons.

## Checks

You need Python 3.11 and Node.js 22 or newer, and no packages.

```sh
python -m unittest discover -s tests
node --test tests/*.test.mjs
python tools/planted_faults.py             # about five minutes: small faults, one at a time
python tools/sync_starter.py --check       # the code in the guide is the code of the starter app
python evals/summarize.py --check          # evals/results.json follows from the raw files
python tools/show_results.py --check       # the numbers in the READMEs follow from evals/results.json
```

If you fix a mistake that the tests did not notice, add it to `tests/planted_faults.json`: the file, the text in it,
and the wrong text.

What needs a browser runs in CI in Chrome, Edge, Firefox and Safari. On your computer:

```sh
WEBAPP7_BROWSER=chrome python -m unittest -v tests.test_browser tests.test_evals
python tools/planted_faults.py --browser chrome
```

## A release

1. Set the version in the three `plugin.json` files and in `.claude-plugin/marketplace.json`, also in the links that
   `tests/test_docs.py` names and in the two places of `tests/planted_faults.json`. Describe the changes in
   `CHANGELOG.md`.
2. Install it with all three agents in empty profiles: `python tools/verify_hosts.py`. CI does it for Claude Code and
   Codex. Antigravity needs a computer that has it.
3. Merge when all jobs are green, tag the merge commit, and wait until all runs of the tag are over, those on macOS too.
4. Build the files from the tag with `python tools/build_cache_release.py --out dist`. Compare them with what the run of
   the tag has signed: `gh attestation verify`. Then publish both ZIP files and `SHA256SUMS.txt` together. A release
   cannot be changed later.
5. Download them again and compare: `gh release verify`, `gh release verify-asset`, `gh attestation verify`.

Be kind: [Code of conduct](CODE_OF_CONDUCT.md).

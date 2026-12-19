# Contributing to webapp7

Contributions that sharpen the seven principles, tighten the real-app acceptance checks, or improve
three-host plugin packaging are welcome.

## Development workflow

1. Fork the repository and create a topic branch from `main`.
2. Keep `plugins/webapp7/` text-only apart from `assets/icon.png` (no runtime scripts, hooks, MCP
   servers, or network calls).
3. Keep all three host manifests (`plugin.json`, `.claude-plugin/plugin.json`,
   `.codex-plugin/plugin.json`) and `.claude-plugin/marketplace.json` synchronized.
4. When version numbers, checks, or test counts change, regenerate the README assets with Python 3.12
   (standard library only):

   ```sh
   python tools/generate_art.py
   ```

5. Verify everything before opening a pull request:

   ```sh
   python -m unittest discover -s tests -v
   python tools/generate_art.py --check
   python tools/build_release_zip.py --check-temp
   python tools/build_cache_release.py --check-temp
   node --test tests/runtime.test.mjs
   ```

6. Before a release, run `python tools/verify_hosts.py` with trusted, installed CLI binaries.
   This uses local catalogs and temporary profiles. Pass e.g. `--claude --codex` to run a subset
   or `--agy /path/to/agy` to choose a binary. Missing requested CLIs fail the check.
   Report CLI versions, registration and file matches separately from live agent or device tests.
7. Check that both READMEs point to the new release and that the release notes preserve the
   literal `$webapp7:webapp7` prompt. Pass a UTF-8 notes file to the release tool to avoid shell
   expansion. Build both ZIPs with `python tools/build_cache_release.py --out dist`. Compare
   each published ZIP and `SHA256SUMS.txt` with a clean build of the tag.
8. Keep executable cache checks outside the host plugin. Use Node.js 22 or 24 for the runtime
   tests. Run `python -I -B cachekit/gate.py demo` with and without `--worker` in a trusted
   Aside session. Include the actual results separately from hosted CI. Confirm that
   `--fault version` and `--fault missing` both block. Use only synthetic builds and
   test data. Review the [companion contract](cachekit/README.md) before making changes.

## Style and hygiene

- Use UTF-8 with LF line endings and a trailing newline on all text files (enforced by tests).
- Never include local machine paths, credentials, or personal contact details.
- Keep `README.md` (English) and `README.ko.md` (Korean) aligned in structure and facts.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md).

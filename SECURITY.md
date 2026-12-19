# Security

## What this plugin contains

Apart from its PNG icon (`assets/icon.png`), webapp7 ships text only: one skill (`SKILL.md`), two reference documents, an
agent display file (`agents/openai.yaml`), manifests, a README, and a license. It has no scripts, hooks,
MCP servers, executables, or network calls, and it asks no host for extra permissions.

The skill tells agents not to install packages, deploy, or change host settings on their own. Any such
action still goes through the permissions and approvals of the host you run (Antigravity CLI, Claude Code,
or Codex).

## Separate cache verification tool

The optional `cachekit/` archive and repository-level `action.yml` run only when
explicitly invoked. Check the release digest and review the code and both plans.
Use a dedicated test machine with no personal browser sessions, secrets or production
access. Only run trusted previews with synthetic public data. The test executes
application code and can register a service worker on a temporary loopback origin.
Loopback isolation and the replay content policy do not make untrusted scripts safe.

`pin` reads local build files. `audit` and `verify` make HTTP GET requests to the
origins in the plans. `verify` and the browser demos serve selected responses from
memory at 127.0.0.1, start Aside REPL checks and open visible tabs. Only the temporary
rehearsal switches versions. No production deployment API is used. Never use a private
runner with unreviewed code or untrusted plan files. Retire the dedicated test profile
if an interrupted run leaves test data behind.

## Reporting a problem

Please report security concerns through GitHub's private vulnerability reporting on this repository
(Security tab, "Report a vulnerability"). Do not include secrets or private data in public issues.

# webapp7 plugin

The `webapp7` skill applies six core rules when an agent builds, changes or reviews a web app.
Optional Rule 7 covers installable PWAs on iOS and Android. Separate guidance covers accessible
count-ups and scroll animations.

- Skill: [`skills/webapp7/SKILL.md`](skills/webapp7/SKILL.md)
- Seven principles and the real-app acceptance matrix (English canonical): [`skills/webapp7/references/webapp-principles.md`](skills/webapp7/references/webapp-principles.md)
- Optional motion rules (English canonical): [`skills/webapp7/references/motion.md`](skills/webapp7/references/motion.md)

The same folder installs on Antigravity CLI (`plugin.json`), Claude Code (`.claude-plugin/plugin.json`),
and Codex (`.codex-plugin/plugin.json`). The package contains nine text files and one PNG icon. It ships
no scripts, hooks or MCP servers and makes no network calls. MIT licensed.

For deployment rehearsals the skill links to the
[separate cache verification tool](https://github.com/Technoetic/webapp7/blob/v0.6.0/cachekit/README.md).
It checks trusted A/B previews and rollback in a browser when explicitly run. Installing
the skill does not install this tool or change your app, server or deployment pipeline.

## Install

Claude Code 2.1.275 or later, in one step inside a session:

```text
/plugin install webapp7 --marketplace Technoetic/webapp7
```

Other hosts and versions:

```sh
claude plugin marketplace add Technoetic/webapp7 && claude plugin install webapp7@technoetic-webapp7
agy plugin install https://github.com/Technoetic/webapp7/tree/v0.6.0/plugins/webapp7
codex plugin marketplace add Technoetic/webapp7 && codex plugin add webapp7@technoetic-webapp7
```

## Use

- Claude Code: `/webapp7:webapp7 <request>`
- Codex: `$webapp7:webapp7 <request>`
- Antigravity CLI: `/webapp7 <request>` (per the Antigravity docs)

More in the [repository README](https://github.com/Technoetic/webapp7) ([Korean README](https://github.com/Technoetic/webapp7/blob/main/README.ko.md)).

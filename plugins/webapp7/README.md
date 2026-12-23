# webapp7

Rules, working code and checks for web apps that survive deployments, slow networks and half-typed text. One folder
for Claude Code, Codex and Antigravity CLI: thirteen text files and an icon. It runs no program and connects to nothing.

What it changes, measured with twelve apps, and when something else is better:
[README](https://github.com/Technoetic/webapp7/blob/v0.7.2/README.md) ·
[한국어](https://github.com/Technoetic/webapp7/blob/v0.7.2/README.ko.md)

## Install

```sh
claude plugin marketplace add Technoetic/webapp7
claude plugin install webapp7@technoetic-webapp7
```

```sh
codex plugin marketplace add Technoetic/webapp7
codex plugin add webapp7@technoetic-webapp7
```

```sh
agy plugin install https://github.com/Technoetic/webapp7/tree/v0.7.2/plugins/webapp7
```

## Use

Ask for a web app as usual, or call the skill by its name:

| Agent | Example |
|---|---|
| Claude Code | `/webapp7:webapp7 Build a web app for our equipment checks` |
| Codex | `$webapp7:webapp7 Review the routing of this app and change nothing` |
| Antigravity CLI | `/webapp7 Make open tabs notice a new version` |

## Pages

| Page | Content |
|---|---|
| [SKILL.md](skills/webapp7/SKILL.md) | The seven rules, and which other page a task needs |
| [starter.md](skills/webapp7/references/starter.md) | The main files of a small app, to copy. [The whole app](https://github.com/Technoetic/webapp7/tree/v0.7.2/examples/starter) |
| [frameworks.md](skills/webapp7/references/frameworks.md) | What frameworks and hosts already do |
| [webapp-principles.md](skills/webapp7/references/webapp-principles.md) | Reasons, difficult cases, acceptance checks |
| [pwa.md](skills/webapp7/references/pwa.md) | Rule 7: apps that people install |
| [motion.md](skills/webapp7/references/motion.md) | Count-up numbers and scroll effects |
| [cache-gate.md](skills/webapp7/references/cache-gate.md) | Checking two builds before a deployment |

MIT License.

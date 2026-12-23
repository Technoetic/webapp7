# Security

## The plugin

It is text and one icon: rules, examples and checks for the agent, manifests, a license. It contains no program, no
hook and no MCP server, asks for no permission and connects to nothing. Text can still make an agent act, so this is
what it says: do not install packages, do not change settings, deploy only where and when the user asks, and change
nothing in a review. Whatever the agent does goes through the permissions of Claude Code, Codex or Antigravity.

The code in the guide is meant to be copied. The server of [`examples/starter`](examples/starter/) is for small
internal apps: it has no sign-in and no encryption and listens to its own computer only. The guide does not print that
server, so look at what the server of your app listens to.

## The deployment check `cachekit`

It is a separate download and a GitHub Action. It runs only when you start it. Then it

- reads the build folders you name (`pin`) and sends `GET` requests to the three test servers of your plans,
- serves what it received at a random port of 127.0.0.1 and **runs the scripts of both builds in a browser** there,
- in Chrome, Edge and Firefox uses an empty profile that is deleted afterwards, and in Safari a separate window that
  starts empty. In Aside it opens tabs in your own window, and what your app stores for that address stays in your
  profile.

So run it only with builds and plans that you trust, with test data, and without a signed-in session. In a pull request
of somebody you do not know, both come from that person: the plans say which addresses are asked, and the scripts run
on your runner. Use the action there only with the event `pull_request`, without secrets, and not on a computer of your
own.

The security policy that your test servers send stays in force, without its addresses for reports and without
`upgrade-insecure-requests`. A second one keeps the pages from loading anything from other computers, but that is no
sandbox: a `preconnect` still opens a connection there, without asking for anything. The check passes on no cookies and
no `Authorization`, sends nothing that writes, prints no content of your app, and never deploys.

## Release files

Since v0.2.0 releases of this repository cannot be changed later, and neither can their tags. Each of them has a
signed record of its tag and commit. Since v0.7.0 the files also have one of the build:

```sh
gh release verify-asset v0.7.1 webapp7-plugin-0.7.1.zip --repo Technoetic/webapp7
gh attestation verify webapp7-plugin-0.7.1.zip --repo Technoetic/webapp7 --source-ref refs/tags/v0.7.1
```

You can also build them yourself. The bytes are the same on every computer: `python tools/build_cache_release.py`.

## Supported versions

The newest release. Problems are fixed in a new version, not in old ones.

## Report a problem

Please use [private reporting](https://github.com/Technoetic/webapp7/security/advisories/new) and not a public issue.
Leave out passwords and private data. The project has one maintainer, so an answer can take some days.

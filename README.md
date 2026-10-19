# WhatShips

**Everything in your release is readable. Here is the proof, and a check.**

<p>
<img src="docs/images/1-rebuilt-from-the-installer.png" alt="A feature of an open-source app rebuilt from its installer in 22 minutes: 100,000 of 100,000 outputs identical, 238 of 238 project tests pass, 18 of 18 planted bugs caught" width="49%">
<img src="docs/images/2-check-what-you-ship.png" alt="The same web shop built two ways: the leaky build fails with a payments key, source maps and a .env file; the fixed build passes" width="49%">
</p>

With AI agents and open reverse-engineering tools such as
[REA](https://github.com/morluto/rea), a compiled app is no longer a black box.
This repository has two parts:

1. **[The proof](docs/case-study.md).** One feature of a real, MIT-licensed
   Electron app, rebuilt from its compiled release in 22 minutes without
   opening its source. The rebuild gives identical output on 100,000 of 100,000
   generated inputs and passes all 238 of the project's own tests. The same
   installer also ships 1,858 of the app's original source files inside its
   source maps.
2. **The check.** `whatships` scans a build or release before you publish it
   and reports what anyone who downloads it can take: source code inside
   source maps, keys and tokens, packaged `.env` and key files, internal
   endpoints, and weakened Electron isolation. It fails CI when something
   serious ships.

If your product's moat is that its code is hard to read, the moat is gone.
What you can still control is what you ship.

## The check

Python 3.10 or newer. Standard library only; nothing to install.

```bash
python whatships.py scan dist/
```

```text
whatships 0.1.0  dist/
  4 files, 2.4 KB, 4 read as text
  original source recoverable: 2 of the app's own files (982 B) from 1 source maps
  critical 1  high 2  medium 0  low 1  info 0

WS002  Credentials and secrets: 1
  [critical] Stripe secret or restricted key  sk_l… (32 chars)  (in 2 places)
      .env.production:1   fingerprint 9fb33d067cdb2131
  fix: Revoke the credential first; deleting it from the next build does not un-ship this one. ...
...
FAIL: findings at or above 'high'.
```

It reads a build folder, an Electron `.asar`, `.zip` (and `.apk`, `.jar`,
`.vsix`, `.crx`), tarballs and `.deb` packages, opening archives nested inside
them. Nothing in the release is executed.

| Check | Looks for | Default severity |
|---|---|---|
| WS001 | Source maps that embed source code; the app's own files are counted apart from dependencies | high |
| WS002 | Private keys; AWS, GitHub, Slack, Stripe, OpenAI and Anthropic keys; credentials in URLs; JWTs (a `service_role` token is critical); high-entropy values assigned to secret-like names | critical to info |
| WS003 | `.env` files, key stores, SSH keys, `.npmrc` with tokens, `.git`, databases, test files | critical to low |
| WS004 | Endpoints on loopback, private-network, internal or staging hosts | low |
| WS005 | Electron windows with `nodeIntegration`, no `contextIsolation`, no `webSecurity` or no sandbox | medium |

Secret values are never printed. A finding shows the first four characters,
the length, and a fingerprint.

```bash
python whatships.py scan release.deb --fail-on medium            # stricter gate
python whatships.py scan app.asar --json report.json --markdown report.md
```

Exit codes: `0` may ship, `1` a finding at or above `--fail-on` (default
`high`), `2` the release could not be read.

**Accepting a finding.** Add its fingerprint and a reason to `whatships.allow`:

```text
# fingerprint      reason
9fb33d067cdb2131   publishable key, public by design (reviewed 2026-10-18)
```

**In CI**, scan the artifact you are about to publish:

```yaml
- run: python whatships.py scan dist/ --markdown whatships-report.md
```

### Before and after

[`demo/`](demo/) builds one small shop front end two ways. The *before* build
makes the common mistake: a payments key and a staging API URL are inlined from
the environment, source maps ship with the source inside, and `.env.production`
is copied into the output. It fails with a critical finding. The *after* build
calls its own server, which holds the key, and ships no maps. It passes even at
`--fail-on low`. CI builds both and requires exactly that.

## The proof

[docs/case-study.md](docs/case-study.md) has the timeline, the four checks on
the rebuild, and its limits. The rebuild is in [`rebuild/`](rebuild/).

```bash
python scripts/setup_oracle.py       # pinned 114 MB release -> the compiled original, as an oracle
cd rebuild && npm install && npm run differential && npm run upstream
```

## Responsible use

Point whatships at your own builds. The case study analyzed an MIT-licensed
app, which its license permits. REA's
[disclaimer](https://github.com/morluto/rea/blob/main/DISCLAIMER.md) applies to
anything you analyze with it: lawful analysis, interoperability and security
research, never bypassing protections or copying software you have no right to.

## Layout

```text
whatships/        the scanner (stdlib Python)
tests/            scanner tests: python -m unittest discover -s tests
demo/             the before/after build
rebuild/          Super Productivity's short syntax, rebuilt from the compiled release
docs/             the case study
scripts/          setup_oracle.py: download the pinned release and prepare the oracle
```

Code: MIT. The rebuild reimplements behavior of Super Productivity
(MIT, Copyright (c) 2018 Johannes Millan); see [rebuild/NOTICE](rebuild/NOTICE).

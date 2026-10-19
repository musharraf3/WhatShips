# Rebuilding a feature from a compiled app in 22 minutes

**The question.** If you ship an app, how much of it can someone else take back
out of the build? Not the code you published. The installer people download.

**The target.** [Super Productivity](https://github.com/super-productivity/super-productivity)
v19.2.0, an Electron to-do app with 23k stars, released 11 October 2026. It is
MIT licensed, so this is lawful and the result can be checked against the real
source. The feature is "short syntax": type `Write report 1h #work +Q4 @friday 3pm`
and the app turns it into a task with an estimate, a tag, a project and a due
date.

**The tools.** An AI coding agent with [REA](https://github.com/morluto/rea)
(Reverse Engineer Anything), the open-source MCP server for reverse engineering.

## What happened

| Time | Step |
|---|---|
| 16:55 | Downloaded the Linux release (114 MB, sha256 `aa48aa09…`) |
| 17:02 | REA mapped the Electron app statically: 1,390 files, 529 JavaScript files parsed, 66 IPC channels, 2 context-bridge APIs exposing 76 members, 26 network endpoints |
| 17:05 | Followed the feature's call site to one 13.5 KB minified chunk |
| 17:08–17:12 | Wrote the rebuild from that chunk and three small helpers (845 lines, five files) |
| 17:15 | Identical output to the original on 100,000 of 100,000 generated inputs |
| 17:17 | Passed 238 of 238 tests from the project's own test suite |

The original TypeScript was not opened until 17:16, after the rebuild was finished.

## How the rebuild was checked

Agreement is only meaningful if the check could have failed, so there are four
independent checks.

| Check | Result |
|---|---|
| **Differential test.** The untouched compiled original runs in Node as an oracle. Rebuild and original get the same 100,000 generated titles, configurations and clocks (5 seeds). Every output field is compared. | 100,000 / 100,000 identical |
| **Duration helper**, alone, on 50,025 strings, including inputs short syntax never produces | 50,025 / 50,025 identical |
| **The project's own tests.** `short-syntax.spec.ts` from the v19.2.0 tag, sha256-pinned, run unmodified with its imports routed to the rebuild | 238 / 238 pass |
| **Planted bugs.** 18 one-line bugs, each in a copy of the rebuild, to prove the differential test notices a wrong rebuild | 18 / 18 caught |

The differential test found exactly one real difference along the way. The
original multiplies `hours × 1000 × 60 × 60`; the first rebuild multiplied by
3,600,000. Floating point is not associative, so 105 of 50,025 durations
differed in the last digit (16,559,999.999999998 against 16,560,000). The
rebuild now multiplies in the same order.

The first run of planted bugs caught 15 of 20. The five misses showed where the
generated inputs were thin. Two of those bugs were in code that short syntax can
never reach. The other three were gaps in coverage: no `@24` input, no project
titles where an exact match and a longer prefix disagree, and no weekly repeat
whose time had already passed. The generator was extended, and the duration
helper got its own test.

## What the build gave away that the feature did not need

The release ships its source maps, and the source maps embed the original code:
**1,858 of the app's own source files, 10.1 MB, recoverable verbatim** from the
installer. That includes `short-syntax.ts`, the exact file rebuilt above.

For an open-source app this is harmless; the code is public anyway. For a
closed-source product, the same build setting hands the entire codebase to
anyone who downloads it. That is the part worth checking in your own releases,
and it is what [`whatships`](../README.md) checks.

Otherwise the release is well run. A whatships scan found no credentials and no
weakened Electron isolation. Its low findings are a local-development database
URL in the self-hosting help text, 32 test files packaged with the app, and
loopback addresses for local helpers.

## Limits

- The rebuild matches the original on what was tested: 100,000 generated
  inputs and the project's own suite. Behavior outside the generator's grammar
  is not proven equal.
- The same agent read the minified code and wrote the rebuild. That is reverse
  engineering followed by reimplementation, not a legal clean-room process.
- The rebuild reproduces two behaviors that look unintended: time spent is
  filed under the wall-clock date rather than the `now` passed in, and a
  two-digit-year fix also uses the wall clock. They are kept for fidelity and
  noted in the code.
- Super Productivity was chosen because it is open source. Do the same to
  software you do not have the right to analyze and you are breaking its
  license, and possibly the law.

## Reproduce

```bash
python scripts/setup_oracle.py          # download the pinned release, lay out the compiled oracle
cd rebuild && npm install
npm run differential                    # rebuild vs original, 20,000 cases
npm run durations                       # duration helper vs original
npm run upstream                        # the project's own 238 tests
npm run mutants                         # planted bugs
```

REA's map of the app (step 2 above) is optional to reproduce. It needs Node.js
22.19 or newer:

```bash
npx rea-agents@6.7.0 analyze-javascript-application /path/to/app.asar --format json > app-graph.json
```

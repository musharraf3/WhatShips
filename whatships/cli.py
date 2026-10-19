"""whatships: see what your release gives away before anyone else does.

    python -m whatships scan dist/                       # a build folder
    python -m whatships scan app.asar --fail-on medium   # stricter gate
    python -m whatships scan release.deb --json report.json --markdown report.md

Exit codes: 0 the release may ship, 1 a finding at or above --fail-on,
2 the release could not be read. Standard library only; nothing to install.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from whatships import __version__
from whatships.archive import ArchiveError
from whatships.checks import SEVERITIES
from whatships.scan import Allowlist, Report, scan

CHECK_NAMES = {
    "WS001": "Source maps carrying source code",
    "WS002": "Credentials and secrets",
    "WS003": "Sensitive files packaged",
    "WS004": "Internal or staging endpoints",
    "WS005": "Weakened Electron isolation",
}
FIXES = {
    "WS001": "Build without source maps, or upload them to your error tracker instead of shipping them "
             "(webpack devtool: false / 'hidden-source-map'; Vite build.sourcemap: false; "
             "Next.js productionBrowserSourceMaps: false; esbuild sourcemap: false).",
    "WS002": "Revoke the credential first; deleting it from the next build does not un-ship this one. "
             "Then move the call behind a server you control. Anything in a client build is public.",
    "WS003": "Add the files to your packager's ignore list (electron-builder 'files', .npmignore, .dockerignore) "
             "and rotate anything they contained.",
    "WS004": "Make sure these hosts are not reachable from the internet, or remove them from release builds.",
    "WS005": "Use contextIsolation: true, nodeIntegration: false and sandbox: true, and expose a narrow API "
             "through a preload script with contextBridge.",
}


def _size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:,.0f} {unit}" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024
    return str(n)


def render_terminal(report: Report, threshold: str, limit: int) -> str:
    c = report.counts()
    exposure = report.source_exposure()
    lines = [
        f"whatships {__version__}  {report.target}",
        f"  {report.files:,} files, {_size(report.bytes)}, {report.text_files:,} read as text",
    ]
    if exposure["own_source_files"]:
        lines.append(f"  original source recoverable: {exposure['own_source_files']:,} of the app's own files "
                     f"({_size(exposure['own_source_bytes'])}) from {exposure['maps_with_source']:,} source maps")
    lines.append("  " + "  ".join(f"{s} {c[s]}" for s in SEVERITIES)
                 + (f"  (accepted {sum(1 for f in report.findings if f.accepted)})" if any(f.accepted for f in report.findings) else ""))
    lines.append("")
    shown = 0
    by_check: dict[str, list] = {}
    for f in report.active():
        by_check.setdefault(f.check, []).append(f)
    for check, items in by_check.items():
        lines.append(f"{check}  {CHECK_NAMES.get(check, check)}: {len(items)}")
        for f in items[: max(0, limit - shown)] if check != "WS001" else items[:3]:
            where = f"{f.path}" + (f":{f.line}" if f.line else "")
            more = f.detail.get("occurrences", 1)
            lines.append(f"  [{f.severity}] {f.title}  {f.evidence}" + (f"  (in {more} places)" if more > 1 else ""))
            lines.append(f"      {where}   fingerprint {f.fingerprint}")
            note = f.detail.get("note") or f.detail.get("why")
            if note:
                lines.append(f"      {note}")
            shown += 1
        if check == "WS001" and len(items) > 3:
            lines.append(f"  ... {len(items) - 3} more source maps")
        lines.append(f"  fix: {FIXES[check]}")
        lines.append("")
    verdict = "FAIL" if report.fails(threshold) else "PASS"
    lines.append(f"{verdict}: {'findings at or above' if verdict == 'FAIL' else 'nothing at or above'} '{threshold}'"
                 + ("" if verdict == "PASS" else ". Accept a finding by adding '<fingerprint> <reason>' to whatships.allow."))
    return "\n".join(lines)


def render_markdown(report: Report, threshold: str) -> str:
    c = report.counts()
    exposure = report.source_exposure()
    out = [f"# whatships report", "",
           f"Target: `{Path(report.target).name}`" + (f" (sha256 `{report.sha256[:16]}…`)" if report.sha256 else ""),
           "", f"**{'FAIL' if report.fails(threshold) else 'PASS'}** at `--fail-on {threshold}`. "
           f"{report.files:,} files, {_size(report.bytes)}.", "",
           "| Severity | " + " | ".join(SEVERITIES) + " |", "|---" * (len(SEVERITIES) + 1) + "|",
           "| Findings | " + " | ".join(str(c[s]) for s in SEVERITIES) + " |", ""]
    if exposure["own_source_files"]:
        out += [f"Original source recoverable from the release: **{exposure['own_source_files']:,} of the app's own "
                f"files** ({_size(exposure['own_source_bytes'])}) in {exposure['maps_with_source']:,} source maps.", ""]
    for check, name in CHECK_NAMES.items():
        items = [f for f in report.active() if f.check == check]
        if not items:
            continue
        out += [f"## {check} {name} ({len(items)})", "", f"Fix: {FIXES[check]}", "",
                "| Severity | Finding | Where | Evidence | Fingerprint |", "|---|---|---|---|---|"]
        for f in items[:50]:
            where = f"`{f.path.split('!/')[-1]}`" + (f":{f.line}" if f.line else "")
            out.append(f"| {f.severity} | {f.title} | {where} | {f.evidence.replace('|', '/')} | `{f.fingerprint}` |")
        if len(items) > 50:
            out.append(f"| | {len(items) - 50} more | | | |")
        out.append("")
    if report.hosts:
        out += ["## Hosts the code refers to", "", ", ".join(f"`{h}`" for h, _ in report.hosts.most_common(40)), ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    parser = argparse.ArgumentParser(prog="whatships", description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=f"whatships {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("scan", help="scan a build folder or release archive")
    s.add_argument("target", type=Path)
    s.add_argument("--fail-on", choices=[*SEVERITIES, "never"], default="high",
                   help="lowest severity that fails the scan (default: high)")
    s.add_argument("--allow", type=Path, default=Path("whatships.allow"),
                   help="allowlist of accepted fingerprints (default: whatships.allow if present)")
    s.add_argument("--include-dependencies", action="store_true",
                   help="also scan node_modules for secrets and endpoints (noisy)")
    s.add_argument("--json", type=Path, metavar="PATH", help="write the full report as JSON")
    s.add_argument("--markdown", type=Path, metavar="PATH", help="write a markdown report")
    s.add_argument("--limit", type=int, default=25, help="findings to print (default 25)")
    args = parser.parse_args(argv)

    try:
        allowlist = Allowlist.load(args.allow)
        report = scan(args.target, allowlist=allowlist, include_dependencies=args.include_dependencies)
    except (ArchiveError, ValueError, OSError) as exc:
        print(f"whatships: {exc}", file=sys.stderr)
        return 2
    print(render_terminal(report, args.fail_on, args.limit))
    if args.json:
        args.json.write_text(json.dumps(report.to_json(args.fail_on), indent=2) + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(render_markdown(report, args.fail_on) + "\n", encoding="utf-8")
    return 1 if report.fails(args.fail_on) else 0

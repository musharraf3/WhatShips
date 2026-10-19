"""Scan one release and decide whether it may ship."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from whatships import archive, checks
from whatships.checks import SEVERITIES, Finding

DEPENDENCY_PATH = re.compile(r"(^|/|!/)node_modules/")


@dataclass
class Allowlist:
    """Accepted findings: one per line, "<fingerprint> <reason>". Lines starting with # are comments."""
    entries: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None) -> "Allowlist":
        if path is None or not path.exists():
            return cls()
        entries = {}
        for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fp, _, reason = line.partition(" ")
            if not re.fullmatch(r"[0-9a-f]{16}", fp) or not reason.strip():
                raise ValueError(f"{path}:{number}: expected '<16-hex fingerprint> <reason>'")
            entries[fp] = reason.strip()
        return cls(entries)


@dataclass
class Report:
    target: str
    sha256: str | None
    files: int
    bytes: int
    text_files: int
    findings: list[Finding]
    hosts: Counter
    skipped_large: list[str]

    def active(self) -> list[Finding]:
        return [f for f in self.findings if not f.accepted]

    def counts(self) -> dict[str, int]:
        c = Counter(f.severity for f in self.active())
        return {s: c.get(s, 0) for s in SEVERITIES}

    def fails(self, threshold: str) -> bool:
        if threshold == "never":
            return False
        limit = SEVERITIES.index(threshold)
        return any(SEVERITIES.index(f.severity) <= limit for f in self.active())

    def source_exposure(self) -> dict:
        own: set[str] = set()
        own_bytes = 0
        maps = 0
        for f in self.findings:
            if f.check == "WS001":
                maps += 1
                own.update(f.detail.get("own_sources", []))
                own_bytes += f.detail.get("own_source_bytes", 0)
        return {"maps_with_source": maps, "own_source_files": len(own), "own_source_bytes": own_bytes}

    def to_json(self, threshold: str) -> dict:
        return {
            "tool": "whatships",
            "target": self.target,
            "sha256": self.sha256,
            "files": self.files,
            "bytes": self.bytes,
            "text_files": self.text_files,
            "fail_on": threshold,
            "passed": not self.fails(threshold),
            "counts": self.counts(),
            "accepted": sum(1 for f in self.findings if f.accepted),
            "source_exposure": self.source_exposure(),
            "external_hosts": dict(self.hosts.most_common()),
            "not_read_too_large": self.skipped_large,
            "findings": [f.to_json() for f in self.findings],
        }


GROUPED = ("WS002", "WS004")


def _group(findings: list[Finding]) -> list[Finding]:
    """One finding per value: the same key or host in forty files is one problem."""
    first: dict[tuple[str, str], Finding] = {}
    out = []
    for f in findings:
        if f.check not in GROUPED:
            out.append(f)
            continue
        key = (f.check, f.fingerprint)
        if key not in first:
            first[key] = f
            f.detail["occurrences"] = 1
            out.append(f)
            continue
        kept = first[key]
        kept.detail["occurrences"] += 1
        also = kept.detail.setdefault("also_in", [])
        if len(also) < 5:
            also.append(f.path + (f":{f.line}" if f.line else ""))
        if SEVERITIES.index(f.severity) < SEVERITIES.index(kept.severity):
            kept.severity = f.severity
    return out


def scan(target: Path, *, allowlist: Allowlist | None = None, include_dependencies: bool = False) -> Report:
    allowlist = allowlist or Allowlist()
    findings: list[Finding] = []
    hosts: Counter = Counter()
    files = total = text_files = 0
    skipped: list[str] = []
    tests: list[str] = []

    for member in archive.members(target):
        files += 1
        total += member.size
        findings.extend(checks.check_sensitive_files(member.path, member.data))
        if member.data is None:
            if member.size > archive.MAX_FILE_BYTES:
                skipped.append(member.path)
            continue
        text = checks.as_text(member.path, member.data)
        if text is None:
            continue
        text_files += 1
        in_dependency = bool(DEPENDENCY_PATH.search(member.path))
        findings.extend(checks.check_source_maps(member.path, text))
        if in_dependency and not include_dependencies:
            # Third-party packages are full of example URLs and test keys. Their
            # source maps still count above: shipping them is still shipping code.
            continue
        if checks.is_test_file(member.path):
            # Test code ships by mistake, but it creates no windows and its URLs
            # are fixtures. Strong credential patterns still apply: a real key in
            # a test file has shipped just the same.
            tests.append(member.path)
            findings.extend(checks.check_secrets(member.path, text, strong_only=True))
            continue
        findings.extend(checks.check_secrets(member.path, text))
        findings.extend(checks.check_endpoints(member.path, text, hosts))
        findings.extend(checks.check_electron(member.path, text))

    if tests:
        findings.append(Finding("WS003", "low", "Test files packaged", tests[0],
                                evidence=f"{len(tests)} test files ship with the app",
                                fingerprint=checks.fingerprint("test-files"),
                                detail={"paths": tests[:200]}))
    findings = _group(findings)

    for f in findings:
        if f.fingerprint in allowlist.entries:
            f.accepted = allowlist.entries[f.fingerprint]

    findings.sort(key=lambda f: (SEVERITIES.index(f.severity), f.check, f.path, f.line or 0))
    digest = None
    if target.is_file():
        h = hashlib.sha256()
        with target.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                h.update(chunk)
        digest = h.hexdigest()
    return Report(str(target), digest, files, total, text_files, findings, hosts, skipped)

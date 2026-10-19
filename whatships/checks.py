"""What a release gives away to anyone who downloads it.

Each check looks at the files of one release and reports findings with the
file and line they came from. Values that look like secrets are never
printed whole: a finding shows the first four characters, the length, and a
fingerprint (sha256 prefix) that an allowlist can refer to.

  WS001  source maps that carry the original source code
  WS002  credentials: private keys, cloud and SaaS tokens, high-entropy secrets
  WS003  sensitive files packaged by mistake (.env, keys, .git, databases)
  WS004  endpoints that look internal (localhost, private IPs, staging hosts)
  WS005  Electron windows created with weakened isolation
  WS006  every external host the code talks to (inventory, never a failure)

Pattern checks are deliberately conservative. A match is evidence that a
value is present, not proof that it is live; a "public by design" key such as
a Stripe publishable key is reported at info level with that explanation.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath

SEVERITIES = ("critical", "high", "medium", "low", "info")
TEXT_SUFFIXES = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".map", ".json", ".html", ".htm", ".css",
                 ".txt", ".md", ".yml", ".yaml", ".xml", ".plist", ".env", ".ini", ".cfg", ".conf",
                 ".properties", ".toml", ".py", ".sh", ".svg", ".vue", ".svelte", ".npmrc", ".netrc",
                 ".pem", ".key", ".crt", ".cer", ".asc", ".gradle", ".swift", ".kt", ".java", ".cs", ".go", ".rb", ".php")
MAX_TEXT_BYTES = 64 * 1024 * 1024


@dataclass
class Finding:
    check: str
    severity: str
    title: str
    path: str
    line: int | None = None
    evidence: str = ""
    fingerprint: str = ""
    detail: dict = field(default_factory=dict)
    accepted: str | None = None     # allowlist reason, when accepted

    def to_json(self) -> dict:
        out = {"check": self.check, "severity": self.severity, "title": self.title,
               "path": self.path, "line": self.line, "evidence": self.evidence,
               "fingerprint": self.fingerprint}
        if self.detail:
            out["detail"] = self.detail
        if self.accepted:
            out["accepted"] = self.accepted
        return out


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:16]


def redact(value: str) -> str:
    return f"{value[:4]}… ({len(value)} chars)" if len(value) > 6 else "…"


def entropy(value: str) -> float:
    counts = Counter(value)
    return -sum(n / len(value) * math.log2(n / len(value)) for n in counts.values())


def as_text(path: str, data: bytes) -> str | None:
    """Decode files that are text. Binary files (no known suffix, NUL bytes) are skipped."""
    name = PurePosixPath(path.split("!/")[-1]).name.lower()
    known = name.endswith(TEXT_SUFFIXES) or name.startswith(".env") or "." not in name
    if not known or len(data) > MAX_TEXT_BYTES or b"\x00" in data[:8192]:
        return None
    return data.decode("utf-8", "replace")


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


# --------------------------------------------------------------------------- WS001

DEPENDENCY_SOURCE = re.compile(r"(^|/)(node_modules|bower_components|vendor|\.pnpm|webpack/(bootstrap|runtime)|\(webpack\))(/|$)|^webpack/|^\(webpack\)")
INLINE_MAP = re.compile(r"sourceMappingURL=data:application/json;(?:charset=[\w-]+;)?base64,([A-Za-z0-9+/=]+)")


def _source_map_finding(path: str, doc: dict, inline: bool) -> Finding | None:
    sources = doc.get("sources") or []
    contents = doc.get("sourcesContent") or []
    own = [(s, c) for s, c in zip(sources, contents)
           if c and not DEPENDENCY_SOURCE.search(str(s).replace("\\", "/").lstrip("./"))]
    with_content = sum(1 for c in contents if c)
    if not with_content:
        return None
    return Finding(
        "WS001", "high" if own else "medium",
        "Source map ships the original source code" + (" (inline)" if inline else ""),
        path,
        evidence=f"{with_content} of {len(sources)} sources embedded; {len(own)} are the app's own files",
        fingerprint=fingerprint(path),
        detail={"sources": len(sources), "sources_with_content": with_content,
                "own_sources": [s for s, _ in own],
                "own_source_bytes": sum(len(c) for _, c in own), "inline": inline})


def check_source_maps(path: str, text: str) -> list[Finding]:
    findings = []
    if path.lower().endswith(".map"):
        try:
            doc = json.loads(text)
        except json.JSONDecodeError:
            return []
        if isinstance(doc, dict):
            # Index maps nest their maps under "sections".
            docs = [s.get("map", {}) for s in doc.get("sections", [])] if "sections" in doc else [doc]
            for d in docs:
                f = _source_map_finding(path, d, inline=False)
                if f:
                    findings.append(f)
    for m in INLINE_MAP.finditer(text):
        try:
            doc = json.loads(base64.b64decode(m.group(1)))
        except (ValueError, json.JSONDecodeError):
            continue
        f = _source_map_finding(path, doc, inline=True)
        if f:
            f.line = line_of(text, m.start())
            findings.append(f)
    return findings


# --------------------------------------------------------------------------- WS002

def _jwt_role(token: str) -> str | None:
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return claims.get("role") if isinstance(claims, dict) else None
    except (ValueError, IndexError, json.JSONDecodeError):
        return None


@dataclass(frozen=True)
class Pattern:
    id: str
    severity: str
    title: str
    regex: re.Pattern
    note: str = ""


PATTERNS = (
    Pattern("private-key", "critical", "Private key",
            re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY(?: BLOCK)?-----")),
    Pattern("aws-access-key", "critical", "AWS access key ID",
            re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    Pattern("github-token", "critical", "GitHub token",
            re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{82})\b")),
    Pattern("slack-token", "critical", "Slack token",
            re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    Pattern("stripe-secret", "critical", "Stripe secret or restricted key",
            re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}\b")),
    Pattern("anthropic-key", "critical", "Anthropic API key",
            re.compile(r"\bsk-ant-[A-Za-z0-9_-]{32,}")),
    Pattern("openai-key", "critical", "OpenAI API key",
            re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20}T3BlbkFJ[A-Za-z0-9_-]{20,}|\bsk-proj-[A-Za-z0-9_-]{40,}")),
    Pattern("credentials-in-url", "high", "Credentials embedded in a URL",
            re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@\"'`]{1,64}:[^/\s@\"'`]{3,128}@[A-Za-z0-9.-]+")),
    Pattern("google-api-key", "medium", "Google API key",
            re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
            "Browser keys for Maps or Firebase are public by design and safe only when restricted to your domains and APIs."),
    Pattern("stripe-publishable", "info", "Stripe publishable key",
            re.compile(r"\bpk_live_[A-Za-z0-9]{20,}\b"),
            "Publishable keys are meant to be public."),
    Pattern("jwt", "medium", "JSON Web Token",
            re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
            "A token signed for a client role may be public by design; one for a service role is a master key."),
)

GENERIC_ASSIGNMENT = re.compile(
    r"""(?ix)
    (?P<name>[a-z0-9_.$-]*(?:secret|passwd|password|api[_-]?key|apikey|access[_-]?token|auth[_-]?token|private[_-]?key|client[_-]?secret)[a-z0-9_]*)
    ["']?\s*[:=]\s*["'`]
    (?P<value>[^"'`\s]{16,200})
    ["'`]""")
PLACEHOLDER = re.compile(r"(?i)^(?:x+|\*+|0+|your|example|placeholder|changeme|dummy|test|sample|redacted|<|\$\{|\{\{|process\.env|import\.meta)")


NOT_A_SECRET_NAME = re.compile(r"(?i)(url|uri|endpoint|path|host|domain|link|href|label|placeholder|hint|message|text|title)$")
NOT_A_SECRET_VALUE = re.compile(r"^(?:[a-z][a-z0-9+.-]*://|/|\./|www\.|#|@)", re.I)


def check_secrets(path: str, text: str, *, strong_only: bool = False) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for p in PATTERNS:
        for m in p.regex.finditer(text):
            value = m.group(0)
            if (p.id, value) in seen:
                continue
            seen.add((p.id, value))
            severity, note = p.severity, p.note
            if p.id == "credentials-in-url":
                userinfo, host = value.split("://", 1)[1].rsplit("@", 1)
                if re.fullmatch(r"\d{2,5}", userinfo.rsplit(":", 1)[1]):
                    continue  # "localhost:4200@evil.com": a host and port, not a user and password
                if strong_only:
                    continue  # in a test file this is a fixture, not a deployment
                if classify_host(host) in ("loopback", "private network", "internal name"):
                    severity, note = "low", f"Points at a local or private address ({host}); likely a development example."
            if p.id == "jwt":
                role = _jwt_role(value)
                if role in ("service_role", "admin", "superuser"):
                    severity, note = "critical", f"The token's role claim is '{role}'."
                elif role:
                    note = f"The token's role claim is '{role}'. " + p.note
            findings.append(Finding("WS002", severity, p.title, path, line_of(text, m.start()),
                                    evidence=redact(value), fingerprint=fingerprint(value),
                                    detail={"pattern": p.id, **({"note": note} if note else {})}))
    for m in ([] if strong_only else GENERIC_ASSIGNMENT.finditer(text)):
        value = m.group("value")
        if NOT_A_SECRET_NAME.search(m.group("name")) or NOT_A_SECRET_VALUE.search(value):
            continue
        if PLACEHOLDER.search(value) or entropy(value) < 3.5 or not re.search(r"\d", value) \
                or not re.search(r"[A-Za-z]", value) or any(value == f.evidence for f in findings):
            continue
        if any(v == value for _, v in seen):
            continue
        seen.add(("generic", value))
        findings.append(Finding("WS002", "medium", "High-entropy value assigned to a secret-like name",
                                path, line_of(text, m.start()),
                                evidence=f"{m.group('name')} = {redact(value)}", fingerprint=fingerprint(value),
                                detail={"pattern": "generic-assignment", "entropy": round(entropy(value), 2)}))
    return findings


# --------------------------------------------------------------------------- WS003

SENSITIVE_FILES = (
    (re.compile(r"(^|/)\.env(\.[\w.-]+)?$"), "high", "Environment file", r"\.(example|sample|template|dist)$"),
    (re.compile(r"\.(pem|key|p12|pfx|jks|keystore|ppk)$", re.I), "high", "Key or certificate store", None),
    (re.compile(r"(^|/)id_(rsa|dsa|ecdsa|ed25519)$"), "critical", "SSH private key", None),
    (re.compile(r"(^|/)\.(npmrc|netrc|pypirc|git-credentials)$"), "high", "Credentials file", None),
    (re.compile(r"(^|/)\.git/(config|HEAD|index)$"), "high", "Git repository packaged", None),
    (re.compile(r"(^|/)\.aws/credentials$"), "critical", "AWS credentials file", None),
    (re.compile(r"\.(sqlite3?|db)$", re.I), "medium", "Database file", None),
    (re.compile(r"(^|/)\.DS_Store$"), "low", "macOS folder metadata (lists file names)", None),
)


def check_sensitive_files(path: str, data: bytes | None) -> list[Finding]:
    inner = path.split("!/")[-1]
    out = []
    for regex, severity, title, exempt in SENSITIVE_FILES:
        if regex.search(inner) and not (exempt and re.search(exempt, inner)):
            detail = {}
            if inner.endswith(".npmrc") and data and b"_authToken" not in data:
                severity, detail = "low", {"note": "no auth token inside"}
            out.append(Finding("WS003", severity, title, path, fingerprint=fingerprint(inner), detail=detail))
            break
    return out


TEST_FILE = re.compile(
    r"(^|/)(__tests__|__mocks__|__fixtures__|tests?)/"      # test directories
    r"|(^|/)[^/]+\.(test|spec)\.[cm]?[jt]sx?$"             # app.test.js, app.spec.ts
    r"|(^|/)test_[^/]+\.py$|(^|/)[^/]+_test\.(py|go)$")    # test_app.py, app_test.go


def is_test_file(path: str) -> bool:
    return bool(TEST_FILE.search(path.split("!/")[-1]))


# --------------------------------------------------------------------------- WS004 / WS006

URL = re.compile(r"\b(?:https?|wss?)://(?P<host>\[[0-9a-fA-F:]+\]|[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?)*)(?::\d{2,5})?")
INTERNAL_SUFFIXES = (".internal", ".local", ".localhost", ".corp", ".lan", ".intranet", ".home.arpa")
# An environment word as a whole label ("staging.api.x.com", "qa.x.com") or joined
# to another word with a hyphen ("api-dev.x.com", "dev-api.x.com"). A bare "dev."
# or "test." label alone is not enough: dev.azure.com and test.pypi.org are public.
ENV_LABEL = re.compile(r"^(?:staging|stage|stg|qa|uat|preprod|pre-prod|nonprod)\d*$")
ENV_JOINED = re.compile(r"^(?:[a-z0-9]+-)+(?:dev|test|staging|stage|stg|qa|uat)\d*$|^(?:dev|test|staging|stage|stg|qa|uat)\d*(?:-[a-z0-9]+)+$")
# Hosts that appear in nearly every bundle as namespaces or documentation, not as endpoints.
NOT_ENDPOINTS = {"www.w3.org", "w3.org", "schemas.xmlsoap.org", "schemas.microsoft.com", "purl.org",
                 "ns.adobe.com", "xmlns.com", "json-schema.org", "example.com", "example.org", "example.net",
                 "www.example.com", "localhost.localdomain"}


def classify_host(host: str) -> str | None:
    h = host.strip("[]").lower()
    try:
        ip = ipaddress.ip_address(h)
        if ip.is_loopback:
            return "loopback"
        if ip.is_private or ip.is_link_local:
            return "private network"
        return None
    except ValueError:
        pass
    if h == "localhost" or h.endswith(INTERNAL_SUFFIXES):
        return "internal name"
    labels = h.split(".")[:-2]          # everything left of the registrable domain (approximately)
    if any(ENV_LABEL.match(l) or ENV_JOINED.match(l) for l in labels):
        return "staging or development"
    return None


HOST_TITLES = {
    "loopback": "Endpoint on a loopback address",
    "private network": "Endpoint on a private network address",
    "internal name": "Endpoint on an internal host name",
    "staging or development": "Endpoint on a staging or development host",
}


def check_endpoints(path: str, text: str, hosts: Counter) -> list[Finding]:
    out = []
    seen = set()
    for m in URL.finditer(text):
        host = m.group("host").lower()
        if host in NOT_ENDPOINTS:
            continue
        hosts[host] += 1
        kind = classify_host(host)
        if kind and (host, kind) not in seen:
            seen.add((host, kind))
            out.append(Finding("WS004", "low", HOST_TITLES[kind], path, line_of(text, m.start()),
                               evidence=m.group(0)[:120], fingerprint=fingerprint(host),
                               detail={"host": host, "kind": kind}))
    return out


# --------------------------------------------------------------------------- WS005

ELECTRON_FLAGS = (
    ("nodeIntegration", r"nodeIntegration\s*:\s*(?:true|!0)\b", "medium",
     "Renderer pages get full Node.js access; any injected script can run programs."),
    ("contextIsolation", r"contextIsolation\s*:\s*(?:false|!1)\b", "medium",
     "Page scripts share a context with the preload script and can reach what it exposes."),
    ("webSecurity", r"webSecurity\s*:\s*(?:false|!1)\b", "medium",
     "Same-origin policy is off for the window."),
    ("sandbox", r"\bsandbox\s*:\s*(?:false|!1)\b", "low",
     "The renderer process runs without the Chromium sandbox."),
    ("allowRunningInsecureContent", r"allowRunningInsecureContent\s*:\s*(?:true|!0)\b", "medium",
     "HTTPS pages may load scripts over plain HTTP."),
)


def check_electron(path: str, text: str) -> list[Finding]:
    if not path.lower().endswith((".js", ".mjs", ".cjs")) or "webPreferences" not in text and "BrowserWindow" not in text:
        return []
    out = []
    for name, pattern, severity, why in ELECTRON_FLAGS:
        for m in re.finditer(pattern, text):
            out.append(Finding("WS005", severity, f"Electron window option {name} weakened", path,
                               line_of(text, m.start()), evidence=m.group(0), fingerprint=fingerprint(path + name),
                               detail={"why": why, "note": "pattern match; confirm the option reaches a BrowserWindow"}))
            break
    return out

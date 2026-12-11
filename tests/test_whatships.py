"""whatships against releases built in the test, in every container it reads.

Every fake credential is assembled at runtime from pieces, so this file never
contains a string shaped like a real key (and secret scanners never flag it).

    python -m unittest discover -s tests
"""

from __future__ import annotations

import base64
import io
import json
import struct
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from whatships import cli
from whatships.archive import members
from whatships.checks import classify_host
from whatships.scan import Allowlist, scan

J = "".join
AWS_KEY = J(["AKIA", "Q3EXAMPLE", "7KJ2MNP"])                       # 20 chars, the AWS shape
STRIPE_SECRET = J(["sk_", "live_", "4eC39HqLyjWDarjtT1zdp7dc"])
STRIPE_PUBLIC = J(["pk_", "live_", "TYooMQauvdEDq54NiTphI7jx"])
GOOGLE_KEY = J(["AIza", "SyD-9tSrke72PouQMnMX-a7eZSW0jkFMBWY"])
PRIVATE_KEY = J(["-----BEGIN ", "RSA PRIVATE KEY-----\nMIIBOgIBAAJBAKj34GkxFhD90vcNLYLInFEX6Ppy1tPf9Cnzj4p4WGeKLs1Pt8Qu\n-----END RSA PRIVATE KEY-----"])
GENERIC = J(["9f8e7d6c5b4a", "3k2j1h0g"])
LEAKY_URL = J(["https://admin", ":s3cretpass", "@db.acme.com/"])
LOCAL_URL = J(["postgres://app", ":hunter2pass", "@localhost:5432/app"])


def jwt(role: str) -> str:
    part = lambda obj: base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")
    return f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part({'iss': 'supabase', 'role': role})}.c2lnbmF0dXJlc2lnbmF0dXJl"


def inline_map(sources: list[str]) -> str:
    doc = {"version": 3, "sources": sources, "sourcesContent": [f"// {s}\nexport const x = 1;\n" for s in sources], "mappings": ""}
    return "//# sourceMappingURL=data:application/json;base64," + base64.b64encode(json.dumps(doc).encode()).decode()


def release_files() -> dict[str, bytes]:
    """A small leaky Electron app."""
    files = {
        "package.json": b'{"name": "leaky", "main": "main.js"}',
        "main.js": (
            "const { BrowserWindow } = require('electron');\n"
            "new BrowserWindow({ webPreferences: { nodeIntegration: !0, contextIsolation: false } });\n"
        ).encode(),
        "renderer/app.js": (
            f"const AWS = '{AWS_KEY}';\n"
            f"const pay = '{STRIPE_SECRET}', pub = '{STRIPE_PUBLIC}';\n"
            f"const maps = '{GOOGLE_KEY}';\n"
            f"const anon = '{jwt('anon')}';\nconst admin = '{jwt('service_role')}';\n"
            f"const config = {{ apiSecret: '{GENERIC}', apiUrl: 'https://api.acme.com/v1/secretpath1' }};\n"
            "fetch('https://staging.acme.com/health'); fetch('http://192.168.1.10:8080/x');\n"
            "fetch('https://dev.azure.com/org'); fetch('https://api-dev.acme.com/q');\n"
            "const db = 'postgres://app:hunter2pass@localhost:5432/app';\n"
            "const leak = 'https://admin:s3cretpass@db.acme.com/';\n"
            "const notCreds = 'http://localhost:4200@evil.com/';\n"
            "const label = { password: 'Enter your password here please' };\n"
            + inline_map(["src/renderer/app.ts", "node_modules/lodash/lodash.js"]) + "\n"
        ).encode(),
        "renderer/app.js.map": json.dumps({
            "version": 3, "sources": ["webpack/bootstrap", "src/App.tsx", "../node_modules/react/index.js"],
            "sourcesContent": ["boot", "export default function App() {}", "react"], "mappings": ""}).encode(),
        "renderer/vendor.js.map": json.dumps({
            "version": 3, "sources": ["node_modules/react/index.js"], "sourcesContent": ["react"], "mappings": ""}).encode(),
        "renderer/no-content.js.map": json.dumps({"version": 3, "sources": ["src/a.ts"], "mappings": ""}).encode(),
        ".env": b"DATABASE_URL=x\n",
        ".env.example": b"DATABASE_URL=\n",
        "certs/server.pem": PRIVATE_KEY.encode(),
        "main.test.js": (f"nodeIntegration: true; const k = '{AWS_KEY[:-1]}X';\n").encode(),
        "node_modules/somelib/README.md": f"example key {STRIPE_SECRET[:-2]}zz".encode(),
        "logo.png": b"\x89PNG\r\n\x1a\n\x00\x00" + AWS_KEY.encode(),
    }
    return files


def write_dir(root: Path, files: dict[str, bytes]) -> Path:
    for name, data in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return root


def make_asar(files: dict[str, bytes]) -> bytes:
    tree: dict = {"files": {}}
    bodies = b""
    for name, data in files.items():
        node = tree
        *dirs, leaf = name.split("/")
        for d in dirs:
            node = node["files"].setdefault(d, {"files": {}})
        node["files"][leaf] = {"size": len(data), "offset": str(len(bodies))}
        bodies += data
    header = json.dumps(tree).encode()
    padded = header + b"\0" * (-len(header) % 4)
    payload = struct.pack("<I", len(header)) + padded
    pickle = struct.pack("<I", len(payload)) + payload
    return struct.pack("<II", 4, len(pickle)) + pickle + bodies


def make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def make_tar(files: dict[str, bytes], prefix: str = "") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, data in files.items():
            info = tarfile.TarInfo(prefix + name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def make_deb(files: dict[str, bytes]) -> bytes:
    def member(name: str, data: bytes) -> bytes:
        header = f"{name:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(data):<10}`\n".encode()
        return header + data + (b"\n" if len(data) % 2 else b"")
    data_tar = make_tar({"opt/leaky/resources/app.asar": make_asar(files)}, prefix="./")
    return b"!<arch>\n" + member("debian-binary", b"2.0\n") + member("data.tar.gz", data_tar)


def summary(report):
    return sorted((f.check, f.severity, f.title, f.path.split("!/")[-1]) for f in report.findings)


class DirectoryBoundaries(unittest.TestCase):
    def test_directory_scan_skips_symbolic_links(self):
        with tempfile.TemporaryDirectory() as location:
            base = Path(location)
            release = base / "release"
            release.mkdir()
            (release / "ordinary.txt").write_text("expected")
            outside = base / "outside.txt"
            outside.write_text("must not be read")
            try:
                (release / "linked.txt").symlink_to(outside)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"test environment cannot create symlinks: {exc}")
            self.assertEqual([m.path for m in members(release)], ["ordinary.txt"])


class LeakyRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.files = release_files()
        cls.report = scan(write_dir(cls.root / "app", cls.files))
        cls.by_pattern = {f.detail.get("pattern"): f for f in cls.report.findings if f.check == "WS002"}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_each_credential_pattern_is_found_and_redacted(self):
        for pattern, severity in [("aws-access-key", "critical"), ("stripe-secret", "critical"),
                                  ("private-key", "critical"), ("google-api-key", "medium"),
                                  ("stripe-publishable", "info"), ("generic-assignment", "medium")]:
            with self.subTest(pattern):
                self.assertEqual(self.by_pattern[pattern].severity, severity)
        text = json.dumps(self.report.to_json("high"))
        for secret in (AWS_KEY, STRIPE_SECRET, GENERIC, GOOGLE_KEY):
            self.assertNotIn(secret, text, "a secret value leaked into the report")

    def test_a_service_role_token_is_critical_and_a_client_token_is_not(self):
        jwts = [f for f in self.report.findings if f.detail.get("pattern") == "jwt"]
        self.assertEqual(sorted(f.severity for f in jwts), ["critical", "medium"])

    def test_credentials_in_urls_depend_on_where_they_point(self):
        urls = [f for f in self.report.findings if f.detail.get("pattern") == "credentials-in-url"]
        self.assertEqual(sorted(f.severity for f in urls), ["high", "low"])   # db.acme.com, localhost
        self.assertFalse(any("evil" in f.evidence for f in urls))             # host:port is not user:pass

    def test_labels_urls_and_placeholders_are_not_secrets(self):
        generic = [f for f in self.report.findings if f.detail.get("pattern") == "generic-assignment"]
        self.assertEqual([f.evidence.split(" =")[0] for f in generic], ["apiSecret"])

    def test_source_maps_count_only_the_apps_own_files(self):
        exposure = self.report.source_exposure()
        self.assertEqual(exposure["own_source_files"], 2)   # src/App.tsx and inline src/renderer/app.ts
        maps = {f.path: f for f in self.report.findings if f.check == "WS001"}
        self.assertEqual(maps["renderer/app.js.map"].severity, "high")
        self.assertEqual(maps["renderer/vendor.js.map"].severity, "medium")   # dependencies only
        self.assertNotIn("renderer/no-content.js.map", maps)                    # no sources inside
        self.assertTrue(any(f.detail.get("inline") for f in maps.values()))

    def test_sensitive_files(self):
        found = {f.path: f.title for f in self.report.findings if f.check == "WS003"}
        self.assertIn(".env", found)
        self.assertNotIn(".env.example", found)
        self.assertIn("certs/server.pem", found)
        self.assertEqual(found["main.test.js"], "Test files packaged")

    def test_electron_flags_in_app_code_but_not_in_tests(self):
        electron = {(f.path, f.title) for f in self.report.findings if f.check == "WS005"}
        self.assertEqual(electron, {("main.js", "Electron window option nodeIntegration weakened"),
                                    ("main.js", "Electron window option contextIsolation weakened")})

    def test_internal_hosts(self):
        hosts = {f.detail["host"]: f.detail["kind"] for f in self.report.findings if f.check == "WS004"}
        self.assertEqual(hosts, {"staging.acme.com": "staging or development",
                                 "192.168.1.10": "private network",
                                 "api-dev.acme.com": "staging or development",
                                 "localhost": "internal name"})

    def test_dependencies_and_binaries_are_skipped_unless_asked(self):
        paths = {f.path for f in self.report.findings if f.check == "WS002"}
        self.assertFalse(any("node_modules" in p or p.endswith(".png") for p in paths))
        noisy = scan(self.root / "app", include_dependencies=True)
        self.assertTrue(any("node_modules" in f.path for f in noisy.findings if f.check == "WS002"))

    def test_every_container_gives_the_same_findings(self):
        expected = summary(self.report)
        for name, blob in [("app.asar", make_asar(self.files)), ("app.zip", make_zip(self.files)),
                           ("app.tar.gz", make_tar(self.files)), ("leaky.deb", make_deb(self.files))]:
            with self.subTest(name):
                path = self.root / name
                path.write_bytes(blob)
                self.assertEqual(summary(scan(path)), expected)

    def test_allowlist_accepts_by_fingerprint(self):
        key = self.by_pattern["aws-access-key"]
        allow = self.root / "whatships.allow"
        allow.write_text(f"# reviewed\n{key.fingerprint} rotated on 2026-10-18, fixture only\n", encoding="utf-8")
        report = scan(self.root / "app", allowlist=Allowlist.load(allow))
        accepted = [f for f in report.findings if f.accepted]
        self.assertEqual([f.detail["pattern"] for f in accepted], ["aws-access-key"])
        self.assertEqual(report.counts()["critical"], self.report.counts()["critical"] - 1)


class Hosts(unittest.TestCase):
    def test_public_services_that_start_with_dev_are_not_staging(self):
        for host in ("dev.azure.com", "developer.apple.com", "test.pypi.org", "dev.to", "api.github.com"):
            self.assertIsNone(classify_host(host), host)

    def test_environment_hosts(self):
        for host in ("staging.example.io", "qa.api.example.io", "api-staging.example.io", "dev-api.example.io",
                     "uat2.example.io"):
            self.assertEqual(classify_host(host), "staging or development", host)
        self.assertEqual(classify_host("10.0.0.5"), "private network")
        self.assertEqual(classify_host("127.0.0.1"), "loopback")
        self.assertEqual(classify_host("billing.corp"), "internal name")


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        out = io.StringIO()
        import contextlib
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(args))
        return code, out.getvalue()

    def test_exit_codes_follow_the_threshold(self):
        app = write_dir(self.root / "app", {"a.js": f"x = '{GOOGLE_KEY}'".encode()})
        self.assertEqual(self.run_cli("scan", str(app), "--allow", str(self.root / "none"))[0], 0)      # medium < high
        self.assertEqual(self.run_cli("scan", str(app), "--fail-on", "medium", "--allow", str(self.root / "none"))[0], 1)
        self.assertEqual(self.run_cli("scan", str(app), "--fail-on", "never", "--allow", str(self.root / "none"))[0], 0)

    def test_clean_build_passes(self):
        app = write_dir(self.root / "clean", {"index.html": b"<script src=app.js></script>",
                                              "app.js": b"fetch('https://api.example-shop.com/items')"})
        code, out = self.run_cli("scan", str(app), "--fail-on", "low", "--allow", str(self.root / "none"))
        self.assertEqual(code, 0, out)
        self.assertIn("PASS", out)

    def test_unreadable_targets_exit_2_with_a_sentence(self):
        bogus = self.root / "notes.txt"
        bogus.write_text("hello", encoding="utf-8")
        for target in (self.root / "missing", bogus):
            code, out = self.run_cli("scan", str(target))
            self.assertEqual(code, 2)
            self.assertNotIn("Traceback", out)

    def test_a_malformed_allowlist_is_an_error_not_a_silent_pass(self):
        app = write_dir(self.root / "app", {"a.js": AWS_KEY.encode()})
        allow = self.root / "bad.allow"
        allow.write_text("not-a-fingerprint because\n", encoding="utf-8")
        self.assertEqual(self.run_cli("scan", str(app), "--allow", str(allow))[0], 2)

    def test_reports_are_written(self):
        app = write_dir(self.root / "app", release_files())
        j, m = self.root / "r.json", self.root / "r.md"
        self.run_cli("scan", str(app), "--json", str(j), "--markdown", str(m), "--allow", str(self.root / "none"))
        doc = json.loads(j.read_text(encoding="utf-8"))
        self.assertFalse(doc["passed"])
        self.assertIn("WS002 Credentials and secrets", m.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

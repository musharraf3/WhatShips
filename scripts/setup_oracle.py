"""Download the exact Super Productivity release used in the case study and lay
out its compiled front end as the oracle the rebuild is tested against.

    python scripts/setup_oracle.py

1. Downloads superProductivity-amd64.deb for v19.2.0 from the project's GitHub
   release (114 MB) and checks its sha256.
2. Reads the Electron app.asar inside it with whatships' own archive reader
   (nothing from the package is executed).
3. Writes the compiled browser bundle to work/oracle/bundle/ as ES modules.

Re-running it reuses the download when the checksum still matches.
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from whatships import archive  # noqa: E402

VERSION = "v19.2.0"
URL = f"https://github.com/super-productivity/super-productivity/releases/download/{VERSION}/superProductivity-amd64.deb"
SHA256 = "aa48aa092d3ac456460277b04b8a93fb0fed009385729bf2898f56d893dd2443"
DEB = ROOT / "targets" / "superProductivity-amd64-19.2.0.deb"
BUNDLE = ROOT / "work" / "oracle" / "bundle"
PREFIX = "app.asar!/.tmp/angular-dist/browser/"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    DEB.parent.mkdir(parents=True, exist_ok=True)
    if not DEB.exists() or sha256(DEB) != SHA256:
        print(f"downloading {URL}")
        partial = DEB.with_suffix(".part")
        with urllib.request.urlopen(URL, timeout=600) as response, partial.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
        if sha256(partial) != SHA256:
            partial.unlink()
            print(f"the downloaded file does not match the pinned sha256 {SHA256[:12]}", file=sys.stderr)
            return 2
        partial.replace(DEB)
    print(f"release ok  {DEB.name}  sha256 {SHA256[:12]}")

    BUNDLE.mkdir(parents=True, exist_ok=True)
    written = 0
    for member in archive.members(DEB):
        _, _, inner = member.path.partition("app.asar!/")
        if not inner or member.data is None:
            continue
        if ("app.asar!/" + inner).startswith(PREFIX) and inner.endswith(".js") and "/" not in inner[len(PREFIX) - len("app.asar!/"):]:
            (BUNDLE / Path(inner).name).write_bytes(member.data)
            written += 1
    (BUNDLE / "package.json").write_text('{"type":"module"}\n', encoding="utf-8")
    print(f"oracle ready  {written} compiled modules in {BUNDLE.relative_to(ROOT)}")
    return 0 if written else 2


if __name__ == "__main__":
    raise SystemExit(main())

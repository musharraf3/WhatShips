"""Run whatships from a clone with no install:  python whatships.py scan <release>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from whatships.cli import main  # noqa: E402

raise SystemExit(main())

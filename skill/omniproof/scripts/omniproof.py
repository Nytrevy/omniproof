#!/usr/bin/env python3
"""Launcher: python scripts/omniproof.py <command> (works from any directory, stdlib only)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))

from omniproof.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())

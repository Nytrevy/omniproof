#!/usr/bin/env python3
"""guard/guard.py is the source; the skill's package carries a generated copy.

Two copies must exist: Claude Code installs the guard plugin from guard/ alone, and pip and the installers ship only skill/omniproof.
Edit guard/guard.py, then run:  python tools/sync_guard.py          (CI runs it with --check, which writes nothing)
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SOURCE = REPO / "guard" / "guard.py"
COPY = REPO / "skill" / "omniproof" / "lib" / "omniproof" / "guard.py"


def main(argv):
    if argv not in ([], ["--check"]):
        print(__doc__)
        return 2
    want = SOURCE.read_bytes()
    if COPY.exists() and COPY.read_bytes() == want:
        print("guard.py: the copy is up to date")
        return 0
    if argv:
        print(f"{COPY.relative_to(REPO).as_posix()} differs from guard/guard.py. Edit guard/guard.py only, then run: python tools/sync_guard.py")
        return 1
    COPY.write_bytes(want)
    print(f"guard.py: copied to {COPY.relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

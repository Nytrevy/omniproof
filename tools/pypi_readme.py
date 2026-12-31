"""Make README.md readable on PyPI: relative links point nowhere there, so they become links to this version on GitHub. Run on a throwaway checkout."""
import re
import sys
from pathlib import Path

BASE = "https://github.com/Nytrevy/omniproof/blob/"


def absolute(text: str, ref: str) -> str:
    text = re.sub(r"(!\[[^\]]*\])\((?!https?://)([^)\s]+)\)", lambda m: f"{m[1]}({BASE.replace('/blob/', '/raw/')}{ref}/{m[2]})", text)
    return re.sub(r"\]\((?!https?://|#|mailto:)([^)\s]+)\)", lambda m: f"]({BASE}{ref}/{m[1]})", text)


if __name__ == "__main__":
    p = Path(__file__).resolve().parent.parent / "README.md"
    p.write_text(absolute(p.read_text(encoding="utf-8"), sys.argv[1]), encoding="utf-8", newline="\n")

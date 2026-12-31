import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
from pypi_readme import absolute  # noqa: E402


def test_only_relative_links_change():
    base = "https://github.com/Nytrevy/omniproof/blob/v1/"
    assert absolute("[a](docs/A.md#x) [b](#here) [c](https://x.y/z)", "v1") == f"[a]({base}docs/A.md#x) [b](#here) [c](https://x.y/z)"
    assert absolute("![i](demo/x.gif)", "v1") == f"![i]({base.replace('/blob/', '/raw/')}demo/x.gif)"  # a blob page is not an image
    text = (REPO / "README.md").read_text(encoding="utf-8")
    assert "](docs/" in text and "](docs/" not in absolute(text, "v1")

"""Small shared helpers (stdlib only)."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path, chunk: int = 1 << 16) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")


def read_json(path: Path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def write_json(path: Path, obj) -> None:
    """Atomic write (temp file + replace) so a crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh, indent=2, ensure_ascii=False, sort_keys=False, default=str)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_text(path: Path, limit: int = 5_000_000) -> str:
    with open(path, "rb") as fh:
        raw = fh.read(limit)
    return raw.decode("utf-8", errors="replace")


_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'",
                         "–": "-", "—": "-", " ": " "})


def norm_text(text: str) -> str:
    """Normalize for tolerant comparison: NFKC, quotes/dashes, case, whitespace."""
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES).lower()
    return re.sub(r"\s+", " ", text).strip()


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


NUMBER_RE = re.compile(r"(?<![\w.,])-?\d[\d.,]*\d%?|(?<![\w.,])-?\d%?")


def parse_number(value, locale: str = "auto") -> Decimal | None:
    """Parse '1.234,56', '1,234.56', 'R$ 10', '12,5%' (returns 0.125) etc. into Decimal.

    locale: 'auto' | 'pt' (comma decimal) | 'en' (dot decimal).
    Returns None when the value is not a number (never guesses silently).
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    s = str(value).strip()
    percent = s.endswith("%")
    s = re.sub(r"[^\d,.\-eE+]", "", s.replace("%", ""))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        if locale == "en" or (locale == "auto" and re.fullmatch(r"-?\d{1,3}(,\d{3})+", s) and s.count(",") > 1):
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".") if s.count(",") == 1 else s.replace(",", "")
    elif "." in s and locale == "pt" and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return d / 100 if percent else d


PERCENT_WORD = re.compile(r"\s*(percent|per cent|por cento|pct\.?|pontos percentuais)\b", re.I)


def extract_numbers(text: str, locale: str = "auto") -> list[tuple[str, Decimal]]:
    """Numbers in text; '38%', '38 percent' and '38 por cento' all become 0.38."""
    out = []
    for m in NUMBER_RE.finditer(text):
        raw = m.group(0).rstrip(".,")
        val = parse_number(raw, locale)
        if val is None:
            continue
        if not raw.endswith("%") and PERCENT_WORD.match(text, m.end()):
            val = val / 100
        out.append((raw, val))
    return out


def decimals_of(raw) -> int:
    """Number of decimal places written in a claimed value ('12,30' -> 2)."""
    s = str(raw).strip().rstrip("%")
    m = re.search(r"[.,](\d+)\s*$", s)
    if not m:
        return 0
    return len(m.group(1))


def tail(text: str, n: int = 2000) -> str:
    return text if len(text) <= n else "…" + text[-n:]


def write_text(path, text: str) -> None:
    """Write UTF-8 text with LF line endings on every OS (Python 3.9 compatible)."""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)

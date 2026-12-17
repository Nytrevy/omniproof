"""Go and Rust support without their compilers: mutation sites, public API and test files.

Same approach as `jsmut`: strings, characters and comments are masked first (same length, so columns stay valid),
then operators are found on the remaining text. Each language gets its own masking because their literals differ:
Go has raw strings in backticks and runes; Rust has raw strings (r#"…"#), byte strings, char literals that look like
lifetimes ('a), and nested block comments. Rust code after `#[cfg(test)]` is test code and is never mutated.
"""
from __future__ import annotations

import re

from . import jsmut

GO_EXT, RUST_EXT = (".go",), (".rs",)

_COMMON = [
    (r"(?<![=!<>])==(?!=)", "!=", "== -> !="), (r"!=(?!=)", "==", "!= -> =="),
    (r"<=", "<", "LtE -> Lt"), (r">=", ">", "GtE -> Gt"),
    (r"(?<=\s)<(?=\s)", "<=", "Lt -> LtE"), (r"(?<=\s)>(?=\s)", ">=", "Gt -> GtE"),
    (r"&&", "||", "And -> Or"), (r"\|\|", "&&", "Or -> And"),
    (r"(?<=\s)\+(?=\s)", "-", "Add -> Sub"), (r"(?<=\s)-(?=\s)", "+", "Sub -> Add"),
    (r"(?<=\s)\*(?=\s)", "/", "Mult -> Div"), (r"(?<=\s)/(?=\s)", "*", "Div -> Mult"),
    (r"\breturn\s+true\b", "return false", "return True -> False"),
    (r"\breturn\s+false\b", "return true", "return False -> True"),
]
_GO_OPS = [(re.compile(p), r, l) for p, r, l in _COMMON + [
    (r"strings\.(ToLower|ToUpper|TrimSpace)\(([^()]*)\)", r"(\2)", "drop strings.{0}()")]]
_RUST_OPS = [(re.compile(p), r, l) for p, r, l in _COMMON + [
    (r"\.(to_lowercase|to_uppercase|trim|trim_start|trim_end)\(\)", "", "drop .{0}()")]]
_GO_SKIP = ("import ", "package ", "import(")
_RUST_SKIP = ("use ", "mod ", "#[", "extern crate")


def lang(rel: str) -> str | None:
    rel = rel.replace("\\", "/")
    if rel.endswith(GO_EXT):
        return "go"
    if rel.endswith(RUST_EXT):
        return "rust"
    return None


def is_test(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    return rel.endswith("_test.go") or (rel.endswith(".rs") and (rel.startswith("tests/") or "/tests/" in rel))


def is_source(rel: str) -> bool:
    return lang(rel) is not None and not is_test(rel) and "/vendor/" not in "/" + rel and "target/" not in rel


# ------------------------------------------------------------------ masking
def mask_go(source: str) -> list[str]:
    out, cur, i, n, state = [], [], 0, len(source), None  # None | '"' | "'" | "`" | "//" | "/*"
    while i < n:
        ch, nxt = source[i], source[i + 1] if i + 1 < n else ""
        if ch == "\n":
            out.append("".join(cur))
            cur = []
            if state in ("//", '"', "'"):
                state = None
            i += 1
            continue
        if state is None:
            if ch == "/" and nxt in "/*" and nxt:
                state = "/" + nxt
                cur.append("  ")
                i += 2
                continue
            if ch in "\"'`":
                state = ch
                cur.append(" ")
                i += 1
                continue
            cur.append(ch)
        elif state == "/*":
            if ch == "*" and nxt == "/":
                state = None
                cur.append("  ")
                i += 2
                continue
            cur.append(" ")
        elif state == "//":
            cur.append(" ")
        else:
            if state != "`" and ch == "\\" and nxt:
                cur.append("  ")
                i += 2
                continue
            if ch == state:
                state = None
            cur.append(" ")
        i += 1
    out.append("".join(cur))
    return out


_CHAR = re.compile(r"'(?:\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F]{1,6}\}|.)|[^\\'\n])'")


def mask_rust(source: str) -> list[str]:
    buf = list(source)
    i, n, depth = 0, len(source), 0

    def blank(a, b):
        for k in range(a, b):
            if buf[k] != "\n":
                buf[k] = " "

    while i < n:
        ch, nxt = source[i], source[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            j = source.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
            continue
        if ch == "/" and nxt == "*":
            j, depth = i + 2, 1
            while j < n and depth:
                if source.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif source.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            blank(i, j)
            i = j
            continue
        m = re.compile(r"b?r(#*)\"").match(source, i) if ch in "rb" and (i == 0 or not (source[i - 1].isalnum() or source[i - 1] == "_")) else None
        if m:
            end = source.find('"' + m.group(1), m.end())
            end = n if end < 0 else end + 1 + len(m.group(1))
            blank(i, end)
            i = end
            continue
        if ch == '"' or (ch == "b" and nxt == '"' and (i == 0 or not source[i - 1].isalnum())):
            j = i + (2 if ch == "b" else 1)
            while j < n and source[j] != '"':
                j += 2 if source[j] == "\\" else 1
            blank(i, min(j + 1, n))
            i = j + 1
            continue
        if ch == "'":
            m = _CHAR.match(source, i)
            if m:  # a char literal; otherwise a lifetime ('a), left as is
                blank(i, m.end())
                i = m.end()
                continue
        i += 1
    lines = "".join(buf).split("\n")
    # #[cfg(test)] and everything after it is test code
    for k, line in enumerate(lines):
        if line.strip().startswith("#[cfg(test)]"):
            lines[k:] = [" " * len(x) for x in lines[k:]]
            break
    return lines


# ------------------------------------------------------------------ mutation
def _table(rel_or_lang: str):
    lg = rel_or_lang if rel_or_lang in ("go", "rust") else lang(rel_or_lang)
    if lg == "go":
        return mask_go, _GO_OPS, _GO_SKIP
    if lg == "rust":
        return mask_rust, _RUST_OPS, _RUST_SKIP
    raise ValueError(f"not a Go or Rust file: {rel_or_lang}")


def sites_for(rel: str):
    m, ops, skip = _table(rel)
    return lambda source: [(jsmut.kind_of(label), ln, label) for ln, _a, _b, _r, label in jsmut.collect(m(source), ops, skip)]


def mutate_for(rel: str):
    m, ops, skip = _table(rel)

    def _mutate(source: str, index: int):
        ln, a, b, rep, label = jsmut.collect(m(source), ops, skip)[index]
        lines = source.split("\n")
        seg = lines[ln - 1][a:b]
        for rx, r, _l in ops:  # re-run the matching rule on the original text to expand groups (\2)
            mm = rx.fullmatch(seg)
            if mm and r == rep:
                rep = mm.expand(r)
                break
        lines[ln - 1] = lines[ln - 1][:a] + rep + lines[ln - 1][b:]
        return "\n".join(lines), (label, ln)
    return _mutate


# ------------------------------------------------------------------ public API
_GO_FUNC = re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Z]\w*)\s*[\[(]", re.M)
_GO_DECL = re.compile(r"^(?:type|var|const)\s+([A-Z]\w*)", re.M)
_GO_GROUP = re.compile(r"^(?:var|const|type)\s*\(([^)]*)\)", re.M)
_RUST_PUB = re.compile(r"^\s*pub\s+(?:const\s+|async\s+|unsafe\s+|extern\s+\"[^\"]*\"\s+)*"
                       r"(?:fn|struct|enum|trait|type|const|static|mod|union)\s+([A-Za-z_]\w*)", re.M)


def exports(rel: str, source: str) -> list[str]:
    lg = lang(rel)
    if lg == "go":
        text = "\n".join(mask_go(source))
        names = set(_GO_FUNC.findall(text)) | set(_GO_DECL.findall(text))
        for grp in _GO_GROUP.findall(text):
            names |= {ln.split()[0] for ln in grp.splitlines() if ln.split() and ln.split()[0][:1].isupper()}
        return sorted(names)
    if lg == "rust":
        return sorted(set(_RUST_PUB.findall("\n".join(mask_rust(source)))))
    return []


def test_command(root, files) -> list | None:
    """`go test ./...` / `cargo test` when the project has a go.mod / Cargo.toml and the tool is installed."""
    import shutil
    from pathlib import Path
    root = Path(root)
    if (root / "go.mod").is_file() and shutil.which("go"):
        return ["go", "test", "./..."]
    if (root / "Cargo.toml").is_file() and shutil.which("cargo"):
        return ["cargo", "test", "-q"]
    return None

"""JavaScript / TypeScript support without a JS parser: mutation sites, public exports and test files.

Python gets AST-based mutation; for JS/TS a careful text approach is enough to answer the auditor's question ("would
the tests notice if this changed line were wrong?"). Strings, template literals and comments are masked first, so an
operator inside a string is never mutated. Operators that are ambiguous in TS/JSX (`<` in generics or tags) are only
mutated when surrounded by spaces. No dependency, no Node.js needed to find sites (only to run the tests).
"""
from __future__ import annotations

import re

JS_EXT = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx")
JS_TEST = re.compile(r"(\.|_)(test|spec)\.[cm]?[jt]sx?$|(^|/)(__tests__|tests?)/")

# (pattern on the masked line, replacement, label). Order matters: longer operators first.
_OPS = [
    (r"===", "!==", "=== -> !=="), (r"!==", "===", "!== -> ==="),
    (r"(?<![=!<>])==(?!=)", "!=", "== -> !="), (r"!=(?!=)", "==", "!= -> =="),
    (r"<=", "<", "LtE -> Lt"), (r">=(?!>)", ">", "GtE -> Gt"),
    (r"(?<=\s)<(?=\s)", "<=", "Lt -> LtE"), (r"(?<=\s)>(?=\s)", ">=", "Gt -> GtE"),
    (r"&&", "||", "And -> Or"), (r"\|\|", "&&", "Or -> And"),
    (r"(?<=\s)\+(?=\s)", "-", "Add -> Sub"), (r"(?<=\s)-(?=\s)", "+", "Sub -> Add"),
    (r"(?<=\s)\*(?=\s)", "/", "Mult -> Div"), (r"(?<=\s)/(?=\s)", "*", "Div -> Mult"),
    (r"\breturn\s+true\b", "return false", "return True -> False"),
    (r"\breturn\s+false\b", "return true", "return False -> True"),
    (r"\.(toLowerCase|toUpperCase|trim|trimStart|trimEnd)\(\)", "", "drop .{0}()"),
]
_OPS_RX = [(re.compile(p), r, label) for p, r, label in _OPS]


def is_js(rel: str) -> bool:
    return rel.endswith(JS_EXT) and not rel.endswith(".d.ts")


def is_js_test(rel: str) -> bool:
    return bool(JS_TEST.search(rel.replace("\\", "/")))


def mask(source: str) -> list[str]:
    """Each line with strings, template literals and comments replaced by spaces (same length)."""
    out, cur, i, n = [], [], 0, len(source)
    state = None  # None | "'" | '"' | "`" | "//" | "/*"
    while i < n:
        ch = source[i]
        if ch == "\n":
            out.append("".join(cur))
            cur = []
            if state == "//" or state in ("'", '"'):
                state = None
            i += 1
            continue
        nxt = source[i + 1] if i + 1 < n else ""
        if state is None:
            if ch == "/" and nxt == "/":
                state = "//"
                cur.append("  ")
                i += 2
                continue
            if ch == "/" and nxt == "*":
                state = "/*"
                cur.append("  ")
                i += 2
                continue
            if ch in "'\"`":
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
        else:  # inside a string
            if ch == "\\" and nxt:
                cur.append("  ")
                i += 2
                continue
            if ch == state:
                state = None
            cur.append(" ")
        i += 1
    out.append("".join(cur))
    return out


def sites(source: str) -> list[tuple[str, int, str]]:
    """(kind, 1-based line, label) for every mutable spot, in source order. Kind is "op" for operators."""
    found = []
    for ln, line in enumerate(mask(source), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("import ", "export {", "export *", "require(")):
            continue
        taken = []
        for rx, _rep, label in _OPS_RX:
            for m in rx.finditer(line):
                if any(a <= m.start() < b for a, b in taken):
                    continue
                taken.append((m.start(), m.end()))
                kind = "call" if label.startswith("drop") else ("return" if label.startswith("return") else "op")
                found.append((kind, ln, label.format(m.group(1)) if "{0}" in label else label, m.start(), m.end()))
    found.sort(key=lambda s: (s[1], s[3]))
    return [(k, ln, label) for k, ln, label, _a, _b in found]


def mutate(source: str, index: int) -> tuple[str, tuple]:
    """Apply the `index`-th site of `sites(source)`; returns (new source, (label, line))."""
    masked = mask(source)
    found = []
    for ln, line in enumerate(masked, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("import ", "export {", "export *", "require(")):
            continue
        taken = []
        for rx, rep, label in _OPS_RX:
            for m in rx.finditer(line):
                if any(a <= m.start() < b for a, b in taken):
                    continue
                taken.append((m.start(), m.end()))
                found.append((ln, m.start(), m.end(), rep, label.format(m.group(1)) if "{0}" in label else label))
    found.sort(key=lambda s: (s[0], s[1]))
    ln, a, b, rep, label = found[index]
    lines = source.split("\n")
    lines[ln - 1] = lines[ln - 1][:a] + rep + lines[ln - 1][b:]
    return "\n".join(lines), (label, ln)


_EXPORT = re.compile(r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function\*?|class|const|let|var|interface|type|enum)"
                     r"\s+([A-Za-z_$][\w$]*)", re.M)
_EXPORT_LIST = re.compile(r"^\s*export\s*\{([^}]*)\}", re.M)
_CJS = re.compile(r"(?:module\.)?exports\.([A-Za-z_$][\w$]*)\s*=")
_CJS_OBJ = re.compile(r"module\.exports\s*=\s*\{([^}]*)\}")


def exports(source: str) -> list[str]:
    """Public names a JS/TS module exports (ES modules and CommonJS)."""
    text = "\n".join(mask(source))  # never read names out of strings or comments
    names = set(_EXPORT.findall(text)) | set(_CJS.findall(text))
    for grp in _EXPORT_LIST.findall(text) + _CJS_OBJ.findall(text):
        for part in grp.split(","):
            part = part.strip()
            if not part:
                continue
            name = re.split(r"\s+as\s+", part)[-1].strip()  # ES: `a as b` exports b
            name = name.split(":")[0].strip()                 # CommonJS: `{ other: x }` exports other
            if re.fullmatch(r"[A-Za-z_$][\w$]*", name):
                names.add(name)
    if re.search(r"^\s*export\s+default\b", text, re.M):
        names.add("default")
    return sorted(names)

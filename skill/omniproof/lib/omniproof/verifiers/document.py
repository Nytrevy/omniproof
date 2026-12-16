"""Document Verification Plugin: structure, completeness and integrity of produced documents."""
from __future__ import annotations

import json
import re

from ..util import local_link_path, markdown_links, norm_text, strip_accents, strip_code
from .base import FAIL, PASS, ArgError, CheckResult, Verifier, need, opt_int, str_list

HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$", re.M)
# Conventional markers are matched case-SENSITIVELY ("TODO:" is a marker, "a todo list app" is not).
PLACEHOLDERS = [r"(?-i:\bTODO\b)", r"(?-i:\bTBD\b)", r"(?-i:\bFIXME\b)", r"(?-i:\bXXX\b)", r"lorem ipsum",
                r"\[insert[^\]]*\]", r"\[inserir[^\]]*\]", r"<placeholder>", r"\{\{[^}]*\}\}",
                r"(?-i:\bPREENCHER\b)", r"(?-i:\bA DEFINIR\b)",
                r"\(em breve\)|\(coming soon\)"]


def _n(s):
    return strip_accents(norm_text(s))


def _words(text: str) -> int:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    return len(re.findall(r"\b\w[\w'-]*\b", text))


class DocumentVerifier(Verifier):
    name = "document"
    categories = ("document", "content", "research")
    description = "Structure, completeness and integrity of Markdown/text/JSON outputs."

    def _read(self, ctx, path):
        return ctx.read_file(path)

    def check_sections(self, args, ctx):
        """Required Markdown headings are present (optionally in order). args: path, required=[...], ordered=false"""
        path, _ = need(args, "path", "required")
        required = str_list(args, "required", required=True)
        p, text = self._read(ctx, path)
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        heads = [_n(h) for _, h in HEADING_RE.findall(strip_code(text))]
        positions, missing = [], []
        for r in required:
            idx = next((i for i, h in enumerate(heads) if _n(r) in h), None)
            if idx is None:
                missing.append(r)
            else:
                positions.append(idx)
        data = {"headings": heads[:50], "missing": missing}
        fp = ctx.fingerprint([p])
        if missing:
            return CheckResult(FAIL, f"missing section(s): {missing}", data, fp)
        if args.get("ordered") and positions != sorted(positions):
            return CheckResult(FAIL, "sections present but out of the required order", data, fp)
        return CheckResult(PASS, f"all {len(required)} required section(s) present", data, fp)

    def check_length(self, args, ctx):
        """Word count within bounds. args: path, min_words, max_words"""
        (path,) = need(args, "path")
        p, text = self._read(ctx, path)
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        n = _words(text)
        lo, hi = opt_int(args, "min_words", minimum=0), opt_int(args, "max_words", minimum=0)
        if lo is None and hi is None:
            raise ArgError("give min_words and/or max_words")
        if lo is not None and hi is not None and lo > hi:
            raise ArgError("min_words is greater than max_words")
        fp = ctx.fingerprint([p])
        if lo is not None and n < lo:
            return CheckResult(FAIL, f"{n} words < min {lo}", {"words": n}, fp)
        if hi is not None and n > hi:
            return CheckResult(FAIL, f"{n} words > max {hi}", {"words": n}, fp)
        return CheckResult(PASS, f"{n} words within bounds", {"words": n}, fp)

    def check_list_items(self, args, ctx):
        """Count list items ("- x", "* x", "1. x"), outside code blocks; optionally each must match a pattern. args: path, exact | min | max, each_matches (regex)"""
        (path,) = need(args, "path")
        p, text = self._read(ctx, path)
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        exact, lo, hi = (opt_int(args, k, minimum=0) for k in ("exact", "min", "max"))
        if exact is None and lo is None and hi is None and not args.get("each_matches"):
            raise ArgError("give exact, min, max and/or each_matches")
        items = [m.group(1) for m in re.finditer(r"^\s{0,3}(?:[-*+]|\d{1,3}[.)])\s+(.+)$", re.sub(r"```.*?```", "", text, flags=re.S), re.M)]
        n, fp, data = len(items), ctx.fingerprint([p]), {"items": len(items)}
        problems = []
        if exact is not None and n != exact:
            problems.append(f"{n} items, expected exactly {exact}")
        if lo is not None and n < lo:
            problems.append(f"{n} items < min {lo}")
        if hi is not None and n > hi:
            problems.append(f"{n} items > max {hi}")
        if args.get("each_matches"):
            try:
                rx = re.compile(str(args["each_matches"]))
            except re.error as e:
                raise ArgError(f"each_matches is not a valid regex: {e}") from None
            miss = [it[:60] for it in items if not rx.search(it)]
            if miss:
                problems.append(f"{len(miss)} item(s) do not match /{rx.pattern}/: {miss[:3]}")
        if problems:
            return CheckResult(FAIL, "; ".join(problems), data, fp)
        return CheckResult(PASS, f"{n} list item(s)" + (", each matching the pattern" if args.get("each_matches") else ""), data, fp)

    def check_no_placeholders(self, args, ctx):
        """No TODO/TBD/lorem ipsum/[insert…]/{{var}} or other unfinished markers. args: path (globs ok), extra=[regex], ignore_code=false"""
        (path,) = need(args, "path")
        files = ctx.expand(path)
        if not files:
            return CheckResult(FAIL, f"{path} does not exist")
        try:
            pats = [re.compile(p, re.I | re.M) for p in PLACEHOLDERS + str_list(args, "extra")]
        except re.error as e:
            raise ArgError(f"invalid regex in extra: {e}") from None
        skip_code = bool(args.get("ignore_code", False))
        hits = []
        for f in files:
            text = ctx.read(f)
            if skip_code:
                text = strip_code(text)
            for rx in pats:
                for m in rx.finditer(text):
                    hits.append({"file": ctx.rel(f), "line": text.count("\n", 0, m.start()) + 1, "match": m.group(0)[:40]})
        fp = ctx.fingerprint(files)
        if hits:
            return CheckResult(FAIL, f"{len(hits)} placeholder/unfinished marker(s) found", {"hits": hits[:30]}, fp)
        return CheckResult(PASS, f"no placeholders in {len(files)} file(s)", {}, fp)

    def check_links(self, args, ctx):
        """Relative links/images in a Markdown file point to existing files. args: path"""
        (path,) = need(args, "path")
        p, text = self._read(ctx, path)
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        broken, outside = [], []
        for t in markdown_links(text):
            local = local_link_path(t)
            if local is None:
                continue
            try:
                if not ctx.path((p.parent / local).resolve()).exists():
                    broken.append(t)
            except Exception:  # noqa: BLE001 - outside the project or unresolvable
                outside.append(t)
        broken += outside
        fp = ctx.fingerprint([p])
        if broken:
            return CheckResult(FAIL, f"broken link(s): {broken[:10]}", {"broken": broken}, fp)
        return CheckResult(PASS, "all relative links resolve", {}, fp)

    def check_json(self, args, ctx):
        """File is valid JSON and has required keys (dot paths, e.g. 'data.items'). args: path, required_keys=[], types={key: 'list|dict|str|number|bool'}"""
        (path,) = need(args, "path")
        p, text = self._read(ctx, path)
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        fp = ctx.fingerprint([p])
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as e:
            return CheckResult(FAIL, f"invalid JSON: {e}", {}, fp)
        tmap = {"list": list, "dict": dict, "str": str, "number": (int, float), "bool": bool, "null": type(None)}
        required_keys = str_list(args, "required_keys")
        types = args.get("types") or {}
        if not isinstance(types, dict):
            raise ArgError("types must be an object {key: type}")
        unknown = sorted({str(t) for t in types.values()} - set(tmap))
        if unknown:
            raise ArgError(f"unknown type(s) {unknown}; use {sorted(tmap)}")
        missing, wrong = [], []
        for key in required_keys + [k for k in types if k not in required_keys]:
            cur, ok = obj, True
            for part in key.split("."):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    ok = False
                    break
            if not ok:
                missing.append(key)
            elif key in types:
                want = tmap[types[key]]
                if not isinstance(cur, want) or (types[key] == "number" and isinstance(cur, bool)):
                    wrong.append(key)
        if missing or wrong:
            return CheckResult(FAIL, f"missing keys {missing}, wrong types {wrong}", {"missing": missing, "wrong_types": wrong}, fp)
        return CheckResult(PASS, "valid JSON with required keys", {}, fp)

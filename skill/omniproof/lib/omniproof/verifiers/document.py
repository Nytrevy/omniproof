"""Document Verification Plugin: structure, completeness and integrity of produced documents."""
from __future__ import annotations

import json
import re

from ..util import norm_text, read_text, strip_accents
from .base import ERROR, FAIL, PASS, CheckResult, Verifier, need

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
        p = ctx.path(path)
        if not p.is_file():
            return None, None
        return p, read_text(p)

    def check_sections(self, args, ctx):
        """Required Markdown headings are present (optionally in order). args: path, required=[...], ordered=false"""
        path, required = need(args, "path", "required")
        p, text = self._read(ctx, path)
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        heads = [_n(h) for _, h in HEADING_RE.findall(text)]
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
        lo, hi = args.get("min_words"), args.get("max_words")
        fp = ctx.fingerprint([p])
        if lo is not None and n < int(lo):
            return CheckResult(FAIL, f"{n} words < min {lo}", {"words": n}, fp)
        if hi is not None and n > int(hi):
            return CheckResult(FAIL, f"{n} words > max {hi}", {"words": n}, fp)
        return CheckResult(PASS, f"{n} words within bounds", {"words": n}, fp)

    def check_no_placeholders(self, args, ctx):
        """No TODO/TBD/lorem ipsum/[insert…]/{{var}} or other unfinished markers. args: path (globs ok), extra=[regex]"""
        (path,) = need(args, "path")
        files = ctx.expand(path)
        if not files:
            return CheckResult(FAIL, f"{path} does not exist")
        pats = [re.compile(p, re.I | re.M) for p in PLACEHOLDERS + list(args.get("extra", []))]
        hits = []
        for f in files:
            text = read_text(f)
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
        broken = []
        for m in re.finditer(r"!?\[[^\]]*\]\(([^)\s]+)", text):
            t = m.group(1)
            if re.match(r"^[a-z][a-z0-9+.-]*:", t, re.I) or t.startswith("#"):
                continue
            try:
                if not ctx.path((p.parent / t.split("#")[0]).resolve()).exists():
                    broken.append(t)
            except Exception:
                broken.append(t)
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
        tmap = {"list": list, "dict": dict, "str": str, "number": (int, float), "bool": bool}
        missing, wrong = [], []
        for key in list(args.get("required_keys", [])) + [k for k in args.get("types", {}) if k not in args.get("required_keys", [])]:
            cur, ok = obj, True
            for part in key.split("."):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    ok = False
                    break
            if not ok:
                missing.append(key)
            elif key in args.get("types", {}):
                want = tmap.get(args["types"][key])
                if want is None:
                    return CheckResult(ERROR, f"unknown type {args['types'][key]}")
                if not isinstance(cur, want) or (args["types"][key] == "number" and isinstance(cur, bool)):
                    wrong.append(key)
        if missing or wrong:
            return CheckResult(FAIL, f"missing keys {missing}, wrong types {wrong}", {}, fp)
        return CheckResult(PASS, "valid JSON with required keys", {}, fp)

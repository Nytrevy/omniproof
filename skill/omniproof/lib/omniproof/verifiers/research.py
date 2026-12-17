"""Research Verification Plugin (offline by design).

Checks claims against LOCAL source files the agent says it used. Remote URLs are never fetched
(no data leaves the machine); they are reported as `unverifiable`, not as passes.
"""
from __future__ import annotations

import difflib
import re
from urllib.parse import urlparse

from ..util import extract_numbers, local_link_path, norm_text, strip_accents, strip_code
from .base import FAIL, PASS, UNVERIFIABLE, CheckResult, Verifier, need, opt_int, str_list

LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
URL_RE = re.compile(r"(?<![(\[])\bhttps?://[^\s)>\]]+")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s)\]]+")
PLACEHOLDER_HOSTS = {"example.com", "example.org", "example.net", "localhost", "test.com", "foo.com",
                     "bar.com", "domain.com", "website.com", "yoursite.com", "url.com", "link.com"}


def _norm(s: str) -> str:
    return strip_accents(norm_text(s))


def _best_match(needle: str, hay: str) -> float:
    if not needle or not hay:
        return 0.0
    n = len(needle)
    best = 0.0
    step = max(1, n // 4)
    for i in range(0, max(1, len(hay) - n + 1), step):
        r = difflib.SequenceMatcher(None, needle, hay[i:i + n]).quick_ratio()
        if r > best:
            best = difflib.SequenceMatcher(None, needle, hay[i:i + n]).ratio()
    return round(best, 3)


class ResearchVerifier(Verifier):
    name = "research"
    categories = ("research", "document")
    description = "Quotes, numbers and citations checked against local sources; no network."

    def _source(self, ctx, src):
        return ctx.read_file(src)

    def check_quote(self, args, ctx):
        """A quoted passage appears in the source (whitespace/case/accents tolerant). args: quote, source"""
        quote, src = need(args, "quote", "source")
        p, text = self._source(ctx, src)
        if p is None:
            return CheckResult(FAIL, f"source {src} does not exist — citation cannot be grounded")
        nq, nt = _norm(quote), _norm(text)
        fp = ctx.fingerprint([p])
        if nq in nt:
            return CheckResult(PASS, f"quote found in {src}", {"quote": quote[:200]}, fp)
        sim = _best_match(nq, nt)
        return CheckResult(FAIL, f"quote NOT found in {src} (closest similarity {sim})",
                           {"quote": quote[:200], "closest_similarity": sim}, fp)

    def check_claim(self, args, ctx):
        """Every number (and listed keyword) in a claim appears in the source. args: claim, source, keywords=[]"""
        claim, src = need(args, "claim", "source")
        p, text = self._source(ctx, src)
        if p is None:
            return CheckResult(FAIL, f"source {src} does not exist")
        src_nums = {v for _, v in extract_numbers(text)}
        missing = [raw for raw, v in extract_numbers(claim) if v not in src_nums]
        nt = _norm(text)
        missing_kw = [k for k in str_list(args, "keywords") if _norm(k) not in nt]
        data = {"claim": claim[:300], "numbers_missing": missing, "keywords_missing": missing_kw}
        fp = ctx.fingerprint([p])
        if not extract_numbers(claim) and not args.get("keywords"):
            return CheckResult(UNVERIFIABLE, "claim has no numbers and no keywords to check", data, fp)
        if missing or missing_kw:
            return CheckResult(FAIL, f"not supported by {src}: numbers {missing} keywords {missing_kw}", data, fp)
        return CheckResult(PASS, f"all numbers/keywords of the claim appear in {src}", data, fp)

    MULT = [(re.compile(r"(?i)\b(doubl\w*|twice|two-?fold|dobr\w*|duplic\w*)\b"), 2.0),
            (re.compile(r"(?i)\b(tripl\w*|three-?fold|tripl?ic\w*)\b"), 3.0),
            (re.compile(r"(?i)\b(quadrupl\w*|four-?fold|quadruplic\w*)\b"), 4.0),
            (re.compile(r"(?i)\b(halv\w*|pela metade|cut in half)\b"), 0.5)]

    @classmethod
    def _mults(cls, text):
        return [(m.group(0), f) for rx, f in cls.MULT for m in rx.finditer(text)]

    def check_claims_file(self, args, ctx):
        """Every sentence with a number or a multiplier word (doubled, tripled, halved...) in `document` is backed by one of `sources`. args: document, sources=[...]"""
        doc, _ = need(args, "document", "sources")
        sources = str_list(args, "sources", required=True)
        dp, doc_text = ctx.read_file(doc)
        if dp is None:
            return CheckResult(FAIL, f"{doc} does not exist")
        texts, files = [], [dp]
        for s in sources:
            p, t = self._source(ctx, s)
            if p is None:
                return CheckResult(FAIL, f"source {s} does not exist")
            texts.append(t)
            files.append(p)
        src_nums = {v for t in texts for _, v in extract_numbers(t)}
        src_mults = {f for t in texts for _, f in self._mults(t)}
        body = re.sub(r"\[[^\]]*\]\([^)]*\)|https?://\S+|^#.*$", " ", strip_code(doc_text), flags=re.M)
        unsupported = []
        checked = 0
        for sent in re.split(r"(?<=[.!?])\s+|\n+", body):
            nums = extract_numbers(sent)
            mults = self._mults(sent)
            if not nums and not mults:
                continue
            checked += 1
            miss = [raw for raw, v in nums if v not in src_nums] + [w for w, f in mults if f not in src_mults]
            if miss:
                unsupported.append({"sentence": sent.strip()[:200], "numbers": miss})
        data = {"sentences_with_numbers": checked, "unsupported": unsupported[:20]}
        fp = ctx.fingerprint(files)
        if checked == 0:
            return CheckResult(UNVERIFIABLE, "document has no numeric claims to check", data, fp)
        if unsupported:
            return CheckResult(FAIL, f"{len(unsupported)}/{checked} numeric sentence(s) not backed by sources", data, fp)
        return CheckResult(PASS, f"{checked} numeric sentence(s) backed by sources", data, fp)

    def check_citations(self, args, ctx):
        """Links/citations in a document: local targets exist, no placeholder or malformed URLs; remote URLs are unverifiable offline unless allow_remote_unverified. args: document, min_citations=1"""
        (doc,) = need(args, "document")
        min_citations = opt_int(args, "min_citations", 1, minimum=0)
        dp, text = ctx.read_file(doc)
        if dp is None:
            return CheckResult(FAIL, f"{doc} does not exist")
        text = strip_code(text)
        targets = [m.group(2) for m in LINK_RE.finditer(text)] + URL_RE.findall(text)
        dois = DOI_RE.findall(text)
        local_missing, bad, remote = [], [], []
        for t in targets:
            if t.startswith("#") or t.startswith("mailto:"):
                continue
            u = urlparse(t)
            if u.scheme in ("http", "https"):
                host = (u.hostname or "").lower()
                if not host or "." not in host:
                    bad.append(t)
                elif host in PLACEHOLDER_HOSTS or host.endswith((".example", ".invalid", ".test")):
                    bad.append(t)
                else:
                    remote.append(t)
            elif u.scheme:
                bad.append(t)
            else:
                local = local_link_path(t)
                if local is None:
                    continue
                try:
                    if not ctx.path((dp.parent / local).resolve()).exists():
                        local_missing.append(t)
                except Exception:  # noqa: BLE001 - outside the project
                    local_missing.append(t)
        n = len(targets) + len(dois)
        data = {"citations": n, "remote": sorted(set(remote)), "placeholder_or_malformed": bad,
                "local_missing": local_missing, "dois": dois}
        fp = ctx.fingerprint([dp])
        if n < min_citations:
            return CheckResult(FAIL, f"only {n} citation(s) (min {min_citations})", data, fp)
        if bad or local_missing:
            return CheckResult(FAIL, f"invalid citations: placeholder/malformed {bad}, missing local {local_missing}", data, fp)
        net = (getattr(ctx, "config", None) or {}).get("network") or {}
        if remote and net.get("link_check"):  # only when the USER enabled it in config.json
            from ..netcheck import check_url
            urls = sorted(set(remote))[: int(net.get("max_links", 20))]
            dead = []
            for url in urls:
                ok, detail = check_url(url, float(net.get("timeout_s", 8)))
                if not ok:
                    dead.append(f"{url} ({detail})")
            data["remote_checked"] = len(urls)
            data["remote_dead"] = dead
            if dead:
                return CheckResult(FAIL, f"{len(dead)} remote link(s) do not exist or are refused: " + "; ".join(dead)[:300], data, fp)
            if len(urls) == len(set(remote)):
                return CheckResult(PASS, f"{n} citation(s); {len(urls)} remote link(s) exist (existence only, not content)",
                                   data, fp)
        if remote and not args.get("allow_remote_unverified", False):
            return CheckResult(UNVERIFIABLE, f"{len(set(remote))} remote URL(s) not fetched (offline): existence and content unverified",
                               data, fp)
        return CheckResult(PASS, f"{n} citation(s) well-formed; local targets exist", data, fp)

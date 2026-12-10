"""Evidence Engine: append-only, hash-chained ledger.

Evidence kinds:
  observed  - produced by a verifier/guardian/auditor that inspected the work itself (the ONLY proof)
  inferred  - derived by reasoning from observed data (never proof on its own)
  assumed   - taken for granted without checking (explicitly marked as such)
  claimed   - a statement made by the agent (recorded, never proof)
"""
from __future__ import annotations

import json
from pathlib import Path

from .util import canonical, now_iso, sha256_text

OBSERVED, INFERRED, ASSUMED, CLAIMED = "observed", "inferred", "assumed", "claimed"
KINDS = (OBSERVED, INFERRED, ASSUMED, CLAIMED)
PROOF_KINDS = {OBSERVED}
ENGINE_SOURCES_PREFIX = ("verifier:", "regression", "auditor", "engine")
GENESIS = "0" * 64


def record_hash(rec: dict) -> str:
    body = {k: v for k, v in rec.items() if k != "hash"}
    return sha256_text(canonical(body))


def counts_as_proof(rec: dict) -> bool:
    return (rec.get("kind") in PROOF_KINDS
            and str(rec.get("source", "")).startswith(ENGINE_SOURCES_PREFIX)
            and rec.get("status") == "pass")


class Ledger:
    def __init__(self, path: Path):
        self.path = Path(path)

    def records(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        with open(self.path, "r", encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    out.append({"_corrupt": True, "_line": i})
        return out

    def head(self) -> str:
        recs = self.records()
        return recs[-1].get("hash", GENESIS) if recs else GENESIS

    def append(self, rec: dict) -> dict:
        if rec.get("kind") not in KINDS:
            raise ValueError(f"invalid evidence kind: {rec.get('kind')}")
        recs = self.records()
        rec = dict(rec)
        rec["seq"] = len(recs)
        rec["ts"] = now_iso()
        rec["prev"] = recs[-1].get("hash", GENESIS) if recs else GENESIS
        rec["hash"] = record_hash(rec)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(canonical(rec) + "\n")
        return rec

    def verify_chain(self) -> list[str]:
        """Return a list of integrity problems (empty = intact)."""
        problems = []
        prev = GENESIS
        for i, rec in enumerate(self.records()):
            if rec.get("_corrupt"):
                problems.append(f"line {rec['_line']}: not valid JSON")
                continue
            if rec.get("seq") != i:
                problems.append(f"record {i}: sequence {rec.get('seq')} out of order (deleted/inserted record?)")
            if rec.get("prev") != prev:
                problems.append(f"record {i}: broken chain (prev hash mismatch)")
            if record_hash(rec) != rec.get("hash"):
                problems.append(f"record {i}: content altered (hash mismatch)")
            prev = rec.get("hash", "")
        return problems

    def runs(self) -> list[str]:
        return [r["run"] for r in self.records() if r.get("type") == "run_start"]

    def run_records(self, run_id: str | None = None) -> list[dict]:
        recs = self.records()
        if run_id is None:
            starts = [r["run"] for r in recs if r.get("type") == "run_start"]
            if not starts:
                return []
            run_id = starts[-1]
        return [r for r in recs if r.get("run") == run_id]

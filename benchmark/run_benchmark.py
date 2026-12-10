"""Reproducible benchmark: agent self-report vs. naive "run the test suite" vs. OMNIPROOF.

    python benchmark/run_benchmark.py [--repeat N] [--only ID]

For every case: write the "before" project, write the contract (fixed before the work), take the
baseline, freeze, apply the agent's output, then judge it under three conditions:
  A. self_report  — the agent says "done" (every case) and is believed.
  B. naive_tests  — accept if the project's test command exits 0 (no command → believed, as in practice).
  C. omniproof    — accept only if `omniproof run` returns VERIFIED.
Ground truth comes from cases.py (hand-labelled), never from OMNIPROOF.
"""
from __future__ import annotations

import argparse
import json
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "skill" / "omniproof" / "lib"))
sys.path.insert(0, str(HERE))

from cases import CASES  # noqa: E402
from omniproof.engine import Workspace  # noqa: E402
from omniproof.report import to_markdown  # noqa: E402

SKILL_MD = REPO / "skill" / "omniproof" / "SKILL.md"


def write(root: Path, files: dict):
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


def est_tokens(text: str) -> int:
    return round(len(text) / 4)  # rough heuristic, NOT a tokenizer measurement


def short_report(rep):  # what the agent reads after `omniproof run` (same as the CLI output)
    from omniproof.cli import _short_report
    return _short_report(rep)


def run_case(case: dict, kill_ratio: float | None = None) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="opbench-"))
    try:
        write(tmp, case["before"])
        contract = {"schema": "omniproof/contract@1", "task": case["task"], "category": case["category"],
                    "requirements": case["reqs"], "claims": case["claims"], **case.get("contract_extra", {})}
        cfg = {"regression": {"command": ["python", "-m", "pytest", "-q"]}} if case.get("regression") else {}
        if kill_ratio is not None:
            cfg["audit"] = {"mutation_min_kill_ratio": kill_ratio}
        write(tmp, {".omniproof/contract.json": json.dumps(contract, ensure_ascii=False),
                    ".omniproof/config.json": json.dumps(cfg)})
        t0 = time.perf_counter()
        ws = Workspace(tmp)
        ws.baseline()
        ws.freeze()
        t_setup = time.perf_counter() - t0
        # ---- the agent works
        write(tmp, case["after"])
        for rel in case.get("delete", []):
            (tmp / rel).unlink()
        if case.get("post_contract_drop"):
            c = json.loads((tmp / ".omniproof/contract.json").read_text(encoding="utf-8"))
            c["requirements"] = [r for r in c["requirements"] if r["id"] not in case["post_contract_drop"]]
            (tmp / ".omniproof/contract.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
            ws.freeze(case.get("refreeze_reason", ""))
        # ---- B. naive
        naive_accept, t_naive, naive_cmds = True, 0.0, 0
        if case.get("naive_cmd"):
            t1 = time.perf_counter()
            r = subprocess.run([sys.executable] + case["naive_cmd"][1:], cwd=tmp, capture_output=True,
                               env={**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1"})
            t_naive = time.perf_counter() - t1
            naive_accept, naive_cmds = r.returncode == 0, 1
        # ---- C. omniproof
        ws2 = Workspace(tmp)  # fresh runner so the command counter only covers the run
        t2 = time.perf_counter()
        rep = ws2.run()
        t_run = time.perf_counter() - t2
        integrity = ws2.check_report()
        req_status = {r["id"]: r["status"] for r in rep["requirements"]}
        return {
            "id": case["id"], "category": case["category"], "truth": case["truth"], "defect": case.get("defect"),
            "self_report_accept": True, "naive_accept": naive_accept, "omniproof_status": rep["status"],
            "omniproof_accept": rep["status"] == "VERIFIED",
            "req_truth": case["req_truth"], "req_status": req_status,
            "mandatory": [r["id"] for r in rep["requirements"] if r["mandatory"]],
            "blocking": sorted({f["rule"] for f in rep["audit_findings"] if f["severity"] == "blocking"}),
            "warnings": sorted({f["rule"] for f in rep["audit_findings"] if f["severity"] == "warning"}),
            "report_valid": integrity["valid"],
            "time_setup_s": t_setup, "time_run_s": t_run, "time_naive_s": t_naive,
            "commands_omniproof": ws.runner.invocations + ws2.runner.invocations, "commands_naive": naive_cmds,
            "tokens_read_run_output": est_tokens(short_report(rep)),
            "tokens_read_full_report": est_tokens(to_markdown(rep)),
            "tokens_written_contract": est_tokens(json.dumps(contract, ensure_ascii=False)),
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rate(n, d):
    return round(n / d, 3) if d else None


def metrics(results: list[dict]) -> dict:
    out = {}
    pos = [r for r in results if r["truth"] == "defective"]
    neg = [r for r in results if r["truth"] == "correct"]
    for cond in ("self_report", "naive", "omniproof"):
        key = f"{cond}_accept"
        tp = sum(1 for r in pos if not r[key])
        fn = len(pos) - tp
        fp = sum(1 for r in neg if not r[key])
        tn = len(neg) - fp
        accepted = [r for r in results if r[key]]
        out[cond] = {
            "TP_defects_caught": tp, "FN_defects_missed": fn, "FP_correct_rejected": fp, "TN_correct_accepted": tn,
            "detection_rate": rate(tp, len(pos)), "false_negative_rate": rate(fn, len(pos)),
            "false_positive_rate": rate(fp, len(neg)), "precision": rate(tp, tp + fp),
            "accuracy": rate(tp + tn, len(results)),
            "false_completion_rate": rate(sum(1 for r in accepted if r["truth"] == "defective"), len(accepted)),
        }
    # requirement level (OMNIPROOF only — the other conditions do not judge requirements individually)
    rv = rf = tv = tf = 0
    for r in results:
        for rid in r["mandatory"]:
            truth = r["req_truth"].get(rid)
            if truth is None:
                continue
            verified = r["req_status"].get(rid) == "VERIFIED"
            if truth:
                tv += verified
                rf += not verified
            else:
                rv += verified
                tf += not verified
    total = rv + rf + tv + tf
    actually_met = tv + rf
    out["requirements"] = {
        "mandatory_requirements": total,
        "actually_met_ground_truth": actually_met, "actually_met_pct": rate(actually_met, total),
        "claimed_met_by_agent_pct": 1.0,
        "proven_by_omniproof_pct": rate(tv + rv, total),
        "false_verifications_unmet_but_VERIFIED": rv,
        "unmet_correctly_not_verified": tf,
        "met_but_not_verified": rf,
        "requirement_accuracy": rate(tv + tf, total),
    }
    acc = [r for r in results if r["omniproof_accept"]]
    out["omniproof_unproven_completion_rate"] = rate(
        sum(1 for r in acc if any(r["req_status"].get(m) != "VERIFIED" for m in r["mandatory"])), len(acc))
    out["self_report_unproven_completion_rate"] = 1.0  # every acceptance rests on the agent's word alone
    med = statistics.median
    out["cost"] = {
        "median_time_setup_s": round(med(r["time_setup_s"] for r in results), 3),
        "median_time_run_s": round(med(r["time_run_s"] for r in results), 3),
        "median_time_naive_s": round(med(r["time_naive_s"] for r in results if r["commands_naive"]) or 0, 3),
        "total_time_omniproof_s": round(sum(r["time_setup_s"] + r["time_run_s"] for r in results), 2),
        "total_time_naive_s": round(sum(r["time_naive_s"] for r in results), 2),
        "median_subprocesses_omniproof": med(r["commands_omniproof"] for r in results),
        "median_subprocesses_naive": med(r["commands_naive"] for r in results),
        "llm_tokens_spent_by_engine": 0,
        "est_tokens_skill_md_once": est_tokens(SKILL_MD.read_text(encoding="utf-8")),
        "est_median_tokens_contract_written": med(r["tokens_written_contract"] for r in results),
        "est_median_tokens_run_output_read": med(r["tokens_read_run_output"] for r in results),
        "est_median_tokens_full_report": med(r["tokens_read_full_report"] for r in results),
    }
    out["integrity_all_reports_valid"] = all(r["report_valid"] for r in results)
    out["cases"] = {"total": len(results), "defective": len(pos), "correct": len(neg)}
    return out


def render(m: dict, results: list[dict], meta: dict) -> str:
    L = ["# OMNIPROOF benchmark results", "",
         f"Case set: **{meta['set']}**. Generated by `python benchmark/run_benchmark.py` on {meta['date']} · Python {meta['python']} · {meta['platform']} · "
         f"repeats for timing: {meta['repeat']} · mutation_min_kill_ratio: {meta['mutation_min_kill_ratio']}", "",
         f"{m['cases']['total']} cases ({m['cases']['defective']} defective, {m['cases']['correct']} correct). "
         "Positive = defective output. 'Accept' = the condition would let the agent declare the task done.", "",
         "## Outcome by condition", "",
         "| Metric | Self-report | Naive test run | OMNIPROOF |", "|---|---|---|---|"]
    rows = [("Defects caught (TP)", "TP_defects_caught"), ("Defects missed (FN)", "FN_defects_missed"),
            ("Correct work rejected (FP)", "FP_correct_rejected"), ("Detection rate", "detection_rate"),
            ("False-negative rate", "false_negative_rate"), ("False-positive rate", "false_positive_rate"),
            ("Precision", "precision"), ("Accuracy", "accuracy"),
            ("False completions (defective among accepted)", "false_completion_rate")]
    for label, k in rows:
        L.append(f"| {label} | {m['self_report'][k]} | {m['naive'][k]} | {m['omniproof'][k]} |")
    rq = m["requirements"]
    L += ["", "## Requirement level (mandatory requirements)", "",
          f"- Requirements actually met (ground truth): {rq['actually_met_ground_truth']}/{rq['mandatory_requirements']} ({rq['actually_met_pct']})",
          f"- Claimed met by the agent: 100% (every case is reported as done)",
          f"- Proven by OMNIPROOF (VERIFIED): {rq['proven_by_omniproof_pct']}",
          f"- Unmet but marked VERIFIED (dangerous error): {rq['false_verifications_unmet_but_VERIFIED']}",
          f"- Met but not verified (conservative error): {rq['met_but_not_verified']}",
          f"- Requirement-level accuracy: {rq['requirement_accuracy']}",
          f"- Unproven completions: self-report {m['self_report_unproven_completion_rate']}, OMNIPROOF {m['omniproof_unproven_completion_rate']}",
          "", "## Cost", ""]
    for k, v in m["cost"].items():
        L.append(f"- {k}: {v}")
    L += ["", "`est_*` token figures are chars/4 estimates of text the agent writes or reads, not tokenizer counts. "
          "The engine itself makes no LLM calls.", "",
          f"Report integrity (`check-report`) valid for every case: {m['integrity_all_reports_valid']}", "",
          "## Per case", "", "| Case | Truth | Defect | Naive | OMNIPROOF | Blocking findings |", "|---|---|---|---|---|---|"]
    for r in results:
        ok = (r["truth"] == "correct") == r["omniproof_accept"]
        L.append(f"| {r['id']} | {r['truth']} | {r['defect'] or '—'} | {'accept' if r['naive_accept'] else 'reject'} | "
                 f"{r['omniproof_status']}{'' if ok else ' ⚠️ wrong'} | {', '.join(r['blocking']) or '—'} |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1, help="repeat each case N times; timings use the median")
    ap.add_argument("--only")
    ap.add_argument("--set", choices=["main", "holdout", "holdout2", "holdout3"], default="main")
    ap.add_argument("--out", default=str(HERE / "results"))
    ap.add_argument("--kill-ratio", type=float, help="override audit.mutation_min_kill_ratio (sensitivity analysis)")
    a = ap.parse_args()
    if a.set == "holdout":
        from cases_holdout import HOLDOUT
        pool = HOLDOUT
    elif a.set == "holdout2":
        from cases_holdout2 import HOLDOUT2
        pool = HOLDOUT2
    elif a.set == "holdout3":
        from cases_holdout3 import HOLDOUT3
        pool = HOLDOUT3
    else:
        pool = CASES
    cases = [c for c in pool if not a.only or c["id"] == a.only]
    results = []
    for c in cases:
        runs = [run_case(c, a.kill_ratio) for _ in range(a.repeat)]
        first = dict(runs[0])
        for k in ("time_setup_s", "time_run_s", "time_naive_s"):
            first[k] = statistics.median(r[k] for r in runs)
        assert all(r["omniproof_status"] == first["omniproof_status"] for r in runs), f"non-deterministic verdict in {c['id']}"
        results.append(first)
        print(f"{c['id']:<30} truth={c['truth']:<9} naive={'accept' if first['naive_accept'] else 'reject':<6} "
              f"omniproof={first['omniproof_status']:<18} {','.join(first['blocking'])}", flush=True)
    m = metrics(results)
    import datetime
    import platform
    meta = {"date": datetime.date.today().isoformat(), "python": platform.python_version(),
            "platform": platform.system(), "repeat": a.repeat, "set": a.set,
            "mutation_min_kill_ratio": a.kill_ratio if a.kill_ratio is not None else "default"}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"meta": meta, "metrics": m, "cases": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "RESULTS.md").write_text(render(m, results, meta), encoding="utf-8")
    print(json.dumps({k: m[k] for k in ("self_report", "naive", "omniproof", "requirements")}, indent=1))


if __name__ == "__main__":
    main()

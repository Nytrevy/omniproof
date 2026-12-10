"""Reproducible benchmark: agent self-report vs. naive "run the test suite" vs. OMNIPROOF.

    python benchmark/run_benchmark.py                 # every set, then results/SUMMARY.md
    python benchmark/run_benchmark.py --set main      # one set -> results/main/
    python benchmark/run_benchmark.py --summary-only  # rebuild SUMMARY.md from the saved results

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
from omniproof.util import write_text as _wt  # noqa: E402

SKILL_MD = REPO / "skill" / "omniproof" / "SKILL.md"


def write(root: Path, files: dict):
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        _wt(p, content)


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
            _wt((tmp / ".omniproof/contract.json"), json.dumps(c, ensure_ascii=False))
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


SETS = ("main", "holdout1", "holdout2", "holdout3")
SET_LABELS = {"main": "Main", "holdout1": "Holdout 1", "holdout2": "Holdout 2", "holdout3": "Holdout 3"}


def load_set(name: str) -> list[dict]:
    if name == "holdout1":
        from cases_holdout import HOLDOUT
        return HOLDOUT
    if name == "holdout2":
        from cases_holdout2 import HOLDOUT2
        return HOLDOUT2
    if name == "holdout3":
        from cases_holdout3 import HOLDOUT3
        return HOLDOUT3
    return CASES


def run_set(name: str, out: Path, repeat: int = 1, only: str | None = None, kill_ratio: float | None = None) -> dict:
    cases = [c for c in load_set(name) if not only or c["id"] == only]
    results = []
    for c in cases:
        runs = [run_case(c, kill_ratio) for _ in range(repeat)]
        first = dict(runs[0])
        for k in ("time_setup_s", "time_run_s", "time_naive_s"):
            first[k] = statistics.median(r[k] for r in runs)
        assert all(r["omniproof_status"] == first["omniproof_status"] for r in runs), f"non-deterministic verdict in {c['id']}"
        results.append(first)
        print(f"[{name}] {c['id']:<30} truth={c['truth']:<9} naive={'accept' if first['naive_accept'] else 'reject':<6} "
              f"omniproof={first['omniproof_status']:<18} {','.join(first['blocking'])}", flush=True)
    m = metrics(results)
    import datetime
    import platform
    meta = {"date": datetime.date.today().isoformat(), "python": platform.python_version(),
            "platform": platform.system(), "repeat": repeat, "set": name,
            "mutation_min_kill_ratio": kill_ratio if kill_ratio is not None else "default"}
    out.mkdir(parents=True, exist_ok=True)
    _wt((out / "results.json"), json.dumps({"meta": meta, "metrics": m, "cases": results}, indent=2, ensure_ascii=False))
    _wt((out / "RESULTS.md"), render(m, results, meta))
    return m


def _pct(x) -> str:
    return "—" if x is None else f"{x * 100:.1f}%".replace(".0%", "%")


def summarize(results_dir: Path) -> dict:
    """Combine every saved set into one comparison: without OMNIPROOF vs with OMNIPROOF."""
    sets = {}
    for name in SETS:
        f = results_dir / name / "results.json"
        if f.is_file():
            sets[name] = json.loads(f.read_text(encoding="utf-8"))
    if not sets:
        raise SystemExit(f"no results under {results_dir}; run the benchmark first")
    allc = [dict(c, set=n) for n, d in sets.items() for c in d["cases"]]
    m = metrics(allc)
    defective = [c for c in allc if c["truth"] != "correct"]
    correct = [c for c in allc if c["truth"] == "correct"]
    meta = next(iter(sets.values()))["meta"]
    from omniproof import __version__
    summary = {"omniproof_version": __version__, "date": meta["date"], "python": meta["python"], "platform": meta["platform"],
               "sets": {n: {"cases": len(d["cases"]),
                            "without_self_report": d["metrics"]["self_report"]["detection_rate"],
                            "without_tests": d["metrics"]["naive"]["detection_rate"],
                            "with": d["metrics"]["omniproof"]["detection_rate"],
                            "with_false_positive_rate": d["metrics"]["omniproof"]["false_positive_rate"]}
                        for n, d in sets.items()},
               "all": m,
               "missed": [{"set": c["set"], "id": c["id"], "defect": c["defect"]} for c in defective if c["omniproof_accept"]],
               "false_positives": [{"set": c["set"], "id": c["id"], "blocking": c["blocking"]} for c in correct
                                   if not c["omniproof_accept"]],
               "median_time_with_s": round(statistics.median(c["time_setup_s"] + c["time_run_s"] for c in allc), 2),
               "median_time_without_tests_s": round(statistics.median(c["time_naive_s"] for c in allc), 2),
               "median_commands_with": statistics.median(c["commands_omniproof"] for c in allc),
               "max_commands_with": max(c["commands_omniproof"] for c in allc)}
    S, N, O = m["self_report"], m["naive"], m["omniproof"]
    rows = [("Defects caught", lambda x: f"{x['TP_defects_caught']} of {len(defective)}"),
            ("Detection rate", lambda x: _pct(x["detection_rate"])),
            ("Defective work accepted as done", lambda x: f"{x['FN_defects_missed']} of {len(defective)}"),
            ("Correct work rejected (false positives)", lambda x: f"{x['FP_correct_rejected']} of {len(correct)}"),
            ("Precision", lambda x: _pct(x["precision"])),
            ("Accuracy", lambda x: _pct(x["accuracy"])),
            ("Defective among accepted work", lambda x: _pct(x["false_completion_rate"]))]
    L = ["# Benchmark summary: without OMNIPROOF vs with OMNIPROOF", "",
         f"OMNIPROOF {__version__} · generated by `python benchmark/run_benchmark.py` on {meta['date']} · "
         f"Python {meta['python']} · {meta['platform']}. {len(allc)} hand-labelled cases "
         f"({len(defective)} defective, {len(correct)} correct). Every agent output claims to be done.", "",
         "| Metric | Without: agent's word | Without: agent's word + test suite | **With OMNIPROOF** |", "|---|---|---|---|"]
    L += [f"| {label} | {f(S)} | {f(N)} | **{f(O)}** |" for label, f in rows]
    L += [f"| Completions without proof | {_pct(m['self_report_unproven_completion_rate'])} | — | "
          f"**{_pct(m['omniproof_unproven_completion_rate'])}** |", "",
          "## By case set", "", "| Set | Cases | Without (agent's word) | Without (+ test suite) | With OMNIPROOF | With: false positives |",
          "|---|---|---|---|---|---|"]
    for n, v in summary["sets"].items():
        L.append(f"| {SET_LABELS[n]} | {v['cases']} | {_pct(v['without_self_report'])} | {_pct(v['without_tests'])} | "
                 f"{_pct(v['with'])} | {_pct(v['with_false_positive_rate'])} |")
    L += ["", "## Still missed", ""]
    L += [f"- `{x['id']}` ({SET_LABELS[x['set']]}): {x['defect']}" for x in summary["missed"]] or ["- none"]
    L += ["", "## Correct work rejected", ""]
    L += [f"- `{x['id']}` ({SET_LABELS[x['set']]}): {', '.join(x['blocking'])}" for x in summary["false_positives"]] or ["- none"]
    L += ["", "## Cost", "",
          f"- Median time per case: {summary['median_time_with_s']} s with OMNIPROOF (baseline + verification), "
          f"{summary['median_time_without_tests_s']} s for the test suite alone.",
          f"- Median subprocesses per case with OMNIPROOF: {summary['median_commands_with']} (up to {summary['max_commands_with']} with mutation testing).",
          "- LLM tokens spent by the engine: 0.",
          f"- Report integrity (`check-report`) valid in every case: {m['integrity_all_reports_valid']}.", "",
          "Per-case details: `" + "`, `".join(f"{n}/RESULTS.md" for n in sets) + "`."]
    _wt(results_dir / "SUMMARY.md", "\n".join(L) + "\n")
    _wt(results_dir / "summary.json", json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=("all",) + SETS + ("holdout",), default="all",
                    help="case set to run (default: all, then SUMMARY.md); 'holdout' = holdout1")
    ap.add_argument("--repeat", type=int, default=1, help="repeat each case N times; timings use the median")
    ap.add_argument("--only", help="run a single case id (debugging; results are not summarized)")
    ap.add_argument("--out", help="output folder (single set only; default results/<set>)")
    ap.add_argument("--kill-ratio", type=float, help="override audit.mutation_min_kill_ratio (sensitivity analysis)")
    ap.add_argument("--summary-only", action="store_true", help="rebuild SUMMARY.md from the saved results")
    a = ap.parse_args()
    results_dir = HERE / "results"
    if a.summary_only:
        s = summarize(results_dir)
        print(json.dumps({k: s["all"][k]["detection_rate"] for k in ("self_report", "naive", "omniproof")}))
        return
    name = "holdout1" if a.set == "holdout" else a.set
    if name == "all" and a.out:
        ap.error("--out needs a single --set")
    for n in (SETS if name == "all" else (name,)):
        m = run_set(n, Path(a.out) if a.out else results_dir / n, a.repeat, a.only, a.kill_ratio)
        print(json.dumps({k: m[k]["detection_rate"] for k in ("self_report", "naive", "omniproof")}))
    if not a.out and not a.only and a.kill_ratio is None:
        s = summarize(results_dir)
        print(f"summary: without {_pct(s['all']['naive']['detection_rate'])}, with {_pct(s['all']['omniproof']['detection_rate'])} "
              f"-> {results_dir / 'SUMMARY.md'}")


if __name__ == "__main__":
    main()

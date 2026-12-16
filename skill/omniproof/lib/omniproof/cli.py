"""Command-line interface. Exit codes: 0 VERIFIED/ok, 1 PARTIALLY_VERIFIED, 2 UNVERIFIED/invalid, 3 refused (policy/budget)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .classifier import triage
from .engine import BudgetExceeded, ContractError, Workspace
from .evidence import ASSUMED, CLAIMED, INFERRED
from .planner import record as plan_record
from .planner import validate_plan
from .requirements import analyze
from .security import PolicyError, redact
from .util import read_json

EXIT = {"VERIFIED": 0, "PARTIALLY_VERIFIED": 1, "UNVERIFIED": 2}


def _out(obj, as_json: bool):
    if as_json or not isinstance(obj, str):
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        print(obj)


def _short_report(rep: dict) -> str:
    lines = [f"OMNIPROOF {rep['status']}  ({rep['run']})"]
    na = rep.get("next_action") or {}
    if na:
        lines.append(f"  NEXT: {na['action']} — {na['why']}")
    for r in rep["requirements"]:
        lines.append(f"  {r['id']:<6} {'M' if r['mandatory'] else 'o'} {r['status']:<11} {str(r['reason'])[:110]}")
    for f in rep["audit_findings"]:
        if f["severity"] == "blocking":
            lines.append(f"  BLOCKING {f['rule']}{' ['+f['requirement']+']' if f.get('requirement') else ''}: {f['message'][:160]}")
    warn = sum(1 for f in rep["audit_findings"] if f["severity"] == "warning")
    if warn:
        lines.append(f"  {warn} warning(s) — see .omniproof/report.md")
    lines.append("  full report: .omniproof/report.md")
    return "\n".join(lines)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(prog="omniproof", description="Evidence-based verification for AI agent work.")
    p.add_argument("--root", default=".", help="project root (default: current directory)")
    p.add_argument("--config", help="explicit config file")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze", help="requirements, ambiguities, category and verification level for a request")
    a.add_argument("request")
    t = sub.add_parser("triage", help="only the verification level: skip | light | full")
    t.add_argument("request")
    i = sub.add_parser("init", help="create .omniproof/contract.json draft from a request")
    i.add_argument("request")
    i.add_argument("--force", action="store_true")
    sub.add_parser("validate", help="validate contract.json")
    sub.add_parser("baseline", help="snapshot files, API and tests BEFORE changing anything")
    sub.add_parser("review", help="find weak acceptance criteria in contract.json BEFORE the work")
    f = sub.add_parser("freeze", help="freeze the contract (criteria cannot change silently afterwards)")
    f.add_argument("--reason", default="")
    f.add_argument("--accept-weak", default="", help="freeze despite blocking review findings; say what the user agreed to")
    sub.add_parser("red", help="run the frozen checks BEFORE the work: they should fail (red-first, like TDD)")
    sub.add_parser("run", help="verify + regression + adversarial audit + report")
    sub.add_parser("report", help="print the last report")
    sub.add_parser("check-report", help="detect forged, edited or stale reports")
    pl = sub.add_parser("plan", help="validate .omniproof/plan.json or record a step outcome")
    pl.add_argument("action", choices=["validate", "done", "failed"])
    pl.add_argument("step", nargs="?")
    pl.add_argument("--note", default="")
    ev = sub.add_parser("note", help="record an agent note (never counts as proof)")
    ev.add_argument("kind", choices=[CLAIMED, INFERRED, ASSUMED])
    ev.add_argument("text")
    ev.add_argument("--requirement")
    sub.add_parser("verifiers", help="list verifiers and check types")
    args = p.parse_args(argv)
    if getattr(args, "request", None) is not None and not args.request.strip():
        print("error: the request is empty", file=sys.stderr)
        return 2

    if args.cmd == "analyze":
        _out(analyze(args.request), True)
        return 0
    if args.cmd == "triage":
        _out(triage(args.request), True)
        return 0
    try:
        if not Path(args.root).is_dir():
            raise FileNotFoundError(f"project root is not a directory: {args.root}")
        ws = Workspace(Path(args.root), Path(args.config) if args.config else None)
        if args.cmd == "init":
            res = ws.init(args.request, args.force)
            _out({"contract": str(ws.contract_path), "category": res["category"], "triage": res["triage"],
                  "requirements": [{k: r[k] for k in ("id", "text", "mandatory", "vague_terms", "suggested_checks")} for r in res["requirements"]],
                  "ambiguities": res["ambiguities"], "missing_information": res["missing_information"],
                  "verification_limits": res["verification_limits"],
                  "next": "fill `checks` for every requirement, then `omniproof baseline` and `omniproof freeze`"}, True)
            return 0
        if args.cmd == "validate":
            v = ws.validate()
            _out(v, True)
            return 0 if not v["errors"] else 2
        if args.cmd == "baseline":
            _out(ws.baseline(), True)
            return 0
        if args.cmd == "review":
            res = ws.review()
            _out(res, True)
            return 0 if res["ok"] else 2
        if args.cmd == "freeze":
            _out(ws.freeze(args.reason, args.accept_weak), True)
            return 0
        if args.cmd == "red":
            res = ws.red()
            _out(res, True)
            return 0 if not res["already_passing"] else 1
        if args.cmd == "run":
            rep = ws.run()
            _out(rep if args.json else _short_report(rep), args.json)
            return EXIT[rep["status"]]
        if args.cmd == "report":
            rep = read_json(ws.report_json)
            if not rep or rep.get("status") not in EXIT:
                print("no report yet: run `omniproof run`")
                return 2
            _out(rep if args.json else ws.report_md.read_text(encoding="utf-8"), args.json)
            return EXIT[rep["status"]]
        if args.cmd == "check-report":
            res = ws.check_report()
            _out(res, True)
            return 0 if res["valid"] and not res["stale"] else 2
        if args.cmd == "plan":
            plan = read_json(ws.plan_path)
            if plan is None:
                print(f"no plan at {ws.plan_path}")
                return 2
            if args.action == "validate":
                contract = read_json(ws.contract_path)
                res = validate_plan(plan, contract)
                _out(res, True)
                return 0 if res["ok"] else 2
            if not args.step:
                print("step id required")
                return 2
            res = plan_record(ws.plan_state_path, plan, args.step, args.action, args.note,
                              int(ws.config["limits"]["max_step_attempts"]))
            _out(res, True)
            return 3 if res.get("action") == "escalate" else 0
        if args.cmd == "note":
            rec = ws.ledger.append({"type": "note", "kind": args.kind, "source": "agent", "run": None,
                                    "requirement": args.requirement, "summary": redact(args.text)[:2000]})
            _out({"recorded": rec["seq"], "kind": args.kind, "counts_as_proof": False}, True)
            return 0
        if args.cmd == "verifiers":
            _out({n: {"description": v.description, "categories": list(v.categories), "checks": v.check_types()}
                  for n, v in ws.registry.items()}, True)
            return 0
    except (ContractError, ValueError, OSError, RuntimeError) as e:  # OSError includes FileNotFoundError
        print(f"error: {e}", file=sys.stderr)
        return 2
    except (PolicyError, BudgetExceeded) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 3
    return 2


if __name__ == "__main__":
    sys.exit(main())

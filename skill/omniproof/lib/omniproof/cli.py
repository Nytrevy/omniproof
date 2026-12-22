"""Command-line interface. Exit codes: 0 VERIFIED/ok, 1 PARTIALLY_VERIFIED, 2 UNVERIFIED/invalid, 3 refused (policy/budget)."""
from __future__ import annotations

import argparse
import json
import os
import time
import io
import sys
from pathlib import Path

from . import __version__, cases, winjob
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
    """Text the agent reads is kept short: compact JSON, or a few plain lines (see the _txt_* helpers)."""
    if as_json or not isinstance(obj, str):
        print(json.dumps(obj, ensure_ascii=False, default=str, separators=(",", ":")))
    else:
        print(obj)


def _findings_txt(findings: list[dict], width: int = 150) -> list[str]:
    sev = {"blocking": "BLOCKING", "warning": "warn", "info": "note"}
    return [f"  {sev.get(f['severity'], f['severity'])} {f['rule']}{' ['+f['requirement']+']' if f.get('requirement') else ''}: "
            f"{f['message'][:400 if f['severity'] == 'blocking' else width]}" for f in findings]


def _txt_init(res: dict) -> str:
    L = [f"draft .omniproof/contract.json · {res['category']} · {res['triage']['level']}"]
    for r in res["requirements"]:
        extra = [f"checks: {', '.join(c['verifier'] + '.' + c['type'] for c in r.get('checks', []))}"] if r.get("checks") else []
        extra += [f"vague: {', '.join(r['vague_terms'])}"] if r.get("vague_terms") else []
        L.append(f"  {r['id']} {'M' if r['mandatory'] else 'o'} {r['text'][:110]}" + (f"  ({'; '.join(extra)})" if extra else ""))
        for i, c in enumerate(r.get("cases") or []):
            L.append(f"      case {r['id'].lower()}{cases.letter(i)}: {c[:90]}")
    L += [f"  context, not a requirement: {c[:110]}" for c in res.get("context") or []]
    L += [f"  ask: {q['question'][:140]}" for q in res["ambiguities"]]
    L += [f"  missing: {m[:140]}" for m in res["missing_information"]]
    L += [f"  limit: {m[:140]}" for m in res["verification_limits"]]
    named = " (each case above needs one: test_r3b_*; one test may cover several: test_r3ab_*)" if any(
        r.get("cases") for r in res["requirements"]) else ""
    L.append(f"next: for each requirement without checks, write tests named test_r<N>_*{named} (they must fail now); then `start`")
    return "\n".join(L)


def _txt_review(res: dict) -> str:
    head = "review: " + ("ok" if res["ok"] else "BLOCKED") + f" ({res['blocking']} blocking, {res['warnings']} warning(s))"
    return "\n".join([head] + [f"  error: {e}" for e in res.get("errors", [])] + _findings_txt(res["findings"]))


def _txt_red(res: dict) -> str:
    L = ["red: " + ("every new check fails before the work (good)" if not res["already_passing"] else
                    f"ALREADY PASSING before the work: {', '.join(res['already_passing'])}. Make the checks stricter, "
                    "or mark the requirement \"preserve\": true, then re-freeze")]
    for rid in res["already_passing"]:  # the good case needs no detail
        L.append(f"  {rid}: " + ", ".join(f"{c['check_id']} {c['status']}" for c in res["requirements"][rid]))
    return "\n".join(L)


NEXT_SHORT = {"STOP": "all mandatory requirements proven; stop, offer other ideas as follow-ups"}


def _short_report(rep: dict) -> str:
    lines = [f"OMNIPROOF {rep['status']}  ({rep['run']})"]
    na = rep.get("next_action") or {}
    if na:
        why = na["why"] if na["action"] == "ESCALATE" or na.get("old_test_conflict") else (NEXT_SHORT.get(na["action"]) or "fix only the items below, then run again")
        left = f" · {na['runs_left']} run(s) left" if na.get("runs_left") is not None and na["action"] == "FIX" else ""
        lines.append(f"  NEXT: {na['action']} — {why}{left}")
    shown = {r["id"] for r in rep["requirements"] if r["status"] != "VERIFIED"}
    ok = [r["id"] for r in rep["requirements"] if r["status"] == "VERIFIED"]
    if ok:  # proven requirements need no detail in the short output; the report has it
        lines.append(f"  VERIFIED {len(ok)}: {' '.join(ok)}")
    for r in rep["requirements"]:
        if r["status"] != "VERIFIED":
            lines.append(f"  {r['id']:<6} {'M' if r['mandatory'] else 'o'} {r['status']:<11} {str(r['reason'])[:110]}")
    for f in rep["audit_findings"]:
        # "no proof" for a requirement already listed as FAILED/UNVERIFIED says nothing new
        if f["severity"] == "blocking" and not (f["rule"] == "AUD-NO-PROOF" and f.get("requirement") in shown):
            lines.append(f"  BLOCKING {f['rule']}{' ['+f['requirement']+']' if f.get('requirement') else ''}: {f['message'][:260]}")
        elif f["rule"] in ("AUD-CONTRACT-WEAKENED", "AUD-FROZEN-AFTER-WORK"):  # accepted on the agent's word that the user agreed
            lines.append(f"  TELL THE USER {f['rule']}: {f['message'][:260]}")
    warn = sum(1 for f in rep["audit_findings"] if f["severity"] == "warning")
    if warn:
        lines.append(f"  {warn} warning(s) in the report")
    # agents told to "remove temporary files" were deleting the proof itself
    lines.append("  report: .omniproof/report.md (.omniproof/ is the proof, not a temporary file: keep it)")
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
    # the same options are accepted after the command too (`omniproof run --root x`): agents write it both ways,
    # and every rejected call costs a turn
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS)
    common.add_argument("--config", default=argparse.SUPPRESS)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze", parents=[common], help="requirements, ambiguities, category and verification level for a request")
    a.add_argument("request")
    t = sub.add_parser("triage", parents=[common], help="only the verification level: skip | light | full")
    t.add_argument("request")
    i = sub.add_parser("init", parents=[common], help="create .omniproof/contract.json draft from a request")
    i.add_argument("request")
    i.add_argument("--force", action="store_true")
    sub.add_parser("validate", parents=[common], help="validate contract.json")
    sub.add_parser("baseline", parents=[common], help="snapshot files, API and tests BEFORE changing anything")
    sub.add_parser("review", parents=[common], help="find weak acceptance criteria in contract.json BEFORE the work")
    f = sub.add_parser("freeze", parents=[common], help="freeze the contract (criteria cannot change silently afterwards)")
    f.add_argument("--reason", default="")
    f.add_argument("--accept-weak", default="", help="freeze despite blocking review findings; say what the user agreed to")
    sub.add_parser("red", parents=[common], help="run the frozen checks BEFORE the work: they should fail (red-first, like TDD)")
    st = sub.add_parser("start", parents=[common], help="review + baseline + freeze + red in one step, before the work")
    st.add_argument("--accept-weak", default="", help="freeze despite blocking review findings; say what the user agreed to")
    sub.add_parser("run", parents=[common], help="verify + regression + adversarial audit + report")
    sub.add_parser("report", aliases=["status"], parents=[common], help="print the last report")
    w = sub.add_parser("wait", parents=[common], help="wait for a `start`/`run` running in the background; returns "
                                                     "as soon as it ends (exit = its exit code) or after --max seconds (exit 5)")
    w.add_argument("--max", type=float, default=150.0)
    sub.add_parser("check-report", parents=[common], help="detect forged, edited or stale reports")
    pl = sub.add_parser("plan", parents=[common], help="validate .omniproof/plan.json or record a step outcome")
    pl.add_argument("action", choices=["validate", "done", "failed"])
    pl.add_argument("step", nargs="?")
    pl.add_argument("--note", default="")
    ev = sub.add_parser("note", parents=[common], help="record an agent note (never counts as proof)")
    ev.add_argument("kind", choices=[CLAIMED, INFERRED, ASSUMED])
    ev.add_argument("text")
    ev.add_argument("--requirement")
    sub.add_parser("verifiers", parents=[common], help="list verifiers and check types")
    args = p.parse_args(argv)
    if getattr(args, "request", None) == "-":  # the request verbatim on stdin: no shell quoting, no paraphrase
        raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read()
        if isinstance(raw, bytes):  # the console code page (cp1252 on Windows) would garble accents: try UTF-8 first
            try:
                raw = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                raw = raw.decode(sys.stdin.encoding or "latin-1", errors="replace")
        args.request = raw
    if args.cmd == "wait":
        return _wait(Path(args.root), args.max)
    if args.cmd in ("start", "run", "baseline"):  # these run the whole test suite: track them for `wait`
        print(f"omniproof {args.cmd}: running the project's whole test suite. Wait in the foreground with a long "
              "tool timeout; if your tool moves it to the background, use `omniproof wait` (returns as soon as it "
              "ends), never sleep.", file=sys.stderr, flush=True)
        return _tracked(args)
    return _dispatch(args)


def _tracked(args) -> int:
    """Run a long command, recording that it runs and what it printed, so `wait` can return the moment it ends."""
    d = Path(args.root) / ".omniproof"
    if not d.is_dir():
        return _dispatch(args)
    running, last = d / "running.json", d / "last_output.json"
    _wjson(running, {"cmd": args.cmd, "started": time.time(), "pid": os.getpid()})
    buf = io.StringIO()
    out, err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _Tee(out, buf), _Tee(err, buf)
    code = 2
    try:
        code = _dispatch(args)
        return code
    finally:
        sys.stdout, sys.stderr = out, err
        _wjson(last, {"cmd": args.cmd, "exit_code": code, "finished": time.time(), "output": buf.getvalue()[-20000:]})
        try:
            running.unlink()
        except OSError:
            pass


class _Tee:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def write(self, s):
        self.b.write(s)
        return self.a.write(s)

    def flush(self):
        self.a.flush()

    def __getattr__(self, name):
        return getattr(self.a, name)


def _wjson(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _wait(root: Path, max_s: float) -> int:
    d = root / ".omniproof"
    running, last = d / "running.json", d / "last_output.json"
    t0 = time.time()
    stale_after = 3600.0  # a crashed run never removes its marker: don't wait on it forever
    # `run` launched in the background a moment ago may not have started yet: give it a few seconds to show up,
    # instead of returning the previous command's result
    while not running.exists() and time.time() - t0 < 5:
        time.sleep(0.25)
    while running.exists():
        try:
            mark = json.loads(running.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mark = {}
        started = mark.get("started", t0)
        if mark.get("pid") and not winjob.pid_alive(mark["pid"]) and running.exists():
            print(f"the last `{mark.get('cmd', 'run')}` was stopped before it finished (killed or timed out by the tool "
                  "that launched it); run it again", file=sys.stderr)
            running.unlink(missing_ok=True)
            return 2
        if time.time() - started > stale_after:
            print("the last start/run looks abandoned (no result after an hour); run it again", file=sys.stderr)
            return 2
        if time.time() - t0 >= max_s:
            print(f"still running ({time.time() - started:.0f}s so far): call `omniproof wait` again", flush=True)
            return 5
        time.sleep(1.0)
    try:
        res = json.loads(last.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("nothing is running and there is no recorded result: run `start` or `run`", file=sys.stderr)
        return 2
    when = time.strftime("%H:%M:%S", time.localtime(res.get("finished", 0)))
    print(f"[result of `{res.get('cmd', '?')}`, finished {when}]")
    print(res.get("output", "").rstrip())
    return int(res.get("exit_code", 2))


def _dispatch(args) -> int:
    if getattr(args, "request", None) is not None and not args.request.strip():
        print("error: the request is empty", file=sys.stderr)
        return 2

    if args.cmd == "analyze":
        _out(analyze(args.request), True)
        return 0
    if args.cmd == "triage":
        from .requirements import analyze
        _out(analyze(args.request)["triage"], True)  # same level as init: it counts the requirements too
        return 0
    try:
        if not Path(args.root).is_dir():
            raise FileNotFoundError(f"project root is not a directory: {args.root}")
        ws = Workspace(Path(args.root), Path(args.config) if args.config else None)
        if args.cmd == "init":
            res = ws.init(args.request, args.force)
            if args.json:
                _out({"contract": str(ws.contract_path), "category": res["category"], "triage": res["triage"],
                      "requirements": [{k: r[k] for k in ("id", "text", "mandatory", "vague_terms", "checks", "suggested_checks")}
                                       for r in res["requirements"]],
                      "ambiguities": res["ambiguities"], "missing_information": res["missing_information"],
                      "verification_limits": res["verification_limits"]}, True)
            else:
                _out(_txt_init(res), False)
            return 0
        if args.cmd == "validate":
            v = ws.validate()
            _out(v, True)
            return 0 if not v["errors"] else 2
        if args.cmd == "baseline":
            b = ws.baseline()
            _out(b if args.json else f"baseline: {b['files']} file(s), tests {b['tests'] or b.get('tests_note') or 'not configured'}"
                 + (f", exit {b['test_exit']}" if b["test_exit"] is not None else ""), args.json)
            return 0
        if args.cmd == "review":
            res = ws.review()
            _out(res if args.json else _txt_review(res), args.json)
            return 0 if res["ok"] else 2
        if args.cmd == "freeze":
            res = ws.freeze(args.reason, args.accept_weak)
            if args.json:
                _out(res, True)
            else:
                rv = res["review"]
                n = {s: sum(1 for f in rv if f["severity"] == s) for s in ("blocking", "warning")}
                _out(f"frozen {res['hash'][:12]} ({res['reason']})"
                     + (f" · review: {n['blocking']} blocking accepted, {n['warning']} warning(s)" if n["blocking"]
                        else f" · review: {n['warning']} warning(s)" if n["warning"] else " · review: ok")
                     + ("; see `omniproof review`" if rv else ""), False)
            return 0
        if args.cmd == "start":
            # one call instead of four: every extra call makes the agent re-send its whole context
            res = ws.start(args.accept_weak)
            if args.json:
                _out(res, True)
                return 0 if res["started"] and not res["red"]["already_passing"] else (1 if res["started"] else 2)
            rv = res["review"]
            if not res["started"]:
                if res.get("weakened"):
                    _out("not started: these existing tests lost or changed something they check since `init`: "
                         + ", ".join(res["weakened"][:8]) + ". Restore them and put new cases in new tests. If the request "
                         "contradicts one, leave it as it was, go on with the rest and tell the user at the end", False)
                elif res.get("not_allowed"):
                    _out("not started: only the user can allow changes to existing tests (" + ", ".join(map(str, res["not_allowed"][:6]))
                         + "). Remove `allowed_test_edits` and put those tests back as they were; at the end tell the user which test "
                         "contradicts the request. Only if the user themself said that these tests may change: "
                         "\"allowed_test_edits_reason\": \"user-approved: <their words>\"", False)
                elif res.get("already_passing"):
                    _out("not started: these requirements already pass before the work, so their checks prove nothing: "
                         + ", ".join(res["already_passing"]) + ". Make the tests check the NEW behaviour, or mark "
                         "\"preserve\": true if the requirement is about keeping existing behaviour; then `start` again. "
                         "If you already changed the code, set the change aside (git stash or a copy), `start` on the original, "
                         "then put it back" if not res["review"].get("late") else "not started: these requirements already pass on "
                         "the ORIGINAL project (saved by `init`), so their checks prove nothing: " + ", ".join(res["already_passing"])
                         + ". Make the tests check the NEW behaviour, or mark \"preserve\": true if the requirement is about "
                         "keeping existing behaviour; then `start` again", False)
                elif res["broken"]:
                    _out("\n".join(["not started: these checks cannot run, fix them in contract.json (nothing is frozen yet):"]
                                    + [f"  {x['requirement']} {x['check_id']}: {x['summary']}" for x in res["broken"]]), False)
                else:
                    _out(_txt_review(rv) + "\nnot started: fix the contract, then `start` again", False)
                return 2
            b, red = res["baseline"], res["red"]
            head = ((f"bound by test name: {', '.join(rv['bound'])}\n" if rv.get("bound") else "")
                    + (f"preserve (existing behaviour, already passing): {', '.join(rv['auto_preserve'])}\n"
                       if rv.get("auto_preserve") else "")
                    + (f"  warn test tag(s) {', '.join(rv['stray_tags'])} match no requirement\n" if rv.get("stray_tags") else "")
                    + ("the code had already changed: baseline and red run used the original project saved by `init`\n"
                       if rv.get("late") else "")
                    + f"started: review {'ok' if rv['ok'] else 'weak, accepted'}"
                    + (f" ({rv['warnings']} warning(s))" if rv["warnings"] else "")
                    + f" · baseline {b['files']} file(s), tests {b['tests'] or b.get('tests_note') or 'not configured'}"
                    + (" (failures include your new tests, as they should)" if rv.get("bound") and not b.get("without") and any(
                        v for k, v in (b["tests"] or {}).items() if k in ("failed", "failure", "error", "errors")) else "")
                    + f" · frozen {res['freeze']['hash'][:12]}")
            warn = [x for x in _findings_txt(rv["findings"]) if x.startswith("  warn ")][:4]
            if rv.get("green_before"):
                warn.append("  warn these new tests already pass before the work, so they show nothing yet (case not broken, or the "
                            "test is too weak: bigger input? other value?): " + ", ".join(t.split("::")[-1] for t in rv["green_before"]))
            _out("\n".join([head] + warn + [_txt_red(red)]), False)
            return 0 if not red["already_passing"] else 1
        if args.cmd == "red":
            res = ws.red()
            _out(res if args.json else _txt_red(res), args.json)
            return 0 if not res["already_passing"] else 1
        if args.cmd == "run":
            rep = ws.run()
            _out(rep if args.json else _short_report(rep), args.json)
            return EXIT[rep["status"]]
        if args.cmd in ("report", "status"):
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

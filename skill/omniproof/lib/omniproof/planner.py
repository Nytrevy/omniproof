"""Execution Planner: validate a plan, order it, flag risk, track attempts and replan on failure.

plan.json: {"steps": [{"id": "S1", "action": "...", "depends_on": [], "requirements": ["R1"],
                       "risk": "low|medium|high", "tools": [], "destructive": false}]}
"""
from __future__ import annotations

import re
from pathlib import Path

from .util import now_iso, read_json, write_json

DESTRUCTIVE = re.compile(r"(?i)\b(delete|remove|drop|truncate|wipe|overwrite|force[- ]push|reset --hard|rm -rf|"
                         r"migrate|deploy|publish|send|apagar|deletar|remover|sobrescrever|publicar|enviar|migrar)\b")
RISK_ORDER = {"low": 0, "medium": 1, "high": 2}


def validate_plan(plan: dict, contract: dict | None = None) -> dict:
    steps = plan.get("steps", []) if isinstance(plan, dict) else []
    errors, warnings = [], []
    if not isinstance(steps, list):
        return {"ok": False, "errors": ["'steps' must be a list"], "warnings": [], "order": [], "parallel_layers": [],
                "needs_authorization": [], "high_risk": [], "uncovered_requirements": [], "model_hint": {}}
    bad = [i for i, s in enumerate(steps) if not isinstance(s, dict) or not isinstance(s.get("id"), str) or not s.get("id")]
    if bad:
        errors.append(f"steps {bad} must be objects with a string 'id'")
    steps = [s for i, s in enumerate(steps) if i not in bad]
    for s in steps:
        for key in ("depends_on", "requirements", "tools"):
            if key in s and not isinstance(s[key], list):
                errors.append(f"{s['id']}: '{key}' must be a list")
    steps = [dict(s, depends_on=s.get("depends_on", []) if isinstance(s.get("depends_on", []), list) else [],
                  requirements=s.get("requirements", []) if isinstance(s.get("requirements", []), list) else [])
             for s in steps]
    ids = [s.get("id") for s in steps]
    if not steps:
        errors.append("plan has no steps")
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errors.append(f"duplicate step ids: {sorted(dup)}")
    known = set(ids)
    for s in steps:
        for d in s.get("depends_on", []):
            if d not in known:
                errors.append(f"{s.get('id')}: depends on unknown step {d}")
    # Kahn's algorithm -> layers of steps that can run in parallel
    indeg = {s["id"]: len([d for d in s.get("depends_on", []) if d in known]) for s in steps if s.get("id")}
    children = {i: [] for i in indeg}
    for s in steps:
        for d in s.get("depends_on", []):
            if d in children:
                children[d].append(s["id"])
    layers, ready = [], sorted(i for i, n in indeg.items() if n == 0)
    seen = 0
    while ready:
        layers.append(ready)
        seen += len(ready)
        nxt = []
        for i in ready:
            for c in children[i]:
                indeg[c] -= 1
                if indeg[c] == 0:
                    nxt.append(c)
        ready = sorted(nxt)
    if seen < len(indeg):
        errors.append(f"dependency cycle among: {sorted(i for i, n in indeg.items() if n > 0)}")
    needs_auth, high = [], []
    for s in steps:
        if s.get("destructive") or DESTRUCTIVE.search(str(s.get("action", ""))):
            needs_auth.append(s.get("id"))
        if s.get("risk") == "high":
            high.append(s.get("id"))
        if s.get("risk") and s["risk"] not in RISK_ORDER:
            warnings.append(f"{s.get('id')}: unknown risk level {s['risk']!r}")
    uncovered = []
    if contract:
        covered = {r for s in steps for r in s.get("requirements", [])}
        uncovered = [r.get("id") for r in contract.get("requirements", [])
                     if isinstance(r, dict) and r.get("mandatory", True) and r.get("id") not in covered]
        if uncovered:
            warnings.append(f"mandatory requirements not covered by any step: {uncovered}")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "order": [i for layer in layers for i in layer],
            "parallel_layers": layers, "needs_authorization": needs_auth, "high_risk": high,
            "uncovered_requirements": uncovered,
            "model_hint": {sid: ("capable" if (sid in high or sid in needs_auth) else "economical") for sid in ids}}


def descendants(plan: dict, step_id: str) -> list[str]:
    children = {}
    for s in plan.get("steps", []):
        for d in s.get("depends_on", []):
            children.setdefault(d, []).append(s["id"])
    out, stack = [], [step_id]
    while stack:
        for c in children.get(stack.pop(), []):
            if c not in out:
                out.append(c)
                stack.append(c)
    return out


def record(state_path: Path, plan: dict, step_id: str, outcome: str, note: str, max_attempts: int) -> dict:
    """Record a step outcome (done|failed). Returns the replanning decision."""
    if outcome not in ("done", "failed"):
        raise ValueError("outcome must be 'done' or 'failed'")
    if step_id not in {s.get("id") for s in plan.get("steps", []) if isinstance(s, dict)}:
        raise ValueError(f"unknown step {step_id}")
    state = read_json(state_path, {"steps": {}})
    st = state["steps"].setdefault(step_id, {"attempts": 0, "history": []})
    st["history"].append({"ts": now_iso(), "outcome": outcome, "note": note})
    decision = {"step": step_id, "outcome": outcome}
    if outcome == "failed":
        st["attempts"] += 1
        blocked = descendants(plan, step_id)
        decision.update(attempts=st["attempts"], max_attempts=max_attempts, blocked_steps=blocked)
        if st["attempts"] >= max_attempts:
            decision["action"] = "escalate"
            decision["message"] = (f"step {step_id} failed {st['attempts']} times: stop retrying and report to the user "
                                   f"with the attempt history (limit {max_attempts}).")
        else:
            decision["action"] = "retry_with_new_approach"
            decision["message"] = f"replan {step_id} (attempt {st['attempts'] + 1}/{max_attempts}); blocked until fixed: {blocked}"
    else:
        st["done"] = True
        decision["action"] = "continue"
    write_json(state_path, state)
    return decision

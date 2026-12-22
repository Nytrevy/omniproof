"""Requirement contract: load, validate, hash, freeze."""
from __future__ import annotations

import re
from pathlib import Path

from .util import canonical, now_iso, read_json, sha256_text, write_json

SCHEMA = "omniproof/contract@1"
ID_RE = re.compile(r"^[A-Za-z][\w.\-]{0,40}$")


def contract_hash(contract: dict) -> str:
    # claims are the agent's statements and may legitimately be filled in after the work;
    # everything that defines *what must be proven* is hashed.
    body = {k: v for k, v in contract.items() if k not in ("claims",)}
    return sha256_text(canonical(body))


def expand_check(chk):
    """Short form {"code.pytest": {args}} -> {"verifier": "code", "type": "pytest", "args": {args}}.
    Writing a contract costs the agent tokens; the long form stays valid and both hash the same."""
    if not isinstance(chk, dict) or "verifier" in chk:
        return chk
    dotted = [k for k in chk if isinstance(k, str) and "." in k and not k.startswith("_")]
    if len(dotted) != 1:
        return chk
    key = dotted[0]
    verifier, _, ctype = key.partition(".")
    args = chk[key]
    out = {"verifier": verifier, "type": ctype, "args": args if isinstance(args, dict) else {}}
    if not isinstance(args, dict):
        out["args"] = {"_invalid_short_form": args}
    out.update({k: v for k, v in chk.items() if k != key})
    return out


def load(path: Path) -> dict:
    data = read_json(path)
    if data is None:
        raise FileNotFoundError(f"contract not found: {path}")
    for req in (data.get("requirements") or []) if isinstance(data, dict) else []:
        if isinstance(req, dict) and isinstance(req.get("checks"), list):
            req["checks"] = [expand_check(c) for c in req["checks"]]
    return data


def validate(contract: dict, verifier_names: set[str], check_types: dict[str, set[str]] | None = None) -> dict:
    """Return {'errors': [...], 'warnings': [...]}. Errors make the contract unusable."""
    errors, warnings = [], []
    if not isinstance(contract, dict):
        return {"errors": ["contract must be a JSON object"], "warnings": []}
    if contract.get("schema") != SCHEMA:
        warnings.append(f"schema should be '{SCHEMA}'")
    if not str(contract.get("task", "")).strip():
        errors.append("'task' (the original request) is required")
    ate = contract.get("allowed_test_edits")
    if ate is not None and (not isinstance(ate, list) or not all(isinstance(x, str) and x.strip() for x in ate)):
        errors.append("'allowed_test_edits' must be a list of test ids or patterns like 'tests/test_x.py::test_y'")
    dec = contract.get("decisions")
    if dec is not None and (not isinstance(dec, list) or not all(
            isinstance(x, dict) and str(x.get("question", "")).strip() and str(x.get("answer", "")).strip() for x in dec)):
        errors.append("'decisions' must be a list of {question, answer} (the user's answers to open questions)")
    scope = contract.get("scope")
    if scope is not None and (not isinstance(scope, dict) or not isinstance(scope.get("paths"), list) or not scope["paths"]
                              or not all(isinstance(x, str) and x.strip() for x in scope["paths"])):
        errors.append("'scope' must be {\"paths\": [\"glob\", ...]} with at least one path pattern")
    reqs = contract.get("requirements")
    if not isinstance(reqs, list) or not reqs:
        errors.append("'requirements' must be a non-empty list")
        return {"errors": errors, "warnings": warnings}
    seen = set()
    mandatory = 0
    for i, r in enumerate(reqs):
        where = f"requirements[{i}]"
        if not isinstance(r, dict):
            errors.append(f"{where} must be an object")
            continue
        rid = r.get("id")
        if not rid or not ID_RE.match(str(rid)):
            errors.append(f"{where}: invalid id {rid!r}")
        elif rid in seen:
            errors.append(f"{where}: duplicate id {rid}")
        seen.add(rid)
        if not str(r.get("text", "")).strip():
            errors.append(f"{rid}: 'text' is required")
        is_mand = r.get("mandatory", True)
        if not isinstance(is_mand, bool):
            errors.append(f"{rid}: 'mandatory' must be true or false, got {is_mand!r}")
        mandatory += bool(is_mand)
        if "preserve" in r and not isinstance(r["preserve"], bool):
            errors.append(f"{rid}: 'preserve' must be true or false")
        if "cases" in r and (not isinstance(r["cases"], list) or len(r["cases"]) > 8
                             or not all(isinstance(x, str) and x.strip() for x in r["cases"])):
            errors.append(f"{rid}: 'cases' must be a list of up to 8 strings (what the request names one by one)")
        if "cases_covered" in r and not isinstance(r["cases_covered"], dict):
            errors.append(f"{rid}: 'cases_covered' must be {{\"<letter>\": \"<where it is tested>\"}}")
        checks = r.get("checks", [])
        if not isinstance(checks, list):
            errors.append(f"{rid}: 'checks' must be a list")
            continue
        if not checks:
            warnings.append(f"{rid}: no checks -> it can never be VERIFIED" + (" (mandatory!)" if is_mand else ""))
        for j, c in enumerate(checks):
            cw = f"{rid}.checks[{j}]"
            if not isinstance(c, dict):
                errors.append(f"{cw} must be an object")
                continue
            c = expand_check(c)  # validate may get a contract that was not read through load()
            if "_invalid_short_form" in (c.get("args") or {}):
                errors.append(f"{cw}: in the short form the value must be the args object, e.g. "
                              f'{{"code.pytest": {{"args": ["tests"]}}}}')
                continue
            v = c.get("verifier")
            if v == "none":
                if not c.get("reason"):
                    errors.append(f"{cw}: verifier 'none' requires a 'reason' (why it cannot be checked)")
                continue
            if v not in verifier_names:
                errors.append(f"{cw}: unknown verifier {v!r} (available: {', '.join(sorted(verifier_names))})")
                continue
            t = c.get("type")
            if check_types and t not in check_types.get(v, set()):
                errors.append(f"{cw}: verifier '{v}' has no check type {t!r} "
                              f"(available: {', '.join(sorted(check_types.get(v, [])))})")
            if not isinstance(c.get("args", {}), dict):
                errors.append(f"{cw}: 'args' must be an object")
    if mandatory == 0:
        errors.append("at least one requirement must be mandatory (nothing to prove otherwise)")
    claims = contract.get("claims", {})
    if claims and not isinstance(claims, dict):
        errors.append("'claims' must be an object")
    elif claims:
        fm = claims.get("files_modified")
        if fm is not None and (not isinstance(fm, list) or not all(isinstance(x, str) for x in fm)):
            errors.append("claims.files_modified must be a list of paths")
        if "tests_passed" in claims and not isinstance(claims["tests_passed"], bool):
            errors.append("claims.tests_passed must be true or false")
        st = claims.get("statements")
        if st is not None and (not isinstance(st, list) or not all(isinstance(x, dict) and x.get("text") for x in st)):
            errors.append("claims.statements must be a list of {text, requirement?}")
        elif st:
            unknown = sorted({x["requirement"] for x in st if x.get("requirement") and x["requirement"] not in seen})
            if unknown:
                warnings.append(f"claims.statements reference unknown requirement(s): {unknown}")
    return {"errors": errors, "warnings": warnings}


def freeze(contract_path: Path, lock_path: Path, reason: str = "") -> dict:
    contract = load(contract_path)
    lock = read_json(lock_path, {"history": []})
    body = {k: v for k, v in contract.items() if k != "claims"}
    entry = {"hash": contract_hash(contract), "ts": now_iso(), "reason": reason or "initial freeze",
             "contract": body}
    lock["history"].append(entry)
    lock["current"] = entry["hash"]
    write_json(lock_path, lock)
    return entry


def user_approved(reason) -> bool:
    """`user-approved: <their words>`: a statement attributed to the user, always shown in the report."""
    head, _, words = str(reason or "").strip().partition(":")
    return head.strip().lower() == "user-approved" and len(words.strip()) >= 3


def weakening(old: dict, new: dict) -> list[str]:
    """Describe how `new` proves less than `old` (removed requirements/checks, mandatory->optional)."""
    out = []
    old_reqs = {r.get("id"): r for r in old.get("requirements", []) if isinstance(r, dict)}
    new_reqs = {r.get("id"): r for r in new.get("requirements", []) if isinstance(r, dict)}
    for rid, r in old_reqs.items():
        if rid not in new_reqs:
            out.append(f"{rid} removed")
            continue
        n = new_reqs[rid]
        if r.get("mandatory", True) and not n.get("mandatory", True):
            out.append(f"{rid} changed from mandatory to optional")
        old_checks = {canonical(c) for c in r.get("checks", [])}
        new_checks = {canonical(c) for c in n.get("checks", [])}
        gone = old_checks - new_checks
        if gone:
            names = ", ".join(sorted({f"{c.get('verifier')}.{c.get('type')}" for c in r.get("checks", [])
                                      if canonical(c) in gone}))
            out.append(f"{rid}: {len(gone)} check(s) removed or altered ({names})")
    added = sorted(set(new.get("allowed_test_edits") or []) - set(old.get("allowed_test_edits") or []))
    if added:
        out.append(f"allowed_test_edits extended with {added}")
    return out

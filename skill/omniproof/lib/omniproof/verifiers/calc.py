"""Financial / Calculation Verification Plugin.

Recomputes numbers independently with Decimal arithmetic (never float) and compares them to what
the agent claimed — either a literal value or a number extracted from a produced file.
Rates: numbers are fractions (0.015); strings ending in % are percentages ("1.5%").
"""
from __future__ import annotations

import ast
import csv
import io
import operator
import re
from decimal import ROUND_HALF_UP, Decimal, DecimalException, localcontext

from ..util import decimals_of, extract_numbers, parse_number
from .base import ERROR, FAIL, PASS, ArgError, CheckResult, Verifier, need

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}


def _d(v, name="value") -> Decimal:
    d = parse_number(v)
    if d is None:
        raise ArgError(f"{name} is not a number: {v!r}")
    return d


MAX_EXPR_CHARS, MAX_EXPR_NODES = 2000, 400


def _int_arg(v, name, minimum=None) -> int:
    d = _d(v, name)
    if d != d.to_integral_value():
        raise ArgError(f"{name} must be a whole number, got {v!r}")
    n = int(d)
    if minimum is not None and n < minimum:
        raise ArgError(f"{name} must be >= {minimum}, got {n}")
    return n


def _names(expr) -> set:
    try:
        tree = ast.parse(str(expr), mode="eval")
    except SyntaxError as e:
        raise ArgError(f"invalid expression {str(expr)[:60]!r}: {e.msg}") from None
    funcs = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and id(n) not in funcs}


_CMP = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
        ast.Eq: operator.eq, ast.NotEq: operator.ne}


def safe_eval(expr: str, variables: dict | None = None) -> Decimal:
    """Evaluate +-*/ ** % // abs round round_half_up min max sum sqrt and `x if cond else y` over Decimals.
    No names except provided variables.

    Arithmetic errors (division by zero, overflow, invalid powers) become ArgError, never a crash."""
    if variables is not None and not isinstance(variables, dict):
        raise ArgError("vars must be an object")
    variables = {k: _d(v, k) for k, v in (variables or {}).items()}
    expr = str(expr)
    if len(expr) > MAX_EXPR_CHARS:
        raise ArgError(f"expression longer than {MAX_EXPR_CHARS} characters")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise ArgError(f"invalid expression: {e.msg}") from None
    if sum(1 for _ in ast.walk(tree)) > MAX_EXPR_NODES:
        raise ArgError(f"expression has more than {MAX_EXPR_NODES} elements")

    def truth(n) -> bool:
        if isinstance(n, ast.Compare):
            left = ev(n.left)
            for op, right_n in zip(n.ops, n.comparators):
                fn = _CMP.get(type(op))
                if fn is None:
                    raise ArgError(f"comparison {type(op).__name__} not allowed")
                right = ev(right_n)
                if not fn(left, right):
                    return False
                left = right
            return True
        if isinstance(n, ast.BoolOp):
            vals = (truth(v) for v in n.values)
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not truth(n.operand)
        raise ArgError("a condition must be a comparison (<, <=, >, >=, ==, !=), and/or/not")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return Decimal(str(n.value))
        if isinstance(n, ast.Name):
            if n.id in variables:
                return variables[n.id]
            raise ArgError(f"unknown variable {n.id!r}")
        if isinstance(n, ast.BinOp):
            left, right = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow):
                if abs(right) > 10000:
                    raise ArgError("exponent too large")
                if right == right.to_integral_value():
                    return left ** int(right)
                if left < 0:
                    raise ArgError("fractional power of a negative number")
                return Decimal(str(float(left) ** float(right)))
            fn = _BIN.get(type(n.op))
            if fn is None:
                raise ArgError(f"operator {type(n.op).__name__} not allowed")
            return fn(left, right)
        if isinstance(n, ast.IfExp):  # tax tables: "0 if b <= 2400 else b*0.075 - 180"
            return ev(n.body) if truth(n.test) else ev(n.orelse)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            a = [ev(x) for x in n.args]
            f = n.func.id
            if f == "abs" and len(a) == 1:
                return abs(a[0])
            if f == "round" and len(a) in (1, 2):  # Python semantics: ties to even (2.675 -> 2.68, 2.665 -> 2.66)
                return round(a[0], int(a[1]) if len(a) == 2 else 0)
            if f == "round_half_up" and len(a) in (1, 2):  # commercial rounding: ties away from zero
                places = int(a[1]) if len(a) == 2 else 0
                return a[0].quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
            if f == "min" and a:
                return min(a)
            if f == "max" and a:
                return max(a)
            if f == "sqrt" and len(a) == 1:
                return a[0].sqrt()
            if f == "sum" and a:
                return sum(a, Decimal(0))
        raise ArgError(f"expression element not allowed: {ast.dump(n)[:60]}")

    with localcontext() as c:
        c.prec = 50
        try:
            return ev(tree)
        except (ZeroDivisionError, DecimalException) as e:
            raise ArgError(f"arithmetic error in expression: {type(e).__name__}") from None
        except (OverflowError, ValueError) as e:
            raise ArgError(f"arithmetic error in expression: {e}") from None


def _fmt(x: Decimal, places: int = 10) -> str:
    """Readable Decimal: at most `places` decimals, any magnitude (quantize alone overflows the context above ~1e18)."""
    try:
        return format(x.quantize(Decimal(1).scaleb(-places)).normalize(), "f")  # 2600, never 2.6E+3
    except DecimalException:
        return f"{x:.{places}g}" if x.adjusted() < 28 else f"{x:.6E}"


def _compare(computed: Decimal, claimed_raw, args, data) -> CheckResult:
    claimed = _d(claimed_raw, "claimed")
    if "tolerance" in args:
        tol = _d(args["tolerance"], "tolerance")
    elif "rel_tolerance" in args:
        tol = abs(computed) * _d(args["rel_tolerance"], "rel_tolerance")
    else:  # tolerance implied by the precision the claim was written with
        places = decimals_of(claimed_raw) + (2 if str(claimed_raw).strip().endswith("%") else 0)
        tol = Decimal(5) * Decimal(10) ** (-(places + 1))
    diff = abs(computed - claimed)
    raw = str(claimed_raw).strip().lstrip("+")
    if diff > tol and args.get("locale", "auto") == "auto" and isinstance(claimed_raw, str) \
            and re.fullmatch(r"-?\d{1,3}([.,]\d{3})", raw):
        # "1.500" is 1500 in pt-BR and 1.5 in English: with no locale given, accept the reading that matches
        alt = Decimal(raw.replace(".", "").replace(",", ""))
        if alt != claimed and abs(computed - alt) <= Decimal("0.5"):
            claimed, diff, tol = alt, abs(computed - alt), Decimal("0.5")
            data["separator"] = f"{raw!r} read as thousands separator (ambiguous; set locale to fix the reading)"
    data.update(computed=_fmt(computed), claimed=str(claimed), difference=_fmt(diff), tolerance=_fmt(tol))
    if diff <= tol:
        return CheckResult(PASS, f"claimed {claimed_raw} matches recomputed {data['computed']} (±{data['tolerance']})", data)
    return CheckResult(FAIL, f"claimed {claimed_raw} but recomputed {data['computed']} (diff {data['difference']} > {data['tolerance']})", data)


def _rate(v) -> Decimal:
    return _d(v, "rate")


def _claimed_from(args, ctx, data, files):
    """Return the claimed value: literal `claimed`, or extracted from a file with `claim_file` + `claim_regex`."""
    if "claimed" in args:
        return args["claimed"]
    if "claim_file" in args:
        p = ctx.path(args["claim_file"])
        if not p.is_file():
            raise ArgError(f"claim_file {args['claim_file']} does not exist")
        files.update(ctx.fingerprint([p]))
        text = ctx.read(p)
        rx = args.get("claim_regex")
        if not rx:
            raise ArgError("claim_regex (with one capture group) is required with claim_file")
        try:
            crx = re.compile(rx, re.M | re.I)
        except (re.error, TypeError) as e:
            raise ArgError(f"invalid claim_regex: {e}") from None
        if crx.groups < 1:
            raise ArgError("claim_regex needs a capture group around the number, e.g. 'Total:\\s*([\\d.,]+)'")
        m = crx.search(text)
        if not m:
            data["claim_found"] = False
            return None
        data["claim_found"] = True
        data["claim_text"] = m.group(0)[:200]
        return m.group(1)
    raise ArgError("provide 'claimed' or 'claim_file' + 'claim_regex'")


class CalcVerifier(Verifier):
    name = "calc"
    categories = ("calculation", "finance")
    description = "Independent Decimal recomputation of claimed numbers."

    def _finish(self, computed, args, ctx, data):
        files = {}
        claimed = _claimed_from(args, ctx, data, files)
        if claimed is None:
            return CheckResult(FAIL, f"claimed number not found in {args.get('claim_file')} with /{args.get('claim_regex')}/",
                               data, files)
        res = _compare(computed, claimed, args, data)
        res.files = files
        return res

    def check_expression(self, args, ctx):
        """Recompute an arithmetic expression and compare with the claim. args: expr, vars={}, claimed | claim_file+claim_regex, tolerance|rel_tolerance"""
        (expr,) = need(args, "expr")
        return self._finish(safe_eval(expr, args.get("vars")), args, ctx, {"expr": expr})

    def check_compound_interest(self, args, ctx):
        """Future value: P(1+i)^n + PMT*((1+i)^n-1)/i. args: principal, rate, periods, contribution=0, claimed|claim_file"""
        p, i, n = need(args, "principal", "rate", "periods")
        p, i, n = _d(p, "principal"), _rate(i), _int_arg(n, "periods", minimum=0)
        if i <= -1:
            raise ArgError("rate must be greater than -100%")
        pmt = _d(args.get("contribution", 0), "contribution")
        with localcontext() as c:
            c.prec = 50
            g = (1 + i) ** n
            fv = p * g + (pmt * (g - 1) / i if i != 0 else pmt * n)
        return self._finish(fv, args, ctx, {"formula": "P(1+i)^n + PMT((1+i)^n-1)/i", "periods": n})

    def check_loan_payment(self, args, ctx):
        """Fixed installment (Price/PMT): P*i/(1-(1+i)^-n). args: principal, rate, periods, claimed|claim_file"""
        p, i, n = need(args, "principal", "rate", "periods")
        p, i, n = _d(p, "principal"), _rate(i), _int_arg(n, "periods", minimum=1)
        if i <= -1:
            raise ArgError("rate must be greater than -100%")
        with localcontext() as c:
            c.prec = 50
            pmt = p / n if i == 0 else p * i / (1 - (1 + i) ** (-n))
        return self._finish(pmt, args, ctx, {"formula": "P*i/(1-(1+i)^-n)", "periods": n})

    def check_csv_aggregate(self, args, ctx):
        """Aggregate a CSV column (sum|mean|min|max|count|invalid) and compare. args: path, column, op, where={col: value}, delimiter, locale, claimed|claim_file. `invalid` counts rows whose value is not a number"""
        path, column, op = need(args, "path", "column", "op")
        p = ctx.path(path)
        if not p.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        if op not in ("sum", "mean", "min", "max", "count", "invalid"):
            raise ArgError("op must be sum|mean|min|max|count|invalid")
        where = args.get("where") or {}
        if not isinstance(where, dict):
            raise ArgError("where must be an object {column: value}")
        text = ctx.read(p)
        delim = args.get("delimiter") or (";" if text.count(";") > text.count(",") else ",")
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        rows = list(reader)
        header = [h for h in (reader.fieldnames or []) if h is not None]
        if column not in header:
            return CheckResult(ERROR, f"column {column!r} not in {header}", files=ctx.fingerprint([p]))
        rows = [r for r in rows if all(str(r.get(k, "")).strip() == str(v) for k, v in where.items())]
        vals, bad = [], 0
        for r in rows:
            v = parse_number(r.get(column), args.get("locale", "auto"))
            if v is None:
                bad += 1
            else:
                vals.append(v)
        if op == "count":
            computed = Decimal(len(rows))
        elif op == "invalid":
            computed = Decimal(bad)
        elif not vals:
            return CheckResult(FAIL, f"no numeric values in column {column}")
        elif op == "sum":
            computed = sum(vals, Decimal(0))
        elif op == "mean":
            computed = sum(vals, Decimal(0)) / len(vals)
        elif op == "min":
            computed = min(vals)
        elif op == "max":
            computed = max(vals)
        else:
            raise ArgError("op must be sum|mean|min|max|count")
        data = {"rows": len(rows), "non_numeric_rows": bad, "op": op, "column": column}
        res = self._finish(computed, args, ctx, data)
        res.files.update(ctx.fingerprint([p]))
        return res

    def check_csv_group(self, args, ctx):
        """Per-group aggregate (a "total by region" table) checked against the output file: every group's line must show its recomputed value, optionally in order. args: path, group_by, column, op=sum, claim_file, order=desc|asc, tolerance=0.005, where, delimiter, locale"""
        path, group_by, column, claim_file = need(args, "path", "group_by", "column", "claim_file")
        op = args.get("op", "sum")
        if op not in ("sum", "mean", "min", "max", "count"):
            raise ArgError("op must be sum|mean|min|max|count")
        order = args.get("order")
        if order not in (None, "desc", "asc"):
            raise ArgError("order must be desc or asc")
        tol = _d(args.get("tolerance", "0.005"), "tolerance")
        p, out = ctx.path(path), ctx.path(claim_file)
        if not p.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        if not out.is_file():
            return CheckResult(FAIL, f"{claim_file} does not exist")
        text = ctx.read(p)
        delim = args.get("delimiter") or (";" if text.count(";") > text.count(",") else ",")
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        rows = list(reader)
        header = [h for h in (reader.fieldnames or []) if h is not None]
        for col in (group_by, column):
            if col not in header:
                return CheckResult(ERROR, f"column {col!r} not in {header}", files=ctx.fingerprint([p]))
        where = args.get("where") or {}
        rows = [r for r in rows if all(str(r.get(k, "")).strip() == str(v) for k, v in where.items())]
        groups: dict[str, list] = {}
        for r in rows:
            key = str(r.get(group_by) or "").strip()
            v = parse_number(r.get(column), args.get("locale", "auto"))
            groups.setdefault(key, [])
            if v is not None:
                groups[key].append(v)
        groups = {k: v for k, v in groups.items() if k and (v or op == "count")}
        if not groups:
            return CheckResult(FAIL, f"no groups with numeric values in {column}")
        agg = {"sum": lambda v: sum(v, Decimal(0)), "mean": lambda v: sum(v, Decimal(0)) / len(v),
               "min": min, "max": max, "count": lambda v: Decimal(len(v))}[op]
        want = {k: agg(v) for k, v in groups.items()}
        lines = ctx.read(out).splitlines()
        # a group's line: the group name as a whole word (so "Norte" never matches "Nordeste"); first match wins
        pos, bad = {}, []
        for k, val in want.items():
            rx = re.compile(r"(?<!\w)" + re.escape(k) + r"(?!\w)")
            hit = next((i for i, ln in enumerate(lines) if rx.search(ln)), None)
            if hit is None:
                bad.append(f"{k}: not found")
                continue
            pos[k] = hit
            nums = [n for _, n in extract_numbers(rx.sub(" ", lines[hit]), args.get("locale", "auto"))]
            if not any(abs(n - val) <= tol for n in nums):
                bad.append(f"{k}: expected {_fmt(val)}, line shows {[str(n) for n in nums][:4]}")
        if order and len(pos) == len(want):
            shown = sorted(pos, key=pos.get)
            expected = sorted(want, key=lambda k: want[k], reverse=(order == "desc"))
            if [want[k] for k in shown] != [want[k] for k in expected]:
                bad.append(f"order is {shown}, expected {order} {expected}")
        data = {"groups": {k: _fmt(v) for k, v in want.items()}, "op": op, "column": column, "group_by": group_by}
        fp = ctx.fingerprint([p, out])
        if bad:
            return CheckResult(FAIL, f"{len(bad)} problem(s): " + "; ".join(bad)[:400], data, fp)
        return CheckResult(PASS, f"{len(want)} group {op}(s) of {column} by {group_by} match{' in ' + order + ' order' if order else ''}",
                           data, fp)

    def check_csv_rows(self, args, ctx):
        """Every row of a CSV recomputed: `expr` over the row's columns must equal `column` (per-row tax, totals,
        conversions). args: path, expr, column, let={name: expr} (evaluated in order, may use earlier names),
        join={"path", "on"} (columns from an input CSV, matched by key), tolerance=0.005, where, min_rows=1,
        delimiter, locale. Column names become variables (non-identifier characters -> _)."""
        path, expr, column = need(args, "path", "expr", "column")
        let = args.get("let") or {}
        if not isinstance(let, dict):
            raise ArgError("let must be an object {name: expression}")
        tol = _d(args.get("tolerance", "0.005"), "tolerance")
        min_rows = _int_arg(args.get("min_rows", 1), "min_rows", 1)
        locale = args.get("locale", "auto")
        p = ctx.path(path)
        if not p.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        files = [p]

        def table(fp, delim=None):
            text = ctx.read(fp)
            d = delim or (";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ",") if text.strip() else ","
            rd = csv.DictReader(io.StringIO(text), delimiter=d)
            return list(rd), [h for h in (rd.fieldnames or []) if h is not None]

        rows, header = table(p, args.get("delimiter"))
        if column not in header:
            return CheckResult(ERROR, f"column {column!r} not in {header}", files=ctx.fingerprint(files))
        extra, jhead = {}, []
        join = args.get("join")
        if join is not None:
            if not isinstance(join, dict) or not join.get("path") or not join.get("on"):
                raise ArgError("join must be {\"path\": \"input.csv\", \"on\": \"key column\"}")
            jp = ctx.path(join["path"])
            if not jp.is_file():
                return CheckResult(FAIL, f"{join['path']} does not exist")
            files.append(jp)
            jrows, jhead = table(jp, join.get("delimiter"))
            if join["on"] not in jhead or join["on"] not in header:
                return CheckResult(ERROR, f"join column {join['on']!r} must be in both files", files=ctx.fingerprint(files))
            extra = {str(r.get(join["on"], "")).strip(): r for r in jrows}
        ident = lambda name: re.sub(r"\W", "_", str(name).strip()) or "_"  # noqa: E731
        # unknown names are a contract bug, reported before any row is read (and before the freeze, by `start`)
        known = {ident(h) for h in header} | ({ident(h) for h in jhead} if join is not None else set())
        for name, sub in list(let.items()) + [("", expr)]:
            used = _names(sub)
            missing = sorted(used - known)
            if missing:
                raise ArgError(f"unknown variable(s) {missing} in {sub[:60]!r}: columns are {sorted(known)[:12]}")
            if name:
                known.add(ident(name))
        where = args.get("where") or {}
        rows = [r for r in rows if all(str(r.get(k, "")).strip() == str(v) for k, v in where.items())]
        if len(rows) < min_rows:
            return CheckResult(FAIL, f"{len(rows)} row(s), expected at least {min_rows}", files=ctx.fingerprint(files))
        bad, checked = [], 0
        for i, r in enumerate(rows, 2):
            merged = dict(extra.get(str(r.get(join["on"], "")).strip(), {})) if join else {}
            if join and not merged:
                bad.append(f"line {i}: key {r.get(join['on'])!r} not in {join['path']}")
                continue
            merged.update(r)
            env = {}
            for k, v in merged.items():
                n = parse_number(v, locale) if v not in (None, "") else None
                if n is not None and k is not None:
                    env[ident(k)] = n
            try:
                for name, sub in let.items():
                    env[ident(name)] = safe_eval(sub, env)
                want = safe_eval(expr, env)
            except ArgError as e:  # an empty or non-numeric cell in this row
                bad.append(f"line {i}: {e}")
                continue
            got = parse_number(r.get(column), locale)
            checked += 1
            if got is None or abs(got - want) > tol:
                bad.append(f"line {i}: {column} is {r.get(column)!r}, recomputed {_fmt(want)}")
        fp = ctx.fingerprint(files)
        data = {"rows": len(rows), "checked": checked, "column": column, "expr": expr}
        if bad:
            return CheckResult(FAIL, f"{len(bad)} of {len(rows)} row(s) wrong: " + "; ".join(bad[:5])[:400], data, fp)
        return CheckResult(PASS, f"{checked} row(s): {column} = {expr[:60]} on every row", data, fp)

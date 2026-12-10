"""Example plugin (real and tested): CSV schema verification.

Enable it with `plugins: ["<skill-dir>/plugins/csv_schema.py"]` in the config (paths in the skill's plugins/
folder or inside the project are accepted). It shows the full plugin contract: subclass Verifier,
add `check_<type>` methods that return CheckResult, and export VERIFIERS.
"""
from __future__ import annotations

import csv
import io

from omniproof.util import parse_number, read_text
from omniproof.verifiers.base import FAIL, PASS, CheckResult, Verifier, need


class CsvSchemaVerifier(Verifier):
    name = "csv"
    categories = ("calculation", "automation", "document")
    description = "CSV structure: required columns, no empty cells, numeric columns."

    def check_schema(self, args, ctx):
        """CSV has required columns, min rows, no empty required cells, numeric columns parse. args: path, columns, numeric=[], min_rows=1, delimiter"""
        path, columns = need(args, "path", "columns")
        p = ctx.path(path)
        if not p.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        text = read_text(p)
        delim = args.get("delimiter") or (";" if text.count(";") > text.count(",") else ",")
        rows = list(csv.DictReader(io.StringIO(text), delimiter=delim))
        header = list(rows[0].keys()) if rows else next(csv.reader(io.StringIO(text), delimiter=delim), [])
        problems = []
        missing = [c for c in columns if c not in header]
        if missing:
            problems.append(f"missing columns {missing}")
        if len(rows) < int(args.get("min_rows", 1)):
            problems.append(f"{len(rows)} rows < min {args.get('min_rows', 1)}")
        empty = [(i + 2, c) for i, r in enumerate(rows) for c in columns if c in header and not str(r.get(c) or "").strip()]
        if empty:
            problems.append(f"{len(empty)} empty required cell(s), first at line/column {empty[0]}")
        bad_num = [(i + 2, c) for i, r in enumerate(rows) for c in args.get("numeric", [])
                   if c in header and str(r.get(c) or "").strip() and parse_number(r.get(c)) is None]
        if bad_num:
            problems.append(f"{len(bad_num)} non-numeric value(s) in numeric columns, first at {bad_num[0]}")
        data = {"rows": len(rows), "header": header}
        fp = ctx.fingerprint([p])
        if problems:
            return CheckResult(FAIL, "; ".join(problems), data, fp)
        return CheckResult(PASS, f"{len(rows)} rows match the schema", data, fp)


VERIFIERS = [CsvSchemaVerifier()]

"""Example plugin (real and tested): CSV schema verification.

Enable it with `plugins: ["<skill-dir>/plugins/csv_schema.py"]` in the config (paths in the skill's plugins/
folder or inside the project are accepted). It shows the full plugin contract: subclass Verifier,
add `check_<type>` methods that return CheckResult, and export VERIFIERS.
"""
from __future__ import annotations

import csv
import io

from omniproof.util import parse_number
from omniproof.verifiers.base import FAIL, PASS, CheckResult, Verifier, need, opt_int, str_list


class CsvSchemaVerifier(Verifier):
    name = "csv"
    categories = ("calculation", "automation", "document")
    description = "CSV structure: required columns, no empty cells, numeric columns."

    def check_schema(self, args, ctx):
        """CSV has required columns, min rows, no empty required cells, numeric columns parse. args: path, columns, numeric=[], min_rows=1, delimiter"""
        path, _ = need(args, "path", "columns")
        columns = str_list(args, "columns", required=True)
        numeric = str_list(args, "numeric")
        min_rows = opt_int(args, "min_rows", 1, minimum=0)
        p, text = ctx.read_file(path)
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        delim = args.get("delimiter") or (";" if text.count(";") > text.count(",") else ",")
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        rows = list(reader)
        header = [h for h in (reader.fieldnames or []) if h is not None]
        problems = []
        missing = [c for c in columns if c not in header]
        if missing:
            problems.append(f"missing columns {missing}")
        if len(rows) < min_rows:
            problems.append(f"{len(rows)} rows < min {min_rows}")
        empty = [(i + 2, c) for i, r in enumerate(rows) for c in columns if c in header and not str(r.get(c) or "").strip()]
        if empty:
            problems.append(f"{len(empty)} empty required cell(s), first at line/column {empty[0]}")
        bad_num = [(i + 2, c) for i, r in enumerate(rows) for c in numeric
                   if c in header and str(r.get(c) or "").strip() and parse_number(r.get(c)) is None]
        if bad_num:
            problems.append(f"{len(bad_num)} non-numeric value(s) in numeric columns, first at {bad_num[0]}")
        data = {"rows": len(rows), "header": header}
        fp = ctx.fingerprint([p])
        if problems:
            return CheckResult(FAIL, "; ".join(problems), data, fp)
        return CheckResult(PASS, f"{len(rows)} rows match the schema", data, fp)


VERIFIERS = [CsvSchemaVerifier()]

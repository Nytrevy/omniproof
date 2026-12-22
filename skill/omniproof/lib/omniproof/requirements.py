"""Requirement Intelligence: turn a natural-language request into a draft contract.

Deterministic and cheap on purpose. It does NOT pretend to understand the request; it surfaces
structure (clauses, modality, numbers, files), ambiguity and missing information so the agent can
write precise, checkable requirements — and ask the user when something is genuinely unclear.
"""
from __future__ import annotations

import ast
import re

from . import cases
from .classifier import PROFILES, classify, triage
from .contract import SCHEMA
from .util import strip_accents

MANDATORY = r"\b(must|shall|required?|need(s|ed)? to|have to|has to|never|always|deve(m|r[aá])?|precisa(m)?|" \
            r"obrigat[oó]ri[oa]|necess[aá]ri[oa]|n[aã]o pode(m)?|nunca|sempre|tem (que|de)|t[eê]m (que|de)|garanta|garantir|" \
            r"exatamente|exactly)\b"
OPTIONAL = r"\b(optional(ly)?|if possible|nice to have|ideally|bonus|could|may|opcional(mente)?|opcionais|se poss[ií]vel|" \
           r"idealmente|poderia|seria bom|de prefer[eê]ncia|preferencialmente|caso queira)\b"
ACTION = r"\b(create|add|implement|fix|write|build|generate|calculate|compute|remove|update|return|support|" \
         r"validate|test|document|research|summari[sz]e|compare|list|send|convert|export|import|criar?|crie|" \
         r"adicion\w+|implement\w+|corrig\w+|escrev\w+|constru\w+|ger\w+|calcul\w+|remov\w+|atualiz\w+|" \
         r"retorn\w+|suport\w+|valid\w+|test\w+|document\w+|pesquis\w+|resum\w+|compar\w+|list\w+|envi\w+|" \
         r"convert\w+|export\w+|import\w+|fa[cç]a|fazer|deve|must|should|precisa)\b"
VAGUE = ["fast", "quick", "quickly", "efficient", "good", "better", "best", "nice", "user-friendly", "intuitive",
         "robust", "scalable", "simple", "modern", "clean", "appropriate", "reasonable", "optimize", "optimized",
         "as needed", "if necessary", "etc", "some", "several", "many", "few", "high quality", "professional",
         "rapido", "rapida", "eficiente", "bom", "boa", "melhor", "amigavel", "intuitivo", "robusto", "escalavel",
         "simples", "moderno", "limpo", "adequado", "adequada", "razoavel", "otimizar", "otimizado",
         "conforme necessario", "se necessario", "alguns", "algumas", "varios", "varias", "muitos", "poucos",
         "alta qualidade", "profissional", "completo", "completa", "bonito", "bonita"]
# "optional parameters" describes the interface, it does not make the requirement optional (matched without accents)
OPTIONAL_THING = r"\b(limites?|argumentos?|parametros?|campos?|colunas?|chaves?|itens|valor(es)?) opciona(l|is)\b|" \
                 r"\boptional (arguments?|args?|parameters?|params?|fields?|columns?|keys?|keywords?|bounds?|limits?|values?)\b"
# sentences that introduce the work or set something aside, not something to prove (matched without accents):
# "Bug nas listas deste projeto (x)", "Obs.: test_y ja falha antes", "ignore esse teste"
TITLE = re.compile(r"^((varios|alguns|several|some|multiple|two|three|dois|tres)\s+)?(bugs?|erros?|problemas?|issues?|errors?|problems?|mudancas?|melhorias?|changes?|improvements?)\s+"
                   r"(em|no|na|nos|nas|do|da|dos|das|neste|nesta|in|with|of|to)\s+(?!.*(?<![a-z_0-9])\d)[^\"'`=:;]{1,110}$")
TITLE_NOT = re.compile(r"\b(que|quando|se|when|if|that|which|devolv\w+|retorn\w+|returns?|gives?|da|mostr\w+|shows?|trav\w+|falh\w+|fails?|"
                       r"crash\w*|perd\w+|loses?|ignor\w+|nao|not|aparec\w+|fica\w*|sai|soma\w*|calcul\w+)\b(?!\s+\w+\s+projeto)")
# the same with a name, a digit or "=" inside, when it is the request's first line and points at "this project"
FIRST_LINE = re.compile(r"^(bugs?|erros?|falhas?|problemas?|issues?|errors?|failures?|problems?|mudancas?|melhorias?|changes?|improvements?)\s.{0,140}"
                        r"\b(deste|neste|desse|nesse|this)\s+(projeto|repositorio|project|repo|repository)\b[^\"]{0,80}$")
ASIDE = re.compile(r"^((obs|observacao|nota|note|ps)\b.{0,160}\b(ja falha\w*|already fail\w*)\b.*|"
                   r"(pode )?(ignorar?|ignore)\s+(esse|este|esta|essa|isso|that|this|it)(\s+(testes?|tests?|falhas?|failures?))?)$")
# how the news arrived, or the line that introduces a list of examples: nothing to prove in the sentence itself, and agents
# spent tests or "none" checks on them. Both still show up as context.
NARRATIVE = re.compile(r"^(recebemos|recebi|chegou|fomos avisados|me avisaram|we (got|received|were told)|i (got|received)|there was)\b(?!.*(\w\(|`))|"
                       r"^(alguns|algumas|varios|some|a few|several) (exemplos?|casos?|examples?|cases?)\b[^:]{0,60}:$")
QUANTITY = {"some", "several", "many", "few", "alguns", "algumas", "varios", "varias", "muitos", "poucos"}
SYMPTOM = re.compile(r"\b(errad\w+|erram?|bugs?|trava\w*|falha\w*|incorret\w+|quebra\w*|wrong|incorrect\w*|broken|breaks?|crash\w*|hangs?|fails?)\b")
FILE_RE = re.compile(r"[\w./\\-]+\.(?:py|js|ts|tsx|jsx|json|ya?ml|md|txt|csv|html|css|go|rs|java|rb|sh|ps1|sql|toml|ini|xlsx|docx|pdf)\b")
NUM_RE = re.compile(r"\d+([.,]\d+)?\s*(%|ms|s|seg|min|h|kb|mb|gb|x|vezes|times|words|palavras|linhas|lines|r\$|usd)?", re.I)

# questions that only make sense when the request talks about the thing they ask about
WHEN = {"What period does the rate refer to (monthly/yearly)?": r"\bjuros?\b|\btaxa\b|interest|\brate\b|\bcdi\b|selic|rendimento|yield"}

CATEGORY_QUESTIONS = {
    # software asks nothing by default: the report lists every changed file, and how to check is the agent's test_r<N>_*
    "software": [],
    "calculation": [(r"arredond|round|decima|casas", "What rounding/precision is expected?"),
                    (r"m[eê]s|mensal|monthly|ano|anual|year|period|per[ií]odo", "What period does the rate refer to (monthly/yearly)?")],
    "research": [(r"fonte|source|cit", "Which sources are acceptable, and must claims be cited?"),
                 (r"\b(19|20)\d\d\b|recente|recent|atual|current", "What time range must the information cover?")],
    "document": [(r"se[cç][aã]o|section|t[oó]pico|estrutura|structure", "Which sections/structure must the document have?"),
                 (r"palavras|words|p[aá]ginas|pages|tamanho|length", "Is there a length limit?")],
    "content": [(r"tom|tone|p[uú]blico|audience", "Who is the audience and what tone is expected?")],
    "automation": [(r"agenda|schedule|cron|trigger|gatilho", "What triggers the automation and what is the expected output?")],
}


# ------------------------------------------------------------------ acceptance examples written in the request
_CALL_START = re.compile(r"(?<![\w.])([A-Za-z_][\w]*(?:\.[A-Za-z_]\w*)*)\(")
_ARROW = re.compile(r"\s*(?:->|→|=>|==|returns?|(?:should|must) (?:return|give|be)|gives|yields|retorna(?:r)?|"
                    r"deve(?:ria)? (?:retornar|devolver|dar|ser)|devolve|resulta em|=)\s*", re.I)
# "f(x) returns 1, but should return 2" reports what happens TODAY: 1 is the bug, not the expectation
_TODAY = re.compile(r"\s*(?:returns?|gives|yields|retorna|devolve|resulta em)\s*$", re.I)
_CORRECTION = re.compile(
    r"(?:\b(?:mas|but|por[eé]m|e)\b[^\"'\n]{0,30}?\b(?:deve(?:ria)?|should|must)\b(?:\s+(?:devolver|retornar|dar|ser|return|give|be))?"
    r"|\b(?:em vez de|ao inv[eé]s de|instead of|rather than)"
    r"|\b(?:o (?:certo|correto|esperado)|the (?:right|correct|expected)(?: \w+)?|expected|esperado)\s*(?:é|e|seria|is|would be|:)?)\s*:?\s*", re.I)
_BUG = re.compile(r"\b(?:bug|erro|errad[oa]|corrij\w*|conserte|fix|wrong|broken|incorrect\w*|hoje|currently|atualmente|"
                  r"deveria|em vez de|instead of)\b", re.I)
_RAISES = re.compile(r"\s*(?:->|→|=>)?\s*(?:raises?|should raise|must raise|throws?|lan[cç]a(?:r)?|deve lan[cç]ar|"
                     r"levanta|gera)\s+([A-Z]\w*(?:Error|Exception|Warning|Exit|Interrupt))\b", re.I)
_NOT_TARGETS = {"print", "len", "range", "round", "int", "str", "float", "bool", "list", "dict", "set", "tuple", "sum",
                "min", "max", "abs", "sorted", "type", "isinstance", "open", "repr", "map", "filter", "zip", "any", "all"}
_JSONISH = {"true": "True", "false": "False", "null": "None", "none": "None"}


def _matching_paren(text: str, start: int) -> int:
    """Index of the ')' closing the '(' at text[start], honouring quotes; -1 if unbalanced."""
    depth, quote, i = 0, None, start
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _literal(src: str):
    """Python/JSON literal -> value; raises ValueError. Accepts true/false/null."""
    src = re.sub(r"\b(true|false|null|none)\b", lambda m: _JSONISH[m.group(1).lower()], src.strip()) \
        if not re.search(r"['\"]", src) else src.strip()
    node = ast.parse(src, mode="eval").body
    value = ast.literal_eval(node)
    if isinstance(value, (set, frozenset, bytes, complex)) or callable(value):
        raise ValueError("not JSON-representable")
    return _jsonable(value)


def _jsonable(v):
    if isinstance(v, tuple):
        return [_jsonable(x) for x in v]
    if isinstance(v, list):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        if not all(isinstance(k, str) for k in v):
            raise ValueError("dict keys must be strings")
        return {k: _jsonable(x) for k, x in v.items()}
    return v


def _leading_literal(rest: str):
    """Longest prefix of `rest` that is a literal (the expected value), or raise ValueError."""
    rest = rest.strip()
    cuts = [m.start() for m in re.finditer(r"[\s,;]|\.(?=\s|$)", rest)] + [len(rest)]
    for cut in sorted(set(cuts), reverse=True):
        piece = rest[:cut].strip().rstrip(".")
        if not piece or piece.endswith(","):
            continue
        try:  # "True, other text" must not become the tuple (True,): only parenthesised tuples count
            if isinstance(ast.parse(piece, mode="eval").body, ast.Tuple) and not piece.startswith("("):
                continue
        except (SyntaxError, ValueError, MemoryError, RecursionError):
            continue
        try:
            return _literal(piece)
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
    raise ValueError("no literal")


def extract_examples(text: str) -> list[dict]:
    """Concrete input/output examples written in a request, e.g. `is_pal("Aba") -> True`, `double(10) == 20`,
    `parse("") raises ValueError`. Returns [{function, args, kwargs, expect | raises, source, pos}]."""
    out = []
    for m in _CALL_START.finditer(text):
        name = m.group(1)
        if name.split(".")[-1] in _NOT_TARGETS:
            continue
        close = _matching_paren(text, m.end() - 1)
        if close < 0 or close - m.end() > 500:
            continue
        inner = text[m.end():close]
        try:
            call = ast.parse(f"f({inner})", mode="eval").body
            args = [_literal(ast.unparse(a)) for a in call.args]
            kwargs = {k.arg: _literal(ast.unparse(k.value)) for k in call.keywords if k.arg}
            if len(kwargs) != len(call.keywords) or any(isinstance(a, ast.Starred) for a in call.args):
                continue
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
        tail = text[close + 1:close + 1 + 300].split("\n")[0]
        if not args and not kwargs:
            continue  # "subtotal() raises ValueError" in prose is a method on some object, not a callable example
        ex = {"function": name, "args": args}
        if kwargs:
            ex["kwargs"] = kwargs
        r = _RAISES.match(tail)
        if r:
            ex["raises"] = r.group(1)
            end = r.end()
        else:
            a = _ARROW.match(tail)
            if not a or not a.group(0).strip():
                continue
            try:
                ex["expect"] = _leading_literal(tail[a.end():])
            except ValueError:
                continue
            end = a.end()
            if _TODAY.match(a.group(0)) and _BUG.search(text):
                fix = _CORRECTION.search(tail, a.end())
                try:  # another call in between: the correction belongs to that one
                    if not fix or _CALL_START.search(tail, a.end(), fix.start()):
                        continue
                    ex["expect"] = _leading_literal(tail[fix.end():])
                except ValueError:
                    continue
                end = fix.end()
        ex["source"] = text[m.start():close + 1 + end].strip() + (" …" if "expect" in ex else "")
        ex["pos"] = m.start()
        out.append(ex)
    return out


def _examples_checks(examples: list[dict], path: str) -> list[dict]:
    by_fn: dict[str, list] = {}
    for e in examples:
        case = {k: e[k] for k in ("args", "kwargs", "expect", "raises") if k in e}
        if case not in by_fn.setdefault(e["function"], []):
            by_fn[e["function"]].append(case)
    # drafted_by: the agent's own test_r<N>_* tests are still bound next to a drafted check
    return [{"verifier": "code", "type": "examples", "args": {"path": path, "function": fn, "cases": cases},
             "drafted_by": "init"} for fn, cases in by_fn.items()]


def _attach_examples(text: str, reqs: list[dict], examples: list[dict], ambiguities: list[dict]) -> None:
    """Add each example to the requirement whose clause contains it (else the first requirement).

    The check goes into `checks` when the file is known (a .py named in the clause, or the only .py in the request);
    otherwise into `suggested_checks` with a `<module.py>` placeholder and a question for the agent."""
    py_files = sorted({f.group(0) for f in FILE_RE.finditer(text) if f.group(0).endswith(".py")})
    spans, cursor = [], 0
    for r in reqs:
        start = text.find(r["text"], cursor)
        start = text.find(r["text"]) if start < 0 else start
        spans.append((start, start + len(r["text"])) if start >= 0 else (-1, -1))
        cursor = max(cursor, start + 1) if start >= 0 else cursor
    groups: dict[int, list] = {}
    for e in examples:
        owner = next((k for k, (a, b) in enumerate(spans) if a <= e["pos"] < b), 0)
        groups.setdefault(owner, []).append(e)
    for k, mine in groups.items():
        r = reqs[k]
        clause_py = [f.group(0) for f in FILE_RE.finditer(r["text"]) if f.group(0).endswith(".py")]
        path = clause_py[0] if clause_py else py_files[0] if len(py_files) == 1 else None
        if path:
            r["checks"].extend(_examples_checks(mine, path))
        else:
            r["suggested_checks"].extend(_examples_checks(mine, "<module.py>"))
            ambiguities.append({"requirement": r["id"], "terms": [],
                                "question": "Which .py file defines " + ", ".join(sorted({e["function"] for e in mine}))
                                            + "? It is needed to run the acceptance examples."})


# reported speech: who said it + a quoted passage (not "pediu"/"asked": a quoted request is still the request)
REPORTED = re.compile(r"\b(?:relatou|reportou|reclamou|escreveu|contou|reported|complained|wrote)\s*:?\s*"
                      r"(?:\"[^\"]{20,}\"|“[^”]{20,}”|'[^'\n]{40,}')", re.I | re.S)

EXISTING_TESTS = re.compile(
    r"\b(?:(?:os|the|all|todos os)\s+)?(?:testes|tests|suite|suite de testes|test suite)\s+(?:existentes|antigos|atuais|"
    r"existing|current|old|que ja existem)\b.{0,40}\b(?:continu|passa|pass|quebr|break|keep|still)"
    r"|\b(?:existing|current) tests?\b.{0,40}\b(?:pass|break|keep|still)"
    r"|\bnao (?:quebre|quebrar|pode quebrar) (?:os |nenhum )?testes?\b|\bdon'?t break (?:the |any )?tests?\b")

ITEM_RE = re.compile(r"^\s*([-*•]|\d{1,2}[.)])\s+")


def _clauses(text: str) -> list[tuple[str, bool, int | None]]:
    """Requirement candidates. A list item ("- x", "3. x") is one requirement, kept whole: its ";" and inner
    sentences belong to the same rule. Prose is split into sentences and ";" parts."""
    # an inline numbered list ("Regras: 1. a. 2. b") becomes one item per line; "1.500,00" is never split
    text = re.sub(r"(?<=[:.!?;])\s+(\d{1,2})[.)]\s+(?=\S)", r"\n\1. ", text)
    parts = []
    for line in re.split(r"\n+", text):
        m = ITEM_RE.match(line)
        item = m is not None
        num = int(m.group(1).rstrip(".)")) if m and m.group(1)[0].isdigit() else None
        line = ITEM_RE.sub("", line).strip()
        if not line:
            continue
        if item:
            if len(line.strip(" .;")) >= 6:
                parts.append((line.strip(" ;").rstrip("."), True, num))
            continue
        for s in re.split(r";\s*|(?<=[.!?])(?<!\.\.\.)\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9])", line):
            s = s.strip(" .;")
            # a short heading that only introduces a list ("Regras:") is not a requirement
            if len(s) >= 6 and not (s.endswith(":") and len(s.split()) <= 4):
                parts.append((s, False, None))
    return parts


def _suggest_checks(text: str, category: str) -> list[dict]:
    t = strip_accents(text.lower())
    out = []
    for f in [m.group(0) for m in FILE_RE.finditer(text)][:2]:
        if f.endswith(".py"):
            out.append({"verifier": "code", "type": "python_syntax", "args": {"paths": [f]}})
        elif f.endswith(".json"):
            out.append({"verifier": "document", "type": "json", "args": {"path": f, "required_keys": []}})
        elif f.endswith(".md"):
            out.append({"verifier": "document", "type": "no_placeholders", "args": {"path": f}})
    if category == "software" or re.search(r"\btest|\bteste|\bbug|corrig|fix", t):
        out.append({"verifier": "code", "type": "pytest", "args": {"args": ["tests"], "min_tests": 1},
                    "_note": "behaviour must be proven by executed tests, not by file existence"})
    if category == "calculation":
        out.append({"verifier": "calc", "type": "expression",
                    "args": {"expr": "<independent formula>", "claim_file": "<output file>", "claim_regex": "<regex with 1 group>"}})
    if category == "research":
        out.append({"verifier": "research", "type": "claims_file", "args": {"document": "<output.md>", "sources": ["<local source>"]}})
        out.append({"verifier": "research", "type": "citations", "args": {"document": "<output.md>"}})
    if category in ("document", "content"):
        out.append({"verifier": "document", "type": "sections", "args": {"path": "<output.md>", "required": []}})
    if category == "skill":
        out.append({"verifier": "skill", "type": "skill", "args": {"path": "<skill folder>"}})
    if category == "security" or re.search(r"secret|segredo|credenc|token|senha|password", t):
        out.append({"verifier": "security", "type": "secrets", "args": {"paths": ["**/*"]}})
    return out


EXAMPLE_HINT = re.compile(r"->|→|=>|==|\bretorna|\breturns?\b|\bdevolve")


def _renumber(reqs: list, ambiguities: list) -> None:
    """The user's rule 3 is R3: a numbered list keeps its numbers, other sentences follow after the last one.
    Agents and users refer to "rule 3"; an offset (the intro sentence taking R1) caused wrong test names."""
    nums = [r["_num"] for r in reqs if r.get("_num") is not None]
    if not nums or len(set(nums)) != len(nums):
        ren = {}
        for i, r in enumerate(reqs, 1):  # no numbered list: plain R1..Rn, without gaps left by dropped sentences
            r.pop("_num", None)
            ren[r["id"]] = f"R{i}"
            r["id"] = f"R{i}"
        for a in ambiguities:
            if a.get("requirement") in ren:
                a["requirement"] = ren[a["requirement"]]
        return
    nxt = max(nums) + 1
    ren = {}
    for r in reqs:
        n = r.pop("_num", None)
        if n is None:
            n, nxt = nxt, nxt + 1
        ren[r["id"]] = f"R{n}"
    for r in reqs:
        r["id"] = ren[r["id"]]
    reqs.sort(key=lambda r: int(r["id"][1:]))
    for a in ambiguities:
        if a.get("requirement") in ren:
            a["requirement"] = ren[a["requirement"]]


def analyze(text: str) -> dict:
    cls = classify(text)
    category = cls["category"]
    reqs, ambiguities, context = [], [], []
    plain = strip_accents(text.lower())
    for i, (clause, item, num) in enumerate(_clauses(text), 1):
        c = strip_accents(clause.lower())
        is_opt = re.search(strip_accents(OPTIONAL), re.sub(OPTIONAL_THING, "", c)) is not None
        is_mand = re.search(strip_accents(MANDATORY), c) is not None
        if not item and not is_mand and (ASIDE.match(c) or (TITLE.match(c) and not TITLE_NOT.search(c.split(" ", 2)[-1]))):
            context.append(clause)  # shown by `init`, never dropped in silence; it also stays in "task"
            continue
        if i == 1 and not item and not is_mand and FIRST_LINE.match(c) and re.match(r"[^\n]+\n\s*\n\s*\S", text.strip()) \
                and not re.search(r"\b(que|quando|se|when|if|that|which)\b", c):
            context.append(clause)
            continue
        if not item and not is_mand and NARRATIVE.match(c):
            context.append(clause)
            continue
        has_action = re.search(strip_accents(ACTION), c) is not None
        # a clause with no verb we know is still kept when it states something checkable (a number, a file, a
        # quoted value, "=" or a column list): dropping it would silently lose a requirement
        constraint = bool(NUM_RE.search(c) or FILE_RE.search(clause) or re.search(r"`[^`]+`|\"[^\"]+\"|=|:", clause))
        if not (item or has_action or is_mand or is_opt or constraint):  # a list item is always a rule
            continue
        vague = sorted({v for v in VAGUE if re.search(r"(?<![\w-])" + re.escape(v) + r"s?(?![\w-])", c)})
        if SYMPTOM.search(c):  # "wrong in some cases" describes the bug; "support some formats" is a vague request
            vague = [v for v in vague if v not in QUANTITY]
        measurable = bool(NUM_RE.search(c) or FILE_RE.search(clause) or re.search(r"`[^`]+`|\"[^\"]+\"", clause))
        req = {"id": f"R{len(reqs) + 1}", "text": clause, "mandatory": not is_opt or is_mand,
               "measurable": measurable, "vague_terms": vague,
               "checks": [], "suggested_checks": _suggest_checks(clause, category), "_num": num}
        reqs.append(req)
        if vague:
            ambiguities.append({"requirement": req["id"], "terms": vague,
                                "question": f"Define a measurable criterion for {', '.join(vague)} in: \"{clause[:80]}\""})
        # "how will this be checked?" is answered by the agent's tests (test_r<N>_*), not by the user: no question
    # the sentence that introduces a numbered list ("Na loja, implemente cupons. Regras: 1. ...") restates the task;
    # as a requirement it was either a duplicate or uncheckable, and agents deleted it. It stays in "task".
    items = [r for r in reqs if r.get("_num") is not None]
    if len(items) >= 3:
        first = reqs.index(items[0])
        keep = [r for r in reqs[:first] if r.get("checks") or EXAMPLE_HINT.search(r["text"]) or FILE_RE.search(r["text"])]
        dropped = {r["id"] for r in reqs[:first] if r not in keep}
        reqs[:first] = keep
        ambiguities[:] = [a for a in ambiguities if a.get("requirement") not in dropped]
    # a quoted bug report ("Um usuário relatou: \"...\"") describes the symptom; the instruction is outside the quote.
    # Its sentences are context, not requirements, as long as something outside the quote is left to prove.
    spans = [(max(text.rfind("\n", 0, m.start()), text.rfind(". ", 0, m.start())) + 1, m.end())
             for m in REPORTED.finditer(text)]
    if spans:
        def _inside(r):
            at = text.find(r["text"])
            for a, b in spans:
                if at >= 0 and a <= at < b:
                    rest = text[b:at + len(r["text"])].strip(" \t\n\"'”.")
                    if len(rest) > 10:  # "...quote." Corrija X  -> the part after the quote is the requirement
                        r["text"] = rest
                        return False
                    return True
            return False
        outside = [r for r in reqs if not _inside(r)]
        if outside and len(outside) < len(reqs):
            gone = {r["id"] for r in reqs if r not in outside}
            reqs[:] = outside
            ambiguities[:] = [a for a in ambiguities if a.get("requirement") not in gone]
    _renumber(reqs, ambiguities)
    if not reqs:
        reqs.append({"id": "R1", "text": text.strip()[:300], "mandatory": True, "measurable": False,
                     "vague_terms": [], "checks": [], "suggested_checks": _suggest_checks(text, category)})
        ambiguities.append({"requirement": "R1", "terms": [], "question": "The request has no explicit, checkable requirement: what does 'done' mean?"})
    # acceptance examples written in the request become `code.examples` drafts (tests the agent cannot weaken)
    examples = extract_examples(text)
    if examples:
        _attach_examples(text, reqs, examples, ambiguities)
    # "the existing tests must keep passing" is proved by the regression run itself (`code.suite`): no second run
    for r in reqs:
        if EXISTING_TESTS.search(strip_accents(r["text"].lower())) and not r["checks"]:
            r["checks"].append({"verifier": "code", "type": "suite", "args": {}, "drafted_by": "init"})
            r["preserve"] = True
    if category in ("software", "automation", "skill", "security"):  # each case the request names needs its own test
        for r in reqs:
            named = cases.extract(r["text"])
            if named and not r["checks"]:
                r["cases"] = named
    questions = [q for rx, q in CATEGORY_QUESTIONS.get(category, []) if not re.search(rx, plain)
                 and (q not in WHEN or re.search(WHEN[q], plain))]
    tri = triage(text, category, len(reqs))
    profile = PROFILES.get(category, PROFILES["general"])
    return {
        "category": category, "classification": cls, "triage": tri,
        "requirements": reqs, "ambiguities": ambiguities, "missing_information": questions, "context": context,
        "examples": [{k: v for k, v in e.items() if k != "pos"} for e in examples],
        "recommended_verifiers": profile["verifiers"], "verification_limits": profile["limits"],
        "contract_draft": {"schema": SCHEMA, "task": text.strip(), "category": category,
                           "requirements": [{k: r[k] for k in ("id", "text", "mandatory", "checks", "preserve", "cases") if k in r}
                                            for r in reqs],
                           "claims": {}},
    }

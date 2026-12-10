"""Requirement Intelligence: turn a natural-language request into a draft contract.

Deterministic and cheap on purpose. It does NOT pretend to understand the request; it surfaces
structure (clauses, modality, numbers, files), ambiguity and missing information so the agent can
write precise, checkable requirements — and ask the user when something is genuinely unclear.
"""
from __future__ import annotations

import re

from .classifier import PROFILES, classify, triage
from .contract import SCHEMA
from .util import strip_accents

MANDATORY = r"\b(must|shall|required?|need(s|ed)? to|have to|has to|never|always|deve(m|r[aá])?|precisa(m)?|" \
            r"obrigat[oó]ri[oa]|necess[aá]ri[oa]|n[aã]o pode(m)?|nunca|sempre|tem que|garanta|garantir)\b"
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
FILE_RE = re.compile(r"[\w./\\-]+\.(?:py|js|ts|tsx|jsx|json|ya?ml|md|txt|csv|html|css|go|rs|java|rb|sh|ps1|sql|toml|ini|xlsx|docx|pdf)\b")
NUM_RE = re.compile(r"\d+([.,]\d+)?\s*(%|ms|s|seg|min|h|kb|mb|gb|x|vezes|times|words|palavras|linhas|lines|r\$|usd)?", re.I)

CATEGORY_QUESTIONS = {
    "software": [(r"\btest|\bteste", "How should correctness be checked (test command / expected behaviour)?"),
                 (FILE_RE.pattern, "Which files or modules are in scope?")],
    "calculation": [(r"arredond|round|decima|casas", "What rounding/precision is expected?"),
                    (r"m[eê]s|mensal|monthly|ano|anual|year|period|per[ií]odo", "What period does the rate refer to (monthly/yearly)?")],
    "research": [(r"fonte|source|cit", "Which sources are acceptable, and must claims be cited?"),
                 (r"\b(19|20)\d\d\b|recente|recent|atual|current", "What time range must the information cover?")],
    "document": [(r"se[cç][aã]o|section|t[oó]pico|estrutura|structure", "Which sections/structure must the document have?"),
                 (r"palavras|words|p[aá]ginas|pages|tamanho|length", "Is there a length limit?")],
    "content": [(r"tom|tone|p[uú]blico|audience", "Who is the audience and what tone is expected?")],
    "automation": [(r"agenda|schedule|cron|trigger|gatilho", "What triggers the automation and what is the expected output?")],
}


def _clauses(text: str) -> list[str]:
    parts = []
    for line in re.split(r"\n+", text):
        line = re.sub(r"^\s*([-*•]|\d+[.)])\s*", "", line).strip()
        if not line:
            continue
        for s in re.split(r";\s*|(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9])", line):
            s = s.strip(" .;")
            if len(s) >= 6:
                parts.append(s)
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


def analyze(text: str) -> dict:
    cls = classify(text)
    category = cls["category"]
    reqs, ambiguities = [], []
    plain = strip_accents(text.lower())
    for i, clause in enumerate(_clauses(text), 1):
        c = strip_accents(clause.lower())
        is_opt = re.search(strip_accents(OPTIONAL), c) is not None
        is_mand = re.search(strip_accents(MANDATORY), c) is not None
        has_action = re.search(strip_accents(ACTION), c) is not None
        if not (has_action or is_mand or is_opt):
            continue
        vague = sorted({v for v in VAGUE if re.search(r"(?<![\w-])" + re.escape(v) + r"s?(?![\w-])", c)})
        measurable = bool(NUM_RE.search(c) or FILE_RE.search(clause) or re.search(r"`[^`]+`|\"[^\"]+\"", clause))
        req = {"id": f"R{len(reqs) + 1}", "text": clause, "mandatory": not is_opt or is_mand,
               "measurable": measurable, "vague_terms": vague,
               "checks": [], "suggested_checks": _suggest_checks(clause, category)}
        reqs.append(req)
        if vague:
            ambiguities.append({"requirement": req["id"], "terms": vague,
                                "question": f"Define a measurable criterion for {', '.join(vague)} in: \"{clause[:80]}\""})
        elif not measurable:
            ambiguities.append({"requirement": req["id"], "terms": [],
                                "question": f"How will \"{clause[:80]}\" be checked objectively?"})
    if not reqs:
        reqs.append({"id": "R1", "text": text.strip()[:300], "mandatory": True, "measurable": False,
                     "vague_terms": [], "checks": [], "suggested_checks": _suggest_checks(text, category)})
        ambiguities.append({"requirement": "R1", "terms": [], "question": "The request has no explicit, checkable requirement: what does 'done' mean?"})
    questions = [q for rx, q in CATEGORY_QUESTIONS.get(category, []) if not re.search(rx, plain)]
    tri = triage(text, category, len(reqs))
    profile = PROFILES.get(category, PROFILES["general"])
    return {
        "category": category, "classification": cls, "triage": tri,
        "requirements": reqs, "ambiguities": ambiguities, "missing_information": questions,
        "recommended_verifiers": profile["verifiers"], "verification_limits": profile["limits"],
        "contract_draft": {"schema": SCHEMA, "task": text.strip(), "category": category,
                           "requirements": [{k: r[k] for k in ("id", "text", "mandatory", "checks")} for r in reqs],
                           "claims": {"files_modified": [], "tests_passed": False, "statements": []}},
    }

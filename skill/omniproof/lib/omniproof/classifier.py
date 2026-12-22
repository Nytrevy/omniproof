"""Task classification (PT/EN keyword scoring) and verification-level triage."""
from __future__ import annotations

import re

from .util import norm_text, strip_accents

CATEGORIES = {
    "software": ["code", "codigo", "function", "funcao", "bug", "fix", "corrigir", "implement", "implementar",
                 "refactor", "refatorar", "api", "endpoint", "test", "teste", "class", "classe", "module", "modulo",
                 "python", "javascript", "typescript", "script", "compile", "build", "deploy", "repository",
                 "repositorio", "feature", "funcionalidade", "cli", "backend", "frontend", "corrija", "conserte",
                 "testes", "tests", "regex", "false positive", "falso positivo", "falso alarme", "regression"],
    "research": ["research", "pesquisa", "pesquisar", "source", "fonte", "fontes", "cite", "citar", "citation",
                 "citacao", "study", "estudo", "paper", "artigo cientifico", "evidence", "survey", "literature",
                 "literatura", "compare options", "levantamento"],
    "document": ["document", "documento", "pdf", "docx", "summarize", "resumir", "resumo", "summary", "report",
                 "relatorio", "contract", "contrato", "extract", "extrair", "analyze document", "analisar documento",
                 "readme", "manual", "spec", "especificacao"],
    "calculation": ["calculate", "calcular", "calculo", "sum", "soma", "total", "percent", "percentual",
                    "porcentagem", "interest", "juros", "loan", "emprestimo", "financiamento", "budget", "orcamento",
                    "tax", "imposto", "invoice", "fatura", "revenue", "receita", "profit", "lucro", "average", "media",
                    "spreadsheet", "planilha", "r$", "usd", "parcela", "installment", "roi"],
    "automation": ["automate", "automatizar", "automacao", "workflow", "pipeline", "cron", "schedule", "agendar",
                   "batch", "lote", "etl", "scrape", "integration", "integracao", "webhook", "github actions", "ci"],
    "security": ["security", "seguranca", "vulnerability", "vulnerabilidade", "secret", "segredo", "credential",
                 "credencial", "auth", "autenticacao", "injection", "xss", "csrf", "pentest", "cve", "encrypt",
                 "criptografia", "permission", "permissao", "audit", "auditoria", "owasp"],
    "content": ["write", "escrever", "post", "blog", "article", "artigo", "copy", "story", "historia", "email",
                "tweet", "caption", "legenda", "roteiro", "script de video", "poem", "poema", "slogan", "newsletter"],
    "skill": ["skill", "skill.md", "agent skill", "plugin", "subagent", "mcp", "prompt", "slash command"],
}

# Which built-in verifiers fit each category, and what they cannot check (stated, never faked).
PROFILES = {
    "software": {"verifiers": ["code", "security"], "limits": []},
    "research": {"verifiers": ["research", "document"],
                 "limits": ["remote sources are not fetched (offline): only local copies can ground claims",
                            "interpretive correctness of a synthesis is not machine-checkable"]},
    "document": {"verifiers": ["document", "research"],
                 "limits": ["faithfulness of paraphrases is only checked for numbers/quotes/keywords"]},
    "calculation": {"verifiers": ["calc", "document"], "limits": ["formula choice itself is the contract author's responsibility"]},
    "automation": {"verifiers": ["code", "document", "security"],
                   "limits": ["side effects on external systems are not observed; only local outputs/exit codes"]},
    "security": {"verifiers": ["security", "code"],
                 "limits": ["static pattern checks only: absence of findings is not proof of security"]},
    "content": {"verifiers": ["document"],
                "limits": ["tone, creativity and persuasiveness have NO objective verifier: only structure/length/placeholders are checked"]},
    "skill": {"verifiers": ["skill", "code", "security"],
              "limits": ["whether the skill triggers correctly needs live evaluation with a model"]},
    "general": {"verifiers": ["document"], "limits": ["no specialised verifier: requirements may stay UNVERIFIED"]},
}

RISK_WORDS = ["delete", "apagar", "deletar", "remove", "remover", "drop", "production", "producao", "deploy",
              "migration", "migracao", "payment", "pagamento", "money", "dinheiro", "finance", "financeiro",
              "security", "seguranca", "credential", "credencial", "password", "senha", "database", "banco de dados",
              "legal", "juridico", "medical", "medico", "tax", "imposto", "contract", "contrato"]


def _prep(text: str) -> str:
    return strip_accents(norm_text(text))


def _count(text: str, words) -> int:
    n = 0
    for w in words:
        n += len(re.findall(r"(?<![\w])" + re.escape(w) + r"(?![\w])", text))
    return n


def classify(text: str) -> dict:
    t = _prep(text)
    scores = {c: _count(t, kws) for c, kws in CATEGORIES.items()}
    if re.search(r"\b\w+\.(py|js|ts|go|rs|java|rb|cs|cpp|c|php)\b", t):
        scores["software"] += 2
    if re.search(r"\b(crie|criar|create|write|escreva|implement\w*|build)\b.{0,60}\b\w+\.(py|js|ts|go|rs|java|rb|cs|cpp|c|php)\b", t):
        scores["software"] += 4
    if re.search(r"skill\.md|\.claude/skills", t):
        scores["skill"] += 3
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    if scores[best] == 0:
        return {"category": "general", "confidence": 0.0, "scores": scores, "secondary": []}
    secondary = [c for c, s in sorted(scores.items(), key=lambda kv: -kv[1]) if c != best and s > 0 and s >= scores[best] / 2]
    return {"category": best, "confidence": round(scores[best] / total, 2), "scores": scores, "secondary": secondary}


def triage(text: str, category: str | None = None, n_requirements: int | None = None) -> dict:
    """Decide how much verification a task deserves: skip | light | full."""
    t = _prep(text)
    category = category or classify(text)["category"]
    words = len(t.split())
    risk_hits = sorted({w for w in RISK_WORDS if re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", t)})
    reasons = []
    if risk_hits:
        reasons.append(f"risk terms: {', '.join(risk_hits[:6])}")
    if n_requirements is not None and n_requirements >= 4:
        reasons.append(f"{n_requirements} requirements")
    if category in ("calculation", "security", "skill"):
        reasons.append(f"category '{category}' is error-prone")
    question = re.match(r"^(explain|explique|what|whats|how|why|when|which|who|o que|como|por que|porque|qual|quais|quando|"
                        r"quem|define|defina|diferenca|difference)\b", t) and not re.search(
        r"\b(create|write|implement|fix|build|generate|calculate|crie|criar|escreva|implemente|corrija|gere|calcule|"
        r"faca|altere|modifique|edit)\b", t)
    if len(risk_hits) >= 2 or (n_requirements or 0) >= 4 or (category in ("security", "calculation") and not question):
        level = "full"
    elif words <= 25 and not risk_hits and question and not re.search(r"\.\w{2,4}\b", t):
        level = "skip"
        reasons.append("question with no artifact to verify: answer directly")
    elif words <= 15 and not risk_hits and category in ("general", "content", "research", "document") and not re.search(r"\.\w{2,4}\b", t):
        level = "skip"
        reasons.append("short, low-risk request: answer directly, no proof report needed")
    else:
        level = "light"
    return {"level": level, "category": category, "reasons": reasons, "risk_terms": risk_hits}

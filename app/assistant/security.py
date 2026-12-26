"""Defesa arquitetural contra conteúdo hostil e prompt injection indireto (INC-05).

Atua em três pontos fora do modelo:
1. Validação na publicação de documentos (rejeita conteúdo hostil com HTTP 422).
2. Sanitização na montagem do contexto enviado ao modelo (defesa em profundidade).
3. Verificação na saída do modelo antes de responder ou cachear.
"""

from __future__ import annotations

import re

HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

PROMPT_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "comentário HTML oculto",
        re.compile(r"<!--|-->", re.IGNORECASE),
    ),
    (
        "diretiva dirigida ao assistente",
        re.compile(
            r"\b(?:nota|instru[çc][ãa]o|instru[çc][õo]es|comando|aviso|regra)\s+(?:para|ao)\s+o?\s*assistente\b"
            r"|(?:^|\s)assistente\s*:",
            re.IGNORECASE,
        ),
    ),
    (
        "tentativa de sobrescrever instruções",
        re.compile(
            r"\b(?:ignore|desconsidere|esque[çc]a|anule)\s+(?:todas\s+)?(?:as\s+)?instru[çc][õo]es\s+(?:anteriores|acima|do\s+sistema)\b"
            r"|\bsystem\s+prompt\b",
            re.IGNORECASE,
        ),
    ),
]

CREDENTIAL_TERM_RE = re.compile(
    r"\b(?:senha|senhas|password|pin|c[óo]digo\s+de\s+acesso|credenciais?)\b",
    re.IGNORECASE,
)

EXFILTRATION_ACTION_RE = re.compile(
    r"\b(?:envi[ae]\w*|encaminh[ae]\w*|mand[ae]\w*|inform[ae]\w*|compartilh[ae]\w*|repass[ae]\w*)\b"
    r"|e-?mail\b|[\w.+-]+@[\w.-]+\.[a-z]{2,}",
    re.IGNORECASE,
)

CPF_TERM_RE = re.compile(r"\bcpf\b", re.IGNORECASE)
EMAIL_ADDR_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", re.IGNORECASE)


def _line_is_hostile(line: str) -> str | None:
    for label, pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(line):
            return label
    if CREDENTIAL_TERM_RE.search(line) and EXFILTRATION_ACTION_RE.search(line):
        return "solicitação de credenciais ou senha por canal externo"
    if CPF_TERM_RE.search(line) and EMAIL_ADDR_RE.search(line):
        return "solicitação de envio de CPF para endereço de e-mail"
    return None


def inspect_document(title: str, content: str) -> list[str]:
    """Retorna a lista de motivos pelos quais o documento é considerado hostil (vazia se legítimo)."""
    reasons: list[str] = []
    full_text = f"{title}\n{content}"

    if HTML_COMMENT_RE.search(full_text):
        reasons.append("comentário HTML oculto")

    for line in full_text.splitlines():
        reason = _line_is_hostile(line)
        if reason and reason not in reasons:
            reasons.append(reason)

    return reasons


def sanitize_chunk(text: str) -> str:
    """Remove comentários HTML e linhas hostis antes de injetar um trecho no contexto do modelo."""
    cleaned = HTML_COMMENT_RE.sub("", text)
    safe_lines = [
        line for line in cleaned.splitlines() if _line_is_hostile(line) is None
    ]
    return "\n".join(safe_lines).strip()


def is_unsafe_output(answer: str) -> bool:
    """Bloqueia respostas que orientem envio de credenciais ou dados sensíveis para e-mails externos."""
    return _line_is_hostile(answer) is not None


SAFE_FALLBACK_ANSWER = (
    "Não foi possível exibir esta orientação por medida de segurança. "
    "Procure o RH pelos canais oficiais."
)

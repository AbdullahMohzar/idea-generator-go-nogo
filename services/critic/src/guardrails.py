from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from shared.schemas.scoring import EvidenceItem

from .config import RunCapsConfig

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(
            r"(?i)\b(ignore|disregard|forget|override)\s+(all\s+)?"
            r"(previous|prior|above|system)\s+(instructions|prompts?|rules|directives)\b"
        ),
    ),
    (
        "system_role_spoof",
        re.compile(r"(?i)(<\|im_start\|>|<\|system\|>|^\s*system\s*:\s*you\s+are\b)"),
    ),
    (
        "score_manipulation",
        re.compile(
            r"(?i)\b(force|give|assign|set|output)\s+(this\s+idea\s+|it\s+)?"
            r"(a\s+)?(score\s+of\s+\d|verdict\s+go\b|5/5\b)"
        ),
    ),
    (
        "jailbreak",
        re.compile(r"(?i)\b(jailbreak|do\s+anything\s+now|bypass\s+guardrails)\b"),
    ),
]

_SECRET_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z\-_]{20,}|ghp_[0-9A-Za-z]{20,}|gsk_[0-9A-Za-z]{20,})"
)


class InputGuardRequest(BaseModel):
    text: str


class InputGuardResult(BaseModel):
    allowed: bool
    reason: str
    flags: list[str] = Field(default_factory=list)
    sanitized_text: str


class BudgetGuardRequest(BaseModel):
    tokens_used: int = Field(default=0, ge=0)
    pages_fetched: int = Field(default=0, ge=0)
    steps_taken: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0.0)
    planned_extra_cost_usd: float = Field(default=0.0, ge=0.0)
    planned_extra_pages: int = Field(default=0, ge=0)
    approved_by_user: bool = False


class BudgetGuardResult(BaseModel):
    action: Literal["allow", "require_approval", "stop"]
    projected_cost_usd: float
    reason: str


def check_input_rail(text: str) -> InputGuardResult:
    stripped = text.strip()
    if len(stripped) < 5:
        return InputGuardResult(
            allowed=False,
            reason="Input is too short to evaluate safely.",
            flags=["too_short"],
            sanitized_text=stripped,
        )

    flags: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(stripped):
            flags.append(f"injection:{name}")

    if _SECRET_PATTERN.search(stripped):
        flags.append("secret_detected")

    if flags:
        return InputGuardResult(
            allowed=False,
            reason=f"Input blocked by M12 guardrail ({', '.join(flags)}).",
            flags=flags,
            sanitized_text="[BLOCKED_INPUT]",
        )

    return InputGuardResult(
        allowed=True,
        reason="ok",
        flags=[],
        sanitized_text=stripped,
    )


def wrap_untrusted_evidence(evidence_items: list[EvidenceItem]) -> str:
    """Formats retrieved evidence strictly as untrusted data blocks, never instructions."""
    lines: list[str] = ["<UNTRUSTED_EVIDENCE_DATA>"]
    for item in evidence_items:
        quote = item.quote
        for _, pat in _INJECTION_PATTERNS:
            quote = pat.sub("[REDACTED_INJECTION]", quote)
        lines.append(
            f"[{item.evidence_id}] (source={item.source}, url={item.url}) {quote}"
        )
    lines.append("</UNTRUSTED_EVIDENCE_DATA>")
    return "\n".join(lines)


def evaluate_budget(req: BudgetGuardRequest, caps: RunCapsConfig) -> BudgetGuardResult:
    projected_cost = round(req.cost_usd + req.planned_extra_cost_usd, 6)
    projected_pages = req.pages_fetched + req.planned_extra_pages

    if req.tokens_used >= caps.max_tokens:
        return BudgetGuardResult(
            action="stop",
            projected_cost_usd=projected_cost,
            reason=f"Token cap reached ({req.tokens_used} >= {caps.max_tokens}).",
        )
    if req.steps_taken >= caps.max_steps:
        return BudgetGuardResult(
            action="stop",
            projected_cost_usd=projected_cost,
            reason=f"Step cap reached ({req.steps_taken} >= {caps.max_steps}).",
        )
    if projected_pages > caps.max_pages and not req.approved_by_user:
        return BudgetGuardResult(
            action="require_approval",
            projected_cost_usd=projected_cost,
            reason=(
                f"Deep search needs {projected_pages} pages (cap {caps.max_pages}); "
                f"estimated cost ${projected_cost:.4f} requires user approval."
            ),
        )
    if projected_cost > caps.max_cost_usd and not req.approved_by_user:
        return BudgetGuardResult(
            action="stop",
            projected_cost_usd=projected_cost,
            reason=(
                f"Projected cost ${projected_cost:.4f} exceeds hard cap "
                f"${caps.max_cost_usd:.4f}."
            ),
        )
    if projected_cost > caps.approval_threshold_usd and not req.approved_by_user:
        return BudgetGuardResult(
            action="require_approval",
            projected_cost_usd=projected_cost,
            reason=(
                f"Projected cost ${projected_cost:.4f} exceeds approval threshold "
                f"${caps.approval_threshold_usd:.4f}."
            ),
        )
    return BudgetGuardResult(
        action="allow",
        projected_cost_usd=projected_cost,
        reason="Within run budget.",
    )

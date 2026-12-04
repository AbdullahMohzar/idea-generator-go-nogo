from __future__ import annotations

import os
import re
from collections.abc import Awaitable, Callable

import httpx

from shared.schemas.critic import (
    ClaimVerdict,
    CriticCheckRequest,
    CriticCheckResponse,
)
from shared.schemas.scoring import EvidenceItem

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "are",
    "was",
    "were",
    "have",
    "has",
    "had",
    "not",
    "but",
    "into",
    "onto",
    "their",
    "there",
    "they",
    "you",
    "your",
    "our",
    "can",
    "will",
    "use",
    "using",
    "used",
    "more",
    "than",
    "also",
    "very",
    "same",
    "already",
    "exists",
    "existing",
    "tool",
    "app",
    "idea",
    "product",
}

EvidenceLookup = Callable[[str], Awaitable[EvidenceItem | None]]


def _content_tokens(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS}


async def default_kb_lookup(evidence_id: str) -> EvidenceItem | None:
    kb_url = os.getenv("KB_URL", "").strip()
    if not kb_url:
        return None
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{kb_url.rstrip('/')}/evidence",
                params={"evidence_id": evidence_id},
            )
            if resp.status_code == 200:
                return EvidenceItem.model_validate(resp.json())
    except Exception:
        return None
    return None


async def verify_claims(
    request: CriticCheckRequest,
    *,
    evidence_lookup: EvidenceLookup | None = None,
) -> CriticCheckResponse:
    """Checks every claim against cited evidence_ids; drops unsupported or ungrounded claims."""
    evidence_map: dict[str, EvidenceItem] = {
        item.evidence_id: item for item in request.evidence_items
    }
    lookup = evidence_lookup or default_kb_lookup

    results: list[ClaimVerdict] = []
    for claim in request.claims:
        if not claim.evidence_ids:
            results.append(
                ClaimVerdict(
                    claim_id=claim.claim_id,
                    supported=False,
                    verified_evidence_ids=[],
                    reason="Rejected: claim cites no evidence_ids.",
                )
            )
            continue

        found_items: list[EvidenceItem] = []
        missing_ids: list[str] = []
        for eid in claim.evidence_ids:
            ev = evidence_map.get(eid)
            if ev is None:
                ev = await lookup(eid)
                if ev is not None:
                    evidence_map[eid] = ev
            if ev is not None:
                found_items.append(ev)
            else:
                missing_ids.append(eid)

        if not found_items:
            results.append(
                ClaimVerdict(
                    claim_id=claim.claim_id,
                    supported=False,
                    verified_evidence_ids=[],
                    reason=f"Rejected: cited evidence_ids do not exist ({missing_ids}).",
                )
            )
            continue

        claim_tokens = _content_tokens(claim.text)
        verified_ids: list[str] = []
        for ev in found_items:
            ev_tokens = _content_tokens(f"{ev.quote} {ev.source}")
            if not claim_tokens or len(claim_tokens & ev_tokens) >= 1:
                verified_ids.append(ev.evidence_id)

        if not verified_ids:
            results.append(
                ClaimVerdict(
                    claim_id=claim.claim_id,
                    supported=False,
                    verified_evidence_ids=[],
                    reason="Rejected: cited evidence quote does not support claim terms.",
                )
            )
            continue

        results.append(
            ClaimVerdict(
                claim_id=claim.claim_id,
                supported=True,
                verified_evidence_ids=verified_ids,
                reason=f"Supported by {len(verified_ids)} verified evidence item(s).",
            )
        )

    return CriticCheckResponse(
        results=results,
        all_supported=all(r.supported for r in results) if results else True,
    )

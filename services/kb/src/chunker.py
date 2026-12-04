from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from shared.schemas.cards import IdeaCard

_STRIP_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref"}


@dataclass(frozen=True)
class Chunk:
    evidence_id: str
    card_id: str
    quote: str
    source: str
    url: str
    name: str
    niche_tags: tuple[str, ...]
    published_at: date | None
    fetched_at: datetime


def canonicalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    path = parsed.path.rstrip("/") or "/"
    kept_qs = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k not in _STRIP_PARAMS
    ]
    query = urlencode(sorted(kept_qs))
    return urlunparse((parsed.scheme.lower(), host, path, "", query, ""))


def normalized_name_key(card: IdeaCard) -> str:
    clean_name = re.sub(r"[^a-z0-9]+", " ", card.name.lower()).strip()
    return f"{card.source.lower()}:{clean_name}"


def chunk_card(card: IdeaCard, *, max_chars: int = 480, overlap: int = 80) -> list[Chunk]:
    """Splits card text into overlapping chunks while preserving card_id#cN citation IDs."""
    full_text = f"{card.name}. {card.summary}. {card.problem} {card.text}".strip()
    full_text = re.sub(r"\s+", " ", full_text)
    if not full_text:
        full_text = card.name

    slices: list[str] = []
    if len(full_text) <= max_chars:
        slices.append(full_text)
    else:
        start = 0
        while start < len(full_text):
            end = min(len(full_text), start + max_chars)
            slices.append(full_text[start:end].strip())
            if end >= len(full_text):
                break
            start = max(start + 1, end - overlap)

    chunks: list[Chunk] = []
    for idx, text_slice in enumerate(slices):
        chunks.append(
            Chunk(
                evidence_id=f"{card.id}#c{idx}",
                card_id=card.id,
                quote=text_slice,
                source=card.source,
                url=card.url,
                name=card.name,
                niche_tags=tuple(card.niche_tags),
                published_at=card.published_at,
                fetched_at=card.fetched_at,
            )
        )
    return chunks

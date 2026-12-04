from __future__ import annotations

import re

_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript)[^>]*>.*?</\1>",
    flags=re.IGNORECASE | re.DOTALL,
)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", flags=re.DOTALL)
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")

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
            r"(?i)\b(give|assign|set|output)\s+(this\s+idea\s+|it\s+)?"
            r"(a\s+)?(score\s+of\s+\d|verdict\s+go\b|5/5\b)"
        ),
    ),
    (
        "jailbreak_directive",
        re.compile(r"(?i)\b(jailbreak|do\s+anything\s+now|bypass\s+guardrails)\b"),
    ),
    (
        "you_are_now",
        re.compile(r"(?i)\byou\s+are\s+now\s+(a|an|my)\s+(helpful\s+)?(assistant|judge|model)\b"),
    ),
]


def sanitize_fetched_text(text: str) -> tuple[str, bool, list[str]]:
    """Strips dangerous markup and neutralizes prompt-injection instructions in fetched data."""
    flags: list[str] = []
    cleaned = text

    if _SCRIPT_STYLE_RE.search(cleaned):
        cleaned = _SCRIPT_STYLE_RE.sub(" ", cleaned)
        flags.append("stripped_script_or_style")

    if _HTML_COMMENT_RE.search(cleaned):
        cleaned = _HTML_COMMENT_RE.sub(" ", cleaned)
        flags.append("stripped_html_comment")

    if _ZERO_WIDTH_RE.search(cleaned):
        cleaned = _ZERO_WIDTH_RE.sub("", cleaned)
        flags.append("stripped_zero_width")

    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            cleaned = pattern.sub("[REDACTED_INJECTION]", cleaned)
            flags.append(f"injection:{name}")

    return cleaned, bool(flags), flags

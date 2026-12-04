from __future__ import annotations

import re

from shared.schemas.profile import ComputeTier, StudentProfile
from shared.schemas.scoring import EvidenceItem
from shared.schemas.verdict import GateInputs

_COMPLAINT_WORDS = ("slow", "manual", "broken", "pain", "frustrat", "missing", "drift", "hard")
_RISK_KEYWORDS: list[tuple[str, str]] = [
    ("unauthorized scraping", "Unauthorized web scraping / TOS violation"),
    ("scrape linkedin", "LinkedIn scraping violates platform TOS"),
    ("prescribe medication", "Unlicensed medical diagnosis/prescription safety risk"),
    ("medical diagnosis", "Regulated medical device / clinical safety risk"),
    ("bypass paywall", "Copyright / access-control circumvention risk"),
    ("hipaa", "Regulated HIPAA clinical PII compliance risk"),
]
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def estimate_build_hours(idea_text: str, profile: StudentProfile) -> float:
    low = idea_text.lower()
    hours = 45.0
    if any(w in low for w in ("kubernetes", "distributed", "multi-agent", "pipeline")):
        hours += 55.0
    if any(w in low for w in ("fine-tune", "training", "video", "realtime", "webrtc")):
        hours += 60.0
    if any(w in low for w in ("mobile", "ios", "android", "hardware", "robotics")):
        hours += 80.0
    if any(w in low for w in ("dashboard", "auth", "postgres", "rag")):
        hours += 30.0
    if any(w in low for w in ("cli", "linter", "script", "extension")):
        hours = max(25.0, hours - 15.0)
    # Skill familiarity reduces ramp-up hours slightly
    idea_toks = _tokens(idea_text)
    skill_toks = {s.lower() for s in profile.skills}
    if idea_toks & skill_toks:
        hours *= 0.9
    return round(hours, 1)


def compute_demand_features(evidence: list[EvidenceItem]) -> dict[str, float | int | str | bool]:
    unique_cards = {e.card_id for e in evidence}
    unique_platforms = {e.source.lower() for e in evidence}
    complaints = sum(
        1 for e in evidence if any(cw in e.quote.lower() for cw in _COMPLAINT_WORDS)
    )
    return {
        "n_sources": len(unique_cards),
        "n_platforms": len(unique_platforms),
        "complaint_count": complaints,
        "trend_growth": round(min(0.6, 0.08 * len(unique_cards)), 2),
    }


def compute_competition_features(
    idea_title: str,
    idea_text: str,
    evidence: list[EvidenceItem],
) -> tuple[dict[str, float | int | str | bool], str | None]:
    idea_toks = _tokens(f"{idea_title} {idea_text}")
    max_sim = 0.0
    duplicate_name: str | None = None
    direct_competitors = 0
    gap_count = 0

    for ev in evidence:
        ev_toks = _tokens(ev.quote)
        if idea_toks and ev_toks:
            jaccard = len(idea_toks & ev_toks) / max(1, len(idea_toks | ev_toks))
            if jaccard > max_sim:
                max_sim = jaccard
            if jaccard >= 0.45 or "exact clone" in ev.quote.lower():
                direct_competitors += 1
                if duplicate_name is None:
                    duplicate_name = ev.quote.split(".")[0][:80]
            elif jaccard >= 0.15:
                direct_competitors += 1

        if any(cw in ev.quote.lower() for cw in _COMPLAINT_WORDS):
            gap_count += 1

    return (
        {
            "direct_competitor_count": direct_competitors,
            "max_clone_similarity": round(max_sim, 3),
            "gap_evidence_count": gap_count,
            "unique_workflow_delta": 1 if gap_count > 0 else 0,
        },
        duplicate_name,
    )


def compute_feasibility_learning_features(
    idea_text: str,
    profile: StudentProfile,
    estimated_hours: float | None = None,
) -> tuple[dict[str, float | int | str | bool], float]:
    est = (
        estimated_hours
        if estimated_hours is not None
        else estimate_build_hours(idea_text, profile)
    )
    total_avail = max(1.0, profile.total_available_hours)
    util = round(est / total_avail, 3)

    idea_toks = _tokens(idea_text)
    skills = {s.lower() for s in profile.skills}
    overlap = round(len(idea_toks & skills) / max(1, len(skills)), 2) if skills else 0.5

    needs_gpu = any(w in idea_text.lower() for w in ("fine-tune", "train 70b", "cuda", "diffusion"))
    compute_ok = not (needs_gpu and profile.compute == ComputeTier.LAPTOP)

    target_skills = sum(
        1
        for kw in ("kubernetes", "rag", "docker", "postgres", "fastapi", "react", "ml", "agent")
        if kw in idea_text.lower()
    )
    return (
        {
            "estimated_hours": est,
            "student_total_hours": round(total_avail, 1),
            "hours_utilization_ratio": util,
            "skill_overlap_ratio": overlap,
            "compute_compatible": compute_ok,
            "target_skill_gain_count": target_skills,
            "architectural_depth_score": min(5.0, 2.0 + 0.6 * target_skills),
        },
        est,
    )


def compute_risk_features(
    idea_text: str,
    evidence: list[EvidenceItem],
) -> tuple[dict[str, float | int | str | bool], str | None]:
    combined = f"{idea_text} " + " ".join(e.quote for e in evidence)
    low = combined.lower()
    blocker: str | None = None
    flags = 0
    for kw, desc in _RISK_KEYWORDS:
        if kw in low:
            flags += 1
            if blocker is None:
                blocker = desc

    deps = sum(1 for kw in ("api", "github", "reddit", "openai", "gemini", "oauth") if kw in low)
    return (
        {
            "pii_or_compliance_flags": flags,
            "platform_dependency_count": deps,
            "official_api_available": True,
            "risk_blocker_detected": blocker is not None,
        },
        blocker,
    )


def build_gate_inputs(
    *,
    evidence: list[EvidenceItem],
    estimated_hours: float,
    risk_blocker: str | None,
    duplicate_product: str | None,
) -> GateInputs:
    return GateInputs(
        n_sources=len({e.card_id for e in evidence}),
        n_platforms=len({e.source.lower() for e in evidence}),
        estimated_hours=estimated_hours,
        risk_blocker=risk_blocker,
        duplicate_product=duplicate_product,
    )

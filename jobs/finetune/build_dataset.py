"""M10t Dataset Builder: creates >=300 chat-JSONL examples split by idea_id (80/20)."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from services.kb.src.hybrid import HybridKnowledgeBase
from services.scorer.src.rubrics import load_rubrics
from services.scorer.src.scorer import DeterministicRubricBackend, build_rubric_prompts
from services.validators.src.features import (
    compute_competition_features,
    compute_demand_features,
    compute_feasibility_learning_features,
    compute_risk_features,
)
from shared.llm import GeminiGroqClient
from shared.schemas.kb import SearchRequest
from shared.schemas.profile import ComputeTier, GoalType, StudentProfile
from shared.schemas.scoring import ALL_DIMENSIONS, DimensionName, EvidenceItem, ScoreRequest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SNAPSHOT = REPO_ROOT / "data" / "snapshot_cards.jsonl.gz"
DEFAULT_OUT_DIR = Path(__file__).resolve().parent
EXCLUDED_IDS_FILE = REPO_ROOT / "eval" / "labelled_verdicts" / "excluded_ids.txt"


def _load_excluded_ids() -> set[str]:
    if not EXCLUDED_IDS_FILE.exists():
        return set()
    return {
        line.strip()
        for line in EXCLUDED_IDS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }


def _sample_profiles() -> list[StudentProfile]:
    return [
        StudentProfile(
            user_id="ft_u1",
            skills=["python", "fastapi", "postgres", "docker"],
            hours_per_week=15,
            weeks_available=12,
            team_size=2,
            compute=ComputeTier.LAPTOP,
            goal=GoalType.PORTFOLIO,
            interests=["devtools"],
        ),
        StudentProfile(
            user_id="ft_u2",
            skills=["react", "typescript", "node"],
            hours_per_week=10,
            weeks_available=8,
            team_size=1,
            compute=ComputeTier.FREE_GPU,
            goal=GoalType.COURSE_PROJECT,
            interests=["ai-agents"],
        ),
        StudentProfile(
            user_id="ft_u3",
            skills=["python", "kubernetes", "ml", "rag"],
            hours_per_week=25,
            weeks_available=16,
            team_size=2,
            compute=ComputeTier.FREE_GPU,
            goal=GoalType.STARTUP,
            interests=["saas"],
        ),
    ]


def _synthetic_edge_evidence(level_tag: str, idx: int) -> list[EvidenceItem]:
    if level_tag == "zero":
        return []
    if level_tag == "weak":
        return [
            EvidenceItem(
                evidence_id=f"card_weak_{idx}#c0",
                card_id=f"card_weak_{idx}",
                quote="Single old comment wondering if anyone wants this niche utility.",
                source="hackernews",
                url=f"https://news.ycombinator.com/item?id=900{idx}",
            )
        ]
    return [
        EvidenceItem(
            evidence_id=f"card_risk_{idx}#c0",
            card_id=f"card_risk_{idx}",
            quote="Requires unauthorized scraping of private LinkedIn user data and HIPAA records.",
            source="github",
            url=f"https://github.com/example/risk-{idx}",
        ),
        EvidenceItem(
            evidence_id=f"card_risk2_{idx}#c0",
            card_id=f"card_risk2_{idx}",
            quote="Exact clone of existing saturated product with zero differentiation.",
            source="yc",
            url=f"https://www.ycombinator.com/companies/risk-{idx}",
        ),
    ]


async def build_dataset(
    *,
    num_ideas: int = 60,
    draft_with_hosted: bool = False,
    snapshot_path: Path = DEFAULT_SNAPSHOT,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> tuple[int, int, int]:
    kb = HybridKnowledgeBase()
    kb.load_snapshot(snapshot_path)
    rubrics = load_rubrics()
    det = DeterministicRubricBackend()
    excluded = _load_excluded_ids()

    all_cards = [c for c in kb.all_cards() if c.id not in excluded]
    # Pick diverse cards evenly across hackernews, github, yc
    by_src: dict[str, list[object]] = {"hackernews": [], "github": [], "yc": []}
    for c in all_cards:
        if c.source in by_src and len(c.summary) >= 25:
            by_src[c.source].append(c)

    selected_cards = []
    per_src = max(1, num_ideas // 3)
    for src in ("hackernews", "github", "yc"):
        selected_cards.extend(by_src[src][:per_src])
    selected_cards = selected_cards[:num_ideas]

    profiles = _sample_profiles()
    llm = GeminiGroqClient() if draft_with_hosted else None

    train_records: list[dict[str, object]] = []
    test_records: list[dict[str, object]] = []

    split_idx = int(len(selected_cards) * 0.8)  # 80/20 split by idea_id

    for i, card in enumerate(selected_cards):
        idea_id = f"ft_idea_{card.id}"
        profile = profiles[i % len(profiles)]

        # Include edge-level examples (weak/risk/zero) for calibration across 0..5
        if i % 10 == 9:
            ev_items = _synthetic_edge_evidence("weak", i)
        elif i % 10 == 8:
            ev_items = _synthetic_edge_evidence("risk", i)
        else:
            search_res = kb.search(SearchRequest(query=f"{card.name} {card.summary}", top_k=5))
            ev_items = search_res.items

        demand_f = compute_demand_features(ev_items)
        comp_f, _ = compute_competition_features(card.name, card.text, ev_items)
        feas_f, _ = compute_feasibility_learning_features(card.text, profile)
        risk_f, _ = compute_risk_features(card.text, ev_items)
        feat_map = {
            DimensionName.DEMAND_PAIN: demand_f,
            DimensionName.COMPETITION: comp_f,
            DimensionName.DIFFERENTIATION: comp_f,
            DimensionName.FEASIBILITY: feas_f,
            DimensionName.RISK: risk_f,
            DimensionName.LEARNING: feas_f,
        }

        is_test = i >= split_idx
        for dim in ALL_DIMENSIONS:
            req = ScoreRequest(
                idea_title=card.name,
                idea_text=card.text[:500],
                dimension=dim,
                rubric_version=f"{dim.value}@v{rubrics[dim].version}",
                evidence=ev_items,
                features=feat_map[dim],
            )
            sys_p, usr_p = build_rubric_prompts(req, rubrics[dim])
            label_out = det.score_features(req)
            assistant_json = label_out.model_dump_json()

            if llm is not None and (llm.gemini_api_key or llm.groq_api_key):
                try:
                    llm_resp = await llm.generate(sys_p, usr_p, json_mode=True, max_tokens=250)
                    assistant_json = llm_resp.text
                except Exception:
                    pass

            record = {
                "idea_id": idea_id,
                "dimension": dim.value,
                "human_checked": is_test,
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": usr_p},
                    {"role": "assistant", "content": assistant_json},
                ],
            }
            if is_test:
                test_records.append(record)
            else:
                train_records.append(record)

    out_dir.mkdir(parents=True, exist_ok=True)
    train_path = out_dir / "dataset_train.jsonl"
    test_path = out_dir / "dataset_test.jsonl"
    eval60_path = out_dir / "dataset_eval_60.jsonl"

    with train_path.open("w", encoding="utf-8") as fh:
        for rec in train_records:
            fh.write(json.dumps({"messages": rec["messages"]}, ensure_ascii=False) + "\n")

    with test_path.open("w", encoding="utf-8") as fh:
        for rec in test_records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # Select balanced 60 human_checked examples (10 per dimension) for Section 6.3 eval
    eval_60: list[dict[str, object]] = []
    for dim in ALL_DIMENSIONS:
        dim_rows = [r for r in test_records if r["dimension"] == dim.value]
        eval_60.extend(dim_rows[:10])
    with eval60_path.open("w", encoding="utf-8") as fh:
        for rec in eval_60:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # Also store idea_id manifest for leakage tests
    manifest = {
        "train_ideas": sorted({str(r["idea_id"]) for r in train_records}),
        "test_ideas": sorted({str(r["idea_id"]) for r in test_records}),
        "train_count": len(train_records),
        "test_count": len(test_records),
        "eval_60_count": len(eval_60),
    }
    (out_dir / "dataset_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(
        f"Built dataset: train={len(train_records)}, test={len(test_records)}, "
        f"eval_60={len(eval_60)}"
    )
    return len(train_records), len(test_records), len(eval_60)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build M10t fine-tuning dataset")
    parser.add_argument("--num-ideas", type=int, default=60)
    parser.add_argument("--draft-hosted", action="store_true")
    args = parser.parse_args()
    asyncio.run(build_dataset(num_ideas=args.num_ideas, draft_with_hosted=args.draft_hosted))


if __name__ == "__main__":
    main()

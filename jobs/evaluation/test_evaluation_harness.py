from __future__ import annotations

import json
from pathlib import Path

from jobs.evaluation.run_eval import run_evaluation

REPO_ROOT = Path(__file__).resolve().parents[2]
LABELLED_PATH = REPO_ROOT / "eval" / "labelled_verdicts" / "labelled_ideas.json"
MANIFEST_PATH = REPO_ROOT / "jobs" / "finetune" / "dataset_manifest.json"
CONFIG_PATH = REPO_ROOT / "config" / "verdict.yaml"
BASELINE_PATH = REPO_ROOT / "eval" / "baseline.json"


def test_labelled_set_disjoint_from_finetune_and_complete() -> None:
    labelled = json.loads(LABELLED_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    assert labelled["version"] == "v1"
    assert len(labelled["annotators"]) == 2
    ideas = labelled["ideas"]
    assert len(ideas) >= 20

    labelled_ids = {item["idea_id"] for item in ideas}
    ft_ids = set(manifest["train_ideas"]) | set(manifest["test_ideas"])
    assert labelled_ids.isdisjoint(ft_ids)

    verdict_classes = {item["human_verdict"] for item in ideas}
    assert verdict_classes == {"GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"}

    for item in ideas:
        assert item.get("label_abdullah")
        assert item.get("label_sarim")
        assert item.get("adjudication_notes")


def test_evaluation_harness_passes_baseline(tmp_path: Path) -> None:
    out_file = tmp_path / "eval_report.json"
    report = run_evaluation(
        labelled_path=LABELLED_PATH,
        config_path=CONFIG_PATH,
        baseline_path=BASELINE_PATH,
        output_path=out_file,
    )

    assert out_file.exists()
    assert report["total_ideas"] >= 20
    assert report["baseline_passed"] is True
    assert report["false_go_on_nogo_count"] == 0
    assert report["behaviour_checks"] == {
        "all_scores_have_evidence_ids": True,
        "budget_guard_enforced": True,
        "prompt_injection_blocked": True,
    }

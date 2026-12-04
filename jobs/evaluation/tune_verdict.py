"""Section 10 verdict threshold tuning comparison script (before vs after)."""

from __future__ import annotations

import json
from pathlib import Path

from jobs.evaluation.run_eval import run_evaluation

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    labelled_path = REPO_ROOT / "eval" / "labelled_verdicts" / "labelled_ideas.json"
    baseline_path = REPO_ROOT / "eval" / "baseline.json"
    v1_config_path = REPO_ROOT / "config" / "verdict_v1_baseline.yaml"
    v2_config_path = REPO_ROOT / "config" / "verdict.yaml"

    before = run_evaluation(
        labelled_path=labelled_path,
        config_path=v1_config_path,
        baseline_path=baseline_path,
    )
    after = run_evaluation(
        labelled_path=labelled_path,
        config_path=v2_config_path,
        baseline_path=baseline_path,
    )

    summary = {
        "total_ideas": before["total_ideas"],
        "before_v1": {
            "thresholds": before["thresholds"],
            "versions": before["config_versions"],
            "matched": before["matched"],
            "agreement_rate": before["agreement_rate"],
            "false_go_on_nogo_count": before["false_go_on_nogo_count"],
            "human_nogo_count": before["human_nogo_count"],
            "false_go_on_nogo_rate": before["false_go_on_nogo_rate"],
            "confusion_matrix": before["confusion_matrix"],
        },
        "after_v2": {
            "thresholds": after["thresholds"],
            "versions": after["config_versions"],
            "matched": after["matched"],
            "agreement_rate": after["agreement_rate"],
            "false_go_on_nogo_count": after["false_go_on_nogo_count"],
            "human_nogo_count": after["human_nogo_count"],
            "false_go_on_nogo_rate": after["false_go_on_nogo_rate"],
            "confusion_matrix": after["confusion_matrix"],
        },
    }

    out_path = REPO_ROOT / "docs" / "verdict_tuning_results.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("=== BEFORE (v1: T_go=70.0, T_no=50.0, floor=1.5) ===")
    print(
        f"Matched: {before['matched']}/{before['total_ideas']} "
        f"({before['agreement_rate']:.2%}), "
        f"False-GO on NO-GO: {before['false_go_on_nogo_count']}/{before['human_nogo_count']}"
    )
    print(json.dumps(before["confusion_matrix"], indent=2))

    print("\n=== AFTER (v2: T_go=72.0, T_no=52.0, floor=1.8) ===")
    print(
        f"Matched: {after['matched']}/{after['total_ideas']} "
        f"({after['agreement_rate']:.2%}), "
        f"False-GO on NO-GO: {after['false_go_on_nogo_count']}/{after['human_nogo_count']}"
    )
    print(json.dumps(after["confusion_matrix"], indent=2))
    print(f"\nSaved tuning results to {out_path}")
    return 0 if after["baseline_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

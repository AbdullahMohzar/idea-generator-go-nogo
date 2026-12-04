from __future__ import annotations

import json
from pathlib import Path

from services.scorer.src.scorer import RawModelOutput
from shared.schemas.scoring import ALL_DIMENSIONS

REPO_ROOT = Path(__file__).resolve().parents[3]
FINETUNE_DIR = REPO_ROOT / "jobs" / "finetune"


def test_finetune_dataset_integrity_and_zero_leakage() -> None:
    train_file = FINETUNE_DIR / "dataset_train.jsonl"
    test_file = FINETUNE_DIR / "dataset_test.jsonl"
    eval_60_file = FINETUNE_DIR / "dataset_eval_60.jsonl"
    manifest_file = FINETUNE_DIR / "dataset_manifest.json"

    assert train_file.exists()
    assert test_file.exists()
    assert eval_60_file.exists()
    assert manifest_file.exists()

    train_rows = [
        json.loads(line) for line in train_file.read_text(encoding="utf-8").splitlines() if line
    ]
    test_rows = [
        json.loads(line) for line in test_file.read_text(encoding="utf-8").splitlines() if line
    ]
    eval_60_rows = [
        json.loads(line) for line in eval_60_file.read_text(encoding="utf-8").splitlines() if line
    ]
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

    # >= 300 total examples and >= 60 human-checked eval examples
    assert len(train_rows) + len(test_rows) >= 300
    assert len(eval_60_rows) >= 60
    assert all(row.get("human_checked") is True for row in eval_60_rows)

    # Zero idea_id overlap between train and test
    train_ideas = set(manifest["train_ideas"])
    test_ideas = set(manifest["test_ideas"])
    assert len(train_ideas) > 0
    assert len(test_ideas) > 0
    assert train_ideas.isdisjoint(test_ideas)

    # All 6 dimensions covered in eval_60 and valid assistant JSON payloads
    dims_seen = {row["dimension"] for row in eval_60_rows}
    assert dims_seen == {d.value for d in ALL_DIMENSIONS}

    for row in [*train_rows[:20], *eval_60_rows]:
        msgs = row["messages"]
        assert [m["role"] for m in msgs] == ["system", "user", "assistant"]
        RawModelOutput.model_validate_json(msgs[2]["content"])

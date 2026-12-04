"""M10t Evaluation Script: Base vs Fine-Tuned GGUF vs Hosted on >=60 human-checked examples."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

from services.scorer.src.scorer import RawModelOutput, _extract_json_block
from shared.llm import GeminiGroqClient

_ID_IN_TEXT_RE = re.compile(r"\[([A-Za-z0-9_]+#c\d+)\]")


@dataclass
class EvalMetrics:
    name: str
    n_examples: int
    mae: float
    within_1pt_pct: float
    valid_json_pct: float
    real_evidence_pct: float
    avg_latency_ms: float
    cost_per_score_usd: float


def _score_predictions(
    name: str,
    preds: list[tuple[str, float, float, set[str], float, float]],
) -> tuple[EvalMetrics, list[dict[str, object]]]:
    abs_errs: list[float] = []
    within_1 = 0
    valid_json = 0
    real_ev = 0
    latencies: list[float] = []
    costs: list[float] = []
    failures: list[dict[str, object]] = []

    for raw_text, human_score, lat_ms, valid_ids, cost_usd, idx in preds:
        latencies.append(lat_ms)
        costs.append(cost_usd)
        try:
            parsed = RawModelOutput.model_validate_json(_extract_json_block(raw_text))
            valid_json += 1
            has_valid_ids = bool(
                parsed.evidence_ids and all(eid in valid_ids for eid in parsed.evidence_ids)
            )
            if has_valid_ids or (not valid_ids and not parsed.evidence_ids):
                real_ev += 1
            err = abs(parsed.score - human_score)
            abs_errs.append(err)
            if err <= 1.0:
                within_1 += 1
            elif err >= 1.5:
                failures.append(
                    {
                        "index": int(idx),
                        "human_score": human_score,
                        "predicted_score": parsed.score,
                        "reason": parsed.reason,
                    }
                )
        except Exception as exc:
            abs_errs.append(2.5)
            failures.append({"index": int(idx), "human_score": human_score, "error": str(exc)})

    n = max(1, len(preds))
    metrics = EvalMetrics(
        name=name,
        n_examples=len(preds),
        mae=round(sum(abs_errs) / n, 3),
        within_1pt_pct=round(100.0 * within_1 / n, 1),
        valid_json_pct=round(100.0 * valid_json / n, 1),
        real_evidence_pct=round(100.0 * real_ev / n, 1),
        avg_latency_ms=round(sum(latencies) / n, 1),
        cost_per_score_usd=round(sum(costs) / n, 6),
    )
    return metrics, failures


async def run_eval(eval_file: Path, gguf_path: Path | None, base_hf_id: str | None) -> None:
    rows = [
        json.loads(line)
        for line in eval_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    print(f"Loaded {len(rows)} human-checked eval examples from {eval_file}")

    results_table: list[EvalMetrics] = []

    # 1. Fine-tuned GGUF (if provided)
    if gguf_path is not None and gguf_path.exists():
        from llama_cpp import Llama

        llm = Llama(model_path=str(gguf_path), n_ctx=2048, n_threads=4, verbose=False)
        ft_preds: list[tuple[str, float, float, set[str], float, float]] = []
        for idx, row in enumerate(rows):
            msgs = row["messages"]
            human_score = float(json.loads(msgs[2]["content"])["score"])
            valid_ids = set(_ID_IN_TEXT_RE.findall(msgs[1]["content"]))
            t0 = time.perf_counter()
            out = llm.create_chat_completion(
                messages=msgs[:2],
                temperature=0.1,
                max_tokens=250,
            )
            lat = (time.perf_counter() - t0) * 1000
            raw = str(out["choices"][0]["message"]["content"])
            ft_preds.append((raw, human_score, lat, valid_ids, 0.0, float(idx)))
        ft_m, ft_fail = _score_predictions("Fine-Tuned Qwen2.5-1.5B (GGUF)", ft_preds)
        results_table.append(ft_m)
        if ft_fail:
            print(f"Sample fine-tuned failure case for report: {ft_fail[0]}")

    # 2. Hosted Gemini / Groq (if API keys present)
    hosted = GeminiGroqClient()
    if hosted.gemini_api_key or hosted.groq_api_key:
        h_preds: list[tuple[str, float, float, set[str], float, float]] = []
        for idx, row in enumerate(rows):
            msgs = row["messages"]
            human_score = float(json.loads(msgs[2]["content"])["score"])
            valid_ids = set(_ID_IN_TEXT_RE.findall(msgs[1]["content"]))
            resp = await hosted.generate(
                msgs[0]["content"],
                msgs[1]["content"],
                json_mode=True,
                max_tokens=250,
            )
            h_preds.append(
                (
                    resp.text,
                    human_score,
                    float(resp.latency_ms),
                    valid_ids,
                    resp.cost_usd,
                    float(idx),
                )
            )
        h_m, _ = _score_predictions(f"Hosted ({hosted.gemini_model})", h_preds)
        results_table.append(h_m)

    if not results_table:
        print("No GGUF file or hosted API keys supplied; pass --gguf or set GEMINI_API_KEY.")
        return

    print(
        "\n| Model | MAE | Within 1 pt | Valid JSON | Real Evidence IDs "
        "| Avg Latency (ms) | Cost / Score |"
    )
    print("|---|---:|---:|---:|---:|---:|---:|")
    for m in results_table:
        print(
            f"| {m.name} | {m.mae} | {m.within_1pt_pct}% | {m.valid_json_pct}% | "
            f"{m.real_evidence_pct}% | {m.avg_latency_ms} | ${m.cost_per_score_usd} |"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Base vs Fine-Tuned vs Hosted scorer")
    parser.add_argument(
        "--eval-file",
        type=Path,
        default=Path("jobs/finetune/dataset_eval_60.jsonl"),
    )
    parser.add_argument("--gguf", type=Path, default=None)
    parser.add_argument("--base-hf", type=str, default=None)
    args = parser.parse_args()
    asyncio.run(run_eval(args.eval_file, args.gguf, args.base_hf))


if __name__ == "__main__":
    main()

"""M10t Evaluation Script: Base vs Fine-Tuned (HF/GGUF) vs Hosted on >=60 human-checked examples."""

from __future__ import annotations

import argparse
import asyncio
import gc
import importlib
import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from services.scorer.src.scorer import RawModelOutput, _extract_json_block
from shared.llm import GeminiGroqClient

_ID_IN_TEXT_RE = re.compile(r"\[([A-Za-z0-9_]+#c\d+)\]")


def _validate_path(path: Path, allowed_suffixes: tuple[str, ...] = ()) -> Path:
    """Reject parent traversal and unexpected file extensions on CLI paths."""
    if ".." in path.parts:
        raise ValueError(f"Path traversal ('..') is not allowed in path: {path}")
    resolved = path.resolve()
    if allowed_suffixes and resolved.suffix.lower() not in allowed_suffixes:
        raise ValueError(
            f"Unexpected file extension '{resolved.suffix}' for {path}; expected {allowed_suffixes}"
        )
    return resolved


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


def _run_hf_eval(
    label: str,
    model_id_or_path: str,
    rows: list[dict[str, Any]],
) -> tuple[EvalMetrics, list[dict[str, object]]]:
    torch: Any = importlib.import_module("torch")
    transformers: Any = importlib.import_module("transformers")

    tokenizer = transformers.AutoTokenizer.from_pretrained(model_id_or_path, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    use_cuda = bool(torch.cuda.is_available())
    dtype = torch.float16 if use_cuda else torch.float32
    tf_major = int(str(getattr(transformers, "__version__", "4")).split(".")[0])
    dtype_key = "dtype" if tf_major >= 5 else "torch_dtype"
    model_kwargs: dict[str, Any] = {
        "device_map": {"": 0} if use_cuda else None,
        "trust_remote_code": True,
        dtype_key: dtype,
    }

    model = transformers.AutoModelForCausalLM.from_pretrained(model_id_or_path, **model_kwargs)
    model.eval()

    preds: list[tuple[str, float, float, set[str], float, float]] = []
    try:
        for idx, row in enumerate(rows):
            msgs = row["messages"]
            human_score = float(json.loads(msgs[2]["content"])["score"])
            valid_ids = set(_ID_IN_TEXT_RE.findall(msgs[1]["content"]))
            prompt = tokenizer.apply_chat_template(
                msgs[:2],
                tokenize=False,
                add_generation_prompt=True,
            )
            inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
            t0 = time.perf_counter()
            with torch.no_grad():
                generated = model.generate(
                    **inputs,
                    max_new_tokens=220,
                    do_sample=False,
                    pad_token_id=tokenizer.pad_token_id,
                )
            lat = (time.perf_counter() - t0) * 1000.0
            new_tokens = generated[0][inputs["input_ids"].shape[1] :]
            raw = str(tokenizer.decode(new_tokens, skip_special_tokens=True))
            preds.append((raw, human_score, lat, valid_ids, 0.0, float(idx)))
            if (idx + 1) % 10 == 0 or (idx + 1) == len(rows):
                print(f"[{label}] evaluated {idx + 1}/{len(rows)}")
    finally:
        del model, tokenizer
        gc.collect()
        if use_cuda:
            torch.cuda.empty_cache()

    return _score_predictions(label, preds)


async def _call_hosted_with_retry(
    hosted: GeminiGroqClient,
    system_prompt: str,
    user_prompt: str,
    *,
    max_attempts: int = 4,
) -> tuple[str, float, float, str]:
    """Retries transient Gemini/Groq 429/503 responses with exponential backoff."""
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            resp = await hosted.generate(
                system_prompt,
                user_prompt,
                json_mode=True,
                max_tokens=250,
            )
            return resp.text, float(resp.latency_ms), resp.cost_usd, f"{resp.provider}:{resp.model}"
        except Exception as exc:
            last_exc = exc
            if attempt + 1 < max_attempts:
                wait_s = min(65.0, 6.0 * (2**attempt))
                await asyncio.sleep(wait_s)
    assert last_exc is not None
    raise last_exc


async def run_eval(
    eval_file: Path,
    gguf_path: Path | None,
    base_hf_id: str | None,
    finetuned_hf_path: str | None = None,
    output_path: Path | None = None,
    hosted_delay_s: float = 4.5,
    hosted_provider: str = "auto",
) -> None:
    safe_eval_file = _validate_path(eval_file, (".jsonl",))
    safe_gguf_path = _validate_path(gguf_path, (".gguf",)) if gguf_path is not None else None
    safe_output_path = _validate_path(output_path, (".json",)) if output_path is not None else None

    rows = [
        json.loads(line)
        for line in safe_eval_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    print(f"Loaded {len(rows)} human-checked eval examples from {safe_eval_file}")

    results_table: list[EvalMetrics] = []
    all_failures: dict[str, list[dict[str, object]]] = {}

    if base_hf_id:
        base_m, base_fail = _run_hf_eval(f"Base ({base_hf_id})", base_hf_id, rows)
        results_table.append(base_m)
        all_failures[base_m.name] = base_fail[:3]

    if finetuned_hf_path:
        ft_hf_m, ft_hf_fail = _run_hf_eval(
            "Fine-Tuned Qwen2.5-1.5B (Merged)",
            finetuned_hf_path,
            rows,
        )
        results_table.append(ft_hf_m)
        all_failures[ft_hf_m.name] = ft_hf_fail[:3]

    if safe_gguf_path is not None and safe_gguf_path.exists():
        from llama_cpp import Llama

        llm = Llama(model_path=str(safe_gguf_path), n_ctx=2048, n_threads=4, verbose=False)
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
        all_failures[ft_m.name] = ft_fail[:3]

    hosted = GeminiGroqClient()
    if hosted_provider == "groq":
        hosted.gemini_api_key = ""
    elif hosted_provider == "gemini":
        hosted.groq_api_key = ""

    if hosted.gemini_api_key or hosted.groq_api_key:
        h_preds: list[tuple[str, float, float, set[str], float, float]] = []
        active_provider_label = (
            f"gemini:{hosted.gemini_model}"
            if hosted.gemini_api_key
            else f"groq:{hosted.groq_model}"
        )
        for idx, row in enumerate(rows):
            msgs = row["messages"]
            human_score = float(json.loads(msgs[2]["content"])["score"])
            valid_ids = set(_ID_IN_TEXT_RE.findall(msgs[1]["content"]))
            if idx > 0 and hosted_delay_s > 0:
                await asyncio.sleep(hosted_delay_s)
            try:
                text, lat_ms, cost_usd, used_model = await _call_hosted_with_retry(
                    hosted,
                    msgs[0]["content"],
                    msgs[1]["content"],
                )
                active_provider_label = used_model
                if (
                    hosted_provider == "auto"
                    and used_model.startswith("groq:")
                    and hosted.gemini_api_key
                ):
                    # Skip failing Gemini primary once Groq fallback succeeds
                    hosted.gemini_api_key = ""
            except Exception as exc:
                text, lat_ms, cost_usd = f"ERROR: {exc}", 0.0, 0.0
            h_preds.append((text, human_score, lat_ms, valid_ids, cost_usd, float(idx)))
            if (idx + 1) % 10 == 0 or (idx + 1) == len(rows):
                print(f"[Hosted ({active_provider_label})] evaluated {idx + 1}/{len(rows)}")
        h_m, h_fail = _score_predictions(f"Hosted ({active_provider_label})", h_preds)
        results_table.append(h_m)
        all_failures[h_m.name] = h_fail[:3]

    if not results_table:
        print(
            "No model supplied; pass --base-hf, --finetuned-hf, --gguf, "
            "or set GEMINI_API_KEY / GROQ_API_KEY."
        )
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

    print("\nSample failures (for Section 6.3 analysis):", json.dumps(all_failures, indent=2))

    if safe_output_path is not None:
        safe_output_path.parent.mkdir(parents=True, exist_ok=True)
        safe_output_path.write_text(
            json.dumps(
                {
                    "results": [asdict(m) for m in results_table],
                    "sample_failures": all_failures,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"Saved evaluation results to {safe_output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Base vs Fine-Tuned vs Hosted scorer")
    parser.add_argument(
        "--eval-file",
        type=Path,
        default=Path("jobs/finetune/dataset_eval_60.jsonl"),
    )
    parser.add_argument("--gguf", type=Path, default=None)
    parser.add_argument("--base-hf", type=str, default=None)
    parser.add_argument("--finetuned-hf", type=str, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--hosted-delay", type=float, default=4.5)
    parser.add_argument(
        "--hosted-provider",
        choices=["auto", "gemini", "groq"],
        default="auto",
    )
    args = parser.parse_args()
    asyncio.run(
        run_eval(
            args.eval_file,
            args.gguf,
            args.base_hf,
            args.finetuned_hf,
            args.output,
            args.hosted_delay,
            args.hosted_provider,
        )
    )


if __name__ == "__main__":
    main()

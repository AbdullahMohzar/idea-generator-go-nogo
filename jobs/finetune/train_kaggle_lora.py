"""M10t Kaggle LoRA Fine-Tuning Script for Qwen2.5-1.5B-Instruct (Python 3.13 / CUDA 13 safe).

Uses FP16 base weights + FP32 LoRA adapters via `peft` and `transformers.Trainer` so it
requires no `bitsandbytes`, no `triton.ops`, and no `trl` version pins.

Run on Kaggle (GPU T4 / T4 x2) with:
  pip install -q peft pyyaml httpx pydantic
  CUDA_VISIBLE_DEVICES=0 python jobs/finetune/train_kaggle_lora.py
"""

from __future__ import annotations

import argparse
import contextlib
import gc
import importlib
import inspect
import json
import os
from pathlib import Path
from typing import Any

import yaml


def _validate_path(path: Path, allowed_suffixes: tuple[str, ...] = ()) -> Path:
    if ".." in path.parts:
        raise ValueError(f"Path traversal ('..') is not allowed in path: {path}")
    resolved = path.resolve()
    if allowed_suffixes and resolved.suffix.lower() not in allowed_suffixes:
        raise ValueError(
            f"Unexpected file extension '{resolved.suffix}' for {path}; expected {allowed_suffixes}"
        )
    return resolved


def _load_tokenized_samples(
    jsonl_path: Path,
    tokenizer: Any,
    max_seq_length: int,
) -> list[dict[str, list[int]]]:
    samples: list[dict[str, list[int]]] = []
    for raw_line in jsonl_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        row = json.loads(line)
        text = str(
            tokenizer.apply_chat_template(
                row["messages"],
                tokenize=False,
                add_generation_prompt=False,
            )
        )
        encoded = tokenizer(
            text,
            truncation=True,
            max_length=max_seq_length,
            padding=False,
        )
        samples.append(
            {
                "input_ids": list(encoded["input_ids"]),
                "attention_mask": list(encoded["attention_mask"]),
            }
        )
    return samples


def train(
    config_path: Path,
    train_jsonl: Path,
    eval_jsonl: Path,
    output_dir: Path,
    *,
    allow_cpu: bool = False,
) -> None:
    os.environ.setdefault("WANDB_DISABLED", "true")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    safe_cfg = _validate_path(config_path, (".yaml", ".yml"))
    safe_train = _validate_path(train_jsonl, (".jsonl",))
    safe_eval = _validate_path(eval_jsonl, (".jsonl",))
    safe_out = _validate_path(output_dir)

    torch: Any = importlib.import_module("torch")
    peft_mod: Any = importlib.import_module("peft")
    transformers_mod: Any = importlib.import_module("transformers")

    use_cuda = bool(torch.cuda.is_available())
    if not use_cuda and not allow_cpu:
        raise RuntimeError(
            "No CUDA GPU detected (torch.cuda.is_available() == False). "
            "In Kaggle right sidebar set: Session options -> Accelerator -> GPU T4 x2 "
            "and Internet -> On, then restart and Run All."
        )

    cfg = yaml.safe_load(safe_cfg.read_text(encoding="utf-8"))
    base_model = str(cfg["base_model"])
    lora_cfg = cfg["lora"]
    train_cfg = cfg["training"]

    safe_out.mkdir(parents=True, exist_ok=True)

    tokenizer = transformers_mod.AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    dtype = torch.float16 if use_cuda else torch.float32
    tf_major = int(str(getattr(transformers_mod, "__version__", "4")).split(".")[0])
    dtype_key = "dtype" if tf_major >= 5 else "torch_dtype"
    model_kwargs: dict[str, Any] = {
        "device_map": {"": 0} if use_cuda else None,
        "trust_remote_code": True,
        dtype_key: dtype,
    }

    model = transformers_mod.AutoModelForCausalLM.from_pretrained(base_model, **model_kwargs)
    model.config.use_cache = False
    if hasattr(model, "enable_input_require_grads"):
        model.enable_input_require_grads()

    # Kaggle preinstalls torchao==0.10.0 which crashes peft's optional torchao check
    for mod_name in ("peft.import_utils", "peft.tuners.lora.torchao"):
        with contextlib.suppress(Exception):
            m: Any = importlib.import_module(mod_name)
            if hasattr(m, "is_torchao_available"):
                m.is_torchao_available = lambda: False

    peft_config = peft_mod.LoraConfig(
        r=int(lora_cfg["r"]),
        lora_alpha=int(lora_cfg["lora_alpha"]),
        lora_dropout=float(lora_cfg["lora_dropout"]),
        target_modules=list(lora_cfg["target_modules"]),
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = peft_mod.get_peft_model(model, peft_config)

    # Keep trainable LoRA weights in FP32 so PyTorch AMP GradScaler never errors on T4 FP16
    if use_cuda:
        for param in model.parameters():
            if param.requires_grad and param.dtype != torch.float32:
                param.data = param.data.to(torch.float32)

    model.print_trainable_parameters()

    max_seq_length = int(train_cfg["max_seq_length"])
    train_rows = _load_tokenized_samples(safe_train, tokenizer, max_seq_length)
    eval_rows = _load_tokenized_samples(safe_eval, tokenizer, max_seq_length)
    print(f"Tokenized train={len(train_rows)} examples, eval={len(eval_rows)} examples")

    class _TokenizedDataset(torch.utils.data.Dataset):
        def __init__(self, rows: list[dict[str, list[int]]]) -> None:
            self._rows = rows

        def __len__(self) -> int:
            return len(self._rows)

        def __getitem__(self, idx: int) -> dict[str, list[int]]:
            return self._rows[idx]

    train_dataset = _TokenizedDataset(train_rows)
    eval_dataset = _TokenizedDataset(eval_rows)

    collator = transformers_mod.DataCollatorForLanguageModeling(
        tokenizer=tokenizer,
        mlm=False,
    )

    ta_params = inspect.signature(transformers_mod.TrainingArguments.__init__).parameters
    ta_kwargs: dict[str, Any] = {
        "output_dir": str(safe_out / "lora_checkpoints"),
        "learning_rate": float(train_cfg["learning_rate"]),
        "num_train_epochs": int(train_cfg["num_train_epochs"]),
        "per_device_train_batch_size": int(train_cfg["per_device_train_batch_size"]),
        "per_device_eval_batch_size": 4,
        "gradient_accumulation_steps": int(train_cfg["gradient_accumulation_steps"]),
        "lr_scheduler_type": str(train_cfg["lr_scheduler_type"]),
        "save_strategy": "no",
        "logging_steps": 10,
        "fp16": use_cuda,
        "seed": int(train_cfg["seed"]),
        "report_to": "none",
        "gradient_checkpointing": use_cuda,
        "gradient_checkpointing_kwargs": {"use_reentrant": False},
        "dataloader_pin_memory": False,
        "remove_unused_columns": False,
    }
    if "warmup_ratio" in ta_params:
        ta_kwargs["warmup_ratio"] = float(train_cfg["warmup_ratio"])
    if "eval_strategy" in ta_params:
        ta_kwargs["eval_strategy"] = "epoch"
    elif "evaluation_strategy" in ta_params:
        ta_kwargs["evaluation_strategy"] = "epoch"

    training_args = transformers_mod.TrainingArguments(**ta_kwargs)

    trainer_params = inspect.signature(transformers_mod.Trainer.__init__).parameters
    trainer_kwargs: dict[str, Any] = {
        "model": model,
        "args": training_args,
        "train_dataset": train_dataset,
        "eval_dataset": eval_dataset,
        "data_collator": collator,
    }
    if "processing_class" in trainer_params:
        trainer_kwargs["processing_class"] = tokenizer
    elif "tokenizer" in trainer_params:
        trainer_kwargs["tokenizer"] = tokenizer

    trainer = transformers_mod.Trainer(**trainer_kwargs)
    trainer.train()

    eval_metrics = trainer.evaluate()
    print(f"Final eval metrics: {eval_metrics}")

    merged_path = safe_out / str(cfg["export"]["merged_dir"])
    merged_path.mkdir(parents=True, exist_ok=True)
    merged_model = model.merge_and_unload()
    if use_cuda:
        merged_model = merged_model.to(torch.float16)
    merged_model.save_pretrained(str(merged_path), safe_serialization=True)
    tokenizer.save_pretrained(str(merged_path))
    print(f"Saved merged model cleanly to {merged_path}")

    del trainer, model, merged_model
    gc.collect()
    if use_cuda:
        torch.cuda.empty_cache()


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaggle FP16 LoRA fine-tuning for M10 scorer")
    parser.add_argument("--config", type=Path, default=Path("jobs/finetune/config.yaml"))
    parser.add_argument(
        "--train-file",
        type=Path,
        default=Path("jobs/finetune/dataset_train.jsonl"),
    )
    parser.add_argument(
        "--eval-file",
        type=Path,
        default=Path("jobs/finetune/dataset_eval_60.jsonl"),
    )
    parser.add_argument("--output-dir", type=Path, default=Path("/kaggle/working/m10_out"))
    parser.add_argument("--allow-cpu", action="store_true")
    args = parser.parse_args()
    train(
        args.config,
        args.train_file,
        args.eval_file,
        args.output_dir,
        allow_cpu=args.allow_cpu,
    )


if __name__ == "__main__":
    main()

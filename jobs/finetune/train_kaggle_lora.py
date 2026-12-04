"""M10t Kaggle QLoRA Fine-Tuning Script for Qwen2.5-1.5B-Instruct.

Run on Kaggle (free T4 GPU) with:
  pip install -q transformers peft trl bitsandbytes accelerate datasets pyyaml
  python jobs/finetune/train_kaggle_lora.py --config jobs/finetune/config.yaml
"""

from __future__ import annotations

import argparse
import gc
import importlib
import inspect
import os
from pathlib import Path
from typing import Any

import yaml


def train(config_path: Path, train_jsonl: Path, eval_jsonl: Path, output_dir: Path) -> None:
    os.environ.setdefault("WANDB_DISABLED", "true")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    torch: Any = importlib.import_module("torch")
    datasets_mod: Any = importlib.import_module("datasets")
    peft_mod: Any = importlib.import_module("peft")
    transformers_mod: Any = importlib.import_module("transformers")
    trl_mod: Any = importlib.import_module("trl")

    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    base_model = cfg["base_model"]
    lora_cfg = cfg["lora"]
    train_cfg = cfg["training"]

    output_dir.mkdir(parents=True, exist_ok=True)
    bnb_config = transformers_mod.BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
    )

    tokenizer = transformers_mod.AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    device_map: dict[str, int] | None = {"": 0} if torch.cuda.is_available() else None
    model = transformers_mod.AutoModelForCausalLM.from_pretrained(
        base_model,
        quantization_config=bnb_config,
        device_map=device_map,
        trust_remote_code=True,
    )
    model.config.use_cache = False
    model = peft_mod.prepare_model_for_kbit_training(model)

    peft_config = peft_mod.LoraConfig(
        r=lora_cfg["r"],
        lora_alpha=lora_cfg["lora_alpha"],
        lora_dropout=lora_cfg["lora_dropout"],
        target_modules=lora_cfg["target_modules"],
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = peft_mod.get_peft_model(model, peft_config)
    model.print_trainable_parameters()

    ds = datasets_mod.load_dataset(
        "json",
        data_files={"train": str(train_jsonl), "validation": str(eval_jsonl)},
    )

    def format_chat(example: dict[str, object]) -> dict[str, str]:
        text = str(
            tokenizer.apply_chat_template(
                example["messages"],
                tokenize=False,
                add_generation_prompt=False,
            )
        )
        return {"text": text}

    ds = ds.map(format_chat, remove_columns=ds["train"].column_names)

    sft_params = inspect.signature(trl_mod.SFTConfig.__init__).parameters
    sft_kwargs: dict[str, Any] = {
        "output_dir": str(output_dir / "lora_checkpoints"),
        "learning_rate": float(train_cfg["learning_rate"]),
        "num_train_epochs": int(train_cfg["num_train_epochs"]),
        "per_device_train_batch_size": int(train_cfg["per_device_train_batch_size"]),
        "gradient_accumulation_steps": int(train_cfg["gradient_accumulation_steps"]),
        "warmup_ratio": float(train_cfg["warmup_ratio"]),
        "lr_scheduler_type": str(train_cfg["lr_scheduler_type"]),
        "save_strategy": "epoch",
        "save_total_limit": 1,
        "logging_steps": 10,
        "fp16": torch.cuda.is_available(),
        "seed": int(train_cfg["seed"]),
        "report_to": "none",
        "gradient_checkpointing": True,
        "gradient_checkpointing_kwargs": {"use_reentrant": False},
    }
    if "max_seq_length" in sft_params:
        sft_kwargs["max_seq_length"] = int(train_cfg["max_seq_length"])
    elif "max_length" in sft_params:
        sft_kwargs["max_length"] = int(train_cfg["max_seq_length"])
    if "eval_strategy" in sft_params:
        sft_kwargs["eval_strategy"] = "epoch"
    elif "evaluation_strategy" in sft_params:
        sft_kwargs["evaluation_strategy"] = "epoch"
    if "dataset_text_field" in sft_params:
        sft_kwargs["dataset_text_field"] = "text"

    sft_config = trl_mod.SFTConfig(**sft_kwargs)

    trainer_params = inspect.signature(trl_mod.SFTTrainer.__init__).parameters
    trainer_kwargs: dict[str, Any] = {
        "model": model,
        "args": sft_config,
        "train_dataset": ds["train"],
        "eval_dataset": ds["validation"],
    }
    if "processing_class" in trainer_params:
        trainer_kwargs["processing_class"] = tokenizer
    elif "tokenizer" in trainer_params:
        trainer_kwargs["tokenizer"] = tokenizer

    trainer = trl_mod.SFTTrainer(**trainer_kwargs)
    trainer.train()

    # Save LoRA adapter separately, release 4-bit VRAM, then merge cleanly into FP16 on CPU
    adapter_dir = output_dir / "lora_adapter"
    trainer.model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    del trainer, model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    base_fp16 = transformers_mod.AutoModelForCausalLM.from_pretrained(
        base_model,
        torch_dtype=torch.float16,
        device_map="cpu",
        trust_remote_code=True,
    )
    peft_loaded = peft_mod.PeftModel.from_pretrained(base_fp16, str(adapter_dir))
    merged_model = peft_loaded.merge_and_unload()

    merged_path = output_dir / cfg["export"]["merged_dir"]
    merged_model.save_pretrained(str(merged_path), safe_serialization=True)
    tokenizer.save_pretrained(str(merged_path))
    print(f"Saved clean FP16 merged model to {merged_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaggle QLoRA fine-tuning for M10 scorer")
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
    args = parser.parse_args()
    train(args.config, args.train_file, args.eval_file, args.output_dir)


if __name__ == "__main__":
    main()

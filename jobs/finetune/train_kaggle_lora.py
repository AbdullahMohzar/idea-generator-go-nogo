"""M10t Kaggle QLoRA Fine-Tuning Script for Qwen2.5-1.5B-Instruct.

Run on Kaggle (free T4 GPU) with:
  pip install -q transformers peft trl bitsandbytes accelerate datasets pyyaml
  python jobs/finetune/train_kaggle_lora.py --config jobs/finetune/config.yaml
"""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml


def train(config_path: Path, train_jsonl: Path, eval_jsonl: Path, output_dir: Path) -> None:
    import torch
    from datasets import load_dataset
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    base_model = cfg["base_model"]
    lora_cfg = cfg["lora"]
    train_cfg = cfg["training"]

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
    )

    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        base_model,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
    )
    model = prepare_model_for_kbit_training(model)

    peft_config = LoraConfig(
        r=lora_cfg["r"],
        lora_alpha=lora_cfg["lora_alpha"],
        lora_dropout=lora_cfg["lora_dropout"],
        target_modules=lora_cfg["target_modules"],
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, peft_config)
    model.print_trainable_parameters()

    ds = load_dataset(
        "json",
        data_files={"train": str(train_jsonl), "validation": str(eval_jsonl)},
    )

    def format_chat(example: dict[str, object]) -> dict[str, str]:
        text = tokenizer.apply_chat_template(
            example["messages"],
            tokenize=False,
            add_generation_prompt=False,
        )
        return {"text": text}

    ds = ds.map(format_chat, remove_columns=ds["train"].column_names)

    sft_config = SFTConfig(
        output_dir=str(output_dir / "lora_checkpoints"),
        learning_rate=float(train_cfg["learning_rate"]),
        num_train_epochs=int(train_cfg["num_train_epochs"]),
        per_device_train_batch_size=int(train_cfg["per_device_train_batch_size"]),
        gradient_accumulation_steps=int(train_cfg["gradient_accumulation_steps"]),
        max_seq_length=int(train_cfg["max_seq_length"]),
        warmup_ratio=float(train_cfg["warmup_ratio"]),
        lr_scheduler_type=str(train_cfg["lr_scheduler_type"]),
        eval_strategy="epoch",
        save_strategy="epoch",
        logging_steps=10,
        fp16=True,
        seed=int(train_cfg["seed"]),
        dataset_text_field="text",
    )

    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        args=sft_config,
        train_dataset=ds["train"],
        eval_dataset=ds["validation"],
    )
    trainer.train()

    # Merge adapter into FP16 base model for GGUF quantization via llama.cpp
    merged_path = output_dir / cfg["export"]["merged_dir"]
    merged_model = trainer.model.merge_and_unload()
    merged_model.save_pretrained(str(merged_path))
    tokenizer.save_pretrained(str(merged_path))
    print(f"Saved merged model to {merged_path}")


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

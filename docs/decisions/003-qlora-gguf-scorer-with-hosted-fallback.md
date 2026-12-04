# DDR-003: QLoRA 1.5B GGUF Scorer (M10) with Hosted Gemini/Groq Fallback

- **Title:** Serve a Kaggle QLoRA fine-tuned 1.5B GGUF rubric scorer locally with schema retry and hosted Gemini/Groq fallback
- **Status:** Accepted
- **Context:** Running 4 parallel validation agents (`M9`) on every Discover candidate and Validate request would hit rate limits and accumulate latency/cost if every rubric call relied exclusively on hosted APIs. At the same time, a tiny 1.5B CPU model occasionally drifts from strict JSON or cites non-existent `evidence_id`s.
- **Options:**
  1. Hosted LLM API (`Gemini` / `Groq`) for 100% of rubric scoring calls.
  2. Base 1.5B open model without fine-tuning.
  3. QLoRA fine-tuned `Qwen2.5-1.5B-Instruct` quantized to `Q4_K_M` GGUF running on CPU in `M10`, paired with strict Pydantic + evidence-ID validation, 1 automatic retry, and automatic fallback to `Gemini -> Groq`.
- **Decision:** Option 3 (`services/scorer/` + `jobs/finetune/`).
- **Why:**
  - Keeps routine rubric scoring fast, local, and free on CPU inside our 16 GB laptop budget (~1.5 GB RAM for Q4_K_M).
  - Training on Kaggle T4 GPU over 360 rubric-aligned examples (`288` train / `72` test split strictly by `idea_id`, `60` evaluation examples) teaches the exact JSON schema and `[card_id#cN]` citation rule.
  - Strict validation + 1 retry + hosted fallback prevents broken JSON or hallucinated IDs from ever reaching `M11` Verdict Engine.
- **Cost:** Adds one container (`scorer`) and an offline Kaggle training + GitHub Release artifact workflow (no large weights committed to Git).
- **AI use:** Drafted by Antigravity; split boundaries, schema retry rule, and Kaggle hyperparameter config reviewed and verified by the team.

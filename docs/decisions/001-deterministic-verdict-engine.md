# DDR-001: Deterministic Verdict Engine (M11) with ConfigMap Rules

- **Title:** Compute final verdicts in a deterministic rule engine (M11) rather than via LLM prompt
- **Status:** Accepted
- **Context:** LLM judges exhibit score drift, non-determinism across runs, and hidden bias when weighing competing dimensions (e.g., calling GO on ideas that exceed a student's available hours or lack multi-platform evidence). We need repeatable, auditable, unit-testable verdicts that behave consistently for a given profile and rubric version.
- **Options:**
  1. Single LLM call returning both dimension scores and final `GO / PIVOT / NO-GO` verdict.
  2. LLM scores dimensions only; a deterministic Python service (`M11`) enforces hard gates, weighted scoring, confidence abstention, sensitivity analysis, and what-if search using versioned YAML rules (`ConfigMap`).
- **Decision:** Option 2 — pure deterministic `M11` service (`services/verdict`) with zero LLM dependencies, driven by `config/verdict.yaml` (mounted as a Kubernetes `ConfigMap`).
- **Why:**
  - Guarantees 100% repeatability: identical `(scores, profile, config)` inputs always yield identical verdicts, matching the Section 5.4 worked example (`70.5` -> `69.9` BORDERLINE -> `73.5` stable GO).
  - Enables fast, free, exact unit testing of every hard gate, threshold boundary, floor breach, and 14-run sensitivity check in GitHub Actions on every PR.
  - Supports Section 10 threshold/weight tuning (`T_go`, `T_no`, `floor`, goal weights) via ConfigMap edits without touching model weights or prompts.
- **Cost:** Requires maintaining a dedicated container (`verdict`) and explicit Pydantic/YAML config validation (~30 MB RAM, <5 ms per `/verdict` call).
- **AI use:** Drafted by Antigravity; gate order, floor exclusion on `learning`, and sensitivity redistribution math checked and verified by the team against `Project.pdf` Section 5.

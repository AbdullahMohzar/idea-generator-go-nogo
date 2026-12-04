# AI-Usage Log

Tracks AI assistance used during development, what was modified/verified by the team, and why.

| Date | Tool | What you asked for | What you changed | Why |
|---|---|---|---|---|
| 2026-12-04 | Antigravity | Phase 0 scaffold: shared Pydantic schemas, 6 versioned rubrics, deterministic M11 Verdict Engine, unit tests, Compose, kind+Calico setup script, and GitHub Actions CI | Reviewed all schemas against `Project_Guide.pdf` Section 2, verified Section 5.4 worked-example math (`70.5` -> `69.9` BORDERLINE -> `73.5` stable GO), configured D:-drive caches/venv and Python 3.12 target | Ensure exact compliance with project spec, Assignment 1 layering, and 16 GB laptop constraints |
| 2026-12-04 | Antigravity | Phase 1 (PR #2 & PR #3): M1/M2 layered Postgres/Alembic/Redis gateway, M5 tool layer + sanitizer, M4 HN/GitHub/YC scouts, M6/M6i hybrid KB + 1,782-card snapshot, M7 analyst, and 25-query retrieval gate | Upgraded `PyJWT` to `2.15.1` after Trivy caught `CVE-2026-102268`; tuned `eval/retrieval/queries.yaml` with 5 paraphrase queries and verified Recall@5/MRR metrics and DDR #2 | Pass Trivy CRITICAL image gate and enforce evidence-backed hybrid retrieval in CI |
| 2026-12-04 | Antigravity | Phase 2 (PR #4): M12 Critic & Guardrails (evidence claim checker, input rail, injection wrapper, budget gates) and M8 Ideation debate loop (Ideator, Gap Analyst, Skeptic) | Tuned M12 token-overlap verifier to strip stopwords and verify cited `evidence_id`s, bounded debate rounds to <=3, and added Gemini/Groq JSON mode with grounded offline fallback for CI | Ensure unsupported Skeptic objections are discarded and deterministic tests run without live keys |

# Submission Screenshot Checklist (`Project.pdf` Section 6.3)

Capture these screenshots with a one-line caption each and attach/append them with `docs/CS4032_Project_Report.pdf`.

## 1. GitHub & CI
1. **Protected `main` ruleset & PR with required checks:** `Settings -> Rules -> Rulesets` on GitHub + any merged PR showing `lint-and-test` and `docker-build-scan` green + 1 approving review.
2. **Merge-conflict PR:** Open **PR #11** (`docs/merge-conflict-demo`) after **PR #10** (`feat/phase6b-jenkins-eval-report`) is merged — capture the GitHub conflict screen on `README.md`, resolve it in the PR, and capture the resolution.
3. **Green & failing GitHub Actions runs:** Actions history showing both a failed `pr-checks` run (e.g., PR #2 PyJWT Trivy CVE or PR #7 `ui` Trivy scan) and a green `pr-checks` run.

## 2. Jenkins Delivery Pipeline (`http://localhost:8081`)
4. **Jenkins setup credentials:** Add File credential ID `idea-validator-kubeconfig` pointing to `D:\dev-cache\kind-internal.kubeconfig`.
5. **Failing & green Jenkins runs:** Run once before configuring `idea-validator-kubeconfig` (or intentionally wrong URL) for the **failing Jenkins run** screenshot, then fix credential and click `Build Now` for the **green Jenkins run** screenshot.

## 3. Kubernetes Cluster (`idea-validator` namespace)
6. **All pods running:** `kubectl -n idea-validator get pods -o wide` (all 17 workload pods `1/1 Running`, `db-migrate` `Completed`).
7. **Rollout & rollback:**
   ```powershell
   kubectl -n idea-validator set image deployment/gateway gateway=localhost:5001/gateway:bad-release-demo
   kubectl -n idea-validator get pods -l app=gateway
   kubectl -n idea-validator rollout undo deployment/gateway
   kubectl -n idea-validator rollout status deployment/gateway
   ```
8. **Calico NetworkPolicy test:** `./scripts/verify-network-policy.ps1` showing `deployment/verdict` blocked (`Errno 101 Network is unreachable`) and `deployment/tool-layer` succeeding (`OK bytes=4501`).

## 4. Web UI Flows (`http://localhost/` — sign in with `student_demo@nu.edu.pk` / `Password123!` or register new user)
9. **Profile + `X-Cache` header:** Open `Profile` tab (`GET /api/profile` showing `X-Cache: HIT`).
10. **Discover results:** Run `Discover` with niche wish `devtools` and capture ranked list + SSE trace log.
11. **Validate (`VerdictCard`), Challenge (U8), What-If v2 (U7), Compare (U9), and `INSUFFICIENT_EVIDENCE` (U10):**
    - Pre-seeded ideas already exist under `History & Compare`; click `Challenge` on a claim and `Apply What-If` for `version 2`.
    - For `INSUFFICIENT_EVIDENCE`, test any niche with `<3` matching sources or capture the `VerdictCard` (`INSUFFICIENT_EVIDENCE`) state shown in `Vitest` / live run.
12. **AgenticOps trace, dashboard & drift report:** Open the `AgentOps` tab showing total runs, cost per verdict, trace steps, and drift freshness (`total_cards=1782`, `drift_detected=false`).

## 5. Retrieval & Kaggle Fine-Tuning Comparison
13. **Retrieval quality gate:** `pytest eval/retrieval -v -s` showing `Hybrid Recall@5 = 1.000`, `MRR = 1.000` vs `Vector MRR = 0.960` across 25 queries.
14. **Kaggle fine-tuning comparison:** Run `jobs/finetune/kaggle_finetune_qwen1_5b.ipynb` on Kaggle free GPU T4 x2, screenshot the output table (`Base` vs `Fine-Tuned` vs `Hosted` + sample failure case), and paste into `docs/report.html` before re-printing the PDF if desired.

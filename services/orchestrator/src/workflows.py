from __future__ import annotations

import asyncio
import contextlib
import hashlib
import os
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from shared.schemas.scoring import DimensionScore, EvidenceItem
from shared.schemas.trace import RunEvent, TraceKind, TraceRecord
from shared.schemas.verdict import (
    ChallengeObjection,
    GateInputs,
    VerdictLabel,
    VerdictRequest,
    VerdictResult,
    WhatIfRequest,
    WhatIfResponse,
)

from .clients import DownstreamClients
from .schemas import (
    ApprovalPrompt,
    DiscoverWorkflowRequest,
    OrchestratorChallengeRequest,
    OrchestratorWhatIfRequest,
    RankedDiscoverItem,
    RunState,
    RunStatus,
    ValidateWorkflowRequest,
)

_VERDICT_RANK = {
    VerdictLabel.GO: 4,
    VerdictLabel.PIVOT: 3,
    VerdictLabel.INSUFFICIENT_EVIDENCE: 2,
    VerdictLabel.NO_GO: 1,
}


class OrchestratorEngine:
    """Runs Discover & Validate state machines with retries, budgets, SSE events, and tracing."""

    def __init__(
        self,
        clients: DownstreamClients | None = None,
        *,
        rubric_version: str | None = None,
    ) -> None:
        self._clients = clients or DownstreamClients()
        self._rubric_version = rubric_version or os.getenv("RUBRIC_VERSION", "r1")
        self._runs: dict[str, RunState] = {}
        self._events: dict[str, list[RunEvent]] = {}
        self._step_seq: dict[str, int] = {}
        self._score_cache: dict[
            str, tuple[list[EvidenceItem], list[DimensionScore], GateInputs]
        ] = {}

    def get_run(self, run_id: str) -> RunState | None:
        return self._runs.get(run_id)

    def get_events(self, run_id: str) -> list[RunEvent]:
        return list(self._events.get(run_id, []))

    def _cache_key(
        self,
        idea_text: str,
        profile_version: int,
        rubric_version: str | None = None,
    ) -> str:
        h = hashlib.sha256(idea_text.strip().encode("utf-8")).hexdigest()[:16]
        rv = rubric_version or self._rubric_version
        return f"{h}:pv={profile_version}:rv={rv}"

    async def _trace(
        self,
        run_id: str,
        *,
        agent: str,
        kind: TraceKind,
        step: str,
        message: str,
        tool: str | None = None,
        input_summary: str = "",
        output_summary: str = "",
        latency_ms: int = 0,
        cost_usd: float = 0.0,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cache_hit: bool = False,
        error: str | None = None,
        model: str | None = None,
    ) -> None:
        seq = self._step_seq.get(run_id, 0) + 1
        self._step_seq[run_id] = seq
        now = datetime.now(UTC)

        run = self._runs[run_id]
        run.total_cost_usd = round(run.total_cost_usd + cost_usd, 6)
        run.tokens_total += tokens_in + tokens_out
        run.current_step = step
        run.updated_at = now

        event = RunEvent(
            run_id=run_id,
            status=run.status.value,
            agent=agent,
            step=step,
            message=message,
            cost_usd=run.total_cost_usd,
            tokens_total=run.tokens_total,
            cache_hit=cache_hit,
            ts=now,
        )
        self._events.setdefault(run_id, []).append(event)

        rec = TraceRecord(
            run_id=run_id,
            step_id=seq,
            parent_step=seq - 1 if seq > 1 else None,
            agent=agent,
            kind=kind,
            tool=tool,
            input=input_summary[:240],
            output=output_summary[:240],
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            retries=0,
            model=model,
            cache_hit=cache_hit,
            error=error,
            ts=now,
        )
        await self._clients.record_trace(rec)

    async def start_validate(self, req: ValidateWorkflowRequest) -> RunState:
        run_id = f"run_{uuid.uuid4().hex[:10]}"
        now = datetime.now(UTC)
        state = RunState(
            run_id=run_id,
            workflow="validate",
            status=RunStatus.RUNNING,
            current_step="intake",
            profile=req.profile,
            idea_id=req.idea_id,
            idea_title=req.idea_title,
            idea_text=req.idea_text,
            deep_search=req.deep_search,
            estimated_hours=req.estimated_hours,
            created_at=now,
            updated_at=now,
        )
        self._runs[run_id] = state
        return await self._continue_validate(run_id)

    async def submit_answer(self, run_id: str, answer: str) -> RunState:
        state = self._runs.get(run_id)
        if state is None:
            raise KeyError(f"Run '{run_id}' not found")
        state.clarifying_answer = answer
        state.idea_text = f"{state.idea_text or ''}. Clarification: {answer}".strip()
        state.status = RunStatus.RUNNING
        await self._trace(
            run_id,
            agent="orchestrator",
            kind=TraceKind.DECISION,
            step="clarification_received",
            message="User answered clarifying question; resuming Validate.",
            input_summary=answer,
            output_summary="resumed",
        )
        return await self._continue_validate(run_id)

    async def submit_approval(self, run_id: str, approved: bool) -> RunState:
        state = self._runs.get(run_id)
        if state is None:
            raise KeyError(f"Run '{run_id}' not found")
        state.approved_deep_search = approved
        state.status = RunStatus.RUNNING
        await self._trace(
            run_id,
            agent="budget_gate",
            kind=TraceKind.DECISION,
            step="budget_decision",
            message=(
                "Deep search approved by user."
                if approved
                else "Deep search declined by user."
            ),
            output_summary="approved" if approved else "declined",
        )
        return await self._continue_validate(run_id)

    async def _continue_validate(self, run_id: str) -> RunState:
        state = self._runs[run_id]
        title = state.idea_title or "Project Idea"
        text = state.idea_text or ""

        # Step 1: M12 Input guardrail
        t0 = time.perf_counter()
        guard = await self._clients.guard_input(f"{title}. {text}")
        await self._trace(
            run_id,
            agent="critic",
            kind=TraceKind.DECISION,
            step="input_rail",
            tool="guard_input",
            input_summary=title,
            output_summary="allowed" if guard.get("allowed") else "blocked",
            latency_ms=int((time.perf_counter() - t0) * 1000),
            message="Input passed guardrail." if guard.get("allowed") else str(guard.get("reason")),
        )
        if not guard.get("allowed"):
            state.status = RunStatus.BLOCKED
            state.error = str(guard.get("reason"))
            return state

        # Step 1b: U5 Clarifying question ONLY if description is underspecified (<30 chars)
        if len(text.strip()) < 30 and not state.clarifying_answer:
            state.status = RunStatus.WAITING_FOR_ANSWER
            state.clarifying_question = (
                "Target user and core workflow are brief — who is the exact user and what "
                "primary problem does this solve?"
            )
            await self._trace(
                run_id,
                agent="orchestrator",
                kind=TraceKind.DECISION,
                step="clarify",
                message=state.clarifying_question,
                output_summary="waiting_for_answer",
            )
            return state

        # Step 1c: U4 Budget approval gate for expensive deep search
        if state.deep_search and state.approved_deep_search is None:
            budget_res = await self._clients.guard_budget(
                {
                    "tokens_used": state.tokens_total,
                    "pages_fetched": 4,
                    "steps_taken": self._step_seq.get(run_id, 0),
                    "cost_usd": state.total_cost_usd,
                    "planned_extra_cost_usd": 0.06,
                    "planned_extra_pages": 16,
                    "approved_by_user": False,
                }
            )
            if budget_res.get("action") == "require_approval":
                state.status = RunStatus.WAITING_FOR_APPROVAL
                state.approval_prompt = ApprovalPrompt(
                    action="deep_search",
                    estimated_cost_usd=float(budget_res.get("projected_cost_usd", 0.06)),
                    reason=str(budget_res.get("reason")),
                )
                await self._trace(
                    run_id,
                    agent="budget_gate",
                    kind=TraceKind.DECISION,
                    step="await_approval",
                    message=state.approval_prompt.reason,
                    output_summary="waiting_for_approval",
                )
                return state

        # Check incremental cache before calling KB + M9
        ckey = self._cache_key(
            f"{title}:{text}",
            state.profile.profile_version,
            self._rubric_version,
        )
        if ckey in self._score_cache:
            ev_items, dim_scores, gate_inputs = self._score_cache[ckey]
            await self._trace(
                run_id,
                agent="validators",
                kind=TraceKind.TOOL_CALL,
                step="score_cache",
                tool="cache_lookup",
                message="Reused cached evidence & dimension scores (nothing changed).",
                output_summary=f"hit:{len(dim_scores)}_scores",
                cache_hit=True,
            )
        else:
            # Optional Step 2a: On-demand scout when deep search is approved
            if state.deep_search and state.approved_deep_search:
                t_sc = time.perf_counter()
                scout_count = 0
                with contextlib.suppress(Exception):
                    sc_resp = await self._clients.scout_on_demand(source="hn", limit=5)
                    scout_count = int(sc_resp.get("count", len(sc_resp.get("cards", []))))
                await self._trace(
                    run_id,
                    agent="scouts",
                    kind=TraceKind.TOOL_CALL,
                    step="on_demand_scout",
                    tool="scout_on_demand",
                    input_summary="hn (limit=5)",
                    output_summary=f"fetched {scout_count} fresh cards",
                    latency_ms=int((time.perf_counter() - t_sc) * 1000),
                    message=f"Deep search triggered on-demand M4 scout ({scout_count} cards).",
                )

            # Step 2: Evidence retrieval from M6
            t_kb = time.perf_counter()
            top_k = 12 if (state.deep_search and state.approved_deep_search) else 6
            kb_resp = await self._clients.search_kb(f"{title} {text}", top_k=top_k)
            ev_items = [EvidenceItem.model_validate(i) for i in kb_resp.get("items", [])]
            await self._trace(
                run_id,
                agent="kb_retriever",
                kind=TraceKind.TOOL_CALL,
                step="evidence",
                tool="search_kb",
                input_summary=title,
                output_summary=f"retrieved {len(ev_items)} evidence items",
                latency_ms=int((time.perf_counter() - t_kb) * 1000),
                message=f"Retrieved {len(ev_items)} evidence items from M6.",
            )

            # Step 3 & 4: Parallel M9 validation scorers + computed features
            t_val = time.perf_counter()
            val_payload: dict[str, Any] = {
                "idea_title": title,
                "idea_text": text,
                "profile": state.profile.model_dump(mode="json"),
                "evidence_items": [e.model_dump(mode="json") for e in ev_items],
            }
            if state.estimated_hours is not None:
                val_payload["estimated_hours"] = state.estimated_hours
            val_resp = await self._clients.validate_score(val_payload)
            dim_scores = [DimensionScore.model_validate(s) for s in val_resp["scores"]]
            gate_inputs = GateInputs.model_validate(val_resp["gate_inputs"])
            fallbacks = int(val_resp.get("fallback_count", 0))
            await self._trace(
                run_id,
                agent="validators",
                kind=TraceKind.LLM_CALL,
                step="parallel_scorers",
                tool="validate_score",
                input_summary=f"{len(ev_items)} evidence items",
                output_summary=f"6 dimension scores (fallbacks={fallbacks})",
                latency_ms=int((time.perf_counter() - t_val) * 1000),
                tokens_in=650,
                tokens_out=180,
                cost_usd=0.0008,
                model="scorer-fallback@v1" if fallbacks > 0 else "scorer-lora@v1",
                message="4 parallel M9 scorers produced 6 evidence-backed dimension scores.",
            )
            self._score_cache[ckey] = (ev_items, dim_scores, gate_inputs)

        # Step 5 & 7: M11 Deterministic Verdict Engine
        t_vrd = time.perf_counter()
        v_req = VerdictRequest(
            idea_id=state.idea_id or "idea_custom",
            version=1,
            run_id=run_id,
            profile=state.profile,
            scores=dim_scores,
            gate_inputs=gate_inputs,
            objections=[],
        )
        v_raw = await self._clients.compute_verdict(v_req.model_dump(mode="json"))
        verdict = VerdictResult.model_validate(v_raw)

        state.evidence_items = ev_items
        state.verdict_request = v_req
        state.verdict = verdict
        state.status = RunStatus.COMPLETED
        await self._trace(
            run_id,
            agent="verdict_engine",
            kind=TraceKind.DECISION,
            step="verdict",
            tool="compute_verdict",
            output_summary=f"{verdict.verdict.value} ({verdict.stability.value}, {verdict.score})",
            latency_ms=int((time.perf_counter() - t_vrd) * 1000),
            message=f"Verdict decided by M11 code: {verdict.verdict.value} ({verdict.score}).",
        )
        return state

    async def start_discover(self, req: DiscoverWorkflowRequest) -> RunState:
        run_id = f"run_{uuid.uuid4().hex[:10]}"
        now = datetime.now(UTC)
        state = RunState(
            run_id=run_id,
            workflow="discover",
            status=RunStatus.RUNNING,
            current_step="intake",
            profile=req.profile,
            niche_wish=req.niche_wish,
            created_at=now,
            updated_at=now,
        )
        self._runs[run_id] = state

        if req.niche_wish.strip():
            guard = await self._clients.guard_input(req.niche_wish)
            if not guard.get("allowed"):
                state.status = RunStatus.BLOCKED
                state.error = str(guard.get("reason"))
                await self._trace(
                    run_id,
                    agent="critic",
                    kind=TraceKind.DECISION,
                    step="input_rail",
                    output_summary="blocked",
                    message=state.error,
                )
                return state

        # Step 2: Niches (M7) + Gap evidence (M6)
        niches_resp = await self._clients.get_niches()
        niches = niches_resp.get("niches", [])[:6]
        query = req.niche_wish.strip() or " ".join(req.profile.interests or ["developer tools"])
        kb_resp = await self._clients.search_kb(query, top_k=8)
        ev_items = [EvidenceItem.model_validate(i) for i in kb_resp.get("items", [])]
        await self._trace(
            run_id,
            agent="analyst_and_kb",
            kind=TraceKind.TOOL_CALL,
            step="niches_and_evidence",
            tool="search_kb",
            input_summary=query,
            output_summary=f"{len(niches)} niches, {len(ev_items)} evidence cards",
            message=f"Selected {len(niches)} niches and {len(ev_items)} gap evidence items.",
        )

        # Step 3-6: M8 Ideator/Gap Analyst/Skeptic debate filtered by M12 Critic
        t_deb = time.perf_counter()
        deb_resp = await self._clients.run_debate(
            {
                "profile": req.profile.model_dump(mode="json"),
                "niche_wish": req.niche_wish,
                "niches": niches,
                "evidence_items": [e.model_dump(mode="json") for e in ev_items],
                "max_rounds": req.max_rounds,
                "max_ideas": req.max_ideas,
            }
        )
        survivors = deb_resp.get("survivors", [])
        await self._trace(
            run_id,
            agent="ideation_debate",
            kind=TraceKind.LLM_CALL,
            step="debate",
            tool="discover_debate",
            output_summary=(
                f"{len(survivors)} survivors across {deb_resp.get('rounds_run')} round(s)"
            ),
            latency_ms=int((time.perf_counter() - t_deb) * 1000),
            tokens_in=500,
            tokens_out=220,
            cost_usd=0.0006,
            message=f"Debate produced {len(survivors)} surviving ideas.",
        )

        # Step 7: Validate each survivor through M9 + M11 in parallel
        async def _validate_candidate(cand: dict[str, Any]) -> RankedDiscoverItem:
            val_resp = await self._clients.validate_score(
                {
                    "idea_title": cand["title"],
                    "idea_text": cand["summary"],
                    "profile": req.profile.model_dump(mode="json"),
                    "evidence_items": [e.model_dump(mode="json") for e in ev_items],
                    "estimated_hours": float(cand.get("estimated_hours", 40.0)),
                }
            )
            scores = [DimensionScore.model_validate(s) for s in val_resp["scores"]]
            gates = GateInputs.model_validate(val_resp["gate_inputs"])
            v_req = VerdictRequest(
                idea_id=cand["candidate_id"],
                version=1,
                run_id=run_id,
                profile=req.profile,
                scores=scores,
                gate_inputs=gates,
            )
            v_raw = await self._clients.compute_verdict(v_req.model_dump(mode="json"))
            verdict = VerdictResult.model_validate(v_raw)
            return RankedDiscoverItem(
                candidate_id=cand["candidate_id"],
                title=cand["title"],
                summary=cand["summary"],
                niche=cand["niche"],
                verdict=verdict,
                short_reason=verdict.reason,
            )

        ranked = list(await asyncio.gather(*[_validate_candidate(c) for c in survivors]))
        ranked.sort(
            key=lambda item: (_VERDICT_RANK.get(item.verdict.verdict, 0), item.verdict.score),
            reverse=True,
        )

        state.evidence_items = ev_items
        state.discover_results = ranked
        state.status = RunStatus.COMPLETED
        await self._trace(
            run_id,
            agent="verdict_engine",
            kind=TraceKind.DECISION,
            step="rank_results",
            output_summary=f"ranked {len(ranked)} ideas",
            message=f"Completed Discover with {len(ranked)} ranked ideas.",
        )
        return state

    async def run_challenge(self, req: OrchestratorChallengeRequest) -> VerdictResult:
        state = self._runs.get(req.run_id)
        if state is None or state.verdict_request is None:
            raise KeyError(f"Completed Validate run '{req.run_id}' not found")

        ch_raw = await self._clients.run_challenge(
            {
                "idea_title": state.idea_title or "Idea",
                "idea_text": state.idea_text or "",
                "dimension": req.dimension.value,
                "claim_to_challenge": req.claim_to_challenge,
                "evidence_items": [e.model_dump(mode="json") for e in state.evidence_items],
            }
        )
        obj = ChallengeObjection.model_validate(ch_raw["objection"])
        updated_req = state.verdict_request.model_copy(
            deep=True,
            update={"objections": [*state.verdict_request.objections, obj]},
        )
        v_raw = await self._clients.compute_verdict(updated_req.model_dump(mode="json"))
        new_verdict = VerdictResult.model_validate(v_raw)
        state.verdict_request = updated_req
        state.verdict = new_verdict
        await self._trace(
            req.run_id,
            agent="critic",
            kind=TraceKind.DECISION,
            step="challenge",
            tool="challenge",
            input_summary=req.claim_to_challenge,
            output_summary=f"accepted={obj.accepted}, verdict={new_verdict.verdict.value}",
            message=str(ch_raw.get("summary")),
        )
        return new_verdict

    async def run_whatif(self, req: OrchestratorWhatIfRequest) -> WhatIfResponse:
        state = self._runs.get(req.run_id)
        if state is None or state.verdict_request is None:
            raise KeyError(f"Completed Validate run '{req.run_id}' not found")

        whatif_req = WhatIfRequest(
            verdict_request=state.verdict_request,
            override_dimension=req.override_dimension,
            override_score=req.override_score,
            override_estimated_hours=req.override_estimated_hours,
            clear_risk_blocker=req.clear_risk_blocker,
            clear_duplicate_product=req.clear_duplicate_product,
        )
        raw = await self._clients.simulate_whatif(whatif_req.model_dump(mode="json"))
        parsed = WhatIfResponse.model_validate(raw)
        state.verdict = parsed.simulated_verdict
        await self._trace(
            req.run_id,
            agent="verdict_engine",
            kind=TraceKind.DECISION,
            step="whatif_v2",
            tool="whatif",
            output_summary=(
                f"v{parsed.simulated_verdict.version} -> {parsed.simulated_verdict.verdict.value}"
            ),
            cache_hit=True,
            message="Reused unchanged evidence & scores; computed version 2 in M11.",
        )
        return parsed

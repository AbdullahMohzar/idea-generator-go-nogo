from __future__ import annotations

from shared.schemas.scoring import (
    ALL_DIMENSIONS,
    FIRST_FIVE_DIMENSIONS,
    DimensionName,
    DimensionScore,
)
from shared.schemas.verdict import (
    ChallengeObjection,
    GateDetail,
    GateInputs,
    GatesReport,
    GateStatus,
    SensitivityFlip,
    SensitivityResult,
    StabilityLabel,
    ThresholdsConfig,
    VerdictConfig,
    VerdictLabel,
    VerdictRequest,
    VerdictResult,
    WhatIfOption,
    WhatIfRequest,
    WhatIfResponse,
)


def apply_challenge_objections(
    scores: list[DimensionScore],
    objections: list[ChallengeObjection],
    thresholds: ThresholdsConfig,
) -> list[DimensionScore]:
    """Applies critic-accepted objections; unsupported objections are discarded."""
    penalties: dict[DimensionName, float] = {d: 0.0 for d in ALL_DIMENSIONS}
    conf_penalties: dict[DimensionName, float] = {d: 0.0 for d in ALL_DIMENSIONS}

    for obj in objections:
        if not obj.accepted:
            continue
        penalties[obj.dimension] = min(
            thresholds.challenge_max_penalty,
            penalties[obj.dimension] + thresholds.challenge_penalty,
        )
        conf_penalties[obj.dimension] += thresholds.challenge_conf_penalty

    adjusted: list[DimensionScore] = []
    for item in scores:
        p = penalties[item.dimension]
        cp = conf_penalties[item.dimension]
        if p == 0.0 and cp == 0.0:
            adjusted.append(item)
            continue
        adjusted.append(
            item.model_copy(
                update={
                    "score": round(max(0.0, item.score - p), 4),
                    "confidence": round(max(0.0, item.confidence - cp), 4),
                }
            )
        )
    return adjusted


def evaluate_gates(
    gate_inputs: GateInputs,
    available_hours: float,
    score_map: dict[DimensionName, DimensionScore],
    thresholds: ThresholdsConfig,
) -> tuple[GatesReport, VerdictLabel | None, str | None]:
    """Evaluates all 4 hard gates in deterministic order."""
    if (
        gate_inputs.n_sources >= thresholds.min_sources
        and gate_inputs.n_platforms >= thresholds.min_platforms
    ):
        evidence_gate = GateDetail(
            status=GateStatus.PASS,
            reason=(
                f"{gate_inputs.n_sources} sources across "
                f"{gate_inputs.n_platforms} platforms."
            ),
        )
    else:
        evidence_gate = GateDetail(
            status=GateStatus.FAIL,
            reason=(
                f"Need at least {thresholds.min_sources} sources on "
                f"{thresholds.min_platforms} platforms; got {gate_inputs.n_sources} "
                f"sources on {gate_inputs.n_platforms} platforms."
            ),
        )

    if gate_inputs.estimated_hours <= available_hours:
        feasibility_gate = GateDetail(
            status=GateStatus.PASS,
            reason=(
                f"Estimated {gate_inputs.estimated_hours:.1f}h fits "
                f"{available_hours:.1f}h available."
            ),
        )
    else:
        gap = gate_inputs.estimated_hours - available_hours
        feasibility_gate = GateDetail(
            status=GateStatus.FAIL,
            reason=(
                f"Estimated {gate_inputs.estimated_hours:.1f}h exceeds student's "
                f"{available_hours:.1f}h by {gap:.1f}h."
            ),
        )

    if not gate_inputs.risk_blocker:
        risk_gate = GateDetail(status=GateStatus.PASS, reason="No legal or safety blocker.")
    else:
        risk_gate = GateDetail(
            status=GateStatus.FAIL,
            reason=f"Risk blocker: {gate_inputs.risk_blocker}",
        )

    diff_score = score_map[DimensionName.DIFFERENTIATION].score
    if not gate_inputs.duplicate_product:
        duplicate_gate = GateDetail(
            status=GateStatus.PASS,
            reason="No same-user duplicate product detected.",
        )
    elif diff_score >= thresholds.duplicate_diff_override:
        duplicate_gate = GateDetail(
            status=GateStatus.PASS,
            reason=(
                f"Overlaps {gate_inputs.duplicate_product} but differentiation "
                f"({diff_score:.2f}) >= {thresholds.duplicate_diff_override:.1f}."
            ),
        )
    else:
        duplicate_gate = GateDetail(
            status=GateStatus.FAIL,
            reason=(
                f"Duplicate of existing product '{gate_inputs.duplicate_product}' "
                f"(differentiation {diff_score:.2f} < {thresholds.duplicate_diff_override:.1f})."
            ),
        )

    report = GatesReport(
        evidence=evidence_gate,
        feasibility=feasibility_gate,
        risk=risk_gate,
        duplicate=duplicate_gate,
    )

    if evidence_gate.status == GateStatus.FAIL:
        return report, VerdictLabel.INSUFFICIENT_EVIDENCE, evidence_gate.reason
    if feasibility_gate.status == GateStatus.FAIL:
        return report, VerdictLabel.NO_GO, feasibility_gate.reason
    if risk_gate.status == GateStatus.FAIL:
        return report, VerdictLabel.NO_GO, risk_gate.reason
    if duplicate_gate.status == GateStatus.FAIL:
        return report, VerdictLabel.NO_GO, duplicate_gate.reason

    return report, None, None


def compute_weighted_score(
    score_values: dict[DimensionName, float],
    weights: dict[DimensionName, float],
) -> float:
    weighted_sum = sum(weights[d] * score_values[d] for d in ALL_DIMENSIONS)
    return round(weighted_sum / 5.0, 4)


def compute_overall_confidence(
    score_map: dict[DimensionName, DimensionScore],
    n_sources: int,
) -> float:
    mean_conf = sum(score_map[d].confidence for d in ALL_DIMENSIONS) / len(ALL_DIMENSIONS)
    source_factor = min(1.0, n_sources / 5.0)
    return round(0.7 * mean_conf + 0.3 * source_factor, 4)


def classify_score(
    score_values: dict[DimensionName, float],
    weights: dict[DimensionName, float],
    thresholds: ThresholdsConfig,
) -> tuple[VerdictLabel, float, DimensionName, str]:
    total = compute_weighted_score(score_values, weights)
    weakest = min(ALL_DIMENSIONS, key=lambda d: (score_values[d], ALL_DIMENSIONS.index(d)))
    floor_breaches = [d for d in FIRST_FIVE_DIMENSIONS if score_values[d] < thresholds.floor]

    if total >= thresholds.T_go and not floor_breaches:
        return (
            VerdictLabel.GO,
            total,
            weakest,
            f"Weighted score {total:.2f} >= {thresholds.T_go:.1f} with no floor breaches.",
        )

    if floor_breaches:
        breached = min(floor_breaches, key=lambda d: score_values[d])
        if total >= thresholds.T_no:
            return (
                VerdictLabel.PIVOT,
                total,
                breached,
                (
                    f"Dimension '{breached.value}' ({score_values[breached]:.2f}) is below "
                    f"floor {thresholds.floor:.1f}; pivot to strengthen {breached.value}."
                ),
            )
        return (
            VerdictLabel.NO_GO,
            total,
            breached,
            (
                f"Weighted score {total:.2f} < {thresholds.T_no:.1f} and floor "
                f"breached on {breached.value}."
            ),
        )

    if total >= thresholds.T_no:
        return (
            VerdictLabel.PIVOT,
            total,
            weakest,
            (
                f"Weighted score {total:.2f} is between {thresholds.T_no:.1f} and "
                f"{thresholds.T_go:.1f}; weakest dimension is {weakest.value} "
                f"({score_values[weakest]:.2f})."
            ),
        )

    return (
        VerdictLabel.NO_GO,
        total,
        weakest,
        f"Weighted score {total:.2f} < {thresholds.T_no:.1f}.",
    )


def _perturb_weights(
    base_weights: dict[DimensionName, float],
    target_dim: DimensionName,
    factor: float,
) -> dict[DimensionName, float]:
    new_target = base_weights[target_dim] * factor
    delta = base_weights[target_dim] - new_target
    others_sum = sum(w for d, w in base_weights.items() if d != target_dim)

    perturbed: dict[DimensionName, float] = {}
    for d, w in base_weights.items():
        if d == target_dim:
            perturbed[d] = new_target
        elif others_sum > 0:
            perturbed[d] = w + delta * (w / others_sum)
        else:
            perturbed[d] = w + delta / (len(base_weights) - 1)
    return perturbed


def run_sensitivity_check(
    base_verdict: VerdictLabel,
    score_map: dict[DimensionName, DimensionScore],
    base_weights: dict[DimensionName, float],
    thresholds: ThresholdsConfig,
) -> tuple[StabilityLabel, SensitivityResult]:
    """Runs 14 deterministic perturbations (12 weight +/-20% + 2 least-confident score +/-1)."""
    score_values = {d: score_map[d].score for d in ALL_DIMENSIONS}
    flips: list[SensitivityFlip] = []
    runs = 0

    delta_frac = thresholds.sensitivity_weight_delta
    for d in ALL_DIMENSIONS:
        for label_dir, factor in (("+", 1.0 + delta_frac), ("-", 1.0 - delta_frac)):
            runs += 1
            pw = _perturb_weights(base_weights, d, factor)
            new_verdict, new_score, _, _ = classify_score(score_values, pw, thresholds)
            if new_verdict != base_verdict:
                flips.append(
                    SensitivityFlip(
                        perturbation=f"weight:{d.value}:{label_dir}{int(delta_frac * 100)}%",
                        original_verdict=base_verdict,
                        new_verdict=new_verdict,
                        new_score=round(new_score, 2),
                    )
                )

    least_confident = min(
        ALL_DIMENSIONS,
        key=lambda d: (score_map[d].confidence, score_map[d].score, ALL_DIMENSIONS.index(d)),
    )
    step = thresholds.sensitivity_score_delta
    for label_dir, delta in (("+", step), ("-", -step)):
        runs += 1
        perturbed_scores = dict(score_values)
        perturbed_scores[least_confident] = min(
            5.0, max(0.0, perturbed_scores[least_confident] + delta)
        )
        new_verdict, new_score, _, _ = classify_score(perturbed_scores, base_weights, thresholds)
        if new_verdict != base_verdict:
            flips.append(
                SensitivityFlip(
                    perturbation=f"score:{least_confident.value}:{label_dir}{step:.1f}",
                    original_verdict=base_verdict,
                    new_verdict=new_verdict,
                    new_score=round(new_score, 2),
                )
            )

    stability = StabilityLabel.BORDERLINE if flips else StabilityLabel.STABLE
    return stability, SensitivityResult(runs=runs, flipped=len(flips), flips=flips)


def _find_what_would_make_go(
    base_verdict: VerdictLabel,
    base_stability: StabilityLabel,
    gates: GatesReport,
    gate_inputs: GateInputs,
    available_hours: float,
    score_map: dict[DimensionName, DimensionScore],
    base_weights: dict[DimensionName, float],
    thresholds: ThresholdsConfig,
    max_options: int = 3,
) -> list[WhatIfOption]:
    if base_verdict == VerdictLabel.GO and base_stability == StabilityLabel.STABLE:
        return []

    options: list[WhatIfOption] = []

    if not gates.all_passed():
        if gates.evidence.status == GateStatus.FAIL:
            need_src = max(0, thresholds.min_sources - gate_inputs.n_sources)
            need_plat = max(0, thresholds.min_platforms - gate_inputs.n_platforms)
            options.append(
                WhatIfOption(
                    change=(
                        f"Gather {need_src} more independent sources and cover "
                        f"{need_plat} more platform(s) to pass the Evidence gate."
                    ),
                    new_score=compute_weighted_score(
                        {d: score_map[d].score for d in ALL_DIMENSIONS}, base_weights
                    ),
                    new_verdict=VerdictLabel.PIVOT,
                    new_stability=StabilityLabel.BORDERLINE,
                )
            )
        if gates.feasibility.status == GateStatus.FAIL:
            gap = gate_inputs.estimated_hours - available_hours
            options.append(
                WhatIfOption(
                    change=(
                        f"Reduce project scope by at least {gap:.0f} hours to fit "
                        "available time."
                    ),
                    dimension=DimensionName.FEASIBILITY,
                    new_score=compute_weighted_score(
                        {d: score_map[d].score for d in ALL_DIMENSIONS}, base_weights
                    ),
                    new_verdict=VerdictLabel.PIVOT,
                    new_stability=StabilityLabel.BORDERLINE,
                )
            )
        if gates.risk.status == GateStatus.FAIL:
            options.append(
                WhatIfOption(
                    change=f"Eliminate risk blocker ({gate_inputs.risk_blocker}).",
                    dimension=DimensionName.RISK,
                    new_score=compute_weighted_score(
                        {d: score_map[d].score for d in ALL_DIMENSIONS}, base_weights
                    ),
                    new_verdict=VerdictLabel.PIVOT,
                    new_stability=StabilityLabel.BORDERLINE,
                )
            )
        if gates.duplicate.status == GateStatus.FAIL:
            options.append(
                WhatIfOption(
                    change=(
                        f"Differentiate from '{gate_inputs.duplicate_product}' until "
                        f"differentiation >= {thresholds.duplicate_diff_override:.1f}."
                    ),
                    dimension=DimensionName.DIFFERENTIATION,
                    target_score=thresholds.duplicate_diff_override,
                    new_score=compute_weighted_score(
                        {d: score_map[d].score for d in ALL_DIMENSIONS}, base_weights
                    ),
                    new_verdict=VerdictLabel.PIVOT,
                    new_stability=StabilityLabel.BORDERLINE,
                )
            )
        return options[:max_options]

    # Try smallest single-dimension bumps (+0.5 steps) that achieve STABLE GO, then GO
    stable_candidates: list[tuple[float, WhatIfOption]] = []
    any_go_candidates: list[tuple[float, WhatIfOption]] = []

    for dim in ALL_DIMENSIONS:
        orig_score = score_map[dim].score
        candidate = round(orig_score + 0.5, 2)
        while candidate <= 5.0 + 1e-9:
            candidate_clamped = min(5.0, candidate)
            mod_map = dict(score_map)
            mod_map[dim] = score_map[dim].model_copy(update={"score": candidate_clamped})
            mod_values = {d: mod_map[d].score for d in ALL_DIMENSIONS}
            v, sc, _, _ = classify_score(mod_values, base_weights, thresholds)
            if v == VerdictLabel.GO:
                stab, _ = run_sensitivity_check(v, mod_map, base_weights, thresholds)
                delta = candidate_clamped - orig_score
                opt = WhatIfOption(
                    change=f"Raise {dim.value} from {orig_score:.1f} to {candidate_clamped:.1f}",
                    dimension=dim,
                    target_score=candidate_clamped,
                    new_score=round(sc, 2),
                    new_verdict=v,
                    new_stability=stab,
                )
                if stab == StabilityLabel.STABLE:
                    stable_candidates.append((delta, opt))
                    break
                any_go_candidates.append((delta, opt))
            candidate += 0.5

    if stable_candidates:
        stable_candidates.sort(key=lambda pair: (pair[0], -pair[1].new_score))
        return [opt for _, opt in stable_candidates[:max_options]]

    if any_go_candidates:
        any_go_candidates.sort(key=lambda pair: (pair[0], -pair[1].new_score))
        return [opt for _, opt in any_go_candidates[:max_options]]

    return []


def compute_verdict(request: VerdictRequest, config: VerdictConfig) -> VerdictResult:
    """Runs the full deterministic M11 decision pipeline (Figure 4 in Project.pdf)."""
    thresholds = config.thresholds
    weights_obj = config.weights_by_goal[request.profile.goal]
    weights = weights_obj.as_dict()

    adjusted_scores = apply_challenge_objections(request.scores, request.objections, thresholds)
    score_map: dict[DimensionName, DimensionScore] = {s.dimension: s for s in adjusted_scores}
    score_values: dict[DimensionName, float] = {d: score_map[d].score for d in ALL_DIMENSIONS}

    gates_report, gate_verdict, gate_reason = evaluate_gates(
        request.gate_inputs,
        request.profile.total_available_hours,
        score_map,
        thresholds,
    )

    confidence = compute_overall_confidence(score_map, request.gate_inputs.n_sources)
    raw_score = compute_weighted_score(score_values, weights)
    weakest = min(ALL_DIMENSIONS, key=lambda d: (score_values[d], ALL_DIMENSIONS.index(d)))

    if gate_verdict is not None:
        what_if = _find_what_would_make_go(
            gate_verdict,
            StabilityLabel.STABLE,
            gates_report,
            request.gate_inputs,
            request.profile.total_available_hours,
            score_map,
            weights,
            thresholds,
        )
        return VerdictResult(
            idea_id=request.idea_id,
            version=request.version,
            run_id=request.run_id,
            verdict=gate_verdict,
            stability=StabilityLabel.STABLE,
            score=round(raw_score, 2),
            confidence=round(confidence, 2),
            gates=gates_report,
            weights={d.value: w for d, w in weights.items()},
            thresholds={
                "T_go": thresholds.T_go,
                "T_no": thresholds.T_no,
                "floor": thresholds.floor,
            },
            scores=adjusted_scores,
            weakest_dimension=weakest,
            reason=gate_reason or "Failed hard gate.",
            what_would_make_go=what_if,
            sensitivity=SensitivityResult(runs=0, flipped=0, flips=[]),
            versions=config.versions,
        )

    if confidence < thresholds.min_confidence:
        return VerdictResult(
            idea_id=request.idea_id,
            version=request.version,
            run_id=request.run_id,
            verdict=VerdictLabel.INSUFFICIENT_EVIDENCE,
            stability=StabilityLabel.STABLE,
            score=round(raw_score, 2),
            confidence=round(confidence, 2),
            gates=gates_report,
            weights={d.value: w for d, w in weights.items()},
            thresholds={
                "T_go": thresholds.T_go,
                "T_no": thresholds.T_no,
                "floor": thresholds.floor,
            },
            scores=adjusted_scores,
            weakest_dimension=weakest,
            reason=(
                f"Overall confidence {confidence:.2f} < {thresholds.min_confidence:.2f}; "
                "abstaining instead of guessing."
            ),
            what_would_make_go=[],
            sensitivity=SensitivityResult(runs=0, flipped=0, flips=[]),
            versions=config.versions,
        )

    verdict, score, weakest_dim, reason = classify_score(score_values, weights, thresholds)
    stability, sensitivity = run_sensitivity_check(verdict, score_map, weights, thresholds)

    what_if = _find_what_would_make_go(
        verdict,
        stability,
        gates_report,
        request.gate_inputs,
        request.profile.total_available_hours,
        score_map,
        weights,
        thresholds,
    )

    return VerdictResult(
        idea_id=request.idea_id,
        version=request.version,
        run_id=request.run_id,
        verdict=verdict,
        stability=stability,
        score=round(score, 2),
        confidence=round(confidence, 2),
        gates=gates_report,
        weights={d.value: w for d, w in weights.items()},
        thresholds={
            "T_go": thresholds.T_go,
            "T_no": thresholds.T_no,
            "floor": thresholds.floor,
        },
        scores=adjusted_scores,
        weakest_dimension=weakest_dim,
        reason=reason,
        what_would_make_go=what_if,
        sensitivity=sensitivity,
        versions=config.versions,
    )


def simulate_what_if(request: WhatIfRequest, config: VerdictConfig) -> WhatIfResponse:
    base = compute_verdict(request.verdict_request, config)

    modified_req = request.verdict_request.model_copy(
        deep=True,
        update={"version": request.verdict_request.version + 1},
    )
    if request.override_dimension is not None and request.override_score is not None:
        modified_req.scores = [
            s.model_copy(update={"score": request.override_score})
            if s.dimension == request.override_dimension
            else s
            for s in modified_req.scores
        ]
    if request.override_estimated_hours is not None:
        modified_req.gate_inputs.estimated_hours = request.override_estimated_hours
    if request.clear_risk_blocker:
        modified_req.gate_inputs.risk_blocker = None
    if request.clear_duplicate_product:
        modified_req.gate_inputs.duplicate_product = None

    simulated = compute_verdict(modified_req, config)
    return WhatIfResponse(
        base_verdict=base,
        simulated_verdict=simulated,
        options=base.what_would_make_go,
    )

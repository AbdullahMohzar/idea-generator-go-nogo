from __future__ import annotations

import asyncio
import json
import sys
import types
from pathlib import Path

from fastapi.testclient import TestClient

from services.scorer.src.main import create_app
from services.scorer.src.rubrics import load_rubrics
from services.scorer.src.scorer import LlamaCppBackend, RubricScorerService
from shared.schemas.scoring import DimensionName, EvidenceItem, ScoreRequest


class ScriptedBackend:
    def __init__(self, responses: list[str], model_name: str) -> None:
        self._responses = list(responses)
        self._model_name = model_name
        self.calls = 0

    async def complete(self, system_prompt: str, user_prompt: str) -> tuple[str, str]:
        self.calls += 1
        text = self._responses.pop(0) if self._responses else "{}"
        return text, self._model_name


def _sample_req(
    dim: DimensionName = DimensionName.DEMAND_PAIN,
    with_ev: bool = True,
) -> ScoreRequest:
    evidence = (
        [
            EvidenceItem(
                evidence_id="card_1#c0",
                card_id="card_1",
                quote="Users complain about slow schema drift checks.",
                source="hackernews",
                url="https://news.ycombinator.com/item?id=1",
            )
        ]
        if with_ev
        else []
    )
    return ScoreRequest(
        idea_title="SQLDrift",
        idea_text="Detect Postgres schema drift in pull requests.",
        dimension=dim,
        rubric_version=f"{dim.value}@v1",
        evidence=evidence,
        features={"n_sources": 4, "n_platforms": 2},
    )


def test_scorer_retry_fallback_and_abstention() -> None:
    rubrics = load_rubrics()
    assert len(rubrics) == 6

    # 1. Primary returns invalid JSON first, then valid JSON on retry -> succeeds without fallback
    primary_retry_ok = ScriptedBackend(
        [
            "NOT VALID JSON",
            json.dumps(
                {
                    "score": 4.0,
                    "confidence": 0.85,
                    "evidence_ids": ["card_1#c0"],
                    "reason": "Clear demand in HN.",
                }
            ),
        ],
        "scorer-lora@v1",
    )
    fallback_unused = ScriptedBackend([], "hosted:gemini")
    app1 = create_app(
        RubricScorerService(
            rubrics,
            primary_backend=primary_retry_ok,
            fallback_backend=fallback_unused,
        )
    )
    with TestClient(app1) as c1:
        assert c1.get("/health").status_code == 200
        assert c1.get("/ready").status_code == 200
        r = c1.post("/score", json=_sample_req().model_dump(mode="json"))
        assert r.status_code == 200
        assert r.json()["score"] == 4.0
        assert r.headers["X-Fallback-Used"] == "false"
        assert r.headers["X-Retries"] == "1"
        assert fallback_unused.calls == 0

    # 2. Primary hallucinates fake evidence_id twice -> triggers fallback
    primary_hallucinate = ScriptedBackend(
        [
            json.dumps(
                {
                    "score": 5.0,
                    "confidence": 0.9,
                    "evidence_ids": ["card_fake#c9"],
                    "reason": "Fake",
                }
            ),
            json.dumps(
                {
                    "score": 5.0,
                    "confidence": 0.9,
                    "evidence_ids": ["card_fake#c9"],
                    "reason": "Fake again",
                }
            ),
        ],
        "scorer-lora@v1",
    )
    fallback_ok = ScriptedBackend(
        [
            json.dumps(
                {
                    "score": 3.5,
                    "confidence": 0.8,
                    "evidence_ids": ["card_1#c0"],
                    "reason": "Fallback grounded score.",
                }
            )
        ],
        "hosted:gemini:gemini-2.5-flash",
    )
    app2 = create_app(
        RubricScorerService(
            rubrics,
            primary_backend=primary_hallucinate,
            fallback_backend=fallback_ok,
        )
    )
    with TestClient(app2) as c2:
        r2 = c2.post("/score", json=_sample_req().model_dump(mode="json"))
        assert r2.status_code == 200
        assert r2.json()["model"] == "hosted:gemini:gemini-2.5-flash"
        assert r2.headers["X-Fallback-Used"] == "true"
        assert r2.headers["X-Retries"] == "1"

        # 3. Empty evidence triggers immediate abstention (score=0, confidence=0)
        r3 = c2.post("/score", json=_sample_req(with_ev=False).model_dump(mode="json"))
        assert r3.status_code == 200
        assert r3.json()["score"] == 0.0
        assert r3.json()["confidence"] == 0.0
        assert r3.json()["evidence_ids"] == []
        assert "scorer_fallbacks_total" in c2.get("/metrics").text


def test_llamacpp_backend_serializes_concurrent_calls(
    tmp_path: Path, monkeypatch: object
) -> None:
    gguf_file = tmp_path / "scorer-qwen25-1.5b-q4_k_m.gguf"
    gguf_file.write_bytes(b"GGUF")

    in_flight = 0
    max_in_flight = 0
    seen_threads: list[int] = []

    class FakeLlama:
        def __init__(
            self,
            *,
            model_path: str,
            n_ctx: int,
            n_threads: int,
            n_threads_batch: int,
            verbose: bool,
        ) -> None:
            seen_threads.append(n_threads)
            assert n_threads_batch == n_threads
            assert n_ctx == 1024
            assert verbose is False

        def create_chat_completion(self, **kwargs: object) -> dict[str, object]:
            nonlocal in_flight, max_in_flight
            import time

            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            time.sleep(0.02)
            in_flight -= 1
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "score": 4.0,
                                    "confidence": 0.9,
                                    "evidence_ids": ["card_1#c0"],
                                    "reason": "Mocked GGUF output.",
                                }
                            )
                        }
                    }
                ]
            }

    fake_mod = types.ModuleType("llama_cpp")
    fake_mod.Llama = FakeLlama  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "llama_cpp", fake_mod)  # type: ignore[attr-defined]
    monkeypatch.setenv("SCORER_N_THREADS", "6")  # type: ignore[attr-defined]
    monkeypatch.setenv("SCORER_MODEL_PATH", str(gguf_file))  # type: ignore[attr-defined]

    rubrics = load_rubrics()
    svc = RubricScorerService(rubrics)
    assert isinstance(svc._primary, LlamaCppBackend)
    assert svc.active_model_name == "scorer-lora-gguf:scorer-qwen25-1.5b-q4_k_m.gguf"

    app = create_app(svc)
    with TestClient(app) as client:
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["active_model"] == "scorer-lora-gguf:scorer-qwen25-1.5b-q4_k_m.gguf"

    async def _run_concurrent() -> list[tuple[str, str]]:
        assert svc._primary is not None
        return list(
            await asyncio.gather(
                svc._primary.complete("sys", "u1"),
                svc._primary.complete("sys", "u2"),
                svc._primary.complete("sys", "u3"),
            )
        )

    results = asyncio.run(_run_concurrent())
    assert len(results) == 3
    assert max_in_flight == 1
    assert seen_threads == [6]
    assert all(m == "scorer-lora-gguf:scorer-qwen25-1.5b-q4_k_m.gguf" for _, m in results)

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
K8S_DIR = REPO_ROOT / "k8s"

EXPECTED_DEPLOYMENTS = {
    "gateway",
    "ui",
    "orchestrator",
    "scouts",
    "tool-layer",
    "kb",
    "analyst",
    "ideation",
    "validators",
    "scorer",
    "verdict",
    "critic",
    "agentops",
}
EXPECTED_STATEFULSETS = {"postgres", "redis", "qdrant"}
EXPECTED_CRONJOBS = {"scout-hn", "scout-github", "scout-yc", "kb-ingestion-freshness"}


def _load_all_manifests() -> list[tuple[Path, dict[str, Any]]]:
    docs: list[tuple[Path, dict[str, Any]]] = []
    for path in sorted(K8S_DIR.glob("*.yaml")):
        raw_docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        for doc in raw_docs:
            if doc is not None:
                docs.append((path, doc))
    return docs


def _iter_pod_specs(doc: dict[str, Any]) -> list[dict[str, Any]]:
    kind = doc.get("kind")
    if kind in {"Deployment", "StatefulSet", "Job"}:
        return [doc["spec"]["template"]["spec"]]
    if kind == "CronJob":
        return [doc["spec"]["jobTemplate"]["spec"]["template"]["spec"]]
    return []


def test_all_k8s_manifests_parse_and_target_namespace() -> None:
    docs = _load_all_manifests()
    assert len(docs) >= 30

    for path, doc in docs:
        assert "apiVersion" in doc, f"Missing apiVersion in {path.name}"
        assert "kind" in doc, f"Missing kind in {path.name}"
        meta = doc.get("metadata", {})
        assert meta.get("name"), f"Missing metadata.name in {path.name}"
        if doc["kind"] != "Namespace":
            assert meta.get("namespace") == "idea-validator", (
                f"{path.name} ({doc['kind']}/{meta.get('name')}) wrong namespace"
            )


def test_required_workloads_and_policies_present() -> None:
    docs = _load_all_manifests()
    by_kind: dict[str, set[str]] = {}
    for _, doc in docs:
        by_kind.setdefault(doc["kind"], set()).add(doc["metadata"]["name"])

    assert "idea-validator" in by_kind.get("Namespace", set())
    assert EXPECTED_DEPLOYMENTS.issubset(by_kind.get("Deployment", set()))
    assert EXPECTED_STATEFULSETS.issubset(by_kind.get("StatefulSet", set()))
    assert EXPECTED_CRONJOBS.issubset(by_kind.get("CronJob", set()))
    assert {"db-migrate", "evaluation-harness", "model-import"}.issubset(by_kind.get("Job", set()))
    assert "idea-validator-ingress" in by_kind.get("Ingress", set())
    assert "gateway-hpa" in by_kind.get("HorizontalPodAutoscaler", set())


def test_deployments_and_containers_hardened_and_pinned() -> None:
    docs = _load_all_manifests()
    for path, doc in docs:
        for pod_spec in _iter_pod_specs(doc):
            assert pod_spec.get("automountServiceAccountToken") is False, path.name
            pod_sec = pod_spec.get("securityContext", {})
            assert pod_sec.get("runAsNonRoot") is True, (
                f"{path.name}/{doc['metadata']['name']} must set runAsNonRoot: true"
            )
            for container in pod_spec.get("containers", []):
                image = container.get("image", "")
                assert image, f"{path.name}/{container.get('name')} missing image"
                assert not image.endswith(":latest"), (
                    f"{path.name}/{container.get('name')} uses unpinned/:latest image '{image}'"
                )
                c_sec = container.get("securityContext", {})
                assert c_sec.get("allowPrivilegeEscalation") is False
                res = container.get("resources", {})
                assert res.get("requests"), (
                    f"{path.name}/{container.get('name')} missing resource requests"
                )
                assert res.get("limits"), (
                    f"{path.name}/{container.get('name')} missing resource limits"
                )

        if doc["kind"] == "Deployment":
            strategy = doc["spec"].get("strategy", {})
            assert strategy.get("type") == "RollingUpdate"
            assert strategy["rollingUpdate"].get("maxUnavailable") == 0
            for container in doc["spec"]["template"]["spec"]["containers"]:
                assert container.get("readinessProbe"), (
                    f"{doc['metadata']['name']} missing readinessProbe"
                )
                assert container.get("livenessProbe"), (
                    f"{doc['metadata']['name']} missing livenessProbe"
                )


def test_network_policy_isolates_internet_to_tool_layer_only() -> None:
    policies = list(
        yaml.safe_load_all((K8S_DIR / "50-network-policies.yaml").read_text(encoding="utf-8"))
    )
    by_name = {p["metadata"]["name"]: p for p in policies if p is not None}
    assert "default-deny-egress" in by_name
    assert "allow-ui-to-gateway-only" in by_name
    assert "allow-tool-layer-internet-egress" in by_name

    external_egress_policies = []
    for name, policy in by_name.items():
        for rule in policy.get("spec", {}).get("egress", []):
            for dest in rule.get("to", []):
                if "ipBlock" in dest and dest["ipBlock"].get("cidr") == "0.0.0.0/0":
                    external_egress_policies.append(name)

    assert external_egress_policies == ["allow-tool-layer-internet-egress"]
    tool_selector = by_name["allow-tool-layer-internet-egress"]["spec"]["podSelector"]
    assert tool_selector.get("matchLabels") == {"app": "tool-layer"}


def test_secrets_example_contains_no_real_credentials() -> None:
    secret_doc = yaml.safe_load((K8S_DIR / "02-secrets.example.yaml").read_text(encoding="utf-8"))
    assert secret_doc["kind"] == "Secret"
    for key, val in secret_doc.get("stringData", {}).items():
        assert val == "", f"Secret placeholder key '{key}' must be empty string"

"""Review-only Osaka Namespace PSA v1.36 contract; no live admission proof.

Infra Helm create_namespace=true may create this Namespace first. Application
admission MUST be owner-reviewed before any G5 activation.
"""
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[5]
CANDIDATE = ROOT / "networking/namespace-osaka-proposal.yaml"
EXPECTED = {
    "name": "labbit",
    "istio-injection": "enabled",
    "pod-security.kubernetes.io/enforce": "restricted",
    "pod-security.kubernetes.io/enforce-version": "v1.36",
    "pod-security.kubernetes.io/warn": "restricted",
    "pod-security.kubernetes.io/warn-version": "v1.36",
    "pod-security.kubernetes.io/audit": "restricted",
    "pod-security.kubernetes.io/audit-version": "v1.36",
}


def validate_namespace(doc):
    assert doc["apiVersion"] == "v1"
    assert doc["kind"] == "Namespace"
    assert set(doc) == {"apiVersion", "kind", "metadata"}
    assert doc["metadata"]["name"] == "labbit"
    assert doc["metadata"]["annotations"] == {
        "labbit.io/dr-status": "proposal-not-deployable"
    }
    assert doc["metadata"]["labels"] == EXPECTED


def test_osaka_namespace_candidate_restricts_all_three_psa_modes_v136():
    doc = yaml.safe_load(CANDIDATE.read_text(encoding="utf-8"))
    validate_namespace(doc)
    # Read-only comparison to existing Local source, NOT Osaka admission evidence.
    local = yaml.safe_load((REPO / "apps/local/namespace.yaml").read_text(encoding="utf-8"))
    assert local["metadata"]["labels"] == EXPECTED


@pytest.mark.parametrize(("field", "value"), [
    ("pod-security.kubernetes.io/enforce", "baseline"),
    ("pod-security.kubernetes.io/enforce-version", "latest"),
    ("pod-security.kubernetes.io/warn", "baseline"),
    ("pod-security.kubernetes.io/audit-version", "v1.35"),
    ("istio-injection", "disabled"),
    ("name", "osaka"),
])
def test_osaka_namespace_security_drift_fails(field, value):
    doc = yaml.safe_load(CANDIDATE.read_text(encoding="utf-8"))
    mutated = deepcopy(doc)
    mutated["metadata"]["labels"][field] = value
    with pytest.raises(AssertionError):
        validate_namespace(mutated)


def test_osaka_namespace_proposal_not_registered_in_active_argo():
    # A standalone Namespace proposal is not applied until Infra/Platform
    # agree on label ownership and the first Pod admission sequence.
    for root in ("bootstrap", "apps"):
        for file in (REPO / root).rglob("*.yaml"):
            content = file.read_text(encoding="utf-8")
            assert "networking/namespace-osaka-proposal.yaml" not in content
            assert "namespace-osaka-proposal.yaml" not in content

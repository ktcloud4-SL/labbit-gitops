"""LBT-59 PR38 staged Delivery values: present but deliberately NOT deployed.

Source: labbit-infra Draft #38 current handoff; a synthetic PR38 fixture is used,
not live Terraform outputs. 0 replicas / Argo remains on the ORIGINAL values.
"""
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from check_infra_delivery_handoff import check
from test_infra_pr38_handoff import sample
from verify_handoff_candidate_render import recreate_gate

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ROOT / "handoff-candidates"


def candidate(name):
    return yaml.safe_load(
        (CANDIDATES / f"{name}-handoff-values.yaml").read_text(encoding="utf-8")
    )


def test_candidate_source_contract_matches_after_explicit_future_replicas_only():
    f, boot, _, _ = sample()
    b, w = deepcopy(candidate("backend")), deepcopy(candidate("web"))
    # Project ONLY a synthetic copy to future activation profile and
    # newer official Chart strategy schema; this does not render #96 or grant GO.
    assert b["replicaCount"] == w["replicaCount"] == 0
    assert b.get("deploymentStrategy") == {"type": "Recreate"}
    b["strategy"] = b.pop("deploymentStrategy")
    b["replicaCount"] = w["replicaCount"] = 1
    assert check(f, boot, b, w) == []


@pytest.mark.parametrize("name", ["backend", "web"])
def test_candidates_remain_zero_and_unreferenced_by_argo(name):
    values = candidate(name)
    app = yaml.safe_load(
        (ROOT / "argocd" / f"{name}-application.yaml").read_text(encoding="utf-8")
    )
    assert values["replicaCount"] == 0
    assert app["spec"]["source"]["helm"]["valueFiles"] == [
        f"../../environments/aws-osaka/proposals/LBT-59-osaka-delivery/values/{name}-values.yaml"
    ]
    assert "handoff-candidates" not in str(app)
    assert "syncPolicy" not in app["spec"]
    assert app["spec"]["source"]["targetRevision"] == "REPLACE_WITH_APPROVED_SHA"


def test_backend_gitops_owns_sa_and_infra_owns_csi_without_real_secret():
    b = candidate("backend")
    assert b["serviceAccount"]["name"] == "backend"
    assert b["serviceAccount"]["create"] is True
    assert b["env"] and {
        e["name"]: e["value"] for e in b["env"]
    }["LABBIT_DATABASE_DSN_FILE"] == "/var/secrets/labbit/db-dsn"
    mount, = b["secretFileMounts"]
    assert mount["mountPath"] == "/var/secrets/labbit"
    assert mount["readOnly"] is True
    assert mount["csi"]["driver"] == "secrets-store.csi.k8s.io"
    assert mount["csi"]["readOnly"] is True
    assert mount["csi"]["volumeAttributes"]["secretProviderClass"] == "labbit-db-secret-provider"
    assert b["deploymentStrategy"] == {"type": "Recreate"}
    assert "strategy" not in b  # Current local Chart cannot render it; pending owner integration.
    assert {e["name"]: e["value"] for e in b["env"]}["LABBIT_RUNTIME_ROLES"] == "api,realtime"
    assert "worker" not in {e["name"]: e["value"] for e in b["env"]}["LABBIT_RUNTIME_ROLES"].split(",")
    assert {e["name"]: e["value"] for e in b["env"]}["LABBIT_PUBLIC_ORIGIN"] == "https://unconfigured-dr-host.invalid"


@pytest.mark.parametrize("name", ["backend", "web"])
def test_infra_node_and_sidecar_resource_contract(name):
    v = candidate(name)
    assert v["nodeSelector"] == {"labbit.io/node-role": "service"}
    assert v["podAnnotations"] == {
        "sidecar.istio.io/inject": "true",
        "sidecar.istio.io/proxyCPU": "100m",
        "sidecar.istio.io/proxyMemory": "128Mi",
        "sidecar.istio.io/proxyMemoryLimit": "256Mi",
    }
    if name == "backend":
        assert v["resources"] == {
            "requests": {"cpu": "1000m", "memory": "384Mi"},
            "limits": {"memory": "512Mi"},
        }
    else:
        assert v["serviceAccount"]["name"] == "web"
        assert v["serviceAccount"]["create"] is True


@pytest.mark.parametrize(("name", "mutation", "expected"), [
    ("backend", "missing-sa-owner", "backend.service_account_create"),
    ("backend", "worker-on", "backend.roles"),
    ("backend", "remove-csi", "backend.csi_mount"),
    ("backend", "wrong-spc", "backend.csi_spc"),
    ("backend", "wrong-resources", "backend.resources"),
    ("web", "wrong-selector", "web.node_selector"),
])
def test_candidate_contract_detects_negative_changes(name, mutation, expected):
    f, boot, _, _ = sample()
    b, w = deepcopy(candidate("backend")), deepcopy(candidate("web"))
    b["replicaCount"] = w["replicaCount"] = 1
    v = b if name == "backend" else w
    if mutation == "missing-sa-owner":
        v["serviceAccount"]["create"] = False
    elif mutation == "worker-on":
        next(e for e in v["env"] if e["name"] == "LABBIT_RUNTIME_ROLES")["value"] = "api,realtime,worker"
    elif mutation == "remove-csi":
        v["secretFileMounts"] = []
    elif mutation == "wrong-spc":
        v["secretFileMounts"][0]["csi"]["volumeAttributes"]["secretProviderClass"] = "wrong"
    elif mutation == "wrong-resources":
        v["resources"]["requests"]["cpu"] = "100m"
    elif mutation == "wrong-selector":
        v["nodeSelector"] = {}
    assert expected in check(f, boot, b, w)

@pytest.mark.parametrize(("strategy", "expected"), [
    (None, "PENDING_CHART"),
    ({"type": "Recreate"}, "RECREATE_RENDERED_STATIC_ONLY"),
])
def test_recreate_handoff_non_strict_static_classification(strategy, expected):
    assert recreate_gate(strategy) == expected


def test_recreate_handoff_strict_gate_rejects_unimplemented_chart():
    with pytest.raises(AssertionError, match="PENDING_CHART"):
        recreate_gate(None, require_recreate=True)


def test_recreate_handoff_strict_gate_accepts_exact_chart_result_not_g5():
    assert recreate_gate(
        {"type": "Recreate"}, require_recreate=True
    ) == "RECREATE_RENDERED_STATIC_ONLY"


@pytest.mark.parametrize("strategy", [
    {"type": "RollingUpdate"}, {"type": "Recreate", "rollingUpdate": {"maxUnavailable": 1}},
    {}, {"type": "Recreate", "unapproved": True},
])
def test_recreate_handoff_rejects_unexpected_rendered_strategy(strategy):
    with pytest.raises(AssertionError, match="Unexpected Backend rollout strategy"):
        recreate_gate(strategy)

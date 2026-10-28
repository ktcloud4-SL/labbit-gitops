"""Fail on unexpected drift between Seoul production values and inert Osaka proposal.

This is deliberately NOT a deployment-readiness gate. Documented differences
remain unsafe until the appropriate Osaka Infra/DR approvals are completed.
"""
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

PROPOSAL = Path(__file__).resolve().parents[1]
REPO = PROPOSAL.parents[3]
SEOUL = REPO / "environments/aws-seoul/apps"


def read_yaml(path):
    with path.open("r", encoding="utf-8") as f:
        result = yaml.safe_load(f)
    assert isinstance(result, dict), f"expected mapping: {path}"
    return result


def normalize_env(env):
    assert isinstance(env, list)
    keys = [item["name"] for item in env]
    assert len(keys) == len(set(keys)), "duplicate environment variable name"
    return {item["name"]: item for item in env}


@pytest.mark.parametrize("component", ["backend", "web"])
def test_seoul_baseline_contract_no_unreviewed_drift(component):
    seoul = read_yaml(SEOUL / f"{component}-values.yaml")
    candidate = read_yaml(PROPOSAL / "values" / f"{component}-values.yaml")
    expected = deepcopy(seoul)

    # Intentional inert differences; MUST NOT be copied into active delivery
    # without a new ADR/owner review and DR Gate approval.
    expected["replicaCount"] = 0
    expected["nodeSelector"] = {}
    expected["affinity"] = {}
    expected["serviceAccount"]["name"] = f"osaka-{component}"

    if component == "backend":
        expected["metrics"] = {"enabled": False}  # observability NOT ready
        expected["secretFileMounts"] = []  # Osaka CSI/Pod Identity NOT ready
        seoul_env = normalize_env(expected["env"])
        assert seoul_env["LABBIT_PUBLIC_ORIGIN"]["value"] == (
            "https://labbit.jinnythecloud.cloud"
        ), "unexpected Seoul production host; review cutover contract"
        seoul_env["LABBIT_PUBLIC_ORIGIN"]["value"] = (
            "https://unconfigured-dr-host.invalid"
        )
        # DR standby MUST NOT dispatch worker operations before fencing/DB approval.
        assert seoul_env["LABBIT_RUNTIME_ROLES"]["value"] == "api,realtime,worker"
        seoul_env["LABBIT_RUNTIME_ROLES"]["value"] = "api,realtime"
        # Tracing endpoint is Seoul-specific and awaits Osaka Alloy routing.
        expected["env"] = [
            value for key, value in seoul_env.items() if not key.startswith("OTEL_")
        ]
        normalize_env(candidate["env"])
        assert candidate["secretFileMounts"] == []
    else:
        assert seoul["secretFileMounts"] == []
        assert candidate["secretFileMounts"] == []

    # Every field not deliberately changed above must match the latest Seoul
    # image, ports, health probes, privileges, resource limits and contracts.
    assert candidate == expected, (
        f"{component}: Osaka proposal drifted from current Seoul baseline; "
        "review the difference and explicitly update this contract"
    )


def test_known_activation_blockers_are_still_explicit():
    backend = read_yaml(PROPOSAL / "values/backend-values.yaml")
    apps = []
    for component in ("backend", "web"):
        app = read_yaml(PROPOSAL / f"argocd/{component}-application.yaml")
        apps.append(app)
        assert app["spec"]["source"]["targetRevision"] == "REPLACE_WITH_APPROVED_SHA"
        assert app["spec"]["destination"]["name"] == (
            "REPLACE_WITH_APPROVED_OSAKA_ARGO_CLUSTER"
        )
    assert backend["metrics"]["enabled"] is False
    assert backend["secretFileMounts"] == []
    assert backend["replicaCount"] == 0
    assert all(
        read_yaml(PROPOSAL / f"values/{component}-values.yaml")["replicaCount"] == 0
        for component in ("backend", "web")
    )
    assert len(apps) == 2

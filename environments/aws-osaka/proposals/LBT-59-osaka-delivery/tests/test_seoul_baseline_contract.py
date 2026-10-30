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
        # Seoul activated Preview in #92; Osaka stays inert without Preview or
        # Worker until the separate region, host, and DB approval gates pass.
        # The old pre-Preview baseline is also accepted for branch-only QA;
        # any other role combination must fail rather than silently propagate.
        roles = seoul_env["LABBIT_RUNTIME_ROLES"]["value"]
        assert roles in ("api,realtime,worker", "api,realtime,worker,preview"), (
            "unexpected Seoul runtime role changes; review DR dependencies"
        )
        seoul_preview = roles.endswith(",preview")
        preview_env = {
            "LABBIT_PREVIEW_ALLOWED_PORTS": "3000",
            "LABBIT_PREVIEW_SESSION_TTL": "5m",
            "LABBIT_PREVIEW_ORIGIN_TEMPLATE": "https://{sessionId}.preview.jinnythecloud.cloud",
        }
        for key, approved_value in preview_env.items():
            if seoul_preview:
                assert seoul_env[key]["value"] == approved_value, (
                    f"unreviewed Seoul Preview setting: {key}"
                )
            else:
                assert key not in seoul_env, f"Preview env without Seoul Preview role: {key}"
        seoul_env["LABBIT_RUNTIME_ROLES"]["value"] = "api,realtime"
        # Tracing/Preview endpoints and DNS are Seoul-specific, not Osaka
        # activation inputs. Removing these from the expected candidate is
        # deliberate; worker and Preview must stay off in Osaka Draft.
        expected["env"] = [
            value for key, value in seoul_env.items()
            if not key.startswith(("OTEL_", "LABBIT_PREVIEW_"))
        ]
        normalize_env(candidate["env"])
        assert candidate["secretFileMounts"] == []
    else:
        # Seoul retains Service 80; Osaka deliberately matches the Pod port.
        assert seoul["service"]["port"] == 80, "Seoul Web port changed; review routing"
        expected["service"]["port"] = 8080
        assert seoul["secretFileMounts"] == []
        assert candidate["secretFileMounts"] == []

    # Only the immutable-looking image *tag* is a separately reviewed
    # proposal snapshot. Repository and imagePullPolicy are still part of
    # the Seoul source contract and MUST NOT drift unnoticed.
    # test_proposal and verify_helm_render keep the candidate tag itself
    # explicitly pinned; a G5 release/digest requires new owner approval.
    expected["image"]["tag"] = candidate["image"]["tag"]
    assert candidate == expected, (
        f"{component}: Osaka proposal drifted from current Seoul baseline; "
        "review the difference and explicitly update this contract"
    )



@pytest.mark.parametrize("component", ["backend", "web"])
def test_seoul_image_delivery_does_not_implicitly_promote_osaka_image(monkeypatch, component):
    """Only the Seoul source image changes; inert Osaka stays explicitly pinned."""
    original = read_yaml
    seoul_path = SEOUL / f"{component}-values.yaml"
    reviewed_image = original(PROPOSAL / "values" / f"{component}-values.yaml")["image"]

    def with_new_seoul_image(path):
        config = original(path)
        if path == seoul_path:
            config["image"]["tag"] = "sha-unreviewed-delivery"
        return config

    monkeypatch.setitem(globals(), "read_yaml", with_new_seoul_image)
    test_seoul_baseline_contract_no_unreviewed_drift(component)
    assert original(PROPOSAL / "values" / f"{component}-values.yaml")["image"] == reviewed_image


@pytest.mark.parametrize("component", ["backend", "web"])
def test_non_image_seoul_drift_still_requires_review_after_image_delivery(monkeypatch, component):
    """Do not use the image exemption to silently absorb ports or runtime drift."""
    original = read_yaml
    seoul_path = SEOUL / f"{component}-values.yaml"

    def with_unreviewed_changes(path):
        config = original(path)
        if path == seoul_path:
            config["image"]["tag"] = "sha-unreviewed-delivery"
            config["service"]["targetPort"] = 9999
        return config

    monkeypatch.setitem(globals(), "read_yaml", with_unreviewed_changes)
    with pytest.raises(AssertionError, match="drifted from current Seoul baseline"):
        test_seoul_baseline_contract_no_unreviewed_drift(component)



@pytest.mark.parametrize("component", ["backend", "web"])
@pytest.mark.parametrize("image_field", ["repository", "pullPolicy"])
def test_seoul_image_repository_and_pull_policy_drift_still_fail(
    monkeypatch, component, image_field
):
    """The tag is pinned separately, NOT the whole security-sensitive image block."""
    original = read_yaml
    seoul_path = SEOUL / f"{component}-values.yaml"

    def with_unreviewed_image_policy(path):
        config = original(path)
        if path == seoul_path:
            config["image"]["tag"] = "sha-unreviewed-delivery"
            config["image"][image_field] = (
                "unapproved.invalid/alternate-image"
                if image_field == "repository" else "Always"
            )
        return config

    monkeypatch.setitem(globals(), "read_yaml", with_unreviewed_image_policy)
    with pytest.raises(AssertionError, match="drifted from current Seoul baseline"):
        test_seoul_baseline_contract_no_unreviewed_drift(component)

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

"""Synthetic rendered-manifest CLI tests for safe pending-vs-failure handling.

A pending opt-in Chart is exit 3 ONLY after Backend AND Web are validated.
Manifest regression must exit 1, even if Backend strategy is still missing.
These do not simulate Kubernetes admission, Pod Identity or AWS/G5 readiness.
"""
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


CHECKER = Path(__file__).with_name("verify_handoff_candidate_render.py")
from test_render_guard_negative import fixture
from verify_helm_render import (
    HANDOFF_ANNOTATIONS, HANDOFF_BACKEND_RESOURCES,
    HANDOFF_CSI_VOLUME, HANDOFF_CSI_MOUNT,
)
from copy import deepcopy


def fixture_render(tmp_path, strategy=None, bad_web=False, bad_csi=False, web_strategy=None):
    result = []
    for name in ("backend", "web"):
        documents = deepcopy(fixture(name))
        deployment = next(d for d in documents if d["kind"] == "Deployment")
        pod = deployment["spec"]["template"]
        pod["metadata"]["annotations"] = deepcopy(HANDOFF_ANNOTATIONS)
        pod["spec"]["nodeSelector"] = {"labbit.io/node-role": "service"}
        # Handoff values now use GitOps-created backend/web SA, not Infra SA.
        # Keep the legacy inert release names for Deployment/Service only.
        sa = next(d for d in documents if d["kind"] == "ServiceAccount")
        sa["metadata"]["name"] = name
        pod["spec"]["serviceAccountName"] = name
        if name == "backend":
            app = pod["spec"]["containers"][0]
            app["resources"] = deepcopy(HANDOFF_BACKEND_RESOURCES)
            app["volumeMounts"] = [deepcopy(HANDOFF_CSI_MOUNT)]
            pod["spec"]["volumes"] = [deepcopy(HANDOFF_CSI_VOLUME)]
            if bad_csi:
                pod["spec"]["volumes"][0]["csi"]["volumeAttributes"]["secretProviderClass"] = "wrong"
            rollout = strategy
        else:
            if bad_web:
                pod["spec"]["nodeSelector"] = {"labbit.io/node-role": "unreviewed"}
            rollout = web_strategy
        if rollout is not None:
            deployment["spec"]["strategy"] = rollout
        f = tmp_path / f"{name}.yaml"
        f.write_text(yaml.safe_dump_all(documents, sort_keys=True), encoding="utf-8")
        result.append(str(f))
    return result


def execute(tmp_path, **kwargs):
    paths = fixture_render(tmp_path, **kwargs)
    return subprocess.run(
        [sys.executable, str(CHECKER), *paths, "--require-recreate"],
        capture_output=True, text=True, check=False,
    )


def test_unimplemented_chart_has_distinct_pending_exit_after_valid_manifests(tmp_path):
    result = execute(tmp_path)
    assert result.returncode == 3
    assert "PENDING_CHART:" in result.stdout
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("bad_input", [
    {"bad_web": True}, {"bad_csi": True},
])
def test_real_manifest_error_is_not_masked_as_pending(tmp_path, bad_input):
    result = execute(tmp_path, **bad_input)
    assert result.returncode == 1
    assert "PENDING_CHART:" not in result.stdout


def test_valid_recreate_is_static_only_not_activation(tmp_path):
    result = execute(tmp_path, strategy={"type": "Recreate"})
    assert result.returncode == 0
    assert "RECREATE_RENDERED_STATIC_ONLY" in result.stdout
    assert "NOT deploy approved" in result.stdout


def test_unapproved_rolling_update_is_a_hard_failure(tmp_path):
    result = execute(tmp_path, strategy={"type": "RollingUpdate"})
    assert result.returncode == 1
    assert "PENDING_CHART:" not in result.stdout


def test_bad_web_does_not_become_pending_even_when_recreate_is_present(tmp_path):
    result = execute(tmp_path, strategy={"type": "Recreate"}, bad_web=True)
    assert result.returncode == 1
    assert "PENDING_CHART:" not in result.stdout

@pytest.mark.parametrize("backend_strategy", [None, {"type": "Recreate"}])
def test_recreate_unexpected_web_rollout_is_hard_failure_not_pending(
    tmp_path, backend_strategy
):
    result = execute(
        tmp_path, strategy=backend_strategy, web_strategy={"type": "Recreate"}
    )
    assert result.returncode == 1
    assert "Web Recreate/unreviewed rollout strategy" in result.stderr
    assert "PENDING_CHART:" not in result.stdout


def test_explicit_web_rolling_update_keeps_backend_recreate_independent(tmp_path):
    result = execute(
        tmp_path, strategy={"type": "Recreate"},
        web_strategy={"type": "RollingUpdate", "rollingUpdate": {"maxUnavailable": 1}},
    )
    assert result.returncode == 0
    assert "NOT deploy approved" in result.stdout


@pytest.mark.parametrize("strategy", [None, {"type": "Recreate"}])
@pytest.mark.parametrize("change", [
    "service-selector", "missing-probe", "duplicate-worker", "extra-job",
    "extra-volume", "duplicate-sa", "missing-sa", "web-secret", "token-automount",
])
def test_candidate_manifest_errors_fail_before_pending(tmp_path, strategy, change):
    """Regress the actual false-PENDING cases using complete render fixtures."""
    paths = fixture_render(tmp_path, strategy=strategy)
    component = 1 if change == "web-secret" else 0
    path = Path(paths[component])
    docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
    dep = next(d for d in docs if d["kind"] == "Deployment")
    pod = dep["spec"]["template"]["spec"]
    app = pod["containers"][0]
    if change == "service-selector":
        next(d for d in docs if d["kind"] == "Service")["spec"]["selector"] = {"app": "wrong"}
    elif change == "missing-probe":
        app.pop("readinessProbe")
    elif change == "duplicate-worker":
        app["env"].append({"name": "LABBIT_RUNTIME_ROLES", "value": "api,realtime,worker"})
    elif change == "extra-job":
        docs.append({"apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": "unexpected"}})
    elif change == "extra-volume":
        pod["volumes"].append({"name": "unreviewed", "emptyDir": {}})
    elif change == "duplicate-sa":
        docs.append({"apiVersion": "v1", "kind": "ServiceAccount", "metadata": {"name": "osaka-backend"}})
    elif change == "missing-sa":
        docs = [d for d in docs if d["kind"] != "ServiceAccount"]
    elif change == "web-secret":
        docs.append({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "synthetic-only"}})
    elif change == "token-automount":
        pod["automountServiceAccountToken"] = True
    path.write_text(yaml.safe_dump_all(docs), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CHECKER), *paths, "--require-recreate"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert "PENDING_CHART:" not in result.stdout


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
SIDECAR = {
    "sidecar.istio.io/inject": "true",
    "sidecar.istio.io/proxyCPU": "100m",
    "sidecar.istio.io/proxyMemory": "128Mi",
    "sidecar.istio.io/proxyMemoryLimit": "256Mi",
}


def fixture_render(tmp_path, strategy=None, bad_web=False, bad_csi=False, web_strategy=None):
    pod_backend = {
        "metadata": {"annotations": SIDECAR},
        "spec": {
            "nodeSelector": {"labbit.io/node-role": "service"},
            "serviceAccountName": "osaka-backend",
            "containers": [{
                "name": "common-app",
                "resources": {
                    "requests": {"cpu": "1000m", "memory": "384Mi"},
                    "limits": {"memory": "512Mi"},
                },
                "env": [
                    {"name": "LABBIT_RUNTIME_ROLES", "value": "api,realtime"},
                    {"name": "LABBIT_DATABASE_DSN_FILE", "value": "/var/secrets/labbit/db-dsn"},
                ],
                "volumeMounts": [{"name": "osaka-db-dsn",
                                  "mountPath": "/var/secrets/labbit",
                                  "readOnly": True}],
            }],
            "volumes": [{
                "name": "osaka-db-dsn",
                "csi": {
                    "driver": "secrets-store.csi.k8s.io",
                    "readOnly": True,
                    "volumeAttributes": {
                        "secretProviderClass": "wrong" if bad_csi else "labbit-db-secret-provider",
                    },
                },
            }],
        },
    }
    backend_spec = {"replicas": 0, "template": pod_backend}
    if strategy is not None:
        backend_spec["strategy"] = strategy
    backend = {"kind": "Deployment", "spec": backend_spec}

    pod_web = {
        "metadata": {"annotations": SIDECAR},
        "spec": {
            "nodeSelector": (
                {"labbit.io/node-role": "unreviewed"} if bad_web
                else {"labbit.io/node-role": "service"}
            ),
            "serviceAccountName": "osaka-web",
            "containers": [{
                "name": "common-app",
                "resources": {
                    "requests": {"cpu": "50m", "memory": "64Mi"},
                    "limits": {"memory": "128Mi"},
                },
            }],
            "volumes": None,
        },
    }
    web_spec = {"replicas": 0, "template": pod_web}
    if web_strategy is not None:
        web_spec["strategy"] = web_strategy
    web = [
        {"kind": "ServiceAccount", "metadata": {"name": "osaka-web"}},
        {"kind": "Deployment", "spec": web_spec},
    ]
    result = []
    for name, documents in (
        ("backend", [backend]),
        ("web", web),
    ):
        f = tmp_path / f"{name}.yaml"
        f.write_text(
            yaml.safe_dump_all(documents, sort_keys=True), encoding="utf-8"
        )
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

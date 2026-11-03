"""PR #38 pinned *synthetic* infra-output-to-Delivery contract tests.

No real terraform output was provided, no AWS connection, no deployment.
Matching an offline fixture NEVER proves G5 readiness or writer fencing.
"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from check_infra_delivery_handoff import check

PROPOSAL = Path(__file__).resolve().parents[1]
SIDECAR = {
    "sidecar.istio.io/inject": "true",
    "sidecar.istio.io/proxyCPU": "100m",
    "sidecar.istio.io/proxyMemory": "128Mi",
    "sidecar.istio.io/proxyMemoryLimit": "256Mi",
}
BACKEND_RESOURCES = {
    "requests": {"cpu": "1000m", "memory": "384Mi"},
    "limits": {"memory": "512Mi"},
}
WEB_RESOURCES = {
    "requests": {"cpu": "50m", "memory": "64Mi"},
    "limits": {"memory": "128Mi"},
}


def sample():
    """Pin reviewed PR38 handoff shape (not a fabricated live Output)."""
    workloads = {
        name: {"resources": resources, "podAnnotations": SIDECAR}
        for name, resources in (
            ("backend", BACKEND_RESOURCES), ("web", WEB_RESOURCES)
        )
    }
    foundation = {"delivery_handoff": {"value": {
        "region": "ap-northeast-3", "cluster_name": "labbit-osaka-cluster",
        "namespace": "labbit", "service_account": "backend",
        "security_contract": {
            "namespace_owner": "infra-bootstrap", "psa_profile": "restricted-v1.36",
            "network_policy": {
                "enabled": True, "enforcing_mode": "standard",
                "startup_default_allow": True, "runtime_enforcement_proven": False,
            },
            "database_access": {
                "destination_subnet_cidrs": ["10.20.200.0/24", "10.20.201.0/24"],
                "destination_sg_id": "sg-0123456789abcdef0",
                "source_node_sg_id": "sg-0123456789abcdef1",
                "protocol": "TCP", "port": 5432,
                "gitops_egress_approved": False,
            },
        },
        "capacity_contract": {"node_max_pods": 17, "workloads": workloads},
    }}}
    bootstrap = {"delivery_handoff": {"value": {
        "cluster_name": "labbit-osaka-cluster", "namespace": "labbit",
        "service_account": "backend",
        "secret_provider_class": "labbit-db-secret-provider",
        "secret_file": "/var/secrets/labbit/db-dsn",
        "backend_env": "LABBIT_DATABASE_DSN_FILE",
        "gateway_service": "istio-ingressgateway.istio-system.svc.cluster.local",
        "ingress_enabled": False, "dns_managed": False,
        "app_sync_configured": False,
        "namespace_security": {
            "owner": "infra-bootstrap", "release": "osaka-app-namespace",
            "release_namespace": "kube-system",
            "psa_profile": "restricted-v1.36",
            "admission_proven": False, "gitops_namespace_apply": False,
        },
        "secret_version_contract": {
            "stage": "AWSCURRENT", "format": "raw-postgresql-dsn",
            "value_managed_here": False, "mount_proven": False,
        },
    }}}
    backend = {
        "replicaCount": 1, "nodeSelector": {"labbit.io/node-role": "service"},
        "podAnnotations": deepcopy(SIDECAR),
        "resources": deepcopy(BACKEND_RESOURCES),
        "strategy": {"type": "Recreate"},
        "serviceAccount": {"name": "backend", "create": True},
        "env": [{"name": "LABBIT_RUNTIME_ROLES", "value": "api,realtime"},
                {"name": "LABBIT_DATABASE_DSN_FILE",
                 "value": "/var/secrets/labbit/db-dsn"}],
        "secretFileMounts": [{
            "name": "db-dsn", "mountPath": "/var/secrets/labbit", "readOnly": True,
            "csi": {
                "driver": "secrets-store.csi.k8s.io", "readOnly": True,
                "volumeAttributes": {
                    "secretProviderClass": "labbit-db-secret-provider",
                },
            },
        }],
    }
    web = {
        "replicaCount": 1, "nodeSelector": {"labbit.io/node-role": "service"},
        "podAnnotations": deepcopy(SIDECAR), "resources": deepcopy(WEB_RESOURCES),
        "serviceAccount": {"name": "web", "create": True},
        "secretFileMounts": [],
    }
    return foundation, bootstrap, backend, web


def test_synthetic_reviewed_pr38_handoff_is_internally_consistent():
    # This is not proof that the Helm Chart can render Recreate or the SA/CSI
    # exists: only the two reviewed mock handoffs and future profile agree.
    assert check(*sample()) == []


def test_real_current_pr89_values_still_intentionally_block_activation():
    # The actual Draft still must not become deployable by incorporating
    # simulated foundation/Bootstrap data into its Helm values.
    f, b, _, _ = sample()
    backend = yaml.safe_load(
        (PROPOSAL / "values/backend-values.yaml").read_text(encoding="utf-8")
    )
    web = yaml.safe_load(
        (PROPOSAL / "values/web-values.yaml").read_text(encoding="utf-8")
    )
    gaps = check(f, b, backend, web)
    for required_gap in (
        "backend.replicas", "web.replicas",
        "backend.service_account_name", "backend.csi_mount",
        "backend.resources", "backend.recreate", "backend.node_selector",
        "backend.pod_annotations.sidecar.istio.io/inject",
    ):
        assert required_gap in gaps


@pytest.mark.parametrize(("section", "field", "replacement", "marker"), [
    ("bootstrap", "service_account", "wrong", "cross_root.service_account"),
    ("bootstrap", "namespace", "other", "cross_root.namespace"),
    ("bootstrap", "secret_provider_class", "wrong", "bootstrap.secret_provider_class"),
    ("bootstrap", "secret_file", "/wrong/db", "bootstrap.secret_file"),
    ("bootstrap", "gateway_service", "gateway-istio-wrong", "bootstrap.gateway_service"),
    ("bootstrap", "ingress_enabled", True, "bootstrap.ingress_enabled"),
    ("bootstrap", "dns_managed", True, "bootstrap.dns_managed"),
    ("bootstrap", "app_sync_configured", True, "bootstrap.app_sync_configured"),
    ("backend", "replicaCount", 0, "backend.replicas"),
    ("backend", "strategy", {"type": "RollingUpdate"}, "backend.recreate"),
    ("backend", "deploymentStrategy", {"type": "Recreate"}, "backend.legacy_deploymentStrategy"),
    ("backend", "secretFileMounts", [], "backend.csi_mount"),
    ("backend", "nodeSelector", {}, "backend.node_selector"),
    ("web", "nodeSelector", {}, "web.node_selector"),
])
def test_wrong_handoff_or_activation_input_is_rejected(section, field, replacement, marker):
    f, b, backend, web = sample()
    target = {"foundation": f["delivery_handoff"]["value"],
              "bootstrap": b["delivery_handoff"]["value"],
              "backend": backend, "web": web}[section]
    target[field] = replacement
    assert marker in check(f, b, backend, web)


@pytest.mark.parametrize(("section", "path", "replacement", "marker"), [
    ("bootstrap", ("namespace_security", "owner"), "gitops", "bootstrap.namespace_security.owner"),
    ("bootstrap", ("namespace_security", "release"), "backend-contract", "bootstrap.namespace_security.release"),
    ("bootstrap", ("namespace_security", "psa_profile"), "baseline", "bootstrap.namespace_security.psa_profile"),
    ("bootstrap", ("namespace_security", "gitops_namespace_apply"), True, "bootstrap.namespace_security.gitops_namespace_apply"),
    ("bootstrap", ("namespace_security", "admission_proven"), True, "bootstrap.namespace_security.admission_proven"),
    ("bootstrap", ("secret_version_contract", "stage"), "AWSPREVIOUS", "bootstrap.secret_version_contract.stage"),
    ("bootstrap", ("secret_version_contract", "format"), "json", "bootstrap.secret_version_contract.format"),
    ("bootstrap", ("secret_version_contract", "value_managed_here"), True, "bootstrap.secret_version_contract.value_managed_here"),
    ("foundation", ("security_contract", "network_policy", "enforcing_mode"), "strict", "foundation.network_policy.enforcing_mode"),
    ("foundation", ("security_contract", "network_policy", "startup_default_allow"), False, "foundation.network_policy.startup_default_allow"),
    ("foundation", ("security_contract", "database_access", "port"), 9999, "foundation.database_access.port"),
    ("foundation", ("security_contract", "database_access", "gitops_egress_approved"), True, "foundation.database_access.gitops_egress_approved"),
    ("foundation", ("security_contract", "database_access", "destination_subnet_cidrs"), ["0.0.0.0/0"], "foundation.database_access.destination_subnet_cidrs"),
    ("foundation", ("security_contract", "database_access", "destination_subnet_cidrs"), ["10.20.200.1/24"], "foundation.database_access.destination_subnet_cidrs"),

    ("foundation", ("security_contract", "database_access", "destination_subnet_cidrs"), ["127.0.0.0/24"], "foundation.database_access.destination_subnet_cidrs"),
    ("foundation", ("security_contract", "database_access", "destination_subnet_cidrs"), ["169.254.0.0/24"], "foundation.database_access.destination_subnet_cidrs"),
    ("foundation", ("security_contract", "database_access", "destination_subnet_cidrs"), ["192.0.2.0/24"], "foundation.database_access.destination_subnet_cidrs"),
    ("foundation", ("security_contract", "database_access", "destination_subnet_cidrs"), ["240.0.0.0/24"], "foundation.database_access.destination_subnet_cidrs"),
    ("foundation", ("security_contract", "database_access", "destination_subnet_cidrs"), ["10.20.200.0/24", "10.20.200.0/24"], "foundation.database_access.duplicate_or_overlapping_cidrs"),
    ("foundation", ("security_contract", "database_access", "destination_subnet_cidrs"), ["10.20.200.0/24", "10.20.200.0/25"], "foundation.database_access.duplicate_or_overlapping_cidrs"),
    ("foundation", ("security_contract", "database_access", "destination_sg_id"), "sg-not-a-real-id", "foundation.database_access.destination_sg_id"),
    ("foundation", ("security_contract", "database_access", "source_node_sg_id"), "sg-test", "foundation.database_access.source_node_sg_id"),
    ("foundation", ("security_contract", "database_access", "destination_sg_id"), "missing", "foundation.database_access.destination_sg_id"),
])
def test_latest_infra_security_contract_rejects_drift(section, path, replacement, marker):
    f, b, backend, web = sample()
    cur = f["delivery_handoff"]["value"] if section == "foundation" else b["delivery_handoff"]["value"]
    for part in path[:-1]:
        cur = cur[part]
    cur[path[-1]] = replacement
    assert marker in check(f, b, backend, web)


@pytest.mark.parametrize(("section", "field", "marker"), [
    ("bootstrap", "namespace_security", "bootstrap.namespace_security"),
    ("bootstrap", "secret_version_contract", "bootstrap.secret_version_contract"),
    ("foundation", "security_contract", "foundation.security_contract"),
])
def test_latest_infra_security_contract_missing_is_not_silently_accepted(section, field, marker):
    f, b, backend, web = sample()
    root = f if section == "foundation" else b
    del root["delivery_handoff"]["value"][field]
    assert marker in check(f, b, backend, web)


@pytest.mark.parametrize(("section", "field", "bad", "marker"), [
    ("bootstrap", "namespace_security", [], "bootstrap.namespace_security"),
    ("bootstrap", "secret_version_contract", "x", "bootstrap.secret_version_contract"),
    ("foundation", "security_contract", None, "foundation.security_contract"),
])
def test_malformed_new_contract_fields_report_mismatch_not_crash(section, field, bad, marker):
    f, b, backend, web = sample()
    root = f if section == "foundation" else b
    root["delivery_handoff"]["value"][field] = bad
    assert marker in check(f, b, backend, web)


def test_sa_owner_ambiguity_rejected():
    f, b, backend, web = sample()
    backend["serviceAccount"]["create"] = False
    assert "backend.service_account_create" in check(f, b, backend, web)


def test_spc_mount_mismatch_rejected():
    f, b, backend, web = sample()
    backend["secretFileMounts"][0]["csi"]["volumeAttributes"][
        "secretProviderClass"
    ] = "another-provider"
    assert "backend.csi_spc" in check(f, b, backend, web)


def test_worker_role_is_not_enabled_by_resource_contract():
    f, b, backend, web = sample()
    backend["env"][0]["value"] = "api,realtime,worker"
    assert "backend.roles" in check(f, b, backend, web)


def test_pod_annotation_and_capacity_change_need_review():
    f, b, backend, web = sample()
    backend["podAnnotations"].pop("sidecar.istio.io/inject")
    backend["resources"]["requests"]["cpu"] = "100m"
    gaps = check(f, b, backend, web)
    assert "backend.pod_annotations.sidecar.istio.io/inject" in gaps
    assert "backend.resources" in gaps

def test_both_missing_cluster_names_must_fail_closed():
    f, b, backend, web = sample()
    del f["delivery_handoff"]["value"]["cluster_name"]
    del b["delivery_handoff"]["value"]["cluster_name"]
    gaps = check(f, b, backend, web)
    assert "foundation.required_cluster_name" in gaps
    assert "bootstrap.required_cluster_name" in gaps


@pytest.mark.parametrize("invalid", [None, "", "  ", 123, []])
def test_missing_or_invalid_cluster_name_does_not_count_as_same(invalid):
    f, b, backend, web = sample()
    f["delivery_handoff"]["value"]["cluster_name"] = invalid
    b["delivery_handoff"]["value"]["cluster_name"] = invalid
    gaps = check(f, b, backend, web)
    assert "foundation.required_cluster_name" in gaps
    assert "bootstrap.required_cluster_name" in gaps


def test_both_missing_capacity_resources_must_fail_closed():
    f, b, backend, web = sample()
    del f["delivery_handoff"]["value"]["capacity_contract"]["workloads"]["backend"]["resources"]
    del backend["resources"]
    gaps = check(f, b, backend, web)
    assert "capacity.workloads.backend.resources" in gaps
    assert "backend.required_resources" in gaps


def test_both_missing_sidecar_annotations_must_fail_closed():
    f, b, backend, web = sample()
    del f["delivery_handoff"]["value"]["capacity_contract"]["workloads"]["web"]["podAnnotations"]
    del web["podAnnotations"]
    gaps = check(f, b, backend, web)
    assert "capacity.workloads.web.pod_annotations" in gaps
    assert "web.required_pod_annotations" in gaps


@pytest.mark.parametrize(
    ("target", "bad", "marker"),
    [
        ("backend_sa", "unexpected", "backend.required_service_account"),
        ("web_sa", [], "web.required_service_account"),
        ("backend_pod_annotations", ["bad"], "backend.required_pod_annotations"),
        ("backend_env", [{"name": {"not": "hashable"}, "value": "x"}], "backend.env"),
        ("csi_volume_attributes", ["wrong"], "backend.csi_volume_attributes"),
        ("capacity_backend_resources", [], "capacity.workloads.backend.resources"),
    ],
)
def test_malformed_nested_contract_returns_safe_mismatch_not_exception(target, bad, marker):
    f, b, backend, web = sample()
    if target == "backend_sa":
        backend["serviceAccount"] = bad
    elif target == "web_sa":
        web["serviceAccount"] = bad
    elif target == "backend_pod_annotations":
        backend["podAnnotations"] = bad
    elif target == "backend_env":
        backend["env"] = bad
    elif target == "csi_volume_attributes":
        backend["secretFileMounts"][0]["csi"]["volumeAttributes"] = bad
    elif target == "capacity_backend_resources":
        f["delivery_handoff"]["value"]["capacity_contract"]["workloads"]["backend"]["resources"] = bad
    assert marker in check(f, b, backend, web)


def test_cli_json_reports_consistency_without_authorizing_go(tmp_path):
    f, b, backend, web = sample()
    args = []
    for name, doc in (("foundation", f), ("bootstrap", b),
                      ("backend", backend), ("web", web)):
        p = tmp_path / (name + (".json" if name in ("foundation", "bootstrap") else ".yaml"))
        if name in ("foundation", "bootstrap"):
            p.write_text(json.dumps(doc), encoding="utf-8")
        else:
            p.write_text(yaml.safe_dump(doc), encoding="utf-8")
        args.extend(("--" + name, str(p)))
    script = PROPOSAL / "tests/check_infra_delivery_handoff.py"
    result = subprocess.run(
        [sys.executable, str(script), *args], capture_output=True, text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "CONTRACT_MATCH_NOT_DEPLOY_APPROVED"
    assert report["mismatch_paths"] == []
    assert report["activation_authorized"] is False
    assert report["aws_verified"] is False
    assert report["g5_pass"] is False

    backend["serviceAccount"]["create"] = False
    (tmp_path / "backend.yaml").write_text(yaml.safe_dump(backend), encoding="utf-8")
    denied = subprocess.run(
        [sys.executable, str(script), *args], capture_output=True, text=True,
        check=False,
    )
    assert denied.returncode == 1
    report = json.loads(denied.stdout)
    assert report["status"] == "MISMATCH"
    assert "backend.service_account_create" in report["mismatch_paths"]
    assert report["activation_authorized"] is False

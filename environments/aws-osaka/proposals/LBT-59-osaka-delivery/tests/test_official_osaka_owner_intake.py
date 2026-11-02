"""Synthetic contract checks for the agreed SA/PodIdentity owner split.

Current PR96/PR38 source is NOT auto-fetched or deployed by CI.
Run the CLI with owner-provided, sanitized cross-PR file snapshots for review.
"""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import json

import pytest
import yaml

from check_official_osaka_owner_intake import check

SCRIPT = Path(__file__).with_name("check_official_osaka_owner_intake.py")


def fixture():
    backend = {
        "replicaCount": 0, "strategy": {"type": "Recreate"},
        "service": {"port": 8080, "targetPort": 8080},
        "serviceAccount": {"create": False, "name": "backend"},
        "podSecurityContext": {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}},
        "securityContext": {"runAsUser": 100, "runAsGroup": 101,
                            "allowPrivilegeEscalation": False,
                            "capabilities": {"drop": ["ALL"]}},
        "imagePullSecrets": [{"name": "ghcr-secret"}],
        "secretFileMounts": [{
            "name": "db-dsn-volume", "mountPath": "/var/secrets/labbit",
            "readOnly": True,
            "csi": {"driver": "secrets-store.csi.k8s.io", "readOnly": True,
                    "volumeAttributes": {"secretProviderClass": "labbit-db-secret-provider"}},
        }],
        "metrics": {"serviceMonitor": {"enabled": False}},
        "env": [{"name": "OTEL_TRACES_EXPORTER", "value": "none"},
                {"name": "LABBIT_RUNTIME_ROLES", "value": "api,realtime"},
                {"name": "LABBIT_DATABASE_DSN_FILE", "value": "/var/secrets/labbit/db-dsn"},
                {"name": "LABBIT_PUBLIC_ORIGIN", "value": "https://labbit.jinnythecloud.cloud"}],
    }
    web = {
        "replicaCount": 0, "service": {"port": 8080, "targetPort": 8080},
        "serviceAccount": {"create": True, "name": "web"},
        "podSecurityContext": {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}},
        "securityContext": {"runAsUser": 101, "runAsGroup": 101,
                            "allowPrivilegeEscalation": False,
                            "capabilities": {"drop": ["ALL"]}},
        "imagePullSecrets": [{"name": "ghcr-secret"}],
    }
    def application(name):
        return {
            "metadata": {"name": name},
            "spec": {
                "destination": {"namespace": "labbit"},
                "source": {
                    "path": "charts/common-app",
                    "helm": {
                        "releaseName": name,
                        "valueFiles": ["../../environments/aws-osaka/apps/" + name + "-values.yaml"],
                    },
                },
                "syncPolicy": {"syncOptions": ["ServerSideApply=true"]},
            },
        }
    infra = {
        "delivery_handoff": {
            "value": {
                "namespace": "labbit", "service_account": "backend",
                "secret_provider_class": "labbit-db-secret-provider",
                "namespace_security": {"owner": "infra-bootstrap"},
                "app_sync_configured": False,
            },
        },
    }
    contract_chart = ("apiVersion: v1\nkind: ServiceAccount\n---\n"
                      "apiVersion: secrets-store.csi.x-k8s.io/v1\nkind: SecretProviderClass\n")
    foundation_main = (
        'resource "aws_eks_pod_identity_association" "backend" {\n'
        '  namespace       = var.backend_namespace\n'
        '  service_account = var.backend_service_account\n'
        '  "aws:RequestTag/kubernetes-service-account" = var.backend_service_account\n'
        '  "aws:RequestTag/kubernetes-namespace"       = var.backend_namespace\n'
        '}\n'
    )
    return (backend, web, application("backend"), application("web"),
            infra, contract_chart, foundation_main)


def call(doc=None, *, namespace=False, spc=False, managed_spc=False):
    if doc is None:
        doc = fixture()
    return check(*deepcopy(doc), namespace, spc, managed_spc)


def test_clean_synthetic_contract_is_review_only_never_approval():
    out = call()
    assert out["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO"
    assert out["problems"] == []
    for field in ("activation_authorized", "g5_go", "aws_or_eks_verified",
                  "pod_identity_verified", "spc_mount_verified"):
        assert out[field] is False


@pytest.mark.parametrize(("index", "field", "value", "expected"), [
    (0, "replicaCount", 1, "backend.replicaCount"),
    (1, "replicaCount", 1, "web.replicaCount"),
    (0, "strategy", {"type": "RollingUpdate"}, "backend.strategy"),
    (0, "deploymentStrategy", {"type": "Recreate"}, "backend.legacy_strategy_key"),
    (1, "strategy", {"type": "Recreate"}, "web.strategy.must_remain_default"),
])
def test_wrong_strategy_or_activation_holds(index, field, value, expected):
    docs = list(fixture())
    docs[index][field] = value
    assert expected in call(tuple(docs))["problems"]


@pytest.mark.parametrize(("index", "field", "value", "expected"), [
    (0, "name", "osaka-backend", "backend.serviceAccount.name"),
    (0, "create", True, "backend.serviceAccount.create"),
    (1, "name", "osaka-web", "web.serviceAccount.name"),
    (1, "create", False, "web.serviceAccount.create"),
])
def test_sa_owner_or_name_drift_holds(index, field, value, expected):
    docs = list(fixture())
    docs[index]["serviceAccount"][field] = value
    assert expected in call(tuple(docs))["problems"]


@pytest.mark.parametrize(("index", "port", "value", "expected"), [
    (0, "port", 80, "backend.service.port"),
    (1, "port", 80, "web.service.port"),
    (1, "targetPort", 80, "web.service.targetPort"),
])
def test_service_port_drift_holds(index, port, value, expected):
    docs = list(fixture())
    docs[index]["service"][port] = value
    assert expected in call(tuple(docs))["problems"]


def test_telemetry_not_disabled_or_worker_enabled_holds():
    docs = list(fixture())
    docs[0]["metrics"]["serviceMonitor"]["enabled"] = True
    docs[0]["env"][0]["value"] = "otlp"
    docs[0]["env"][1]["value"] = "api,realtime,worker"
    mismatches = call(tuple(docs))["problems"]
    assert "backend.metrics.serviceMonitor.enabled" in mismatches
    assert "backend.OTEL_TRACES_EXPORTER" in mismatches
    assert "backend.LABBIT_RUNTIME_ROLES.api_realtime_only" in mismatches


@pytest.mark.parametrize(("field", "value", "expected"), [
    ("runAsUser", 1001, "web.securityContext.runAsUser"),
    ("runAsGroup", 1001, "web.securityContext.runAsGroup"),
    ("allowPrivilegeEscalation", True, "web.securityContext.allowPrivilegeEscalation"),
])
def test_web_security_parity_fail_closed(field, value, expected):
    docs = list(fixture())
    docs[1]["securityContext"][field] = value
    assert expected in call(tuple(docs))["problems"]


@pytest.mark.parametrize(("field", "value", "expected"), [
    ("runAsUser", 0, "backend.securityContext.runAsUser"),
    ("runAsGroup", 0, "backend.securityContext.runAsGroup"),
])
def test_backend_security_parity_fail_closed(field, value, expected):
    docs = list(fixture())
    docs[0]["securityContext"][field] = value
    assert expected in call(tuple(docs))["problems"]


@pytest.mark.parametrize("bad_origin", [
    "", "TBD", "http://labbit.jinnythecloud.cloud",
    "https://example.invalid", "https://localhost",
    "https://user:password@labbit.jinnythecloud.cloud",
    "https://labbit.jinnythecloud.cloud/unsafe/path",
])
def test_missing_or_unsafe_origin_holds(bad_origin):
    docs = list(fixture())
    docs[0]["env"][-1]["value"] = bad_origin
    assert "backend.LABBIT_PUBLIC_ORIGIN" in call(tuple(docs))["problems"]


def test_missing_or_duplicate_origin_and_roles_holds():
    for name, expected in (
        ("LABBIT_PUBLIC_ORIGIN", "backend.LABBIT_PUBLIC_ORIGIN"),
        ("LABBIT_RUNTIME_ROLES", "backend.LABBIT_RUNTIME_ROLES.api_realtime_only"),
    ):
        for duplicate in (False, True):
            docs = list(fixture())
            env = docs[0]["env"]
            if duplicate:
                env.append(next(x.copy() for x in env if x["name"] == name))
            else:
                docs[0]["env"] = [x for x in env if x["name"] != name]
            assert expected in call(tuple(docs))["problems"]


def test_missing_nonroot_flag_is_rejected():
    docs = list(fixture())
    del docs[0]["podSecurityContext"]["runAsNonRoot"]
    assert "backend.podSecurityContext.runAsNonRoot" in call(tuple(docs))["problems"]


@pytest.mark.parametrize(("index", "mutation", "expected"), [
    (0, "missing", "backend.imagePullSecrets"),
    (1, "wrong", "web.imagePullSecrets"),
    (0, "imagecred", "backend.imagePullSecrets"),
])
def test_missing_or_wrong_ghcr_pull_secret_reference_holds(index, mutation, expected):
    docs = list(fixture())
    if mutation == "missing":
        docs[index].pop("imagePullSecrets")
    elif mutation == "wrong":
        docs[index]["imagePullSecrets"] = [{"name": "default"}]
    else:
        docs[index]["imagePullSecrets"] = [{"name": "ghcr-secret", "password": "unsafe"}]
    result = call(tuple(docs))
    assert expected in result["problems"]
    assert result["g5_go"] is False


@pytest.mark.parametrize(("field", "bad"), [
    ("mountPath", "/var/secrets/other"),
    ("readOnly", False),
    ("name", "wrong-volume"),
])
def test_backend_dsn_mount_contract_drift_holds(field, bad):
    docs = list(fixture())
    docs[0]["secretFileMounts"][0][field] = bad
    assert "backend.secretFileMounts" in call(tuple(docs))["problems"]


@pytest.mark.parametrize(("path", "bad"), [
    (("driver",), "hostPath"),
    (("readOnly",), False),
    (("volumeAttributes", "secretProviderClass"), "wrong-spc"),
])
def test_backend_csi_secret_contract_drift_holds(path, bad):
    docs = list(fixture())
    target = docs[0]["secretFileMounts"][0]["csi"]
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = bad
    assert "backend.secretFileMounts" in call(tuple(docs))["problems"]


def test_missing_or_duplicate_dsn_env_is_blocked():
    for mutation in ("missing", "duplicate", "wrong"):
        docs = list(fixture())
        if mutation == "missing":
            docs[0]["env"] = [x for x in docs[0]["env"] if x["name"] != "LABBIT_DATABASE_DSN_FILE"]
        elif mutation == "duplicate":
            docs[0]["env"].append({"name": "LABBIT_DATABASE_DSN_FILE",
                                    "value": "/var/secrets/labbit/db-dsn"})
        else:
            next(x for x in docs[0]["env"] if x["name"] == "LABBIT_DATABASE_DSN_FILE")["value"] = "/tmp/other"
        assert "backend.LABBIT_DATABASE_DSN_FILE" in call(tuple(docs))["problems"]


@pytest.mark.parametrize(("index", "field", "bad", "expected"), [
    (0, "seccompProfile", {"type": "Unconfined"}, "backend.podSecurityContext.seccompProfile.type"),
    (1, "seccompProfile", {}, "web.podSecurityContext.seccompProfile.type"),
    (0, "capabilities", {"drop": []}, "backend.securityContext.capabilities.drop"),
    (1, "capabilities", {"add": ["SYS_ADMIN"]}, "web.securityContext.capabilities.drop"),
])
def test_security_profile_and_capabilities_drift_holds(index, field, bad, expected):
    docs = list(fixture())
    target = "podSecurityContext" if field == "seccompProfile" else "securityContext"
    docs[index][target][field] = bad
    assert expected in call(tuple(docs))["problems"]


def test_ghcr_and_csi_presence_does_not_claim_runtime_readiness():
    result = call()
    assert result["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO"
    assert result["ghcr_secret_exists_verified"] is False
    assert result["spc_mount_verified"] is False
    assert result["pod_identity_verified"] is False
    assert any("out-of-band ghcr-secret" in p for p in result["prerequisites_not_verified"])


def test_infra_contract_old_sa_creation_and_name_are_hold():
    docs = list(fixture())
    docs[4]["delivery_handoff"]["value"]["service_account"] = "osaka-backend"
    docs[5] = "apiVersion: v1\nkind: SecretProviderClass\n"
    mismatches = call(tuple(docs))["problems"]
    assert "infra.service_account" in mismatches
    assert "infra.backend_contract.missing_infra_owned_service_account" in mismatches


def test_infra_trust_and_pod_identity_association_wiring_is_mandatory():
    docs = list(fixture())
    docs[6] = docs[6].replace(
        '"aws:RequestTag/kubernetes-service-account" = var.backend_service_account',
        '"aws:RequestTag/kubernetes-service-account" = "osaka-backend"')
    assert "infra.foundation.backend_pod_identity_trust_mapping" in call(tuple(docs))["problems"]
    docs = list(fixture())
    docs[6] = docs[6].replace("service_account = var.backend_service_account",
                               'service_account = "osaka-backend"')
    assert "infra.foundation.backend_pod_identity_association_mapping" in call(tuple(docs))["problems"]


def test_commented_out_serviceaccount_cannot_fake_infra_owner_handoff():
    docs = list(fixture())
    docs[5] = (
        "# old kind: ServiceAccount was removed from Infra contract\n"
        "# kind: ServiceAccount\n"
        "apiVersion: secrets-store.csi.x-k8s.io/v1\n"
        "kind: SecretProviderClass\n"
    )
    result = call(tuple(docs))
    assert "infra.backend_contract.missing_infra_owned_service_account" in result["problems"]
    assert result["status"] == "OWNER_CONTRACT_HOLD"
    assert result["g5_go"] is False


def test_commented_out_spc_does_not_fake_infra_ownership():
    docs = list(fixture())
    docs[5] = "# kind: SecretProviderClass\nkind: ConfigMap\n"
    result = call(tuple(docs))
    assert "infra.backend_contract.missing_infra_owned_spc" in result["problems"]
    assert result["status"] == "OWNER_CONTRACT_HOLD"


def test_active_serviceaccount_with_helm_yaml_declares_infra_owner_not_runtime():
    docs = list(fixture())
    docs[5] = (
        '{{- if .Values.serviceAccount.create }}\n'
        "apiVersion: v1\nkind: ServiceAccount\n"
        '{{- end }}\n'
        "---\nkind: 'SecretProviderClass' # still Infra owned\n"
    )
    result = call(tuple(docs))
    assert "infra.backend_contract.missing_infra_owned_service_account" not in result["problems"]
    assert "infra.backend_contract.missing_infra_owned_spc" not in result["problems"]
    assert result["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO"
    assert result["aws_or_eks_verified"] is False


def test_non_kind_embedded_string_does_not_count_as_resource():
    docs = list(fixture())
    docs[5] = (
        "kind: ConfigMap\n"
        "data:\n"
        "  note: kind: SecretProviderClass\n"
        "  deprecated: kind: ServiceAccount\n"
    )
    result = call(tuple(docs))
    assert "infra.backend_contract.missing_infra_owned_spc" in result["problems"]
    assert "infra.backend_contract.missing_infra_owned_service_account" in result["problems"]


def test_infra_still_owns_namespace_and_spc_not_gitops():
    docs = list(fixture())
    docs[4]["delivery_handoff"]["value"]["namespace_security"]["owner"] = "gitops"
    docs[5] = "kind: ServiceAccount\n"
    mismatches = call(tuple(docs), namespace=True)["problems"]
    assert "infra.namespace_owner" in mismatches
    assert "infra.backend_contract.missing_infra_owned_spc" in mismatches
    assert "gitops.root_app.includes_infra_owned_namespace" in mismatches


def test_spc_outside_root_is_explicit_review_note_not_assumed_applied():
    result = call(spc=True)
    assert result["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO"
    assert any("SPC source exists outside root" in x for x in result["review_notes"])
    assert result["spc_mount_verified"] is False


def test_spc_inside_argo_managed_tree_is_hard_hold_even_if_external_exists():
    result = call(spc=True, managed_spc=True)
    assert result["status"] == "OWNER_CONTRACT_HOLD"
    assert "gitops.root_app.includes_infra_owned_spc" in result["problems"]
    assert result["g5_go"] is False
    assert result["activation_authorized"] is False


@pytest.mark.parametrize(("index", "field", "bad", "expected"), [
    (2, "name", "osaka-backend", "backend.argo.name"),
    (3, "name", "osaka-web", "web.argo.name"),
])
def test_argo_legacy_app_name_holds(index, field, bad, expected):
    docs = list(fixture())
    docs[index]["metadata"][field] = bad
    assert expected in call(tuple(docs))["problems"]


def test_argo_legacy_service_name_or_create_namespace_or_automatic_sync_holds():
    docs = list(fixture())
    docs[2]["spec"]["source"]["helm"]["releaseName"] = "osaka-backend"
    docs[2]["spec"]["syncPolicy"]["syncOptions"].append("CreateNamespace=true")
    docs[3]["spec"]["syncPolicy"]["automated"] = {"prune": True}
    mismatches = call(tuple(docs))["problems"]
    assert "backend.argo.releaseName" in mismatches
    assert "backend.argo.CreateNamespace_conflicts_with_infra_owner" in mismatches
    assert "web.argo.automated_sync_unreviewed" in mismatches


def test_cli_refuses_invalid_input_and_cannot_issue_go():
    with tempfile.TemporaryDirectory() as d:
        paths = {}
        docs = fixture()
        names = ["backend", "web", "backend-app", "web-app", "infra-handoff"]
        for name, obj in zip(names, docs):
            path = Path(d) / (name + ".yaml")
            path.write_text(json.dumps(obj), encoding="utf-8")
            paths[name] = path
        chart = Path(d) / "contract.txt"
        chart.write_text(docs[5], encoding="utf-8")
        foundation = Path(d) / "foundation.tf"
        foundation.write_text(docs[6], encoding="utf-8")
        app_dir = Path(d) / "apps"
        app_dir.mkdir()
        spc = Path(d) / "spc.yaml"  # intentionally absent
        args = [sys.executable, str(SCRIPT)]
        for k, v in paths.items():
            args += ["--" + k, str(v)]
        args += ["--infra-backend-chart", str(chart),
                 "--infra-foundation-main", str(foundation),
                 "--official-app-directory", str(app_dir),
                 "--official-spc-path", str(spc)]
        run = subprocess.run(args, text=True, capture_output=True)
        assert run.returncode == 0, run.stderr
        result = json.loads(run.stdout)
        assert result["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO"
        assert result["g5_go"] is False
        docs[4]["delivery_handoff"]["value"]["service_account"] = "osaka-backend"
        paths["infra-handoff"].write_text(json.dumps(docs[4]), encoding="utf-8")
        app_dir.joinpath("namespace.yaml").write_text("kind: Namespace\n")
        failed = subprocess.run(args, text=True, capture_output=True)
        assert failed.returncode == 2
        result = json.loads(failed.stdout)
        assert result["status"] == "OWNER_CONTRACT_HOLD"
        assert "infra.service_account" in result["problems"]
        assert "gitops.root_app.includes_infra_owned_namespace" in result["problems"]

        # Restore the standalone identity contract and prove an arbitrarily
        # named nested, multi-document manifest cannot bypass SPC ownership.
        docs[4]["delivery_handoff"]["value"]["service_account"] = "backend"
        paths["infra-handoff"].write_text(json.dumps(docs[4]), encoding="utf-8")
        app_dir.joinpath("namespace.yaml").unlink()
        nested = app_dir / "shared"
        nested.mkdir()
        hidden_spc = nested / "unreviewed-resources.yml"
        hidden_spc.write_text(
            "apiVersion: argoproj.io/v1alpha1\nkind: Application\n"
            "---\napiVersion: secrets-store.csi.x-k8s.io/v1\n"
            "kind: SecretProviderClass\nmetadata:\n  name: labbit-db-secret-provider\n",
            encoding="utf-8",
        )
        duplicate = subprocess.run(args, text=True, capture_output=True)
        assert duplicate.returncode == 2, duplicate.stderr
        duplicate_result = json.loads(duplicate.stdout)
        assert duplicate_result["problems"] == ["gitops.root_app.includes_infra_owned_spc"]
        assert duplicate_result["status"] == "OWNER_CONTRACT_HOLD"

        # Comments alone are not a resource declaration.
        hidden_spc.write_text(
            "# kind: SecretProviderClass\n"
            "apiVersion: argoproj.io/v1alpha1\nkind: Application\n",
            encoding="utf-8",
        )
        still_inert = subprocess.run(args, text=True, capture_output=True)
        assert still_inert.returncode == 0, still_inert.stderr
        assert json.loads(still_inert.stdout)["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO"

        # Malformed multi-document sources must not silently pass as safe.
        hidden_spc.write_text("kind: Application\n---\n- unreviewed\n", encoding="utf-8")
        invalid = subprocess.run(args, text=True, capture_output=True)
        assert invalid.returncode == 2, invalid.stderr
        assert json.loads(invalid.stdout)["status"] == "INVALID_INPUT"



@pytest.mark.parametrize("mutation", [
    "duplicate_backend_key",
    "duplicate_nested_helm_key",
    "extra_backend_document",
    "extra_argo_document",
    "empty_argo_document",
    "duplicate_directory_kind",
    "empty_directory_document",
    "symlinked_backend_input",
    "symlinked_directory_manifest",
    "symlinked_directory_subfolder",
    "duplicate_json_key",
])
def test_cli_rejects_duplicate_yaml_and_unreviewed_files(tmp_path, mutation):
    """Real CLI inputs may be ambiguous even when the effective values look safe.

    Synthetic file snapshots only: no real PR96/Infra38 checkout or cluster.
    """
    docs = fixture()
    names = ["backend", "web", "backend-app", "web-app", "infra-handoff"]
    paths = {}
    for name, item in zip(names, docs):
        path = tmp_path / (name + ".yaml")
        path.write_text(json.dumps(item), encoding="utf-8")
        paths[name] = path
    chart = tmp_path / "chart.txt"
    chart.write_text(docs[5], encoding="utf-8")
    foundation = tmp_path / "foundation.tf"
    foundation.write_text(docs[6], encoding="utf-8")
    app_dir = tmp_path / "apps"
    app_dir.mkdir()
    spc = tmp_path / "spc-not-present.yaml"
    args = [sys.executable, str(SCRIPT)]
    for name, path in paths.items():
        args += ["--" + name, str(path)]
    args += [
        "--infra-backend-chart", str(chart),
        "--infra-foundation-main", str(foundation),
        "--official-app-directory", str(app_dir),
        "--official-spc-path", str(spc),
    ]
    baseline = subprocess.run(args, capture_output=True, text=True)
    assert baseline.returncode == 0, baseline.stderr
    assert json.loads(baseline.stdout)["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO"

    if mutation == "duplicate_backend_key":
        with paths["backend"].open("a", encoding="utf-8") as out:
            out.write("\nreplicaCount: 0\n")
    elif mutation == "duplicate_nested_helm_key":
        with paths["backend-app"].open("a", encoding="utf-8") as out:
            out.write("\nspec:\n  source:\n    helm:\n      releaseName: backend\n")
    elif mutation == "extra_backend_document":
        with paths["backend"].open("a", encoding="utf-8") as out:
            out.write("\n---\nkind: ConfigMap\n")
    elif mutation == "extra_argo_document":
        with paths["web-app"].open("a", encoding="utf-8") as out:
            out.write("\n---\nkind: ServiceAccount\n")
    elif mutation == "empty_argo_document":
        with paths["web-app"].open("a", encoding="utf-8") as out:
            out.write("\n---\n")
    elif mutation == "duplicate_directory_kind":
        (app_dir / "hidden.yml").write_text(
            "kind: Namespace\nkind: Application\n", encoding="utf-8")
    elif mutation == "empty_directory_document":
        (app_dir / "hidden.yaml").write_text(
            "kind: Application\n---\n", encoding="utf-8")
    elif mutation == "symlinked_backend_input":
        original = tmp_path / "safe-backend.txt"
        original.write_text(paths["backend"].read_text(encoding="utf-8"),
                            encoding="utf-8")
        paths["backend"].unlink()
        paths["backend"].symlink_to(original)
    elif mutation == "symlinked_directory_manifest":
        original = tmp_path / "valid-manifest.txt"
        original.write_text("kind: Application\n", encoding="utf-8")
        (app_dir / "alias.yaml").symlink_to(original)
    elif mutation == "symlinked_directory_subfolder":
        outside = tmp_path / "unreviewed"
        outside.mkdir()
        (outside / "hidden.yaml").write_text("kind: Namespace\n", encoding="utf-8")
        (app_dir / "alias-folder").symlink_to(outside, target_is_directory=True)
    elif mutation == "duplicate_json_key":
        with paths["infra-handoff"].open("a", encoding="utf-8") as out:
            out.write('\n"delivery_handoff": {}')
        # Ensure valid JSON with a duplicate top-level key.
        paths["infra-handoff"].write_text(
            '{"delivery_handoff": {}, "delivery_handoff": {}}',
            encoding="utf-8",
        )
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 2, (mutation, result.stderr)
    parsed = json.loads(result.stdout)
    assert parsed["status"] == "INVALID_INPUT", (mutation, parsed)
    assert parsed["problems"] == ["input.unreadable_or_invalid"]
    assert parsed["activation_authorized"] is False
    assert parsed["g5_go"] is False


def test_cli_checker_has_no_cloud_or_mutation_calls():
    source = SCRIPT.read_text(encoding="utf-8")
    for bad in ("boto3", "kubectl apply", "terraform apply", "argocd app sync",
                "subprocess.", "requests.", "os.system(", "open(", "write_text("):
        assert bad not in source

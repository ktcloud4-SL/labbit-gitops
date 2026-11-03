"""Synthetic offline regression for PR #96/Infra #38 identity/SPC owner gate.

Real PR38 is private; CI MUST NOT pretend this synthetic test is a checkout,
an applied tfvars audit, a live EKS test or a G5/DR approval.
"""
import json
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from check_pinned_infra38_owner_contract import APP_VAL, AR, BOOT, WARM, check


SCRIPT = Path(__file__).with_name("check_pinned_infra38_owner_contract.py")


def write(root, path, content):
    f = root / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content, encoding="utf-8")
    return f


def put_yaml(root, path, obj):
    return write(root, path, yaml.safe_dump(obj, sort_keys=False))


def fixture(tmp_path, *, aligned=False):
    g = tmp_path / "gitops"
    i = tmp_path / "infra"
    put_yaml(g, APP_VAL / "backend-values.yaml", {
        "serviceAccount": {"create": aligned, "name": "backend"}})
    for name in ("backend", "web"):
        put_yaml(g, AR / f"{name}.yaml", {
            "kind": "Application",
            "metadata": {"name": name},
            "spec": {
                "source": {"helm": {"releaseName": name}},
                "syncPolicy": {"syncOptions": ["ServerSideApply=true"]},
            },
        })
    put_yaml(g, "bootstrap/root-app-aws-osaka.yaml", {
        "kind": "Application",
        "metadata": {"name": "root-app-osaka"},
        "spec": {"sources": [{"path": "apps/aws-osaka"}],
                 "syncPolicy": {"syncOptions": ["CreateNamespace=false"]}},
    })
    put_yaml(g, APP_VAL / "secret-provider-class.yaml", {
        "kind": "SecretProviderClass",
        "metadata": {"name": "labbit-db-secret-provider"},
    })
    sa = "backend" if aligned else "osaka-backend"
    for folder in (BOOT, WARM):
        write(i, folder / "variables.tf", (
            f'variable "backend_service_account" {{\n'
            '  type = string\n'
            f'  default = "{sa}"\n'
            '  validation {\n    condition = true\n  }\n'
            '}\n'
            'variable "backend_namespace" {\n'
            '  type = string\n'
            + ('  default = "labbit"\n' if folder == BOOT else '')
            + '}\n'
        ))
    write(i, WARM / "main.tf", (
        'resource "aws_eks_pod_identity_association" "backend" {\n'
        '  namespace       = var.backend_namespace\n'
        '  service_account = var.backend_service_account\n'
        '}\n'
        '"aws:RequestTag/kubernetes-service-account" = var.backend_service_account\n'
        '"aws:RequestTag/kubernetes-namespace"       = var.backend_namespace\n'
    ))
    write(i, BOOT / "main.tf", (
        'resource "helm_release" "backend_contract" {\n'
        ' values = [yamlencode({ serviceAccount = var.backend_service_account, '
        'secretArn = var.backend_secret_arn })]\n'
        ' depends_on       = [helm_release.app_namespace, helm_release.controllers]\n'
        '}\n'
    ))
    write(i, BOOT / "outputs.tf", (
        'service_account       = var.backend_service_account\n'
        'namespace             = var.backend_namespace\n'
        'secret_provider_class = "labbit-db-secret-provider"\n'
        'app_sync_configured   = false\n'
        'owner                  = "infra-bootstrap"\n'
    ))
    write(i, BOOT / "namespace.tf", (
        'resource "helm_release" "app_namespace" {\n'
        ' lifecycle {\n   prevent_destroy = true\n }\n'
        '}\n'
    ))
    contract = (
        'apiVersion: secrets-store.csi.x-k8s.io/v1\n'
        'kind: SecretProviderClass\n'
        'metadata:\n  name: labbit-db-secret-provider\n'
        'spec:\n  parameters:\n'
        '    usePodIdentity: "true"\n'
        '    objects: |\n'
        '      - objectName: {{ .Values.secretArn }}\n'
        '        objectAlias: db-dsn\n'
        '        objectVersionLabel: AWSCURRENT\n'
    )
    if not aligned:
        contract = ('kind: ServiceAccount\n'
                    'metadata:\n  name: {{ .Values.serviceAccount }}\n'
                    '---\n' + contract)
    write(i, BOOT / "charts/backend-contract/templates/contract.yaml", contract)
    return g, i


def test_actual_pr38_default_shape_holds_without_claiming_aws(tmp_path):
    out = check(*fixture(tmp_path))
    assert out["status"] == "OWNER_CONTRACT_HOLD"
    assert out["gitops_backend_sa"] == "backend"
    assert out["infra_sa_defaults"] == {
        "bootstrap": "osaka-backend", "foundation": "osaka-backend"
    }
    assert out["problems"] == [
        "gitops.backend.serviceAccount.create",
        "infra.backend_contract_unexpected_sa",
        "infra.backend_sa_default_mismatches_gitops_backend",
    ]
    assert out["g5_go"] is False
    assert out["activation_authorized"] is False
    assert out["applied_tfvars_or_live_identity_verified"] is False
    assert any("outside root" in msg for msg in out["review_notes"])


def test_synthetically_aligned_owner_inputs_are_not_deployment_approval(tmp_path):
    out = check(*fixture(tmp_path, aligned=True))
    assert out["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO"
    assert out["problems"] == []
    assert out["g5_go"] is False
    assert out["owner_pr38_applied"] is False
    assert out["gitops_backend_sa_create"] is True
    assert out["expected_backend_sa_owner"] == "gitops-common-app"
    assert out["infra_backend_contract_declares_sa"] is False
    assert out["infra_owner_components"] == ["namespace", "secret-provider-class", "pod-identity-association"]


@pytest.mark.parametrize(("file", "mutate", "expected"), [
    ("warm-standby/variables.tf", "sa", "infra.bootstrap_foundation_sa_default_mismatch"),
    ("warm-standby/main.tf", "identity", "infra.pod_identity_trust_association_input_wiring"),
    ("bootstrap/main.tf", "bootstrap", "infra.bootstrap_spc_handoff_wiring"),
    ("bootstrap/outputs.tf", "output", "infra.delivery_handoff_output_contract"),
    ("bootstrap/namespace.tf", "namespace", "infra.namespace_single_owner_baseline"),
    ("bootstrap/charts/backend-contract/templates/contract.yaml", "version",
     "infra.spc_secret_version_or_alias_contract"),
    ("bootstrap/charts/backend-contract/templates/contract.yaml", "spc",
     "infra.backend_contract_missing_spc"),
    ("bootstrap/charts/backend-contract/templates/contract.yaml", "sa_duplicate",
     "infra.backend_contract_unexpected_sa"),
])
def test_infra_contract_drift_fails_closed(tmp_path, file, mutate, expected):
    g, i = fixture(tmp_path, aligned=True)
    path = Path("aws/terraform/environments/osaka") / file
    p = i / path
    source = p.read_text(encoding="utf-8")
    replacements = {
        "sa": ('default = "backend"', 'default = "osaka-backend"'),
        "identity": ('service_account = var.backend_service_account',
                     'service_account = "osaka-backend"'),
        "bootstrap": ('secretArn = var.backend_secret_arn',
                      'secretArn = "unreviewed"'),
        "output": ('app_sync_configured   = false',
                   'app_sync_configured   = true'),
        "namespace": ('prevent_destroy = true', 'prevent_destroy = false'),
        "version": ('objectVersionLabel: AWSCURRENT',
                    'objectVersionLabel: AWSPREVIOUS'),
        "spc": ('kind: SecretProviderClass', 'kind: ConfigMap'),
        "sa_duplicate": ('kind: SecretProviderClass',
                         'kind: ServiceAccount\n---\nkind: SecretProviderClass'),
    }
    old, new = replacements[mutate]
    assert old in source
    p.write_text(source.replace(old, new), encoding="utf-8")
    result = check(g, i)
    assert result["status"] == "OWNER_CONTRACT_HOLD"
    assert expected in result["problems"], result
    assert result["g5_go"] is False


def test_gitops_backend_sa_disabled_creation_fails_after_gitops_owner_fix(tmp_path):
    g, i = fixture(tmp_path, aligned=True)
    path = g / APP_VAL / "backend-values.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    doc["serviceAccount"]["create"] = False
    put_yaml(g, APP_VAL / "backend-values.yaml", doc)
    out = check(g, i)
    assert out["status"] == "OWNER_CONTRACT_HOLD"
    assert "gitops.backend.serviceAccount.create" in out["problems"]
    assert out["g5_go"] is False


def test_duplicate_in_argo_root_fails_even_if_infra_fixed(tmp_path):
    g, i = fixture(tmp_path, aligned=True)
    put_yaml(g, AR / "other.yml", {
        "apiVersion": "secrets-store.csi.x-k8s.io/v1",
        "kind": "SecretProviderClass",
        "metadata": {"name": "labbit-db-secret-provider"},
    })
    out = check(g, i)
    assert "gitops.argo_manages_infra_owned_namespace_or_spc" in out["problems"]


def test_foundation_namespace_default_must_not_be_assumed(tmp_path):
    g, i = fixture(tmp_path, aligned=True)
    path = i / WARM / "variables.tf"
    source = path.read_text(encoding="utf-8")
    old = 'variable "backend_namespace" {\n  type = string\n}'
    assert old in source
    path.write_text(source.replace(
        old, 'variable "backend_namespace" {\n  type = string\n  default = "labbit"\n}'
    ), encoding="utf-8")
    out = check(g, i)
    assert out["status"] == "OWNER_CONTRACT_HOLD"
    assert "infra.foundation_namespace_must_be_explicit_input" in out["problems"]


def test_source_outside_argo_root_is_only_review_note(tmp_path):
    g, i = fixture(tmp_path, aligned=True)
    out = check(g, i)
    assert "gitops.argo_manages_infra_owned_namespace_or_spc" not in out["problems"]
    assert "GitOps SPC YAML source exists outside root" in out["review_notes"][0]


def test_invalid_tree_missing_required_inputs_does_not_pass(tmp_path):
    g, i = fixture(tmp_path, aligned=True)
    (i / BOOT / "outputs.tf").unlink()
    out = check(g, i)
    assert out["status"] == "INVALID_SOURCE"
    assert out["activation_authorized"] is False
    assert out["g5_go"] is False


def test_cli_reports_hold_as_exit_two_and_never_go(tmp_path):
    g, i = fixture(tmp_path)
    cmd = [sys.executable, str(SCRIPT),
           "--gitops-root", str(g), "--infra-root", str(i)]
    run = subprocess.run(cmd, check=False, capture_output=True, text=True)
    assert run.returncode == 2, run.stderr
    result = json.loads(run.stdout)
    assert result["status"] == "OWNER_CONTRACT_HOLD"
    assert result["g5_go"] is False

"""LBT-59: offline source-level PR96/Infra PR38 SA/PodIdentity/SPC intake.

Run with locally checked-out, owner-approved source trees:
  python check_pinned_infra38_owner_contract.py \
    --gitops-root /path/to/pr96 --infra-root /path/to/pr38

No GitHub checkout, AWS, Argo, Terraform apply, Secret reads or mutation.
CI executes SYNTHETIC negative tests only; it does not clone private infra.
Output is always NOT APPROVED and must not be treated as a G5 pass.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml


BOOT = Path("aws/terraform/environments/osaka/bootstrap")
WARM = Path("aws/terraform/environments/osaka/warm-standby")
AR = Path("apps/aws-osaka")
APP_VAL = Path("environments/aws-osaka/apps")


def read(root: Path, path: Path) -> str:
    f = (root / path).resolve()
    assert f.is_relative_to(root.resolve()) and f.is_file(), (
        f"required source missing or escapes root: {path}"
    )
    return f.read_text(encoding="utf-8")


def one(root: Path, path: Path) -> dict:
    content = read(root, path)
    documents = list(yaml.safe_load_all(content))
    assert len(documents) == 1 and isinstance(documents[0], dict), (
        f"expected one source object: {path}"
    )
    return documents[0]


def default_string(source: str, name: str) -> str:
    """Read only explicitly pinned source defaults, never infer applied tfvars."""
    match = re.search(
        rf'(?m)^variable[ \t]+"{re.escape(name)}"[ \t]*\{{'
        rf'[ \t]*\n[ \t]*type[ \t]*=[ \t]*string[ \t]*\n'
        rf'[ \t]*default[ \t]*=[ \t]*"([^"\n]+)"',
        source,
    )
    assert match, f"unreviewed/missing default for {name}"
    return match.group(1)


def required_string_input(source: str, name: str) -> bool:
    """Foundation namespace is intentionally required, not defaulted."""
    block = re.search(
        rf'(?ms)^variable[ \t]+"{re.escape(name)}"[ \t]*\{{(?P<body>.*?)'
        r'(?=^variable[ \t]+"|\Z)',
        source,
    )
    if not block:
        return False
    body = block.group("body")
    return (bool(re.search(r'(?m)^[ \t]*type[ \t]*=[ \t]*string[ \t]*
    """Only YAML kind declaration lines; not comments or embedded examples."""
    return bool(re.search(
        r'(?m)^[ \t]*kind[ \t]*:[ \t]*["\']?'
        + re.escape(kind) + r'["\']?[ \t]*(?:#.*)?$', source
    ))


def scan_managed_kinds(gitops_root: Path) -> set[str]:
    directory = gitops_root / AR
    assert directory.is_dir(), "GitOps Osaka Application directory missing"
    kinds = set()
    for path in sorted((*directory.rglob("*.yaml"), *directory.rglob("*.yml"))):
        assert path.is_file() and not path.is_symlink()
        for d in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            assert isinstance(d, dict), "invalid Argo manifest document"
            kinds.add(d.get("kind"))
    return kinds


def check(gitops_root: Path, infra_root: Path) -> dict:
    """Compare two source trees without assuming live resource existence."""
    problems = []
    notes = []
    try:
        g = gitops_root.resolve()
        i = infra_root.resolve()
        b = one(g, APP_VAL / "backend-values.yaml")
        b_app = one(g, AR / "backend.yaml")
        w_app = one(g, AR / "web.yaml")
        root_app = one(g, Path("bootstrap/root-app-aws-osaka.yaml"))
        bootvars = read(i, BOOT / "variables.tf")
        warmvars = read(i, WARM / "variables.tf")
        warmmain = read(i, WARM / "main.tf")
        bootmain = read(i, BOOT / "main.tf")
        output = read(i, BOOT / "outputs.tf")
        ns = read(i, BOOT / "namespace.tf")
        contract = read(i, BOOT / "charts/backend-contract/templates/contract.yaml")
        infra_defaults = {
            "bootstrap": default_string(bootvars, "backend_service_account"),
            "foundation": default_string(warmvars, "backend_service_account"),
            "namespace_bootstrap": default_string(bootvars, "backend_namespace"),
            "namespace_foundation_input_required": required_string_input(
                warmvars, "backend_namespace"),
        }
        gitops_spc_path = g / APP_VAL / "secret-provider-class.yaml"
        gitops_spc = (one(g, APP_VAL / "secret-provider-class.yaml")
                      if gitops_spc_path.exists() else None)
        kinds = scan_managed_kinds(g)
    except (AssertionError, OSError, UnicodeError, ValueError, yaml.YAMLError) as err:
        return {
            "status": "INVALID_SOURCE",
            "problems": ["source.unreadable_or_unreviewed"],
            "error_category": type(err).__name__,
            "activation_authorized": False,
            "g5_go": False,
            "aws_or_drill_executed": False,
            "owner_pr38_applied": False,
        }

    def expect(label: str, actual, expected):
        if type(actual) is not type(expected) or actual != expected:
            problems.append(label)

    expect("gitops.backend.serviceAccount.create",
           b.get("serviceAccount", {}).get("create"), True)
    expect("gitops.backend.serviceAccount.name",
           b.get("serviceAccount", {}).get("name"), "backend")
    for label, app, name in (
        ("backend", b_app, "backend"), ("web", w_app, "web")
    ):
        expect(f"gitops.{label}.argo.name", app.get("metadata", {}).get("name"), name)
        expect(f"gitops.{label}.releaseName",
               app.get("spec", {}).get("source", {}).get("helm", {}).get(
                   "releaseName", name), name)
        if app.get("spec", {}).get("syncPolicy", {}).get("automated") is not None:
            problems.append(f"gitops.{label}.unexpected_automatic_sync")
    sources = root_app.get("spec", {}).get("sources", [])
    if (len(sources) != 1 or sources[0].get("path") != "apps/aws-osaka"
            or root_app.get("spec", {}).get("syncPolicy", {}).get("automated") is not None):
        problems.append("gitops.root_app.activation_drift")
    if ("Namespace" in kinds or "SecretProviderClass" in kinds):
        problems.append("gitops.argo_manages_infra_owned_namespace_or_spc")

    # Identical defaults on the two INFRA Terraform state roots do not mean
    # they match GitOps; applied tfvars remain independently unverified.
    if infra_defaults["bootstrap"] != infra_defaults["foundation"]:
        problems.append("infra.bootstrap_foundation_sa_default_mismatch")
    if not infra_defaults["namespace_foundation_input_required"]:
        problems.append("infra.foundation_namespace_must_be_explicit_input")
    if infra_defaults["bootstrap"] != "backend":
        problems.append("infra.backend_sa_default_mismatches_gitops_backend")
    if infra_defaults["namespace_bootstrap"] != "labbit":
        problems.append("infra.backend_namespace_default_mismatch")

    if kind_defined(contract, "ServiceAccount"):
        problems.append("infra.backend_contract_still_creates_sa")
    if not kind_defined(contract, "SecretProviderClass"):
        problems.append("infra.backend_contract_missing_spc")
    if not all(s in bootmain for s in (
        'resource "helm_release" "backend_contract"', 
        'serviceAccount = var.backend_service_account',
        'secretArn = var.backend_secret_arn',
        'depends_on       = [helm_release.app_namespace',
    )):
        problems.append("infra.bootstrap_spc_handoff_wiring")
    if not all(s in warmmain for s in (
        'resource "aws_eks_pod_identity_association" "backend"',
        'namespace       = var.backend_namespace',
        'service_account = var.backend_service_account',
        '"aws:RequestTag/kubernetes-service-account" = var.backend_service_account',
        '"aws:RequestTag/kubernetes-namespace"       = var.backend_namespace',
    )):
        problems.append("infra.pod_identity_trust_association_input_wiring")
    if not all(s in output for s in (
        'service_account       = var.backend_service_account',
        'namespace             = var.backend_namespace',
        'secret_provider_class = "labbit-db-secret-provider"',
        'app_sync_configured   = false',
        'owner                  = "infra-bootstrap"',
    )):
        problems.append("infra.delivery_handoff_output_contract")
    if not all(s in ns for s in (
        'resource "helm_release" "app_namespace"', 'prevent_destroy = true',
    )):
        problems.append("infra.namespace_single_owner_baseline")
    for value in (
        'name: labbit-db-secret-provider', 'usePodIdentity: "true"',
        'objectVersionLabel: AWSCURRENT',
        'objectAlias: db-dsn',
        '.Values.secretArn',
    ):
        if value not in contract:
            problems.append("infra.spc_secret_version_or_alias_contract")
            break

    # #96 SPC source is currently OUTSIDE the root's apps/aws-osaka path.
    # It is not evidence of Argo management, but duplicate declaration
    # must be explicitly removed/excluded before any future activation.
    if gitops_spc is not None:
        if (gitops_spc.get("kind") != "SecretProviderClass"
                or gitops_spc.get("metadata", {}).get("name") != "labbit-db-secret-provider"):
            problems.append("gitops.spc_source_unreviewed")
        notes.append("GitOps SPC YAML source exists outside root; not synced by this "
                     "Root App, but remove/exclude before activation: Infra owns SPC")
    return {
        "status": ("OWNER_CONTRACT_HOLD" if problems
                   else "INPUT_CONTRACT_ONLY_NOT_G5_GO"),
        "gitops_backend_sa": b.get("serviceAccount", {}).get("name"),
        "infra_sa_defaults": {
            "bootstrap": infra_defaults["bootstrap"],
            "foundation": infra_defaults["foundation"],
        },
        "infra_namespace_inputs": {
            "bootstrap_default": infra_defaults["namespace_bootstrap"],
            "foundation_explicit_required": infra_defaults[
                "namespace_foundation_input_required"],
            "actual_tfvars_verified": False,
        },
        "problems": sorted(set(problems)),
        "review_notes": notes,
        "activation_authorized": False,
        "g5_go": False,
        "aws_or_drill_executed": False,
        "owner_pr38_applied": False,
        "applied_tfvars_or_live_identity_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gitops-root", type=Path, required=True)
    parser.add_argument("--infra-root", type=Path, required=True)
    args = parser.parse_args()
    result = check(args.gitops_root, args.infra_root)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    # Source mismatches are a review HOLD, not a runtime failure.
    # No external tool is used; source trees supplied by the reviewer.
    return 0 if result["status"] == (
        "INPUT_CONTRACT_ONLY_NOT_G5_GO"
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
, body))
            and not re.search(r'(?m)^[ \t]*default[ \t]*=', body))


def kind_defined(source: str, kind: str) -> bool:
    """Only YAML kind declaration lines; not comments or embedded examples."""
    return bool(re.search(
        r'(?m)^[ \t]*kind[ \t]*:[ \t]*["\']?'
        + re.escape(kind) + r'["\']?[ \t]*(?:#.*)?$', source
    ))


def scan_managed_kinds(gitops_root: Path) -> set[str]:
    directory = gitops_root / AR
    assert directory.is_dir(), "GitOps Osaka Application directory missing"
    kinds = set()
    for path in sorted((*directory.rglob("*.yaml"), *directory.rglob("*.yml"))):
        assert path.is_file() and not path.is_symlink()
        for d in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            assert isinstance(d, dict), "invalid Argo manifest document"
            kinds.add(d.get("kind"))
    return kinds


def check(gitops_root: Path, infra_root: Path) -> dict:
    """Compare two source trees without assuming live resource existence."""
    problems = []
    notes = []
    try:
        g = gitops_root.resolve()
        i = infra_root.resolve()
        b = one(g, APP_VAL / "backend-values.yaml")
        b_app = one(g, AR / "backend.yaml")
        w_app = one(g, AR / "web.yaml")
        root_app = one(g, Path("bootstrap/root-app-aws-osaka.yaml"))
        bootvars = read(i, BOOT / "variables.tf")
        warmvars = read(i, WARM / "variables.tf")
        warmmain = read(i, WARM / "main.tf")
        bootmain = read(i, BOOT / "main.tf")
        output = read(i, BOOT / "outputs.tf")
        ns = read(i, BOOT / "namespace.tf")
        contract = read(i, BOOT / "charts/backend-contract/templates/contract.yaml")
        infra_defaults = {
            "bootstrap": default_string(bootvars, "backend_service_account"),
            "foundation": default_string(warmvars, "backend_service_account"),
            "namespace_bootstrap": default_string(bootvars, "backend_namespace"),
            "namespace_foundation": default_string(warmvars, "backend_namespace"),
        }
        gitops_spc_path = g / APP_VAL / "secret-provider-class.yaml"
        gitops_spc = (one(g, APP_VAL / "secret-provider-class.yaml")
                      if gitops_spc_path.exists() else None)
        kinds = scan_managed_kinds(g)
    except (AssertionError, OSError, UnicodeError, ValueError, yaml.YAMLError) as err:
        return {
            "status": "INVALID_SOURCE",
            "problems": ["source.unreadable_or_unreviewed"],
            "error_category": type(err).__name__,
            "activation_authorized": False,
            "g5_go": False,
            "aws_or_drill_executed": False,
            "owner_pr38_applied": False,
        }

    def expect(label: str, actual, expected):
        if type(actual) is not type(expected) or actual != expected:
            problems.append(label)

    expect("gitops.backend.serviceAccount.create",
           b.get("serviceAccount", {}).get("create"), True)
    expect("gitops.backend.serviceAccount.name",
           b.get("serviceAccount", {}).get("name"), "backend")
    for label, app, name in (
        ("backend", b_app, "backend"), ("web", w_app, "web")
    ):
        expect(f"gitops.{label}.argo.name", app.get("metadata", {}).get("name"), name)
        expect(f"gitops.{label}.releaseName",
               app.get("spec", {}).get("source", {}).get("helm", {}).get(
                   "releaseName", name), name)
        if app.get("spec", {}).get("syncPolicy", {}).get("automated") is not None:
            problems.append(f"gitops.{label}.unexpected_automatic_sync")
    sources = root_app.get("spec", {}).get("sources", [])
    if (len(sources) != 1 or sources[0].get("path") != "apps/aws-osaka"
            or root_app.get("spec", {}).get("syncPolicy", {}).get("automated") is not None):
        problems.append("gitops.root_app.activation_drift")
    if ("Namespace" in kinds or "SecretProviderClass" in kinds):
        problems.append("gitops.argo_manages_infra_owned_namespace_or_spc")

    # Identical defaults on the two INFRA Terraform state roots do not mean
    # they match GitOps; applied tfvars remain independently unverified.
    if infra_defaults["bootstrap"] != infra_defaults["foundation"]:
        problems.append("infra.bootstrap_foundation_sa_default_mismatch")
    if infra_defaults["namespace_bootstrap"] != infra_defaults["namespace_foundation"]:
        problems.append("infra.bootstrap_foundation_namespace_default_mismatch")
    if infra_defaults["bootstrap"] != "backend":
        problems.append("infra.backend_sa_default_mismatches_gitops_backend")
    if infra_defaults["namespace_bootstrap"] != "labbit":
        problems.append("infra.backend_namespace_default_mismatch")

    if kind_defined(contract, "ServiceAccount"):
        problems.append("infra.backend_contract_still_creates_sa")
    if not kind_defined(contract, "SecretProviderClass"):
        problems.append("infra.backend_contract_missing_spc")
    if not all(s in bootmain for s in (
        'resource "helm_release" "backend_contract"', 
        'serviceAccount = var.backend_service_account',
        'secretArn = var.backend_secret_arn',
        'depends_on       = [helm_release.app_namespace',
    )):
        problems.append("infra.bootstrap_spc_handoff_wiring")
    if not all(s in warmmain for s in (
        'resource "aws_eks_pod_identity_association" "backend"',
        'namespace       = var.backend_namespace',
        'service_account = var.backend_service_account',
        '"aws:RequestTag/kubernetes-service-account" = var.backend_service_account',
        '"aws:RequestTag/kubernetes-namespace"       = var.backend_namespace',
    )):
        problems.append("infra.pod_identity_trust_association_input_wiring")
    if not all(s in output for s in (
        'service_account       = var.backend_service_account',
        'namespace             = var.backend_namespace',
        'secret_provider_class = "labbit-db-secret-provider"',
        'app_sync_configured   = false',
        'owner                  = "infra-bootstrap"',
    )):
        problems.append("infra.delivery_handoff_output_contract")
    if not all(s in ns for s in (
        'resource "helm_release" "app_namespace"', 'prevent_destroy = true',
    )):
        problems.append("infra.namespace_single_owner_baseline")
    for value in (
        'name: labbit-db-secret-provider', 'usePodIdentity: "true"',
        'objectVersionLabel: AWSCURRENT',
        'objectAlias: db-dsn',
        '.Values.secretArn',
    ):
        if value not in contract:
            problems.append("infra.spc_secret_version_or_alias_contract")
            break

    # #96 SPC source is currently OUTSIDE the root's apps/aws-osaka path.
    # It is not evidence of Argo management, but duplicate declaration
    # must be explicitly removed/excluded before any future activation.
    if gitops_spc is not None:
        if (gitops_spc.get("kind") != "SecretProviderClass"
                or gitops_spc.get("metadata", {}).get("name") != "labbit-db-secret-provider"):
            problems.append("gitops.spc_source_unreviewed")
        notes.append("GitOps SPC YAML source exists outside root; not synced by this "
                     "Root App, but remove/exclude before activation: Infra owns SPC")
    return {
        "status": ("OWNER_CONTRACT_HOLD" if problems
                   else "INPUT_CONTRACT_ONLY_NOT_G5_GO"),
        "gitops_backend_sa": b.get("serviceAccount", {}).get("name"),
        "infra_sa_defaults": {
            "bootstrap": infra_defaults["bootstrap"],
            "foundation": infra_defaults["foundation"],
        },
        "infra_namespace_defaults": {
            "bootstrap": infra_defaults["namespace_bootstrap"],
            "foundation": infra_defaults["namespace_foundation"],
        },
        "problems": sorted(set(problems)),
        "review_notes": notes,
        "activation_authorized": False,
        "g5_go": False,
        "aws_or_drill_executed": False,
        "owner_pr38_applied": False,
        "applied_tfvars_or_live_identity_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gitops-root", type=Path, required=True)
    parser.add_argument("--infra-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(check(args.gitops_root, args.infra_root),
                     indent=2, ensure_ascii=False))
    # Source mismatches are a review HOLD, not a runtime failure.
    # No external tool is used; source trees supplied by the reviewer.
    return 0 if check(args.gitops_root, args.infra_root)["status"] == (
        "INPUT_CONTRACT_ONLY_NOT_G5_GO"
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())

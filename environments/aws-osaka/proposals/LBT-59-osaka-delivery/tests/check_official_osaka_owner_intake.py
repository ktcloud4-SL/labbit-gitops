"""LBT-59 read-only cross-PR intake gate: official GitOps #96 versus Infra #38.

Read sanitized file snapshots only. Does not import AWS/Kubernetes clients, write
to the repo, deploy, authorize G5 or establish evidence that any resource exists.
A clear input contract does NOT imply real EKS/PodIdentity/CSI acceptance.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import yaml

# Reuse the strict offline parser introduced for the proposal audit.
# This imports no cloud SDKs and performs no reads or writes on import.
from check_owner_agreed_candidate_drift import _documents


def _read_regular_text(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("required source must be a regular file")
    return path.read_text(encoding="utf-8")


def _single_yaml(path):
    docs = _documents(path)
    if len(docs) != 1 or not isinstance(docs[0], dict):
        raise ValueError("expected one YAML mapping document")
    return docs[0]


def _unique_json_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON key")
        out[key] = value
    return out


def _obj(x):
    return x if isinstance(x, dict) else {}


def _get(root, *keys):
    for k in keys:
        root = _obj(root).get(k)
    return root


def _unwrap(x):
    if isinstance(x, dict) and "delivery_handoff" in x:
        return _get(x, "delivery_handoff", "value")
    return x

def _declares_kind(source, kind):
    """Detect literal YAML kind declarations, ignoring commented-out examples.

    Helm templates are not rendered here. This only checks declarative source
    markers; actual Helm render and cluster adoption remain owner-owned gates.
    """
    if not isinstance(source, str):
        return False
    return bool(re.search(
        r"(?m)^[ \t]*kind[ \t]*:[ \t]*['\"]?" + re.escape(kind)
        + r"['\"]?[ \t]*(?:#.*)?$",
        source,
    ))



def check(backend, web, backend_app, web_app, infra_handoff,
          infra_backend_chart, infra_foundation_main,
          gitops_namespace_present, gitops_spc_present,
          gitops_managed_spc_present=False):
    """Return a never-approved review result; all code paths are non-deploying."""
    problems = []
    reviews = []
    infra = _obj(_unwrap(infra_handoff))

    def want(label, got, expected):
        if type(got) is not type(expected) or got != expected:
            problems.append(label)

    for name, v in (("backend", backend), ("web", web)):
        want(name + ".replicaCount", _get(v, "replicaCount"), 0)
        want(name + ".service.port", _get(v, "service", "port"), 8080)
        want(name + ".service.targetPort", _get(v, "service", "targetPort"), 8080)
        want(name + ".serviceAccount.create", _get(v, "serviceAccount", "create"),
             False if name == "backend" else True)
        want(name + ".serviceAccount.name", _get(v, "serviceAccount", "name"), name)
        want(name + ".imagePullSecrets", _get(v, "imagePullSecrets"),
             [{"name": "ghcr-secret"}])
        want(name + ".podSecurityContext.seccompProfile.type",
             _get(v, "podSecurityContext", "seccompProfile", "type"), "RuntimeDefault")
        want(name + ".securityContext.capabilities.drop",
             _get(v, "securityContext", "capabilities", "drop"), ["ALL"])

    # Source-only parity to reviewed Seoul workloads and published image UID.
    # Actual image permissions and admission still need runtime evidence.
    for name, v, uid in (("backend", backend, 100), ("web", web, 101)):
        want(name + ".securityContext.runAsUser",
             _get(v, "securityContext", "runAsUser"), uid)
        want(name + ".securityContext.runAsGroup",
             _get(v, "securityContext", "runAsGroup"), 101)
        want(name + ".podSecurityContext.runAsNonRoot",
             _get(v, "podSecurityContext", "runAsNonRoot"), True)
        want(name + ".securityContext.allowPrivilegeEscalation",
             _get(v, "securityContext", "allowPrivilegeEscalation"), False)

    want("backend.strategy", _get(backend, "strategy"), {"type": "Recreate"})
    if isinstance(web, dict) and "strategy" in web:
        problems.append("web.strategy.must_remain_default")
    if _get(backend, "deploymentStrategy") is not None:
        problems.append("backend.legacy_strategy_key")
    # App Pod must consume the Infra-owned SPC by an exact read-only CSI file
    # mount; never misinterpret this as proof that the actual Secret exists.
    want("backend.secretFileMounts", _get(backend, "secretFileMounts"), [{
        "name": "db-dsn-volume",
        "mountPath": "/var/secrets/labbit",
        "readOnly": True,
        "csi": {
            "driver": "secrets-store.csi.k8s.io",
            "readOnly": True,
            "volumeAttributes": {"secretProviderClass": "labbit-db-secret-provider"},
        },
    }])
    want("backend.metrics.serviceMonitor.enabled",
         _get(backend, "metrics", "serviceMonitor", "enabled"), False)
    env = backend.get("env") if isinstance(backend, dict) else None
    if not isinstance(env, list) or any(not isinstance(x, dict) for x in env):
        problems.append("backend.env")
    else:
        entries = [x for x in env if x.get("name") == "OTEL_TRACES_EXPORTER"]
        if len(entries) != 1 or entries[0].get("value") != "none":
            problems.append("backend.OTEL_TRACES_EXPORTER")
        dsn = [x.get("value") for x in env if x.get("name") == "LABBIT_DATABASE_DSN_FILE"]
        if dsn != ["/var/secrets/labbit/db-dsn"]:
            problems.append("backend.LABBIT_DATABASE_DSN_FILE")
        roles = [x for x in env if x.get("name") == "LABBIT_RUNTIME_ROLES"]
        if len(roles) != 1 or roles[0].get("value") != "api,realtime":
            problems.append("backend.LABBIT_RUNTIME_ROLES.api_realtime_only")
        origins = [x.get("value") for x in env if x.get("name") == "LABBIT_PUBLIC_ORIGIN"]
        if len(origins) != 1 or not isinstance(origins[0], str):
            problems.append("backend.LABBIT_PUBLIC_ORIGIN")
        else:
            try:
                url = urlsplit(origins[0])
                hostname = (url.hostname or "").lower()
                if (url.scheme != "https" or not hostname or url.username is not None
                        or url.password is not None or url.path not in ("", "/")
                        or url.query or url.fragment or hostname in ("localhost", "example.com")
                        or hostname.endswith((".invalid", ".test", ".example", ".local"))):
                    problems.append("backend.LABBIT_PUBLIC_ORIGIN")
            except ValueError:
                problems.append("backend.LABBIT_PUBLIC_ORIGIN")

    for name, app in (("backend", backend_app), ("web", web_app)):
        want(name + ".argo.name", _get(app, "metadata", "name"), name)
        want(name + ".argo.destination.namespace",
             _get(app, "spec", "destination", "namespace"), "labbit")
        want(name + ".argo.chart", _get(app, "spec", "source", "path"), "charts/common-app")
        helm = _obj(_get(app, "spec", "source", "helm"))
        want(name + ".argo.releaseName", helm.get("releaseName", name), name)
        paths = helm.get("valueFiles")
        if not isinstance(paths, list) or len(paths) != 1 or paths[0] != (
                "../../environments/aws-osaka/apps/" + name + "-values.yaml"):
            problems.append(name + ".argo.valueFiles")
        opts = _get(app, "spec", "syncPolicy", "syncOptions") or []
        if not isinstance(opts, list):
            problems.append(name + ".argo.syncOptions")
        elif any(str(opt).lower().startswith("createnamespace=true") for opt in opts):
            problems.append(name + ".argo.CreateNamespace_conflicts_with_infra_owner")
        if _get(app, "spec", "syncPolicy", "automated") is not None:
            problems.append(name + ".argo.automated_sync_unreviewed")

    # 2026-11-02 owner agreement: Infra owns Namespace, Backend SA, SPC,
    # Pod Identity trust and association. GitOps references Backend SA only.
    # No applied-resource state can be inferred from these source markers.
    want("infra.namespace", infra.get("namespace"), "labbit")
    want("infra.service_account", infra.get("service_account"), "backend")
    want("infra.secret_provider_class", infra.get("secret_provider_class"),
         "labbit-db-secret-provider")
    want("infra.namespace_owner", _get(infra, "namespace_security", "owner"),
         "infra-bootstrap")
    if not _declares_kind(infra_backend_chart, "ServiceAccount"):
        problems.append("infra.backend_contract.missing_infra_owned_service_account")
    if not _declares_kind(infra_backend_chart, "SecretProviderClass"):
        problems.append("infra.backend_contract.missing_infra_owned_spc")

    # Static reference wiring only: role trust and association must both
    # consume the SAME configurable backend SA/namespace variables. Does not
    # verify the actual value, IAM role deployment, or accepted AWS identity.
    if (not isinstance(infra_foundation_main, str)
            or not all(x in infra_foundation_main for x in (
                '"aws:RequestTag/kubernetes-service-account" = var.backend_service_account',
                '"aws:RequestTag/kubernetes-namespace"       = var.backend_namespace',
            ))):
        problems.append("infra.foundation.backend_pod_identity_trust_mapping")
    if (not isinstance(infra_foundation_main, str)
            or 'resource "aws_eks_pod_identity_association" "backend"' not in infra_foundation_main
            or "service_account = var.backend_service_account" not in infra_foundation_main
            or "namespace       = var.backend_namespace" not in infra_foundation_main):
        problems.append("infra.foundation.backend_pod_identity_association_mapping")

    if gitops_namespace_present:
        problems.append("gitops.root_app.includes_infra_owned_namespace")
    if gitops_managed_spc_present:
        problems.append("gitops.root_app.includes_infra_owned_spc")
    if gitops_spc_present:
        reviews.append(
            "GitOps SPC source exists outside root; keep unregistered and remove "
            "or explicitly exclude before activation (Infra owns SPC)."
        )
    if _get(infra, "app_sync_configured") is True:
        problems.append("infra.app_sync_configured_unreviewed")

    return {
        "status": "OWNER_CONTRACT_HOLD" if problems else "INPUT_CONTRACT_ONLY_NOT_G5_GO",
        "contract": "LBT-59-PR96-PR38-OFFLINE/v1",
        "activation_authorized": False,
        "g5_go": False,
        "aws_or_eks_verified": False,
        "pod_identity_verified": False,
        "spc_mount_verified": False,
        "ghcr_secret_exists_verified": False,
        "prerequisites_not_verified": [
            "Infra-owned SPC must exist before backend Pod admission",
            "Infra-created backend ServiceAccount must match GitOps reference and Pod Identity labbit/backend",
            "Approved out-of-band ghcr-secret must exist in labbit before Pod image pull",
            "CSI file mount and actual GHCR image pull require an approved live EKS smoke test",
        ],
        "problems": sorted(set(problems)),
        "review_notes": reviews,
    }


def _managed_infra_resource_kinds(directory):
    """Inspect ALL YAML documents in the official Argo app tree, not filenames.

    A resource named something other than namespace.yaml or an extra YAML
    document must not bypass the Infra Namespace/SPC ownership boundary.
    The directory may be empty in synthetic tests; no Argo or cluster access.
    """
    kinds = set()
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("official app directory missing or symlinked")
    # Check symlinked folders too; rglob("*.yaml") alone need not descend
    # into them, so a policy object could otherwise be invisible to the scan.
    if any(path.is_symlink() for path in directory.rglob("*")):
        raise ValueError("unreviewed symlink in official app tree")
    paths = sorted((*directory.rglob("*.yaml"), *directory.rglob("*.yml")))
    for path in paths:
        for doc in _documents(path):
            if not isinstance(doc, dict):
                raise ValueError("invalid official app YAML document")
            if doc.get("kind") in {"Namespace", "SecretProviderClass"}:
                kinds.add(doc["kind"])
    return kinds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("backend", "web", "backend-app", "web-app", "infra-handoff",
                 "infra-backend-chart", "infra-foundation-main",
                 "official-app-directory", "official-spc-path"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = vars(parser.parse_args())
    try:
        def read_yaml(name):
            return _single_yaml(args[name])
        managed = _managed_infra_resource_kinds(args["official_app_directory"])
        spc = args["official_spc_path"]
        if spc.is_symlink() or (spc.exists() and not spc.is_file()):
            raise ValueError("unreviewed SPC source path")
        result = check(read_yaml("backend"), read_yaml("web"),
                       read_yaml("backend_app"), read_yaml("web_app"),
                       json.loads(_read_regular_text(args["infra_handoff"]),
                                  object_pairs_hook=_unique_json_pairs),
                       _read_regular_text(args["infra_backend_chart"]),
                       _read_regular_text(args["infra_foundation_main"]),
                       "Namespace" in managed,
                       spc.is_file(),
                       "SecretProviderClass" in managed)
    except (OSError, UnicodeError, ValueError, yaml.YAMLError):
        result = {
            "status": "INVALID_INPUT", "activation_authorized": False,
            "g5_go": False, "aws_or_eks_verified": False,
            "problems": ["input.unreadable_or_invalid"], "review_notes": [],
        }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "INPUT_CONTRACT_ONLY_NOT_G5_GO" else 2)


if __name__ == "__main__":
    main()

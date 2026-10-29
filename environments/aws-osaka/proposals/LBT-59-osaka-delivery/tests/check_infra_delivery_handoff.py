"""Offline LBT-57 / LBT-59 *proposed activation* contract consistency check.

This checks schema/value agreement ONLY. It never connects to AWS, Terraform,
Argo, GitOps, Kubernetes, DB or secret APIs and never authorizes deployment.
Source contract: labbit-infra Draft PR #38 head 18af39d8c1ebf52e7c12b9c064891d149b809cc0.
A matching synthetic case is not proof that the real infrastructure exists.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

INFRA_PR_SHA = "18af39d8c1ebf52e7c12b9c064891d149b809cc0"
SPC = "labbit-db-secret-provider"
DSN_PATH = "/var/secrets/labbit/db-dsn"
GATEWAY_SERVICE = "istio-ingressgateway.istio-system.svc.cluster.local"


def unwrap(doc):
    """Accept a single terraform-output-json 'delivery_handoff' or its value."""
    if isinstance(doc, dict) and isinstance(doc.get("delivery_handoff"), dict):
        return doc["delivery_handoff"].get("value")
    return doc


def check(foundation, bootstrap, backend, web):
    """Return non-sensitive mismatch paths; no GO/PASS or permission decision."""
    f = unwrap(foundation)
    b = unwrap(bootstrap)
    issues = []

    def equals(label, got, want):
        if got != want:
            issues.append(label)

    for label, item in (("foundation", f), ("bootstrap", b),
                        ("backend", backend), ("web", web)):
        if not isinstance(item, dict):
            return [label + ".not_object"]

    equals("region", f.get("region"), "ap-northeast-3")
    for key in ("cluster_name", "namespace", "service_account"):
        equals("cross_root." + key, b.get(key), f.get(key))
    equals("foundation.namespace", f.get("namespace"), "labbit")
    equals("foundation.service_account", f.get("service_account"), "osaka-backend")
    equals("bootstrap.secret_provider_class", b.get("secret_provider_class"), SPC)
    equals("bootstrap.secret_file", b.get("secret_file"), DSN_PATH)
    equals("bootstrap.backend_env", b.get("backend_env"), "LABBIT_DATABASE_DSN_FILE")
    equals("bootstrap.gateway_service", b.get("gateway_service"), GATEWAY_SERVICE)
    for key in ("ingress_enabled", "dns_managed", "app_sync_configured"):
        equals("bootstrap." + key, b.get(key), False)

    capacity = f.get("capacity_contract")
    if not isinstance(capacity, dict):
        issues.append("foundation.capacity_contract")
        return issues
    equals("capacity.node_max_pods", capacity.get("node_max_pods"), 17)
    workload = capacity.get("workloads")
    if not isinstance(workload, dict):
        issues.append("capacity.workloads")
        return issues

    for name, values in (("backend", backend), ("web", web)):
        target = workload.get(name)
        if not isinstance(target, dict):
            issues.append("capacity.workloads." + name)
            continue
        equals(name + ".replicas", values.get("replicaCount"), 1)
        equals(name + ".node_selector", values.get("nodeSelector"),
               {"labbit.io/node-role": "service"})
        equals(name + ".resources", values.get("resources"), target.get("resources"))
        for attr in ("sidecar.istio.io/inject", "sidecar.istio.io/proxyCPU",
                     "sidecar.istio.io/proxyMemory", "sidecar.istio.io/proxyMemoryLimit"):
            equals(name + ".pod_annotations." + attr,
                   (values.get("podAnnotations") or {}).get(attr),
                   (target.get("podAnnotations") or {}).get(attr))
        equals(name + ".service_account_name",
               (values.get("serviceAccount") or {}).get("name"),
               "osaka-" + name)
        if name == "backend":
            equals(name + ".service_account_create",
                   (values.get("serviceAccount") or {}).get("create"), False)
        # Infra owns *only* Backend ServiceAccount; Web stays Delivery-owned.
        else:
            equals(name + ".service_account_create",
                   (values.get("serviceAccount") or {}).get("create"), True)

    equals("backend.recreate", backend.get("deploymentStrategy"), {"type": "Recreate"})
    env = backend.get("env") or []
    if not isinstance(env, list) or any(not isinstance(x, dict) for x in env):
        issues.append("backend.env")
    else:
        named = [x.get("name") for x in env]
        if len(named) != len(set(named)):
            issues.append("backend.duplicate_env")
        values = {x.get("name"): x.get("value") for x in env}
        equals("backend.roles", values.get("LABBIT_RUNTIME_ROLES"), "api,realtime")
        equals("backend.dsn_env", values.get("LABBIT_DATABASE_DSN_FILE"), DSN_PATH)

    mounts = backend.get("secretFileMounts")
    if not isinstance(mounts, list) or len(mounts) != 1 or not isinstance(mounts[0], dict):
        issues.append("backend.csi_mount")
    else:
        mount = mounts[0]
        equals("backend.csi_mount_path", mount.get("mountPath"), "/var/secrets/labbit")
        equals("backend.csi_mount_read_only", mount.get("readOnly"), True)
        csi = mount.get("csi")
        if not isinstance(csi, dict):
            issues.append("backend.csi")
        else:
            equals("backend.csi_driver", csi.get("driver"), "secrets-store.csi.k8s.io")
            equals("backend.csi_read_only", csi.get("readOnly"), True)
            equals("backend.csi_spc",
                   (csi.get("volumeAttributes") or {}).get("secretProviderClass"), SPC)
    equals("web.secret_mounts", web.get("secretFileMounts"), [])
    return sorted(set(issues))


def main():
    parser = argparse.ArgumentParser(description="LBT-57/59 offline contract check, NOT deploy approval")
    parser.add_argument("--foundation", type=Path, required=True)
    parser.add_argument("--bootstrap", type=Path, required=True)
    parser.add_argument("--backend", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    opts = parser.parse_args()
    # Only supply owner-reviewed sanitized handoff metadata; avoid Terraform
    # state, credentials, raw Secrets and full generated private outputs.
    f = json.loads(opts.foundation.read_text(encoding="utf-8"))
    b = json.loads(opts.bootstrap.read_text(encoding="utf-8"))
    backend = yaml.safe_load(opts.backend.read_text(encoding="utf-8"))
    web = yaml.safe_load(opts.web.read_text(encoding="utf-8"))
    gaps = check(f, b, backend, web)
    print(json.dumps({
        "status": "MISMATCH" if gaps else "CONTRACT_MATCH_NOT_DEPLOY_APPROVED",
        "infra_source_commit": INFRA_PR_SHA,
        "activation_authorized": False,
        "aws_verified": False,
        "g5_pass": False,
        "mismatch_paths": gaps,
    }, indent=2))
    raise SystemExit(1 if gaps else 0)


if __name__ == "__main__":
    main()

"""Offline LBT-57 / LBT-59 *proposed activation* contract consistency check.

This checks schema/value agreement ONLY. It never connects to AWS, Terraform,
Argo, GitOps, Kubernetes, DB or secret APIs and never authorizes deployment.
Source contract: labbit-infra Draft PR #38 head 233ee3ed3041782e370b0df67cd4780d642eb7e3.
A matching synthetic case is not proof that the real infrastructure exists.
"""
from __future__ import annotations

import argparse
import json
import ipaddress
import re
from pathlib import Path

import yaml

INFRA_PR_SHA = "233ee3ed3041782e370b0df67cd4780d642eb7e3"
SPC = "labbit-db-secret-provider"
DSN_PATH = "/var/secrets/labbit/db-dsn"
GATEWAY_SERVICE = "istio-ingressgateway.istio-system.svc.cluster.local"
RFC1918 = tuple(ipaddress.ip_network(x) for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
SG_PATTERN = re.compile(r"sg-(?:[0-9a-f]{8}|[0-9a-f]{17})\Z")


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
    # Missing values must not compare as equal (None == None). In particular,
    # absent cluster names in both roots are not an approved cluster handoff.
    for key in ("cluster_name", "namespace", "service_account"):
        for root, doc in (("foundation", f), ("bootstrap", b)):
            value = doc.get(key)
            if not isinstance(value, str) or not value.strip():
                issues.append(root + ".required_" + key)
        equals("cross_root." + key, b.get(key), f.get(key))
    equals("foundation.namespace", f.get("namespace"), "labbit")
    equals("foundation.service_account", f.get("service_account"), "backend")
    equals("bootstrap.secret_provider_class", b.get("secret_provider_class"), SPC)
    equals("bootstrap.secret_file", b.get("secret_file"), DSN_PATH)
    equals("bootstrap.backend_env", b.get("backend_env"), "LABBIT_DATABASE_DSN_FILE")
    equals("bootstrap.gateway_service", b.get("gateway_service"), GATEWAY_SERVICE)
    for key in ("ingress_enabled", "dns_managed", "app_sync_configured"):
        equals("bootstrap." + key, b.get(key), False)

    # Infra PR38 233ee3e: Namespace ownership/PSA remains an explicit,
    # pre-backend Infra-owned release, not an unresolved create_namespace=true.
    namespace = b.get("namespace_security")
    if not isinstance(namespace, dict):
        issues.append("bootstrap.namespace_security")
        namespace = {}
    for field, want in {
        "owner": "infra-bootstrap", "release": "osaka-app-namespace",
        "release_namespace": "kube-system", "psa_profile": "restricted-v1.36",
        "admission_proven": False, "gitops_namespace_apply": False,
    }.items():
        equals("bootstrap.namespace_security." + field, namespace.get(field), want)

    secret = b.get("secret_version_contract")
    if not isinstance(secret, dict):
        issues.append("bootstrap.secret_version_contract")
        secret = {}
    for field, want in {
        "stage": "AWSCURRENT", "format": "raw-postgresql-dsn",
        "value_managed_here": False, "mount_proven": False,
    }.items():
        equals("bootstrap.secret_version_contract." + field, secret.get(field), want)

    security = f.get("security_contract")
    if not isinstance(security, dict):
        issues.append("foundation.security_contract")
        security = {}
    equals("foundation.namespace_owner", security.get("namespace_owner"), "infra-bootstrap")
    equals("foundation.psa_profile", security.get("psa_profile"), "restricted-v1.36")
    cni = security.get("network_policy")
    if not isinstance(cni, dict):
        issues.append("foundation.network_policy")
        cni = {}
    for field, want in {
        "enabled": True, "enforcing_mode": "standard",
        "startup_default_allow": True, "runtime_enforcement_proven": False,
    }.items():
        equals("foundation.network_policy." + field, cni.get(field), want)

    db = security.get("database_access")
    if not isinstance(db, dict):
        issues.append("foundation.database_access")
        db = {}
    for field, want in {
        "protocol": "TCP", "port": 5432, "gitops_egress_approved": False,
    }.items():
        equals("foundation.database_access." + field, db.get(field), want)
    # Only approved subnet *references* are accepted. No guessed IPs or
    # 0.0.0.0/0-wide egress; this does not itself add a NetworkPolicy rule.
    cidrs = db.get("destination_subnet_cidrs")
    if not isinstance(cidrs, list) or not cidrs:
        issues.append("foundation.database_access.destination_subnet_cidrs")
    else:
        nets = []
        for cidr in cidrs:
            try:
                if not isinstance(cidr, str):
                    raise ValueError("CIDR must be a string")
                net = ipaddress.ip_network(cidr, strict=True)
                if (net.version != 4 or not any(net.subnet_of(block) for block in RFC1918)
                        or net.prefixlen < 16):
                    raise ValueError("not a bounded RFC1918 IPv4 subnet")
                nets.append(net)
            except (ValueError, TypeError):
                issues.append("foundation.database_access.destination_subnet_cidrs")
                break
        if len(nets) == len(cidrs):
            if any(a.overlaps(b) for i, a in enumerate(nets) for b in nets[i + 1:]):
                issues.append("foundation.database_access.duplicate_or_overlapping_cidrs")
    for field in ("destination_sg_id", "source_node_sg_id"):
        sg = db.get(field)
        if not isinstance(sg, str) or not SG_PATTERN.fullmatch(sg):
            issues.append("foundation.database_access." + field)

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
        required_resources = target.get("resources")
        actual_resources = values.get("resources")
        if not isinstance(required_resources, dict) or not required_resources:
            issues.append("capacity.workloads." + name + ".resources")
        if not isinstance(actual_resources, dict) or not actual_resources:
            issues.append(name + ".required_resources")
        equals(name + ".resources", actual_resources, required_resources)
        target_annotations = target.get("podAnnotations")
        actual_annotations = values.get("podAnnotations")
        if not isinstance(target_annotations, dict):
            issues.append("capacity.workloads." + name + ".pod_annotations")
            target_annotations = {}
        if not isinstance(actual_annotations, dict):
            issues.append(name + ".required_pod_annotations")
            actual_annotations = {}
        for attr in ("sidecar.istio.io/inject", "sidecar.istio.io/proxyCPU",
                     "sidecar.istio.io/proxyMemory", "sidecar.istio.io/proxyMemoryLimit"):
            if not isinstance(target_annotations.get(attr), str) or not target_annotations.get(attr):
                issues.append("capacity.workloads." + name + ".pod_annotations." + attr)
            equals(name + ".pod_annotations." + attr,
                   actual_annotations.get(attr), target_annotations.get(attr))
        service_account = values.get("serviceAccount")
        if not isinstance(service_account, dict):
            issues.append(name + ".required_service_account")
            service_account = {}
        equals(name + ".service_account_name",
               service_account.get("name"), name)
        # GitOps owns Backend and Web ServiceAccounts; Infra has only Pod Identity,
        # Namespace and SPC. Merely matching these inputs never proves live SA existence.
        equals(name + ".service_account_create",
               service_account.get("create"), True)

    equals("backend.recreate", backend.get("strategy"), {"type": "Recreate"})
    if "deploymentStrategy" in backend:
        issues.append("backend.legacy_deploymentStrategy")
    env = backend.get("env") or []
    if not isinstance(env, list) or any(
        not isinstance(x, dict) or not isinstance(x.get("name"), str)
        for x in env
    ):
        issues.append("backend.env")
    else:
        named = [x["name"] for x in env]
        if len(named) != len(set(named)):
            issues.append("backend.duplicate_env")
        env_values = {x["name"]: x.get("value") for x in env}
        equals("backend.roles", env_values.get("LABBIT_RUNTIME_ROLES"), "api,realtime")
        equals("backend.dsn_env", env_values.get("LABBIT_DATABASE_DSN_FILE"), DSN_PATH)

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
            attrs = csi.get("volumeAttributes")
            if not isinstance(attrs, dict):
                issues.append("backend.csi_volume_attributes")
                attrs = {}
            equals("backend.csi_spc", attrs.get("secretProviderClass"), SPC)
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


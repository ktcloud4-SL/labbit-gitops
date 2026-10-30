"""LBT-59: review-only RDS TCP 5432 policy from sanitized Infra #38 output.

No AWS/DB/kubectl/Argo calls, no filesystem writes. Output is a NON-manifest
JSON envelope containing a hypothetical NetworkPolicy for human review ONLY.
Source: Infra PR38 f4f431f. This never approves G5 or network activation.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
from pathlib import Path

SG_PATTERN = re.compile(r"sg-(?:[0-9a-f]{8}|[0-9a-f]{17})\Z")
MAX_SUBNETS = 8
MIN_PREFIX = 24  # conservative review bound; actual subnet mask requires owner review
# ipaddress.is_private includes loopback/link-local/documentation ranges too.
# RDS subnet candidates must be in RFC1918 address space, not merely is_private.
RFC1918 = tuple(ipaddress.ip_network(x) for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def _object(value):
    return value if isinstance(value, dict) else {}


def _unwrap(value):
    if isinstance(value, dict) and "delivery_handoff" in value:
        return _object(value["delivery_handoff"]).get("value")
    return value


def _no_duplicate_keys(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON key")
        out[key] = value
    return out


def review(foundation):
    """Return review envelope; never produce GO or apply-ready YAML."""
    root = _object(_unwrap(foundation))
    sec = _object(root.get("security_contract"))
    mode = _object(sec.get("network_policy"))
    db = _object(sec.get("database_access"))
    errors = []
    checks = {
        "region": (root.get("region"), "ap-northeast-3"),
        "namespace": (root.get("namespace"), "labbit"),
        "backend_service_account": (root.get("service_account"), "osaka-backend"),
        "namespace_owner": (sec.get("namespace_owner"), "infra-bootstrap"),
        "psa_profile": (sec.get("psa_profile"), "restricted-v1.36"),
        "network_policy.enabled": (mode.get("enabled"), True),
        "network_policy.enforcing_mode": (mode.get("enforcing_mode"), "standard"),
        "network_policy.startup_default_allow": (mode.get("startup_default_allow"), True),
        "network_policy.runtime_enforcement_proven": (mode.get("runtime_enforcement_proven"), False),
        "database_access.protocol": (db.get("protocol"), "TCP"),
        "database_access.port": (db.get("port"), 5432),
        "database_access.gitops_egress_approved": (db.get("gitops_egress_approved"), False),
    }
    for key, (actual, expected) in checks.items():
        if type(actual) is not type(expected) or actual != expected:
            errors.append(key)
    if not isinstance(root.get("cluster_name"), str) or not root["cluster_name"].strip():
        errors.append("cluster_name")

    for field in ("destination_sg_id", "source_node_sg_id"):
        if not isinstance(db.get(field), str) or not SG_PATTERN.fullmatch(db[field]):
            errors.append("database_access." + field)
    cidrs = db.get("destination_subnet_cidrs")
    networks = []
    if not isinstance(cidrs, list) or not (1 <= len(cidrs) <= MAX_SUBNETS):
        errors.append("database_access.destination_subnet_cidrs")
    else:
        for raw in cidrs:
            try:
                if not isinstance(raw, str):
                    raise ValueError("CIDR is not string")
                net = ipaddress.ip_network(raw, strict=True)
                if (net.version != 4 or not any(net.subnet_of(block) for block in RFC1918)
                        or net.prefixlen < MIN_PREFIX or net.prefixlen > 30):
                    raise ValueError("not a bounded RFC1918 IPv4 subnet")
                networks.append(net)
            except (ValueError, TypeError):
                errors.append("database_access.destination_subnet_cidrs")
                break
        if len(networks) == len(cidrs):
            for i, left in enumerate(networks):
                if any(left.overlaps(right) for right in networks[i + 1:]):
                    errors.append("database_access.duplicate_or_overlapping_cidrs")
                    break

    output = {
        "status": "INVALID_HANDOFF" if errors else "REVIEW_ONLY_NOT_APPROVED",
        "infra_source_commit": "f4f431f6a45bbf42a3e8060ea49fca1f007110b8",
        "candidate_apply_authorized": False,
        "g5_go": False,
        "aws_verified": False,
        "db_connection_verified": False,
        "runtime_cni_enforcement_verified": False,
        "errors": sorted(set(errors)),
        "owner_review_required": [
            "Infra: confirm actual approved VPC/DB subnet output, SG and current RDS endpoint",
            "Security: confirm CIDR breadth, CNI standard startup exposure and additive policies",
            "Delivery: reconcile service mesh, actual DB TCP/TLS/auth and later Argo activation",
        ],
        "limitations": (
            "Review only. ipBlock CIDRs are wider than a single RDS host and do not enforce SG IDs; "
            "no secret, actual endpoint, route/NACL, Pod Identity, CNI or DB access was checked."
        ),
        "kubernetes_network_policy_candidate": None,
    }
    if not errors:
        output["infra_reference_only"] = {
            "destination_sg_id": db["destination_sg_id"],
            "source_node_sg_id": db["source_node_sg_id"],
            "cidr_count": len(networks),
        }
        output["kubernetes_network_policy_candidate"] = {
            "apiVersion": "networking.k8s.io/v1",
            "kind": "NetworkPolicy",
            "metadata": {
                "name": "osaka-backend-rds5432-review-only",
                "namespace": "labbit",
                "annotations": {
                    "labbit.io/dr-status": "proposal-not-deployable",
                    "labbit.io/source": "infra-LBT-57-output-review-not-approved",
                },
            },
            "spec": {
                "podSelector": {"matchLabels": {
                    "app.kubernetes.io/name": "common-app",
                    "app.kubernetes.io/instance": "osaka-backend",
                }},
                "policyTypes": ["Egress"],
                "egress": [{
                    "to": [{"ipBlock": {"cidr": str(net)}} for net in networks],
                    "ports": [{"protocol": "TCP", "port": 5432}],
                }],
            },
        }
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanitized-foundation", required=True, type=Path)
    args = parser.parse_args()
    # Never pass Terraform state, full output containing secrets, or credentials.
    try:
        inp = json.loads(args.sanitized_foundation.read_text(encoding="utf-8"),
                         object_pairs_hook=_no_duplicate_keys)
        result = review(inp)
    except (ValueError, OSError, UnicodeError):
        result = review(None)
        result["errors"] = ["input.unreadable_or_invalid_json"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "REVIEW_ONLY_NOT_APPROVED" else 1)


if __name__ == "__main__":
    main()

"""LBT-59 RDS subnet-output contract tests; synthetic only, no live AWS."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest

from prepare_rds_egress_review import review

SRC = Path(__file__).resolve().parent / "prepare_rds_egress_review.py"


def fixture():
    # TEST-ONLY addresses. Never promote fixture subnets/SGs to an actual rule.
    return {"delivery_handoff": {"value": {
        "region": "ap-northeast-3", "cluster_name": "synthetic-osaka-cluster",
        "namespace": "labbit", "service_account": "osaka-backend",
        "security_contract": {
            "namespace_owner": "infra-bootstrap", "psa_profile": "restricted-v1.36",
            "network_policy": {
                "enabled": True, "enforcing_mode": "standard",
                "startup_default_allow": True, "runtime_enforcement_proven": False,
            },
            "database_access": {
                "destination_subnet_cidrs": ["10.254.24.0/24", "10.254.25.0/24"],
                "destination_sg_id": "sg-0123456789abcdef0",
                "source_node_sg_id": "sg-0123456789abcdef1",
                "protocol": "TCP", "port": 5432,
                "gitops_egress_approved": False,
            },
        },
    }}}


def change(path, value):
    d = fixture()
    obj = d["delivery_handoff"]["value"]
    for p in path[:-1]:
        obj = obj[p]
    obj[path[-1]] = value
    return d


def test_synthetic_review_is_not_go_or_apply_ready():
    result = review(fixture())
    assert result["status"] == "REVIEW_ONLY_NOT_APPROVED"
    assert result["candidate_apply_authorized"] is False
    assert result["aws_verified"] is False
    assert result["g5_go"] is False
    assert result["db_connection_verified"] is False
    policy = result["kubernetes_network_policy_candidate"]
    assert policy["metadata"]["namespace"] == "labbit"
    assert policy["spec"]["podSelector"] == {"matchLabels": {
        "app.kubernetes.io/name": "common-app",
        "app.kubernetes.io/instance": "osaka-backend",
    }}
    assert policy["spec"]["policyTypes"] == ["Egress"]
    assert policy["spec"]["egress"] == [{
        "to": [{"ipBlock": {"cidr": "10.254.24.0/24"}},
               {"ipBlock": {"cidr": "10.254.25.0/24"}}],
        "ports": [{"protocol": "TCP", "port": 5432}],
    }]
    assert "egress_approved" not in policy["metadata"]
    assert not any("0.0.0.0/0" == x["ipBlock"]["cidr"]
                   for x in policy["spec"]["egress"][0]["to"])


@pytest.mark.parametrize(("path", "bad", "label"), [
    (("region",), "ap-northeast-2", "region"),
    (("namespace",), "seoul", "namespace"),
    (("service_account",), "default", "backend_service_account"),
    (("cluster_name",), "", "cluster_name"),
    (("security_contract", "namespace_owner"), "gitops", "namespace_owner"),
    (("security_contract", "psa_profile"), "baseline", "psa_profile"),
    (("security_contract", "network_policy", "enabled"), False, "network_policy.enabled"),
    (("security_contract", "network_policy", "enforcing_mode"), "strict", "network_policy.enforcing_mode"),
    (("security_contract", "network_policy", "startup_default_allow"), False, "network_policy.startup_default_allow"),
    (("security_contract", "network_policy", "runtime_enforcement_proven"), True, "network_policy.runtime_enforcement_proven"),
    (("security_contract", "database_access", "port"), 80, "database_access.port"),
    (("security_contract", "database_access", "protocol"), "UDP", "database_access.protocol"),
    (("security_contract", "database_access", "gitops_egress_approved"), True, "database_access.gitops_egress_approved"),
    (("security_contract", "database_access", "destination_sg_id"), "bad", "database_access.destination_sg_id"),
    (("security_contract", "database_access", "source_node_sg_id"), None, "database_access.source_node_sg_id"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["0.0.0.0/0"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["10.0.0.0/8"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["10.254.25.11/24"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["8.8.8.0/24"], "database_access.destination_subnet_cidrs"),

    # Python ipaddress.is_private is also True for these NON-RFC1918 blocks;
    # review-only DB egress MUST reject them, not just public addresses.
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["127.0.0.0/24"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["169.254.0.0/24"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["192.0.2.0/24"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["198.18.0.0/24"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["240.0.0.0/24"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["0.0.0.0/24"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["127.0.0.0/24", "10.254.25.0/24"], "database_access.destination_subnet_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["10.254.25.0/24", "10.254.25.0/24"], "database_access.duplicate_or_overlapping_cidrs"),
    (("security_contract", "database_access", "destination_subnet_cidrs"), ["10.254.24.0/24"] * 9, "database_access.destination_subnet_cidrs"),
])
def test_dangerous_or_malformed_output_fails_closed(path, bad, label):
    result = review(change(path, bad))
    assert result["status"] == "INVALID_HANDOFF"
    assert label in result["errors"]
    assert result["kubernetes_network_policy_candidate"] is None
    assert result["candidate_apply_authorized"] is False


@pytest.mark.parametrize("cidr", ["10.20.200.0/24", "172.20.16.0/24", "192.168.50.0/24"])
def test_each_rfc1918_family_is_valid_as_synthetic_review_only(cidr):
    doc = change(("security_contract", "database_access", "destination_subnet_cidrs"), [cidr])
    result = review(doc)
    assert result["status"] == "REVIEW_ONLY_NOT_APPROVED"
    assert result["candidate_apply_authorized"] is False
    assert result["kubernetes_network_policy_candidate"]["spec"]["egress"][0]["to"] == [
        {"ipBlock": {"cidr": cidr}}
    ]


def test_missing_security_or_database_contract_cannot_be_previewed():
    for mutation in ("security_contract", "database_access", "network_policy"):
        d = fixture()
        s = d["delivery_handoff"]["value"]
        if mutation == "security_contract":
            del s[mutation]
        else:
            del s["security_contract"][mutation]
        result = review(d)
        assert result["status"] == "INVALID_HANDOFF"
        assert result["kubernetes_network_policy_candidate"] is None


def test_no_database_egress_added_to_existing_four_policies():
    repo = SRC.parents[1]
    base = repo / "networking" / "networkpolicy-osaka-proposal.yaml"
    content = base.read_text(encoding="utf-8")
    assert "port: 5432" not in content
    assert "ipBlock:" not in content
    assert "osaka-backend-rds5432-review-only" not in content


def test_cli_json_non_manifest_output_and_malformed_json_rejected():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "foundation-sanitized.json"
        path.write_text(json.dumps(fixture()), encoding="utf-8")
        run = subprocess.run([sys.executable, str(SRC), "--sanitized-foundation", str(path)],
                             capture_output=True, text=True)
        assert run.returncode == 0, run.stderr
        result = json.loads(run.stdout)
        assert "apiVersion" not in result
        assert result["kubernetes_network_policy_candidate"]["kind"] == "NetworkPolicy"
        assert result["candidate_apply_authorized"] is False
        path.write_text('{"a":1,"a":2}', encoding="utf-8")
        bad = subprocess.run([sys.executable, str(SRC), "--sanitized-foundation", str(path)],
                             capture_output=True, text=True)
        assert bad.returncode == 1
        assert json.loads(bad.stdout)["kubernetes_network_policy_candidate"] is None


def test_checker_contains_no_cloud_or_apply_api():
    source = SRC.read_text(encoding="utf-8")
    for forbidden in ("boto3", "kubectl apply", "terraform apply", "argocd app sync", "requests.", "subprocess.", "os.system("):
        assert forbidden not in source

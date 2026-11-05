"""LBT-59: read-only owner-aligned NP/VS handoff versus local Helm renders.

#96 owner release names are backend/web, not osaka-backend/osaka-web.
This checks a separate, UNREGISTERED snapshot derived from the original
proposal. No #96/#38 integrated chart, IAM/SA/SPC/RDS, AWS, Kubernetes,
network enforcement, Root App registration or G5 approval is exercised.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys

import yaml

from verify_virtualservice import verify as verify_business_routes


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "networking"
ALIGNED = ROOT / "handoff-candidates/owner-aligned"
NAMES = ("backend", "web")
OLD_HOSTS = {
    "osaka-backend.labbit.svc.cluster.local": "backend.labbit.svc.cluster.local",
    "osaka-web.labbit.svc.cluster.local": "web.labbit.svc.cluster.local",
}
POLICY = "networkpolicy-osaka-proposal.yaml"
ALIGNED_POLICY = "networkpolicy-owner-aligned.yaml"
VS = "virtualservice-proposal.yaml"
ALIGNED_VS = "virtualservice-owner-aligned.yaml"
CONTROL = "virtualservice-control-only-proposal.yaml"
ALIGNED_CONTROL = "virtualservice-control-only-owner-aligned.yaml"


def docs(path: Path) -> list[dict]:
    result = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
    assert result and all(isinstance(x, dict) for x in result), (
        f"empty, null or non-object YAML: {path}"
    )
    return result


def normalize_old_policy(old: list[dict]) -> list[dict]:
    expected = deepcopy(old)
    for p in expected:
        labels = p["spec"]["podSelector"]["matchLabels"]
        old_instance = labels["app.kubernetes.io/instance"]
        assert old_instance in ("osaka-backend", "osaka-web")
        assert labels["app.kubernetes.io/name"] == "common-app"
        labels["app.kubernetes.io/instance"] = old_instance.removeprefix("osaka-")
    # Security owner approved only these two Osaka RDS subnet destinations on
    # 2026-11-05. Preserve every pre-existing DNS/Istiod/Ingress/Web rule and
    # reject all other changes to this owner-aligned offline snapshot.
    backend_egress = [p for p in expected
                      if p["metadata"]["name"] == "osaka-backend-egress"]
    assert len(backend_egress) == 1
    backend_egress[0]["spec"]["egress"].append({
        "to": [
            {"ipBlock": {"cidr": "10.20.200.0/24"}},
            {"ipBlock": {"cidr": "10.20.201.0/24"}},
        ],
        "ports": [{"protocol": "TCP", "port": 5432}],
    })
    return expected


def normalize_old_route(old: dict) -> dict:
    expected = deepcopy(old)
    for route in expected["spec"]["http"]:
        for target in route.get("route", []):
            name = target["destination"]["host"]
            assert name in OLD_HOSTS, f"unexpected inherited route destination: {name}"
            target["destination"]["host"] = OLD_HOSTS[name]
    return expected


def verify_handoff(policy: list[dict], business: dict, control: dict,
                   old_policy: list[dict], old_business: dict, old_control: dict,
                   rendered_backend: list[dict], rendered_web: list[dict]) -> None:
    assert len(policy) == len(old_policy) == 4
    assert policy == normalize_old_policy(old_policy), (
        "owner-aligned policy differs from approved labels + two Osaka RDS /24 subnets"
    )
    assert business == normalize_old_route(old_business), (
        "owner-aligned business route changes behavior beyond destination Service names"
    )
    assert control == normalize_old_route(old_control), (
        "owner-aligned recovery route changes exact Control GET / 503 denial"
    )
    services = {}
    for name, manifests in (("backend", rendered_backend), ("web", rendered_web)):
        services_all = [x for x in manifests if x.get("kind") == "Service"]
        deploy = [x for x in manifests if x.get("kind") == "Deployment"]
        primary = [x for x in services_all
                   if x.get("metadata", {}).get("name") == name]
        assert len(primary) == len(deploy) == 1, (
            f"{name}: exactly one primary Service and Deployment are required"
        )
        s, d = primary[0], deploy[0]
        # Official PR96 enables a second, metrics-only Backend Service.
        # A blanket 'one Service per component' check would falsely reject
        # the real Chart while concealing whether its extra Service is safe.
        extras = [x for x in services_all if x is not s]
        assert len(extras) <= 1 and (not extras or name == "backend"), (
            f"{name}: unexpected extra Service in the official Helm output"
        )
        if extras:
            metrics = extras[0]
            assert metrics.get("metadata", {}).get("name") == "backend-metrics"
            assert metrics.get("metadata", {}).get("namespace") in (None, "labbit")
            assert metrics.get("metadata", {}).get("labels", {}).get(
                "app.kubernetes.io/component") == "metrics"
            assert metrics["spec"]["type"] == "ClusterIP"
            assert metrics["spec"]["ports"] == [{
                "name": "metrics", "port": 9090,
                "targetPort": "metrics", "protocol": "TCP",
            }]
        assert s["metadata"]["name"] == d["metadata"]["name"] == name
        assert s["metadata"].get("namespace") in (None, "labbit")
        assert d["metadata"].get("namespace") in (None, "labbit")
        assert d["spec"]["replicas"] == 0, "handoff must not scale up"
        selector = {
            "app.kubernetes.io/name": "common-app",
            "app.kubernetes.io/instance": name,
        }
        assert d["spec"]["selector"]["matchLabels"] == selector
        assert d["spec"]["template"]["metadata"]["labels"] == selector
        assert s["spec"]["selector"] == selector
        if extras:
            assert extras[0]["spec"]["selector"] == selector, (
                "metrics-only Service must select the same Backend Pods"
            )
        assert s["spec"]["type"] == "ClusterIP"
        assert len(s["spec"]["ports"]) == 1
        assert s["spec"]["ports"][0]["port"] == 8080
        assert s["spec"]["ports"][0]["targetPort"] == 8080
        assert s["spec"]["ports"][0]["protocol"] == "TCP"
        services[name] = s

    reviewed = {p["metadata"]["name"]: p for p in policy}
    assert len(reviewed) == 4
    assert set(reviewed) == {
        "osaka-backend-ingress", "osaka-backend-egress",
        "osaka-web-ingress", "osaka-web-egress",
    }
    for name in NAMES:
        labels = services[name]["spec"]["selector"]
        for direction in ("ingress", "egress"):
            p = reviewed[f"osaka-{name}-{direction}"]
            assert p["metadata"]["namespace"] == "labbit"
            assert p["spec"]["podSelector"]["matchLabels"] == labels
            assert p["spec"]["policyTypes"] == [direction.capitalize()]
    verify_business_routes(business, services["backend"], services["web"])
    assert control["spec"]["hosts"] == business["spec"]["hosts"]
    assert control["spec"]["gateways"] == business["spec"]["gateways"]
    assert control["spec"]["gateways"] == ["REPLACE_WITH_APPROVED_OSAKA_GATEWAY"]
    assert control["spec"]["http"][0]["name"] == "recovery-connector-control-only"
    assert control["spec"]["http"][0]["match"] == [{
        "uri": {"exact": "/connector/v1/control"}, "method": {"exact": "GET"}
    }]
    assert control["spec"]["http"][0]["route"] == [{
        "destination": {
            "host": "backend.labbit.svc.cluster.local",
            "port": {"number": 8080},
        }
    }]
    assert control["spec"]["http"][1] == {
        "name": "recovery-deny-other-traffic",
        "match": [{"uri": {"prefix": "/"}}],
        "directResponse": {"status": 503},
    }


def load_inputs(backend: Path, web: Path):
    return (
        docs(ALIGNED / ALIGNED_POLICY),
        docs(ALIGNED / ALIGNED_VS)[0],
        docs(ALIGNED / ALIGNED_CONTROL)[0],
        docs(ORIGINAL / POLICY),
        docs(ORIGINAL / VS)[0],
        docs(ORIGINAL / CONTROL)[0],
        docs(backend),
        docs(web),
    )


def check_files(backend: Path, web: Path) -> None:
    assert len(docs(ALIGNED / ALIGNED_VS)) == 1
    assert len(docs(ALIGNED / ALIGNED_CONTROL)) == 1
    assert len(docs(ORIGINAL / VS)) == 1
    assert len(docs(ORIGINAL / CONTROL)) == 1
    verify_handoff(*load_inputs(backend, web))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("expected two local Helm render files (backend, web)")
    check_files(Path(sys.argv[1]), Path(sys.argv[2]))
    print("OWNER_ALIGNED_SOURCE_AND_LOCAL_HELM_ONLY: backend/web NP/VS match; "
          "SA/SPC/strategy/G5 and runtime NOT verified")

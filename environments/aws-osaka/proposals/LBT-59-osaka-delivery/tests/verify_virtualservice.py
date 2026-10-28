"""Validate inactive Osaka VirtualService routes against *rendered* Helm Services.

No cluster/API/Argo access. Usage (from repo root):
  python environments/aws-osaka/proposals/LBT-59-osaka-delivery/tests/verify_virtualservice.py \
    environments/aws-osaka/proposals/LBT-59-osaka-delivery/networking/virtualservice-proposal.yaml \
    /tmp/lbt59-osaka-backend.yaml /tmp/lbt59-osaka-web.yaml
"""
from pathlib import Path
import sys

import yaml


def rendered_service(path: str, component: str) -> dict:
    docs = [d for d in yaml.safe_load_all(Path(path).read_text(encoding="utf-8")) if d]
    services = [d for d in docs if d.get("kind") == "Service"]
    assert len(services) == 1, f"{component}: expected exactly one rendered Service"
    svc = services[0]
    assert svc["metadata"]["name"] == f"osaka-{component}"
    assert len(svc["spec"]["ports"]) == 1
    assert svc["spec"]["ports"][0]["protocol"] == "TCP"
    assert svc["spec"]["type"] == "ClusterIP"
    assert svc["metadata"].get("namespace") in (None, "labbit")
    return svc


def verify(vs: dict, backend: dict, web: dict) -> None:
    """Fail closed if routing, future activation sentinel or paths drift."""
    assert vs["apiVersion"] == "networking.istio.io/v1beta1"
    assert vs["kind"] == "VirtualService"
    assert set(vs) == {"apiVersion", "kind", "metadata", "spec"}
    assert vs["metadata"] == {
        "name": "osaka-labbit-route-proposal",
        "namespace": "istio-system",
        "annotations": {"labbit.io/dr-status": "proposal-not-deployable"},
    }, "VirtualService proposal metadata or inert status changed"
    assert set(vs["spec"]) == {"hosts", "gateways", "http"}
    assert vs["spec"]["hosts"] == ["labbit.jinnythecloud.cloud"]
    assert vs["spec"]["gateways"] == ["REPLACE_WITH_APPROVED_OSAKA_GATEWAY"], (
        "do not bind an approved Gateway in this draft"
    )

    def destination(svc: dict) -> dict:
        return {"host": f'{svc["metadata"]["name"]}.labbit.svc.cluster.local',
                "port": {"number": svc["spec"]["ports"][0]["port"]}}

    wanted = [
        ("backend-api", "/api/v1", backend),
        ("backend-connector", "/connector/v1", backend),
        ("backend-realtime", "/realtime/v1", backend),
        ("frontend-web", "/", web),
    ]
    expected_routes = [
        {"name": name,
         "match": [{"uri": {"prefix": prefix}}],
         "route": [{"destination": destination(svc)}]}
        for name, prefix, svc in wanted
    ]
    assert vs["spec"]["http"] == expected_routes, (
        "candidate HTTP/WSS routes do not match actual rendered Service names, "
        "ports, or safe catch-all order"
    )


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("expected candidate VirtualService and two rendered Helm files")
    candidate = yaml.safe_load(Path(sys.argv[1]).read_text(encoding="utf-8"))
    verify(candidate, rendered_service(sys.argv[2], "backend"), rendered_service(sys.argv[3], "web"))
    print("OK: inert Osaka VirtualService matches rendered Backend/Web Service routes")

"""Validate an INERT recovery-phase VirtualService, not an approved gateway.

This checks the declaration against a rendered Backend Service. It does not
prove any live Kubernetes/Envoy policy, WSS authentication, command fencing or
DR phase transition. No cloud credentials or cluster access are used.
"""
from pathlib import Path
import sys

import yaml

from verify_virtualservice import rendered_service


def verify(control: dict, backend: dict) -> None:
    """Control GET only goes to backend; every other HTTP/WSS path gets 503."""
    assert isinstance(control, dict), "Missing recovery route YAML"
    assert set(control) == {"apiVersion", "kind", "metadata", "spec"}
    assert control["apiVersion"] == "networking.istio.io/v1beta1"
    assert control["kind"] == "VirtualService"
    assert control["metadata"] == {
        "name": "osaka-control-only-route-proposal",
        "namespace": "istio-system",
        "annotations": {
            "labbit.io/dr-status": "proposal-not-deployable",
            "labbit.io/dr-phase": "control-only-draft",
        },
    }, "control-only route must remain clearly inert"
    assert backend["metadata"]["name"] == "osaka-backend"
    assert backend["metadata"].get("namespace") in (None, "labbit")
    assert backend["spec"]["type"] == "ClusterIP"
    assert backend["spec"]["ports"] == [{"port": 8080, "protocol": "TCP"}] or (
        backend["spec"]["ports"] == [{
            "port": 8080, "targetPort": 8080, "name": "http",
            "protocol": "TCP",
        }]
    ), "unexpected Backend Service port"
    expected_http = [
        {
            "name": "recovery-connector-control-only",
            "match": [{
                "uri": {"exact": "/connector/v1/control"},
                "method": {"exact": "GET"},
            }],
            "route": [{
                "destination": {
                    "host": "osaka-backend.labbit.svc.cluster.local",
                    "port": {"number": 8080},
                },
            }],
        },
        {
            "name": "recovery-deny-other-traffic",
            "match": [{"uri": {"prefix": "/"}}],
            "directResponse": {"status": 503},
        },
    ]
    assert control["spec"] == {
        "hosts": ["labbit.jinnythecloud.cloud"],
        "gateways": ["REPLACE_WITH_APPROVED_OSAKA_GATEWAY"],
        "http": expected_http,
    }, (
        "recovery mode must route only exact Control GET, then deny all "
        "remaining API, Connector Data WSS, realtime and Web paths with 503"
    )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("expected inert Control-only VirtualService and rendered Backend")
    candidate = yaml.safe_load(Path(sys.argv[1]).read_text(encoding="utf-8"))
    verify(candidate, rendered_service(sys.argv[2], "backend"))
    print("OK: inert Control-only candidate; exact Control GET only, other paths 503")

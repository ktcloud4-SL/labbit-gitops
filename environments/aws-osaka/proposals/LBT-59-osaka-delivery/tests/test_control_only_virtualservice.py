"""Offline rejection cases for the separate, unregistered DR Control-only route.

Real Gateway, Backend auth, Control command authorization and DR fencing are
NOT exercised here. This only validates the intended routing declaration.
"""
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from verify_control_only_virtualservice import verify


CANDIDATE = (
    Path(__file__).resolve().parents[1]
    / "networking/virtualservice-control-only-proposal.yaml"
)


def candidate():
    return yaml.safe_load(CANDIDATE.read_text(encoding="utf-8"))


def backend():
    return {
        "metadata": {"name": "osaka-backend", "namespace": "labbit"},
        "spec": {
            "type": "ClusterIP",
            "ports": [{"port": 8080, "protocol": "TCP"}],
        },
    }


def test_separate_control_only_candidate_validates_without_cloud():
    verify(candidate(), backend())


@pytest.mark.parametrize(
    "mutation",
    [
        "broad-control-prefix",
        "control-post-allowed",
        "connector-data-forwarded",
        "missing-deny-catchall",
        "redirect-instead-of-deny",
        "deny-wrong-status",
        "reversed-rule-order",
        "business-route-added",
        "resolved-gateway-before-approval",
        "activated-metadata",
    ],
)
def test_recovery_route_rejects_fallback_and_business_reopening(mutation):
    doc = deepcopy(candidate())
    routes = doc["spec"]["http"]
    if mutation == "broad-control-prefix":
        routes[0]["match"][0]["uri"] = {"prefix": "/connector/v1"}
    elif mutation == "control-post-allowed":
        routes[0]["match"][0].pop("method")
    elif mutation == "connector-data-forwarded":
        routes.insert(1, {
            "name": "unsafe-terminal-data",
            "match": [{"uri": {"prefix": "/connector/v1/terminal-data"}}],
            "route": [{"destination": {
                "host": "osaka-backend.labbit.svc.cluster.local",
                "port": {"number": 8080},
            }}],
        })
    elif mutation == "missing-deny-catchall":
        routes.pop()
    elif mutation == "redirect-instead-of-deny":
        routes[1].pop("directResponse")
        routes[1]["redirect"] = {"uri": "/"}
    elif mutation == "deny-wrong-status":
        routes[1]["directResponse"]["status"] = 200
    elif mutation == "reversed-rule-order":
        routes.reverse()
    elif mutation == "business-route-added":
        routes.append({
            "name": "unsafe-api",
            "match": [{"uri": {"prefix": "/api/v1"}}],
            "route": [{"destination": {
                "host": "osaka-backend.labbit.svc.cluster.local",
                "port": {"number": 8080},
            }}],
        })
    elif mutation == "resolved-gateway-before-approval":
        doc["spec"]["gateways"] = ["production-gateway"]
    elif mutation == "activated-metadata":
        doc["metadata"]["annotations"]["labbit.io/dr-status"] = "deployed"
    with pytest.raises(AssertionError):
        verify(doc, backend())


@pytest.mark.parametrize(
    ("name", "port"),
    [("backend", 8080), ("osaka-backend", 80)],
)
def test_recovery_does_not_accidentally_point_at_wrong_backend(name, port):
    svc = backend()
    svc["metadata"]["name"] = name
    svc["spec"]["ports"][0]["port"] = port
    with pytest.raises(AssertionError):
        verify(candidate(), svc)


# Request/response expectation is a tiny model of the two HTTP match clauses
# above, not an Envoy, ALB, Istio, WSS handshake or Backend authorization test.
# This independent case matrix makes the intended PUBLIC S2 surface reviewable:
# only exact GET Control may be routed; all other requests get a static 503.
def _declared_public_route(doc, method: str, path: str) -> str:
    for route in doc["spec"]["http"]:
        for match in route.get("match", []):
            uri = match.get("uri", {})
            if "exact" in uri:
                matches_path = path == uri["exact"]
            elif "prefix" in uri:
                matches_path = path.startswith(uri["prefix"])
            else:
                raise AssertionError("Unexpected URI matcher in offline route model")
            method_clause = match.get("method", {})
            matches_method = not method_clause or method_clause.get("exact") == method
            if matches_path and matches_method:
                if "directResponse" in route:
                    return f'static-{route["directResponse"]["status"]}'
                assert route["route"][0]["destination"]["host"] == (
                    "osaka-backend.labbit.svc.cluster.local"
                )
                return "control-backend"
    return "unmatched"


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("GET", "/connector/v1/control", "control-backend"),
        ("POST", "/connector/v1/control", "static-503"),
        ("DELETE", "/connector/v1/control", "static-503"),
        ("OPTIONS", "/connector/v1/control", "static-503"),
        ("GET", "/connector/v1/control/", "static-503"),
        ("GET", "/connector/v1/control-extra", "static-503"),
        ("GET", "/connector/v1/terminal-data", "static-503"),
        ("GET", "/realtime/v1", "static-503"),
        ("GET", "/realtime/v1/live", "static-503"),
        ("GET", "/api/v1/me", "static-503"),
        ("POST", "/api/v1/classes", "static-503"),
        ("GET", "/api/v1", "static-503"),
        ("GET", "/", "static-503"),
        ("GET", "/healthz", "static-503"),
    ],
)
def test_public_request_matrix_stays_control_only(method, path, expected):
    # Phase S2 != business-open. A routed Control GET still requires WSS
    # Upgrade/auth and command-level Fencing before any real activation.
    result = _declared_public_route(candidate(), method, path)
    assert result == expected

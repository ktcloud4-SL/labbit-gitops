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

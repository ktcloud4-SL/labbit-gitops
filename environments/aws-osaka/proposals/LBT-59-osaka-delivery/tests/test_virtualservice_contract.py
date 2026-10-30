"""Targeted negative cases for the proposed (unregistered) Osaka route graph.

The CI also compares this candidate with the *actual Helm rendered* Services;
these in-memory cases ensure the checker rejects the known Seoul-name mismatch.
"""
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from verify_virtualservice import verify


CANDIDATE = Path(__file__).resolve().parents[1] / "networking/virtualservice-proposal.yaml"


def service(name, port):
    return {"metadata": {"name": name, "namespace": "labbit"},
            "spec": {"type": "ClusterIP", "ports": [{"port": port, "protocol": "TCP"}]}}


def candidate():
    return yaml.safe_load(CANDIDATE.read_text(encoding="utf-8"))


def test_inert_route_candidate_matches_approved_proposal_names_only():
    verify(candidate(), service("osaka-backend", 8080), service("osaka-web", 8080))


def test_copying_seoul_virtualservice_backend_name_is_rejected():
    vs = deepcopy(candidate())
    vs["spec"]["http"][0]["route"][0]["destination"]["host"] = "backend.labbit.svc.cluster.local"
    with pytest.raises(AssertionError, match="routes do not match"):
        verify(vs, service("osaka-backend", 8080), service("osaka-web", 8080))


def test_misrouted_connector_or_realtime_path_is_rejected():
    for idx in (1, 2):
        vs = deepcopy(candidate())
        vs["spec"]["http"][idx]["match"][0]["uri"]["prefix"] = "/wrong"
        with pytest.raises(AssertionError, match="routes do not match"):
            verify(vs, service("osaka-backend", 8080), service("osaka-web", 8080))


def test_web_service_port_drift_is_rejected():
    with pytest.raises(AssertionError, match="routes do not match"):
        verify(candidate(), service("osaka-backend", 8080), service("osaka-web", 80))


def test_gateway_must_stay_unresolved_until_approval():
    vs = deepcopy(candidate())
    vs["spec"]["gateways"] = ["labbit-gateway"]
    with pytest.raises(AssertionError, match="Gateway"):
        verify(vs, service("osaka-backend", 8080), service("osaka-web", 8080))

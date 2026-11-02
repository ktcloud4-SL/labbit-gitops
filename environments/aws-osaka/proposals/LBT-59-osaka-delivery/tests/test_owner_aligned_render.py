"""Negative tests for the OFFLINE owner-aligned backend/web network snapshot.

These in-memory Helm manifests cannot establish actual PR96 chart integration,
PodIdentity/SPC/Ingress installation, network enforcement or G5 authorization.
"""
from copy import deepcopy

import pytest

from verify_owner_aligned_render import ALIGNED, ALIGNED_POLICY, ALIGNED_VS, ALIGNED_CONTROL
from verify_owner_aligned_render import ORIGINAL, POLICY, VS, CONTROL, docs, verify_handoff


def fake_render(name):
    selector = {
        "app.kubernetes.io/name": "common-app",
        "app.kubernetes.io/instance": name,
    }
    return [
        {
            "kind": "Service",
            "metadata": {"name": name, "namespace": "labbit"},
            "spec": {"type": "ClusterIP", "selector": selector,
                     "ports": [{"port": 8080, "targetPort": 8080, "protocol": "TCP"}]},
        },
        {
            "kind": "Deployment",
            "metadata": {"name": name, "namespace": "labbit"},
            "spec": {"replicas": 0, "selector": {"matchLabels": selector},
                     "template": {"metadata": {"labels": selector}}},
        },
    ]


def inputs():
    return [
        docs(ALIGNED / ALIGNED_POLICY),
        docs(ALIGNED / ALIGNED_VS)[0],
        docs(ALIGNED / ALIGNED_CONTROL)[0],
        docs(ORIGINAL / POLICY),
        docs(ORIGINAL / VS)[0],
        docs(ORIGINAL / CONTROL)[0],
        fake_render("backend"),
        fake_render("web"),
    ]


def test_aligned_candidate_matches_baseline_except_release_names():
    verify_handoff(*inputs())


@pytest.mark.parametrize("mutation", [
    "policy_unmatched",
    "policy_world_egress",
    "api_to_web",
    "catchall_first",
    "control_post",
    "control_without_503",
    "backend_legacy_release",
    "backend_scaled",
    "web_service_port",
])
def test_owner_aligned_candidate_rejects_drift(mutation):
    args = deepcopy(inputs())
    if mutation == "policy_unmatched":
        args[0][0]["spec"]["podSelector"]["matchLabels"]["app.kubernetes.io/instance"] = "osaka-backend"
    elif mutation == "policy_world_egress":
        args[0][2]["spec"]["egress"] = [{"to": [{"ipBlock": {"cidr": "0.0.0.0/0"}}]}]
    elif mutation == "api_to_web":
        args[1]["spec"]["http"][0]["route"][0]["destination"]["host"] = (
            "web.labbit.svc.cluster.local")
    elif mutation == "catchall_first":
        routes = args[1]["spec"]["http"]
        routes.insert(0, routes.pop())
    elif mutation == "control_post":
        args[2]["spec"]["http"][0]["match"][0]["method"]["exact"] = "POST"
    elif mutation == "control_without_503":
        args[2]["spec"]["http"].pop()
    elif mutation == "backend_legacy_release":
        args[6][0]["metadata"]["name"] = "osaka-backend"
    elif mutation == "backend_scaled":
        args[6][1]["spec"]["replicas"] = 1
    elif mutation == "web_service_port":
        args[7][0]["spec"]["ports"][0]["port"] = 80
    with pytest.raises(AssertionError):
        verify_handoff(*args)


def backend_metrics_service():
    return {
        "kind": "Service",
        "metadata": {"name": "backend-metrics", "namespace": "labbit",
                     "labels": {"app.kubernetes.io/component": "metrics"}},
        "spec": {
            "type": "ClusterIP",
            "selector": {"app.kubernetes.io/name": "common-app",
                         "app.kubernetes.io/instance": "backend"},
            "ports": [{"name": "metrics", "port": 9090,
                       "targetPort": "metrics", "protocol": "TCP"}],
        },
    }


def test_official_backend_metrics_only_service_is_not_mistaken_for_duplicate_primary():
    args = inputs()
    args[6].append(backend_metrics_service())
    verify_handoff(*args)


@pytest.mark.parametrize("mutation", [
    "wrong_name", "wrong_port", "wrong_selector",
    "external_service", "additional_service", "web_metrics",
])
def test_unreviewed_additional_services_fail_closed(mutation):
    args = inputs()
    extra = backend_metrics_service()
    if mutation == "wrong_name":
        extra["metadata"]["name"] = "backend-admin"
    elif mutation == "wrong_port":
        extra["spec"]["ports"][0]["port"] = 8080
    elif mutation == "wrong_selector":
        extra["spec"]["selector"]["app.kubernetes.io/instance"] = "web"
    elif mutation == "external_service":
        extra["spec"]["type"] = "LoadBalancer"
    elif mutation == "additional_service":
        args[6].append(deepcopy(extra))
    elif mutation == "web_metrics":
        extra["metadata"]["name"] = "web-metrics"
        extra["spec"]["selector"]["app.kubernetes.io/instance"] = "web"
        args[7].append(extra)
    if mutation != "web_metrics":
        args[6].append(extra)
    with pytest.raises(AssertionError):
        verify_handoff(*args)

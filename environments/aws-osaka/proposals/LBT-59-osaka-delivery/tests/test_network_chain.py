"""Check declared Seoul ALB -> Istio -> Service route topology vs inert Osaka draft.

No AWS, Argo, Kubernetes, Route53 or HTTP access. This only checks Git
manifests; whether the Seoul networking Argo Application is actually
registered/synced is intentionally NOT asserted.
"""
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[5]
PROPOSAL = REPO / "environments/aws-osaka/proposals/LBT-59-osaka-delivery"
HOST = "labbit.jinnythecloud.cloud"


def load(path):
    return yaml.safe_load((REPO / path).read_text(encoding="utf-8"))


def sample():
    return (
        load("environments/aws-seoul/networking/ingress.yaml"),
        load("platform/01-networking/gateway.yaml"),
        load("platform/01-networking/virtualservice.yaml"),
        load("environments/aws-osaka/proposals/LBT-59-osaka-delivery/networking/virtualservice-proposal.yaml"),
    )


def validate(ingress, gateway, seoul, osaka):
    assert ingress["kind"] == "Ingress"
    assert ingress["metadata"]["namespace"] == "istio-system"
    assert ingress["spec"]["ingressClassName"] == "alb"
    rules = ingress["spec"]["rules"]
    assert len(rules) == 1 and rules[0]["host"] == HOST
    paths = rules[0]["http"]["paths"]
    assert len(paths) == 1
    assert paths[0]["path"] == "/" and paths[0]["pathType"] == "Prefix"
    assert paths[0]["backend"]["service"] == {
        "name": "istio-ingressgateway", "port": {"number": 80}
    }, "Seoul ALB Ingress no longer targets the reviewed Istio gateway"

    assert gateway["kind"] == "Gateway"
    assert gateway["metadata"]["namespace"] == ingress["metadata"]["namespace"]
    assert HOST in [host for server in gateway["spec"]["servers"]
                    for host in server["hosts"]]
    assert any(s["port"]["number"] == 80 and s["port"]["protocol"] == "HTTP"
               for s in gateway["spec"]["servers"])
    assert gateway["spec"]["selector"] == {"istio": "ingressgateway"}

    assert seoul["kind"] == osaka["kind"] == "VirtualService"
    assert seoul["metadata"]["namespace"] == osaka["metadata"]["namespace"] == "istio-system"
    assert HOST in seoul["spec"]["hosts"]
    assert seoul["spec"]["gateways"] == [gateway["metadata"]["name"]]
    assert osaka["spec"]["hosts"] == [HOST]
    assert osaka["spec"]["gateways"] == ["REPLACE_WITH_APPROVED_OSAKA_GATEWAY"]
    assert osaka["metadata"]["annotations"] == {"labbit.io/dr-status": "proposal-not-deployable"}

    expected = [
        ("backend-api", "/api/v1", "backend", "osaka-backend", 8080),
        ("backend-connector", "/connector/v1", "backend", "osaka-backend", 8080),
        ("backend-realtime", "/realtime/v1", "backend", "osaka-backend", 8080),
        ("frontend-web", "/", "web", "osaka-web", 80),
    ]
    assert len(seoul["spec"]["http"]) == len(osaka["spec"]["http"]) == len(expected)
    for old, new, (name, prefix, seoul_svc, osaka_svc, port) in zip(
        seoul["spec"]["http"], osaka["spec"]["http"], expected
    ):
        for route, svc in ((old, seoul_svc), (new, osaka_svc)):
            assert route == {
                "name": name,
                "match": [{"uri": {"prefix": prefix}}],
                "route": [{"destination": {
                    "host": f"{svc}.labbit.svc.cluster.local",
                    "port": {"number": port},
                }}],
            }, f"network chain path drifted: {name}"


def test_current_source_manifests_form_the_reviewed_route_chain():
    validate(*sample())


@pytest.mark.parametrize("change", [
    "ingress_service", "gateway_hostname", "seoul_gateway", "osaka_gateway",
    "seoul_realtime", "osaka_connector",
])
def test_cross_layer_mismatch_is_rejected(change):
    ingress, gateway, seoul, osaka = map(deepcopy, sample())
    if change == "ingress_service":
        ingress["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]["name"] = "web"
    elif change == "gateway_hostname":
        gateway["spec"]["servers"][0]["hosts"] = ["elsewhere.invalid"]
    elif change == "seoul_gateway":
        seoul["spec"]["gateways"] = ["missing-gateway"]
    elif change == "osaka_gateway":
        osaka["spec"]["gateways"] = ["labbit-gateway"]
    elif change == "seoul_realtime":
        seoul["spec"]["http"][2]["route"][0]["destination"]["host"] = "web.labbit.svc.cluster.local"
    else:
        osaka["spec"]["http"][1]["match"][0]["uri"]["prefix"] = "/incorrect"
    with pytest.raises(AssertionError):
        validate(ingress, gateway, seoul, osaka)


def test_seoul_networking_argo_registration_must_be_verified_separately():
    """Source manifest existing is not proof of live Argo registration."""
    app = load("platform/applications/networking.yaml")
    assert app["kind"] == "Application"
    assert app["spec"]["source"]["path"] == "platform/01-networking"
    assert app["spec"]["destination"]["namespace"] == "istio-system"
    root = load("bootstrap/root-app-aws-seoul.yaml")
    assert root["spec"]["sources"][0]["path"] == "apps/aws-seoul"
    # The platform networking Application lives outside Seoul Root's watched path.
    # Actual registration/sync and ALB->Gateway transport need distinct evidence.
    assert app["metadata"]["name"] == "platform-networking"

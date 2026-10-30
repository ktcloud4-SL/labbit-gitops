"""Offline regression for security owner's Osaka-only LBT-59 handoff.

Static contract only: no Kubernetes admission, AWS VPC CNI enforcement, or G5 GO.
"""
from pathlib import Path
from copy import deepcopy

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[5]
FILE = ROOT / "networking/networkpolicy-osaka-proposal.yaml"
CANDIDATES = ROOT / "handoff-candidates"
EXPECTED_COMPONENTS = {"backend", "web"}
GATEWAY = {
    "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "istio-system"}},
    "podSelector": {"matchLabels": {"istio": "ingressgateway"}},
}
DNS = {
    "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "kube-system"}},
    "podSelector": {"matchLabels": {"k8s-app": "kube-dns"}},
}
ISTIOD = {
    "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "istio-system"}},
    "podSelector": {"matchLabels": {"app": "istiod"}},
}


def parse_policies(text):
    docs = [d for d in yaml.safe_load_all(text) if d is not None]
    assert len(docs) == 4
    assert all(d["apiVersion"] == "networking.k8s.io/v1" and d["kind"] == "NetworkPolicy" for d in docs)
    assert len({d["metadata"]["name"] for d in docs}) == 4
    return {d["metadata"]["name"]: d for d in docs}


def assert_osaka_contract(docs):
    assert set(docs) == {
        "osaka-backend-ingress", "osaka-backend-egress",
        "osaka-web-ingress", "osaka-web-egress",
    }
    for component in EXPECTED_COMPONENTS:
        for direction in ("ingress", "egress"):
            d = docs[f"osaka-{component}-{direction}"]
            assert d["metadata"]["namespace"] == "labbit"
            assert d["spec"]["podSelector"] == {
                "matchLabels": {
                    "app.kubernetes.io/name": "common-app",
                    "app.kubernetes.io/instance": f"osaka-{component}",
                }
            }
            assert d["spec"]["policyTypes"] == [direction.capitalize()]
            assert set(d["spec"]) == {"podSelector", "policyTypes", direction}
        ingress = docs[f"osaka-{component}-ingress"]["spec"]["ingress"]
        assert ingress == [{"from": [GATEWAY], "ports": [{"protocol": "TCP", "port": 8080}]}]
        egress = docs[f"osaka-{component}-egress"]["spec"]["egress"]
        assert egress == [
            {"to": [DNS], "ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}]},
            {"to": [ISTIOD], "ports": [{"protocol": "TCP", "port": 15012}]},
        ]


def test_osaka_policy_is_exactly_fail_closed_without_observability():
    assert_osaka_contract(parse_policies(FILE.read_text(encoding="utf-8")))


@pytest.mark.parametrize(("before", "after"), [
    ("port: 8080", "port: 9090"),
    ("port: 15012", "port: 4318"),
    ("istio: ingressgateway", "app.kubernetes.io/instance: osaka-web"),
    ("app.kubernetes.io/instance: osaka-web", "app.kubernetes.io/instance: backend"),
    ("kubernetes.io/metadata.name: istio-system", "kubernetes.io/metadata.name: observability"),
    ("policyTypes: [Egress]", "policyTypes: [Ingress]"),
])
def test_policy_mutations_are_rejected(before, after):
    source = FILE.read_text(encoding="utf-8")
    assert before in source
    mutated = source.replace(before, after, 1)
    with pytest.raises(AssertionError):
        assert_osaka_contract(parse_policies(mutated))


@pytest.mark.parametrize("component", ["backend", "web"])
def test_restricted_candidate_security_context_unchanged(component):
    data = yaml.safe_load(
        (CANDIDATES / f"{component}-handoff-values.yaml").read_text(encoding="utf-8")
    )
    assert data["replicaCount"] == 0
    assert data["podSecurityContext"]["runAsNonRoot"] is True
    assert data["podSecurityContext"]["seccompProfile"]["type"] == "RuntimeDefault"
    assert data["securityContext"]["allowPrivilegeEscalation"] is False
    assert data["securityContext"]["capabilities"]["drop"] == ["ALL"]
    assert data["securityContext"]["runAsUser"] > 0
    assert data["service"]["type"] == "ClusterIP"


def test_psa_reference_is_restricted_v136_not_a_new_vap_override():
    # Existing baseline only; Osaka Namespace admission and VAP are owned by
    # Security/Infra and must be independently confirmed on real EKS at G5.
    namespace = yaml.safe_load((REPO / "apps/local/namespace.yaml").read_text(encoding="utf-8"))
    labels = namespace["metadata"]["labels"]
    for mode in ("enforce", "warn", "audit"):
        assert labels[f"pod-security.kubernetes.io/{mode}"] == "restricted"
        assert labels[f"pod-security.kubernetes.io/{mode}-version"] == "v1.36"
    for doc in parse_policies(FILE.read_text(encoding="utf-8")).values():
        assert doc["kind"] == "NetworkPolicy"


# Dynamic handoff: the security policy must select Helm-rendered Pods, not
# merely resemble Local's expected label names in a standalone YAML.
from verify_osaka_security_render import verify_component


def rendered_workload_sample(component):
    name = f"osaka-{component}"
    selector = {
        "app.kubernetes.io/name": "common-app",
        "app.kubernetes.io/instance": name,
    }
    return [
        {
            "kind": "Deployment",
            "metadata": {"name": name},
            "spec": {
                "replicas": 0,
                "selector": {"matchLabels": selector.copy()},
                "template": {
                    "metadata": {"labels": selector.copy()},
                    "spec": {"containers": [{
                        "name": "common-app",
                        "ports": [{"containerPort": 8080, "protocol": "TCP"}],
                    }]},
                },
            },
        },
        {
            "kind": "Service",
            "metadata": {"name": name},
            "spec": {
                "selector": selector.copy(),
                "type": "ClusterIP",
                "ports": [{
                    "port": 80 if component == "web" else 8080,
                    "targetPort": 8080,
                    "protocol": "TCP",
                }],
            },
        },
    ]


@pytest.mark.parametrize("component", ["backend", "web"])
def test_networkpolicy_selects_corresponding_rendered_workload(component):
    policies = list(parse_policies(FILE.read_text(encoding="utf-8")).values())
    verify_component(policies, component, rendered_workload_sample(component))


@pytest.mark.parametrize(("component", "mutation"), [
    ("backend", "pod-label"),
    ("backend", "deployment-selector"),
    ("backend", "service-selector"),
    ("backend", "service-target-port"),
    ("backend", "replica-start"),
    ("backend", "extra-service"),
    ("web", "pod-label"),
    ("web", "service-selector"),
    ("web", "container-port"),
])
def test_networkpolicy_render_mismatches_fail_closed(component, mutation):
    policies = list(parse_policies(FILE.read_text(encoding="utf-8")).values())
    docs = rendered_workload_sample(component)
    dep, svc = docs
    if mutation == "pod-label":
        dep["spec"]["template"]["metadata"]["labels"]["app.kubernetes.io/instance"] = "backend"
    elif mutation == "deployment-selector":
        dep["spec"]["selector"]["matchLabels"]["app.kubernetes.io/instance"] = "backend"
    elif mutation == "service-selector":
        svc["spec"]["selector"]["app.kubernetes.io/instance"] = "backend"
    elif mutation == "service-target-port":
        svc["spec"]["ports"][0]["targetPort"] = 9090
    elif mutation == "replica-start":
        dep["spec"]["replicas"] = 1
    elif mutation == "extra-service":
        docs.append(deepcopy(svc))
    elif mutation == "container-port":
        dep["spec"]["template"]["spec"]["containers"][0]["ports"][0]["containerPort"] = 9090
    with pytest.raises(AssertionError):
        verify_component(policies, component, docs)


def test_networkpolicy_render_wrong_policy_label_fails_closed():
    policies = list(parse_policies(FILE.read_text(encoding="utf-8")).values())
    policies[0]["spec"]["podSelector"]["matchLabels"]["app.kubernetes.io/instance"] = "backend"
    with pytest.raises(AssertionError):
        verify_component(policies, "backend", rendered_workload_sample("backend"))

"""LBT-59 Osaka-only NetworkPolicy -> actual Helm workload selector gate.

No cluster or AWS access. The real CNI's enforcement and other policies'
additive effects must be independently verified after explicit approval.
"""
from pathlib import Path
import argparse

import yaml


EXPECTED = {
    "backend": {"service_port": 8080, "container_port": 8080},
    "web": {"service_port": 8080, "container_port": 8080},
}


def verify_component(policies, component, manifest):
    """Fail if reviewed policies miss rendered Pods or Service routing."""
    release = f"osaka-{component}"
    selector = {
        "app.kubernetes.io/name": "common-app",
        "app.kubernetes.io/instance": release,
    }
    selected = [
        p for p in policies if p["metadata"]["name"] in (
            f"{release}-ingress", f"{release}-egress"
        )
    ]
    assert len(selected) == 2, f"{component}: exactly two reviewed policies required"
    for policy in selected:
        assert policy["spec"]["podSelector"]["matchLabels"] == selector, (
            f"{component}: NetworkPolicy does not select expected Helm Pods"
        )

    deployments = [d for d in manifest if d.get("kind") == "Deployment"]
    services = [d for d in manifest if d.get("kind") == "Service"]
    assert len(deployments) == len(services) == 1, (
        f"{component}: exactly one Deployment and one Service required"
    )
    dep, svc = deployments[0], services[0]
    assert dep["metadata"]["name"] == svc["metadata"]["name"] == release
    assert dep["metadata"].get("namespace") in (None, "labbit")
    assert svc["metadata"].get("namespace") in (None, "labbit")
    assert dep["spec"]["replicas"] == 0, "Osaka proposal must remain inert"
    assert dep["spec"]["selector"]["matchLabels"] == selector
    pod_labels = dep["spec"]["template"]["metadata"]["labels"]
    assert all(pod_labels.get(k) == v for k, v in selector.items()), (
        f"{component}: rendered Pod labels differ from NetworkPolicy selector"
    )
    assert svc["spec"]["selector"] == selector, (
        f"{component}: Service selects different Pods"
    )
    assert svc["spec"]["type"] == "ClusterIP"
    ports = svc["spec"]["ports"]
    assert len(ports) == 1
    assert ports[0]["protocol"] == "TCP"
    assert ports[0]["port"] == EXPECTED[component]["service_port"]
    assert ports[0]["targetPort"] == EXPECTED[component]["container_port"]
    containers = dep["spec"]["template"]["spec"]["containers"]
    assert len(containers) == 1, f"{component}: unreviewed application container"
    assert any(
        p.get("containerPort") == EXPECTED[component]["container_port"]
        and p.get("protocol") == "TCP" for p in containers[0]["ports"]
    ), f"{component}: expected HTTP container port not rendered"


def verify_files(policy_path, backend_path, web_path):
    # The static security rule set is deliberately strict, not merely well-formed.
    from test_osaka_security_contract import assert_osaka_contract, parse_policies
    policies = parse_policies(Path(policy_path).read_text(encoding="utf-8"))
    assert_osaka_contract(policies)
    items = list(policies.values())
    for component, path in (("backend", backend_path), ("web", web_path)):
        docs = [
            doc for doc in yaml.safe_load_all(
                Path(path).read_text(encoding="utf-8")
            ) if doc is not None
        ]
        verify_component(items, component, docs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path)
    parser.add_argument("backend", type=Path)
    parser.add_argument("web", type=Path)
    args = parser.parse_args()
    verify_files(args.policy, args.backend, args.web)
    print("OK: Osaka NetworkPolicy selects both Helm-rendered Service/Pod pairs")
    print("STATIC_ONLY: no EKS CNI, admission, actual network enforcement or G5 approval")

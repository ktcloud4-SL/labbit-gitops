"""Read-only VPC CNI service-port compatibility review for LBT-59.

AWS documentation cautions that Service port must match application container
port under VPC CNI NetworkPolicy:
https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html
A mismatch is a pre-G5 OWNER_REVIEW hold, not proof of live packet failure.
"""
from pathlib import Path
import argparse
import yaml


def review_component(path, component):
    docs = [x for x in yaml.safe_load_all(Path(path).read_text(encoding="utf-8")) if x]
    services = [x for x in docs if x.get("kind") == "Service"]
    deploys = [x for x in docs if x.get("kind") == "Deployment"]
    assert len(services) == len(deploys) == 1, f"{component}: requires one Service and Deployment"
    service = services[0]
    dep = deploys[0]
    assert service["metadata"]["name"] == dep["metadata"]["name"] == f"osaka-{component}"
    service_ports = service["spec"]["ports"]
    assert len(service_ports) == 1
    sp = service_ports[0]
    assert sp["protocol"] == "TCP"
    target = sp["targetPort"]
    containers = dep["spec"]["template"]["spec"]["containers"]
    assert len(containers) == 1
    ports = containers[0]["ports"]
    assert len(ports) >= 1
    assert isinstance(target, int)
    assert any(p.get("containerPort") == target and p.get("protocol") == "TCP" for p in ports)
    assert isinstance(sp["port"], int)
    # The standard Kubernetes Service port-to-targetPort mapping can work;
    # this is specifically an AWS VPC CNI NetworkPolicy compatibility warning.
    return {
        "component": component,
        "service_port": sp["port"],
        "container_port": target,
        "pending_owner_review": sp["port"] != target,
    }


def review(backend, web):
    return [review_component(backend, "backend"), review_component(web, "web")]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend")
    parser.add_argument("web")
    args = parser.parse_args()
    try:
        results = review(args.backend, args.web)
    except (AssertionError, KeyError, IndexError, TypeError, ValueError, yaml.YAMLError) as exc:
        print("ERROR: invalid rendered Service/Deployment for VPC CNI review")
        raise SystemExit(1) from None
    for result in results:
        if result["pending_owner_review"]:
            print(
                "PENDING_CNI_PORT_PARITY: "
                f'{result["component"]} Service:{result["service_port"]} '
                f'!= container:{result["container_port"]}; '
                "Security/GitOps owner must review before G5"
            )
        else:
            print(
                "STATIC_PARITY_ONLY: "
                f'{result["component"]} {result["service_port"]}; '
                "network policy behavior still requires live EKS verification"
            )
    print("NO_DEPLOYMENT_APPROVAL: check is static, does not query AWS or EKS")

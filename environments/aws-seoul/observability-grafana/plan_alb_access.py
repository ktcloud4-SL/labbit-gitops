"""Generate a scoped Ingress JSON patch; never calls AWS or Kubernetes.

Read existing Ingress JSON from stdin; accept one approved public IPv4 /32.
Output contains network configuration, never Grafana credentials.
"""

import argparse
import ipaddress
import json
import sys

HOST = "grafana.jinnythecloud.cloud"
ACTION = "grafana-allowlisted"


def build_patch(ingress, allowed_cidr):
    network = ipaddress.ip_network(allowed_cidr, strict=True)
    if network.version != 4 or network.prefixlen != 32 or not network.network_address.is_global:
        raise ValueError("Only one approved public IPv4 /32 is accepted")
    meta = ingress["metadata"]
    if (ingress.get("kind"), meta.get("namespace"), meta.get("name")) != (
        "Ingress", "istio-system", "labbit-ingress",
    ):
        raise ValueError("Unexpected Ingress target")
    ann = meta.get("annotations", {})
    if ann.get("alb.ingress.kubernetes.io/ssl-redirect") != "443":
        raise ValueError("Existing HTTPS redirect required")
    if ann.get("alb.ingress.kubernetes.io/load-balancer-name") != "labbit-seoul-alb":
        raise ValueError("Unexpected load balancer")
    rules = ingress["spec"]["rules"]
    if not any(r.get("host") == "labbit.jinnythecloud.cloud" for r in rules):
        raise ValueError("Expected application host is missing")
    forward = {"type": "forward", "forwardConfig": {"targetGroups": [
        {"serviceName": "istio-ingressgateway", "servicePort": 80, "weight": 1},
    ]}}
    condition = [{"field": "source-ip", "sourceIpConfig": {"values": [str(network)]}}]
    action_key = "alb.ingress.kubernetes.io/actions." + ACTION
    condition_key = "alb.ingress.kubernetes.io/conditions." + ACTION
    rule = {"host": HOST, "http": {"paths": [{
        "path": "/", "pathType": "Prefix", "backend": {
            "service": {"name": ACTION, "port": {"name": "use-annotation"}},
        },
    }]}}
    matching = [r for r in rules if r.get("host") == HOST]
    if action_key in ann or condition_key in ann or matching:
        if (matching == [rule] and json.loads(ann.get(action_key, "null")) == forward
                and json.loads(ann.get(condition_key, "null")) == condition):
            return []
        raise ValueError("Existing Grafana access configuration differs; do not overwrite")
    return [
        {"op": "test", "path": "/metadata/resourceVersion", "value": meta["resourceVersion"]},
        {"op": "add", "path": "/metadata/annotations/" + action_key.replace("/", "~1"),
         "value": json.dumps(forward, separators=(",", ":"))},
        {"op": "add", "path": "/metadata/annotations/" + condition_key.replace("/", "~1"),
         "value": json.dumps(condition, separators=(",", ":"))},
        {"op": "add", "path": "/spec/rules/-", "value": rule},
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allowed-cidr", required=True)
    args = parser.parse_args()
    try:
        patch = build_patch(json.load(sys.stdin), args.allowed_cidr)
    except (ValueError, KeyError, TypeError):
        sys.exit("Access patch refused: invalid input or existing configuration conflict")
    print(json.dumps(patch))

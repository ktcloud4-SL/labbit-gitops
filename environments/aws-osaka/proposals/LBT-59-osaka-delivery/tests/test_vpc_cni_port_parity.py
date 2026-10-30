"""Regression for static AWS VPC CNI service-port compatibility diagnostics."""
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from check_vpc_cni_service_port import review_component

ROOT = Path(__file__).resolve().parents[1]


def docs(component, service_port, container_port=8080):
    name = f"osaka-{component}"
    return [
        {
            "kind": "Deployment", "metadata": {"name": name},
            "spec": {"template": {"spec": {"containers": [{
                "ports": [{"containerPort": container_port, "protocol": "TCP"}]
            }]}}},
        },
        {
            "kind": "Service", "metadata": {"name": name},
            "spec": {"ports": [{
                "port": service_port, "targetPort": container_port,
                "protocol": "TCP"
            }]},
        },
    ]


def write_yaml(tmp_path, docs_):
    f = tmp_path / "rendered.yaml"
    f.write_text(yaml.safe_dump_all(docs_), encoding="utf-8")
    return f


def test_web_candidates_use_equal_ports():
    for path in ("values/web-values.yaml", "handoff-candidates/web-handoff-values.yaml"):
        web = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
        assert web["service"]["port"] == 8080
        assert web["service"]["targetPort"] == 8080
    # Port parity is a static check, not evidence of EKS policy enforcement.


@pytest.mark.parametrize(("component", "service_port", "pending"), [
    ("backend", 8080, False),
    ("web", 80, True),
    ("web", 8080, False),
])
def test_parity_check_classifies_source_vs_target(tmp_path, component, service_port, pending):
    r = review_component(write_yaml(tmp_path, docs(component, service_port)), component)
    assert r["pending_owner_review"] is pending
    assert r["container_port"] == 8080


@pytest.mark.parametrize("mutation", ["target", "protocol", "extra-service", "extra-container"])
def test_parity_does_not_accept_invalid_manifest(tmp_path, mutation):
    original = docs("web", 80)
    d = deepcopy(original)
    if mutation == "target":
        d[1]["spec"]["ports"][0]["targetPort"] = 9090
    elif mutation == "protocol":
        d[1]["spec"]["ports"][0]["protocol"] = "UDP"
    elif mutation == "extra-service":
        d.append(deepcopy(d[1]))
    else:
        d[0]["spec"]["template"]["spec"]["containers"].append(deepcopy(
            d[0]["spec"]["template"]["spec"]["containers"][0]
        ))
    with pytest.raises((AssertionError, KeyError, IndexError, TypeError)):
        review_component(write_yaml(tmp_path, d), "web")

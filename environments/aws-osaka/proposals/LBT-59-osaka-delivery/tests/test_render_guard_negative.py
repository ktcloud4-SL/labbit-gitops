"""Synthetic negative-control tests for the *offline* LBT-59 render gate.

No AWS resources, cluster credentials or live Kubernetes objects are used.
A PASS means the validator correctly rejects intentional unsafe mutations.
"""
from copy import deepcopy
from pathlib import Path
import importlib.util

import pytest
import yaml

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("lbt59_helm_render_guard", HERE / "verify_helm_render.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def fixture(component):
    name = f"osaka-{component}"
    labels = {"app.kubernetes.io/instance": name}
    env = [
        {"name": "LABBIT_PUBLIC_ORIGIN", "value": "https://unconfigured-dr-host.invalid"},
        {"name": "LABBIT_DATABASE_DSN_FILE", "value": "/var/secrets/labbit/db-dsn"},
        {"name": "LABBIT_RUNTIME_ROLES", "value": "api,realtime"},
        {"name": "LABBIT_ENVIRONMENT", "value": "production"},
        {"name": "LABBIT_HTTP_ADDR", "value": ":8080"},
        {"name": "LABBIT_ADMIN_ADDR", "value": ":9090"},
        {"name": "LABBIT_SHUTDOWN_GRACE", "value": "10s"},
    ] if component == "backend" else []
    # Mirror exact rendered probes in the current inert values baseline.
    probes = ({
        "livenessProbe": {"httpGet": {"path": "/livez", "port": 9090},
                          "initialDelaySeconds": 10, "periodSeconds": 10},
        "readinessProbe": {"httpGet": {"path": "/readyz", "port": 9090},
                           "initialDelaySeconds": 5, "periodSeconds": 5},
    } if component == "backend" else {
        "livenessProbe": {"httpGet": {"path": "/healthz", "port": 8080},
                          "initialDelaySeconds": 5, "periodSeconds": 10},
        "readinessProbe": {"httpGet": {"path": "/healthz", "port": 8080},
                           "initialDelaySeconds": 3, "periodSeconds": 5},
    })
    return [
        {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": name},
         "spec": {"replicas": 0, "selector": {"matchLabels": labels},
                  "template": {"metadata": {"labels": labels}, "spec": {
                      "serviceAccountName": name, "automountServiceAccountToken": False,
                      "imagePullSecrets": [{"name": "ghcr-secret"}],
                      "securityContext": {"runAsNonRoot": True,
                                          "seccompProfile": {"type": "RuntimeDefault"}},
                      "containers": [{"name": "common-app",
                                      "image": f"ghcr.io/ktcloud4-sl/{component}:" + (
                                          "sha-019ff7e" if component == "backend" else "sha-5a8dd06"
                                      ), "securityContext": {"allowPrivilegeEscalation": False,
                                                            "runAsUser": 100 if component == "backend" else 101,
                                                            "runAsGroup": 101,
                                                            "capabilities": {"drop": ["ALL"]}},
                                      "imagePullPolicy": "IfNotPresent",
                                      "resources": (
                                          {"requests": {"cpu": "100m", "memory": "128Mi"},
                                           "limits": {"memory": "256Mi"}}
                                          if component == "backend" else
                                          {"requests": {"cpu": "50m", "memory": "64Mi"},
                                           "limits": {"memory": "128Mi"}}
                                      ),
                                      "env": env, **probes, "ports": [
                                          {"name": "http", "containerPort": 8080,
                                           "protocol": "TCP"}]}]}}}},
        {"apiVersion": "v1", "kind": "Service", "metadata": {"name": name},
         "spec": {"type": "ClusterIP", "selector": labels,
                  "ports": [{"port": 8080 if component == "backend" else 80,
                             "targetPort": 8080, "protocol": "TCP",
                             "name": "http"}]}},
        {"apiVersion": "v1", "kind": "ServiceAccount", "metadata": {"name": name},
         "automountServiceAccountToken": False},
    ]


def assert_manifest(tmp_path, component, objects):
    path = tmp_path / f"{component}.yaml"
    path.write_text(yaml.safe_dump_all(objects), encoding="utf-8")
    guard.validate(str(path), component)


@pytest.mark.parametrize("component", ["backend", "web"])
def test_accept_minimal_inert_fixture(tmp_path, component):
    assert_manifest(tmp_path, component, fixture(component))


def mutate(component, change):
    objects = deepcopy(fixture(component))
    pod = objects[0]["spec"]["template"]["spec"]
    sec = pod["containers"][0]["securityContext"]
    if change == "replicas":
        objects[0]["spec"]["replicas"] = 1
    elif change == "selector":
        objects[1]["spec"]["selector"]["app.kubernetes.io/instance"] = "backend"
    elif change == "serviceaccount":
        pod["serviceAccountName"] = "backend"
    elif change == "nodeport":
        objects[1]["spec"]["type"] = "NodePort"
    elif change == "externalips":
        objects[1]["spec"]["externalIPs"] = ["198.51.100.1"]
    elif change == "hostport":
        pod["containers"][0]["ports"][0]["hostPort"] = 8080
    elif change == "irsa-annotation":
        objects[2]["metadata"]["annotations"] = {
            "eks.amazonaws.com/role-arn": "arn:aws:iam::123456789012:role/unsafe"
        }
    elif change == "external-dns-annotation":
        objects[1]["metadata"]["annotations"] = {
            "external-dns.alpha.kubernetes.io/hostname": "unsafe.example.com"
        }
    elif change == "namespace":
        objects[0]["metadata"]["namespace"] = "kube-system"
    elif change == "hostpid":
        pod["hostPID"] = True
    elif change == "hostipc":
        pod["hostIPC"] = True
    elif change == "service-port":
        objects[1]["spec"]["ports"][0]["port"] = 443
    elif change == "pod-annotation":
        objects[0]["spec"]["template"]["metadata"]["annotations"] = {
            "unsafe.labbit.io/override": "true"
        }
    elif change == "automount":
        pod["automountServiceAccountToken"] = True
    elif change == "privileged":
        sec["privileged"] = True
    elif change == "hostnetwork":
        pod["hostNetwork"] = True
    elif change == "initcontainer":
        pod["initContainers"] = [{"name": "unapproved", "image": "busybox"}]
    elif change == "secret-volume":
        pod["volumes"] = [{"name": "credentials", "secret": {"secretName": "real"}}]
    elif change == "ingress":
        objects.append({"apiVersion": "networking.k8s.io/v1", "kind": "Ingress",
                        "metadata": {"name": "unsafe"}})
    elif change == "worker-role":
        assert component == "backend"
        pod["containers"][0]["env"][2]["value"] = "api,realtime,worker"
    elif change == "origin":
        assert component == "backend"
        pod["containers"][0]["env"][0]["value"] = "https://labbit.jinnythecloud.cloud"
    elif change == "extra-env":
        pod["containers"][0].setdefault("env", []).append(
            {"name": "UNAPPROVED_CONFIG", "value": "enabled"})
    elif change == "missing-liveness":
        pod["containers"][0].pop("livenessProbe")
    elif change == "missing-readiness":
        pod["containers"][0].pop("readinessProbe")
    elif change == "wrong-liveness-path":
        pod["containers"][0]["livenessProbe"]["httpGet"]["path"] = "/"
    elif change == "wrong-readiness-port":
        pod["containers"][0]["readinessProbe"]["httpGet"]["port"] = 9091
    elif change == "missing-pull-secret":
        pod.pop("imagePullSecrets")
    elif change == "extra-pull-secret":
        pod["imagePullSecrets"].append({"name": "unknown-secret"})
    elif change == "image-pull-policy":
        pod["containers"][0]["imagePullPolicy"] = "Always"
    elif change == "resource-request":
        pod["containers"][0]["resources"]["requests"]["cpu"] = "500m"
    elif change == "resource-limit":
        pod["containers"][0]["resources"]["limits"]["memory"] = "1Gi"
    elif change == "node-selector":
        pod["nodeSelector"] = {"labbit.io/node-role": "backend"}
    elif change == "affinity":
        pod["affinity"] = {"nodeAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": {
            "nodeSelectorTerms": []}}}
    elif change == "tolerations":
        pod["tolerations"] = [{"key": "unreviewed", "operator": "Exists"}]
    elif change == "env-from":
        pod["containers"][0]["envFrom"] = [
            {"secretRef": {"name": "unexpected-external-secret"}}]
    elif change == "command":
        pod["containers"][0]["command"] = ["/bin/sh", "-c", "echo injected"]
    elif change == "args":
        pod["containers"][0]["args"] = ["--unknown-override"]
    elif change == "linux-caps":
        sec["capabilities"]["add"] = ["NET_ADMIN"]
    elif change == "pod-root":
        pod["securityContext"]["runAsNonRoot"] = False
    elif change == "seccomp":
        pod["securityContext"]["seccompProfile"]["type"] = "Unconfined"
    elif change == "container-root":
        sec["runAsUser"] = 0
    elif change == "duplicate-env":
        assert component == "backend"
        pod["containers"][0]["env"].append(
            {"name": "LABBIT_RUNTIME_ROLES", "value": "api,realtime,worker"})
    elif change == "env-valuefrom":
        assert component == "backend"
        pod["containers"][0]["env"][2] = {
            "name": "LABBIT_RUNTIME_ROLES", "valueFrom": {
                "configMapKeyRef": {"name": "unapproved", "key": "roles"}}}
    else:
        raise AssertionError("unknown mutation type")
    return objects


@pytest.mark.parametrize("component", ["backend", "web"])
@pytest.mark.parametrize("change", [
    "replicas", "selector", "serviceaccount", "nodeport", "automount",
    "privileged", "hostnetwork", "initcontainer", "secret-volume", "ingress",
    "externalips", "hostport", "irsa-annotation", "external-dns-annotation",
    "namespace", "hostpid", "hostipc", "service-port", "pod-annotation",
    "extra-env", "env-from", "command", "args", "linux-caps", "pod-root",
    "seccomp", "container-root",
    "missing-liveness", "missing-readiness",
    "wrong-liveness-path", "wrong-readiness-port",
    "missing-pull-secret", "extra-pull-secret", "image-pull-policy",
    "resource-request", "resource-limit", "node-selector", "affinity",
    "tolerations",
])
def test_reject_unsafe_fixture(tmp_path, component, change):
    with pytest.raises(AssertionError):
        assert_manifest(tmp_path, component, mutate(component, change))


def test_reject_active_worker_role(tmp_path):
    with pytest.raises(AssertionError):
        assert_manifest(tmp_path, "backend", mutate("backend", "worker-role"))


def test_reject_live_seoul_origin(tmp_path):
    with pytest.raises(AssertionError):
        assert_manifest(tmp_path, "backend", mutate("backend", "origin"))

@pytest.mark.parametrize("change", ["duplicate-env", "env-valuefrom"])
def test_reject_backend_env_role_overrides(tmp_path, change):
    with pytest.raises(AssertionError):
        assert_manifest(tmp_path, "backend", mutate("backend", change))

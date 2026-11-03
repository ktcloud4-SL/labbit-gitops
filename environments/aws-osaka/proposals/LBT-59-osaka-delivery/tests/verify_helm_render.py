"""Validate actual Helm-rendered *inert* Osaka DR candidate manifests.

Usage: python tests/verify_helm_render.py /tmp/osaka-backend.yaml /tmp/osaka-web.yaml
Helm rendering is separate from real AWS/Argo/Kubernetes acceptance.
"""
from pathlib import Path
import sys

import yaml


HANDOFF_ANNOTATIONS = {
    "sidecar.istio.io/inject": "true",
    "sidecar.istio.io/proxyCPU": "100m",
    "sidecar.istio.io/proxyMemory": "128Mi",
    "sidecar.istio.io/proxyMemoryLimit": "256Mi",
}
HANDOFF_BACKEND_RESOURCES = {
    "requests": {"cpu": "1000m", "memory": "384Mi"},
    "limits": {"memory": "512Mi"},
}
HANDOFF_CSI_VOLUME = {
    "name": "db-dsn-volume",
    "csi": {
        "driver": "secrets-store.csi.k8s.io",
        "readOnly": True,
        "volumeAttributes": {"secretProviderClass": "labbit-db-secret-provider"},
    },
}
HANDOFF_CSI_MOUNT = {
    "name": "db-dsn-volume", "mountPath": "/var/secrets/labbit", "readOnly": True,
}


def validate(path: str, component: str, *, handoff: bool = False) -> None:
    """Share all safety checks; handoff permits only the reviewed PR38 deltas.

    This accepts pre-admission Helm output, never live Pod mutation/token data.
    Neither profile authorizes registration, scaling, or deployment.
    """
    raw = Path(path).read_text(encoding="utf-8")
    documents = [d for d in yaml.safe_load_all(raw) if d is not None]
    assert documents, f"{component}: Helm output is empty"
    assert all(isinstance(d, dict) for d in documents), f"{component}: malformed document"
    allowed = {"Deployment", "Service", "ServiceAccount"}
    handoff_backend = handoff and component == "backend"
    # Confirmed GitOps SA owner: handoff Backend must also render one SA.
    # Infra renders Namespace/SPC/Pod Identity only, never this ServiceAccount.
    kinds = {d.get("kind") for d in documents}
    assert kinds == allowed, f"{component}: unexpected kinds {sorted(kinds)}"
    assert len(documents) == len(allowed), f"{component}: duplicate objects"

    by_kind = {d["kind"]: d for d in documents}
    expected = f"osaka-{component}"  # Inert legacy Helm release, not active owner app
    expected_sa = component if handoff else expected
    for kind, obj in by_kind.items():
        assert obj["metadata"]["name"] == (expected_sa if kind == "ServiceAccount" else expected), f"{component}: {kind} resource name"
        assert not obj["metadata"].get("finalizers"), f"{component}: finalizer"
        # No external-dns annotations, IRSA roles, or unapproved sync hooks
        # may silently enter this deliberately inert proposal.
        assert not obj["metadata"].get("annotations"), f"{component}: unapproved resource annotation"
        assert obj["metadata"].get("namespace") in (None, "labbit"), (
            f"{component}: unapproved resource namespace"
        )
        assert not obj["metadata"].get("annotations", {}).get(
            "argocd.argoproj.io/hook"
        ), f"{component}: migration/sync hook"

    dep = by_kind["Deployment"]
    svc = by_kind["Service"]
    sa = by_kind.get("ServiceAccount")
    assert dep["spec"]["replicas"] == 0, f"{component}: unsafe replica count"
    pod = dep["spec"]["template"]["spec"]
    assert pod["serviceAccountName"] == expected_sa
    assert pod.get("automountServiceAccountToken") is False
    # The chart must preserve the approved registry pull reference. This only
    # validates rendered YAML, not that the Secret exists in Osaka.
    assert pod.get("imagePullSecrets") == [{"name": "ghcr-secret"}], (
        f"{component}: unapproved or missing imagePullSecrets in rendered Pod"
    )
    if handoff:
        assert pod.get("nodeSelector") == {"labbit.io/node-role": "service"}, (
            f"{component}: unapproved handoff nodeSelector"
        )
    else:
        assert not pod.get("nodeSelector"), f"{component}: unapproved nodeSelector"
    assert not pod.get("affinity"), f"{component}: unapproved affinity"
    assert not pod.get("tolerations"), f"{component}: unapproved tolerations"
    if sa is not None:
        assert sa.get("automountServiceAccountToken") is False
    assert not pod.get("initContainers"), f"{component}: unapproved initContainer"
    assert pod.get("hostNetwork") is not True, f"{component}: hostNetwork forbidden"
    assert pod.get("hostPID") is not True, f"{component}: hostPID forbidden"
    assert pod.get("hostIPC") is not True, f"{component}: hostIPC forbidden"
    annotations = dep["spec"]["template"]["metadata"].get("annotations") or {}
    assert annotations == (HANDOFF_ANNOTATIONS if handoff else {}), (
        f"{component}: unapproved Pod annotation"
    )
    labels = dep["spec"]["template"]["metadata"]["labels"]
    selector = svc["spec"]["selector"]
    assert selector, f"{component}: empty Service selector"
    assert all(labels.get(k) == v for k, v in selector.items())
    assert dep["spec"]["selector"]["matchLabels"] == selector
    assert labels.get("app.kubernetes.io/instance") == expected
    assert svc["spec"]["type"] == "ClusterIP"
    assert not svc["spec"].get("externalIPs"), f"{component}: externalIPs bypasses Service type"
    expected_port = 8080
    assert svc["spec"]["ports"] == [{
        "port": expected_port, "targetPort": 8080,
        "protocol": "TCP", "name": "http",
    }], f"{component}: Service port/targetPort unexpected"

    containers = pod["containers"]
    assert len(containers) == 1
    c = containers[0]
    assert c["name"] == "common-app", f"{component}: unapproved container name"
    assert c["ports"] == [{
        "name": "http", "containerPort": 8080, "protocol": "TCP",
    }], f"{component}: unapproved container or host port"
    assert c["image"] == (
        # Source snapshot synced to Seoul main, not DR release approval.
        "ghcr.io/ktcloud4-sl/backend:sha-019ff7e"
        if component == "backend"
        else "ghcr.io/ktcloud4-sl/web:sha-5a8dd06"
    )
    assert c.get("imagePullPolicy") == "IfNotPresent", (
        f"{component}: unexpected image pull policy"
    )
    expected_resources = (
        {"requests": {"cpu": "100m", "memory": "128Mi"},
         "limits": {"memory": "256Mi"}}
        if component == "backend" else
        {"requests": {"cpu": "50m", "memory": "64Mi"},
         "limits": {"memory": "128Mi"}}
    )
    if handoff_backend:
        expected_resources = HANDOFF_BACKEND_RESOURCES
    assert c.get("resources") == expected_resources, (
        f"{component}: unreviewed resource limits or requests"
    )
    # A Helm chart change must not silently drop or retarget the exact
    # readiness/liveness probes inherited from the reviewed Seoul contract.
    # This is an offline manifest assertion, NOT a live health check.
    expected_probes = ({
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
    for probe_name, expected_probe in expected_probes.items():
        assert c.get(probe_name) == expected_probe, (
            f"{component}: missing/unapproved {probe_name} in rendered manifest"
        )

    assert c["securityContext"]["allowPrivilegeEscalation"] is False
    assert c["securityContext"].get("privileged") is not True, f"{component}: privileged container"
    assert "ALL" in c["securityContext"]["capabilities"]["drop"]

    # Common Helm chart accepts extraEnv/extraObjects; exact values-file
    # checks do not protect against injected entries during rendering.
    # Deny ambiguous or unapproved effective container settings.
    assert not c.get("envFrom"), f"{component}: unapproved envFrom"
    assert not c.get("command") and not c.get("args"), (
        f"{component}: unreviewed command/args"
    )
    expected_env = ({
        "LABBIT_ENVIRONMENT": "production",
        "LABBIT_RUNTIME_ROLES": "api,realtime",
        "LABBIT_HTTP_ADDR": ":8080",
        "LABBIT_ADMIN_ADDR": ":9090",
        "LABBIT_PUBLIC_ORIGIN": "https://unconfigured-dr-host.invalid",
        "LABBIT_DATABASE_DSN_FILE": "/var/secrets/labbit/db-dsn",
        "LABBIT_SHUTDOWN_GRACE": "10s",
    } if component == "backend" else {})
    env_items = c.get("env") or []
    assert isinstance(env_items, list), f"{component}: invalid env structure"
    assert all(isinstance(e, dict) and set(e) == {"name", "value"}
               and isinstance(e["name"], str) and isinstance(e["value"], str)
               for e in env_items), f"{component}: unapproved env or valueFrom"
    env_names = [e["name"] for e in env_items]
    assert len(env_names) == len(set(env_names)), (
        f"{component}: ambiguous duplicate environment name"
    )
    assert {e["name"]: e["value"] for e in env_items} == expected_env, (
        f"{component}: unapproved rendered environment variables"
    )

    security = c["securityContext"]
    assert security.get("capabilities", {}).get("add") in (None, []), (
        f"{component}: extra Linux capabilities"
    )
    assert security.get("runAsUser") == (100 if component == "backend" else 101)
    assert security.get("runAsGroup") == 101
    pod_security = pod.get("securityContext") or {}
    assert pod_security.get("runAsNonRoot") is True
    assert pod_security.get("seccompProfile") == {"type": "RuntimeDefault"}

    if handoff_backend:
        assert pod.get("volumes") == [HANDOFF_CSI_VOLUME], f"{component}: unapproved CSI volumes"
        assert c.get("volumeMounts") == [HANDOFF_CSI_MOUNT], f"{component}: unapproved CSI mounts"
    else:
        assert not pod.get("volumes"), f"{component}: secret or data volume before approval"
        assert not c.get("volumeMounts"), f"{component}: mounted volume before approval"
    if component == "backend":
        env = {x["name"]: x.get("value") for x in c.get("env", [])}
        assert env["LABBIT_PUBLIC_ORIGIN"] == "https://unconfigured-dr-host.invalid"
        assert env["LABBIT_DATABASE_DSN_FILE"] == "/var/secrets/labbit/db-dsn"
        assert env["LABBIT_RUNTIME_ROLES"] == "api,realtime"
        assert "worker" not in env["LABBIT_RUNTIME_ROLES"].split(",")

    assert "labbit-seoul-alb" not in raw
    assert "labbit.jinnythecloud.cloud" not in raw
    print(f"OK {component}: nondeployed {'handoff' if handoff else 'inert'} manifest contract")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("expected two pre-rendered YAML files (backend, web)")
    validate(sys.argv[1], "backend")
    validate(sys.argv[2], "web")


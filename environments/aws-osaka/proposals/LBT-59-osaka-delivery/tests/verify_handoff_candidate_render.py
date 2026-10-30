"""Assert nondeployed Infra PR38 handoff candidate Helm output; no AWS/K8s.

This verifies SA ownership, CSI volume wiring, nodeSelector, Istio annotations,
resources, replicaCount=0 and the pending optional Recreate chart dependency.
It NEVER checks actual Secret existence, PodIdentity, old writer fencing or G5 GO.
"""
import argparse
from pathlib import Path

import yaml


class RecreatePendingError(AssertionError):
    """Only missing opt-in Chart strategy qualifies as pending (exit 3)."""


def recreate_gate(strategy, require_recreate=False):
    """Explicit future Chart-owner handoff gate, never an activation GO.

    Ordinary inert PR review records missing strategy as PENDING.
    A later approved Chart revision must pass require_recreate=True before
    Delivery may claim the opt-in strategy is actually rendered.
    """
    if strategy is None:
        if require_recreate:
            raise RecreatePendingError(
                "PENDING_CHART: Backend spec.strategy missing; "
                "do not claim Recreate is rendered"
            )
        return "PENDING_CHART"
    assert strategy == {"type": "Recreate"}, (
        "Unexpected Backend rollout strategy", strategy
    )
    return "RECREATE_RENDERED_STATIC_ONLY"


def verify(backend_path, web_path, require_recreate=False):
    pending_strategy = False
    for name, path in (("backend", backend_path), ("web", web_path)):
        docs = [doc for doc in yaml.safe_load_all(Path(path).read_text(encoding="utf-8")) if isinstance(doc, dict)]
        deployments = [d for d in docs if d.get("kind") == "Deployment"]
        assert len(deployments) == 1, (name, "deployment count")
        deployment = deployments[0]
        spec = deployment["spec"]
        assert spec["replicas"] == 0, (name, "must stay 0 replica")
        pod = spec["template"]
        assert pod["spec"]["nodeSelector"] == {"labbit.io/node-role": "service"}
        assert pod["metadata"]["annotations"] == {
            "sidecar.istio.io/inject": "true",
            "sidecar.istio.io/proxyCPU": "100m",
            "sidecar.istio.io/proxyMemory": "128Mi",
            "sidecar.istio.io/proxyMemoryLimit": "256Mi",
        }
        app, = [c for c in pod["spec"]["containers"] if c["name"] == "common-app"]
        if name == "backend":
            assert pod["spec"]["serviceAccountName"] == "osaka-backend"
            assert not any(d.get("kind") == "ServiceAccount" and
                           d.get("metadata", {}).get("name") == "osaka-backend"
                           for d in docs), "Infra-owned Backend SA must not be generated"
            assert app["resources"] == {
                "requests": {"cpu": "1000m", "memory": "384Mi"},
                "limits": {"memory": "512Mi"},
            }
            assert {"name": "LABBIT_RUNTIME_ROLES", "value": "api,realtime"} in app["env"]
            assert {"name": "LABBIT_DATABASE_DSN_FILE",
                    "value": "/var/secrets/labbit/db-dsn"} in app["env"]
            volumes = pod["spec"].get("volumes", [])
            csi, = [v for v in volumes if v["name"] == "osaka-db-dsn"]
            assert csi["csi"] == {
                "driver": "secrets-store.csi.k8s.io",
                "readOnly": True,
                "volumeAttributes": {"secretProviderClass": "labbit-db-secret-provider"},
            }
            mounts = app.get("volumeMounts", [])
            assert {"name": "osaka-db-dsn", "mountPath": "/var/secrets/labbit",
                    "readOnly": True} in mounts
            assert not any(d.get("kind") in ("Secret", "SecretProviderClass") for d in docs)
            # Chart owner 진욱 must explicitly implement opt-in strategy; values
            # alone do not render Recreate. Absent means REVIEW PENDING, NOT PASS.
            strategy_state = recreate_gate(spec.get("strategy"))
            pending_strategy = strategy_state == "PENDING_CHART"
            if strategy_state == "PENDING_CHART":
                print("PENDING: common-app Chart does not render deploymentStrategy yet")
            else:
                print("RECREATE_RENDERED_STATIC_ONLY: Seoul regression and approvals still pending")
        else:
            # Only the Backend is allowed to opt into Recreate. A shared Chart
            # update must not silently turn Web into a stop-before-start rollout.
            # Missing strategy is Kubernetes default RollingUpdate.
            web_strategy = spec.get("strategy")
            assert web_strategy is None or (
                isinstance(web_strategy, dict)
                and web_strategy.get("type") == "RollingUpdate"
            ), ("Web Recreate/unreviewed rollout strategy", web_strategy)
            assert pod["spec"]["serviceAccountName"] == "osaka-web"
            assert any(d.get("kind") == "ServiceAccount" and
                       d.get("metadata", {}).get("name") == "osaka-web"
                       for d in docs)
            assert app["resources"] == {
                "requests": {"cpu": "50m", "memory": "64Mi"},
                "limits": {"memory": "128Mi"},
            }
            assert not any(v["name"] == "osaka-db-dsn" for v in (pod["spec"].get("volumes") or []))
    # Validate BOTH manifests before classifying an unimplemented Chart as
    # a benign pre-G5 dependency: otherwise a malformed Web render is hidden.
    if require_recreate and pending_strategy:
        recreate_gate(None, require_recreate=True)
    print("OK: Candidate Helm values validated at 0 replicas; unregistered and NOT deploy approved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Validate nondeployed Osaka handoff Helm renders only"
    )
    parser.add_argument("backend", type=Path)
    parser.add_argument("web", type=Path)
    parser.add_argument(
        "--require-recreate", action="store_true",
        help="For a future approved common-app Chart revision; fail when "
             "Backend spec.strategy.type=Recreate is absent. Not deploy approval.",
    )
    opts = parser.parse_args()
    try:
        verify(opts.backend, opts.web, require_recreate=opts.require_recreate)
    except RecreatePendingError as exc:
        print(str(exc))
        raise SystemExit(3) from None

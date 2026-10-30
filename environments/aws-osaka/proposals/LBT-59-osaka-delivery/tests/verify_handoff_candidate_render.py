"""Assert nondeployed Infra PR38 handoff candidate Helm output; no AWS/K8s.

This verifies SA ownership, CSI volume wiring, nodeSelector, Istio annotations,
resources, replicaCount=0 and the pending optional Recreate chart dependency.
It NEVER checks actual Secret existence, PodIdentity, old writer fencing or G5 GO.
"""
import sys
from pathlib import Path

import yaml


def verify(backend_path, web_path):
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
            strategy = spec.get("strategy")
            if strategy is None:
                print("PENDING: common-app Chart does not render deploymentStrategy yet")
            else:
                assert strategy == {"type": "Recreate"}, ("wrong Backend rollout strategy", strategy)
                print("RECREATE_RENDERED: only static Helm validation; Seoul regression still pending")
        else:
            assert pod["spec"]["serviceAccountName"] == "osaka-web"
            assert any(d.get("kind") == "ServiceAccount" and
                       d.get("metadata", {}).get("name") == "osaka-web"
                       for d in docs)
            assert app["resources"] == {
                "requests": {"cpu": "50m", "memory": "64Mi"},
                "limits": {"memory": "128Mi"},
            }
            assert not any(v["name"] == "osaka-db-dsn" for v in (pod["spec"].get("volumes") or []))
    print("OK: Candidate Helm values validated at 0 replicas; unregistered and NOT deploy approved")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: verify_handoff_candidate_render.py backend.yaml web.yaml")
    verify(sys.argv[1], sys.argv[2])

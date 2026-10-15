#!/usr/bin/env python3
"""Run with: uv run --with pyyaml --with kubernetes-validate ops/lbt167/check_manifests.py"""
import io
import pathlib
import re
import subprocess
import tarfile
import tempfile

import kubernetes_validate
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHART = "charts/common-app"
BASELINE = "61024eca832e7651c309eb72bf4a740cfe006b07"
BASE = "environments/local/apps/backend-values.yaml"
STORAGE = "ops/lbt167/profiles/storage-values.yaml"
PREPARED = "ops/lbt167/profiles/prepared-values.yaml"
ARMED = "ops/lbt167/profiles/armed-values.yaml"

def render(files, *, cwd=ROOT, release="backend", extra=()):
    cmd = ["helm", "template", release, CHART, "-n", "labbit"]
    for f in files:
        cmd += ["-f", f]
    result = subprocess.run(cmd + list(extra), cwd=cwd, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    return [d for d in yaml.safe_load_all(result.stdout) if d]

def deployment(docs):
    return next(d for d in docs if d["kind"] == "Deployment")

def pod(docs):
    return deployment(docs)["spec"]["template"]["spec"]

def retained(docs):
    return [d for d in docs if d["kind"] in ("StorageClass", "PersistentVolumeClaim")]

def validate_c1(docs, stage, release="backend"):
    # Trial policy belongs here, not in the shared workload chart.
    assert release == "backend" and deployment(docs)["metadata"]["name"] == "backend"
    assert deployment(docs)["spec"]["replicas"] == 1
    assert len([d for d in docs if d["kind"] == "Deployment"]) == 1
    identities = [
        (d["apiVersion"].rsplit("/", 1)[0] if "/" in d["apiVersion"] else "", d["kind"],
         "" if d["kind"] == "StorageClass" else d["metadata"].get("namespace", "labbit"), d["metadata"]["name"])
        for d in docs
    ]
    assert len(identities) == len(set(identities)), "duplicate Argo resource identity"
    resources = retained(docs)
    assert len(resources) == 2
    sc = next(d for d in resources if d["kind"] == "StorageClass")
    pvc = next(d for d in resources if d["kind"] == "PersistentVolumeClaim")
    assert sc["metadata"]["name"] == "lbt167-ledger-retain" and sc["reclaimPolicy"] == "Retain"
    assert pvc["metadata"]["name"] == "backend-c1-ledger" and pvc["metadata"]["namespace"] == "labbit"
    assert pvc["spec"]["storageClassName"] == sc["metadata"]["name"]
    for d in resources:
        assert d["metadata"]["annotations"]["argocd.argoproj.io/sync-options"] == "Prune=false,Delete=false"
    if stage == "storage":
        return
    main = pod(docs)["containers"][0]
    assert re.fullmatch(r"ghcr.io/ktcloud4-sl/backend:c1-lbt167-[a-f0-9]+@sha256:[a-f0-9]{64}", main["image"])
    entries = main["env"]
    assert len(entries) == len({e["name"] for e in entries}), "duplicate environment name"
    expected = [
        {"name": "LABBIT_C1_DIRECTORY", "value": "/var/lib/labbit/c1"},
        {"name": "LABBIT_C1_POD_UID", "valueFrom": {"fieldRef": {"fieldPath": "metadata.uid"}}},
    ]
    if stage == "armed":
        expected.append({"name": "LABBIT_C1_HARNESS", "value": "WAIT_FOR_OPERATOR"})
    assert [e for e in entries if e["name"].startswith("LABBIT_C1_")] == expected
    volume = next(v for v in pod(docs)["volumes"] if v["name"] == "c1-ledger")
    assert volume["persistentVolumeClaim"]["claimName"] == "backend-c1-ledger"
    mount = next(v for v in main["volumeMounts"] if v["name"] == "c1-ledger")
    assert mount == {"name": "c1-ledger", "mountPath": "/var/lib/labbit/c1", "subPath": "c1"}
    init = next(v for v in pod(docs)["initContainers"] if v["name"] == "c1-ledger-permissions")
    assert init["image"] == main["image"] and init["securityContext"]["runAsUser"] == 100

def main():
    # Complete default objects and the existing Argo Helm owner remain unchanged.
    with tempfile.TemporaryDirectory(prefix="lbt167-render-") as tmp:
        archive = subprocess.check_output(["git", "archive", BASELINE], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
            stream.extractall(tmp, filter="data")
        for environment in ("local", "aws-seoul"):
            for name in ("backend", "web"):
                files = ["environments/" + environment + "/apps/" + name + "-values.yaml"]
                assert render(files, release=name) == render(files, release=name, cwd=tmp), environment + "/" + name + " default drift"
        assert (ROOT / "apps/backend.yaml").read_bytes() == (pathlib.Path(tmp) / "apps/backend.yaml").read_bytes()

    for path in (ROOT / CHART).rglob("*"):
        if path.is_file():
            assert not re.search(r"backendRouterHarness|LABBIT_C1_|lbt167|c1-ledger|common-app\.c1", path.read_text()), "trial policy leaked into shared chart"

    normal = render([BASE])
    storage = render([BASE, STORAGE])
    prepared = render([BASE, STORAGE, PREPARED])
    armed = render([BASE, STORAGE, PREPARED, ARMED])
    for docs, stage in ((storage, "storage"), (prepared, "prepared"), (armed, "armed")):
        validate_c1(docs, stage)
    assert deployment(normal) == deployment(storage), "storage preparation changed Backend"
    assert retained(storage) == retained(prepared) == retained(armed), "ledger identity changed across stages"
    assert "strategy" not in deployment(armed)["spec"], "existing RollingUpdate default changed"

    empty_env_armed = render([BASE, STORAGE, PREPARED, ARMED], extra=("--set-json", "env=[]"))
    validate_c1(empty_env_armed, "armed")
    assert len(pod(empty_env_armed)["containers"][0]["env"]) == 3
    rollback = render([BASE, STORAGE])
    assert deployment(rollback) == deployment(normal), "rollback failed to restore complete original Deployment"
    assert retained(rollback) == retained(armed), "rollback/prune would lose ledger definitions"
    for docs in (normal, storage, prepared, armed, empty_env_armed, rollback):
        for d in docs:
            if d["kind"] != "ServiceMonitor":
                kubernetes_validate.validate(d, "1.36.0", strict=True)
    for files, release, extra, stage in (
        ([BASE, ARMED], "backend", (), "armed"),
        ([BASE, PREPARED], "backend", (), "prepared"),
        ([BASE, STORAGE, PREPARED], "web", (), "prepared"),
        ([BASE, STORAGE, PREPARED], "backend", ("--set", "replicaCount=2"), "prepared"),
        ([BASE, STORAGE, PREPARED], "backend", ("--set-string", "image.tag=sha-c628031"), "prepared"),
    ):
        docs = render(files, release=release, extra=extra)
        try:
            validate_c1(docs, stage, release)
        except AssertionError:
            pass
        else:
            raise AssertionError("unsafe C1 profile accepted by trial validation")
    print("PASS: Local/AWS defaults and Argo Helm owner unchanged; shared chart has no C1 policy; strict schemas; empty env; staged trial validation; retained ledger and rollback")

if __name__ == "__main__":
    main()

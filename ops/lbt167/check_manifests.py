#!/usr/bin/env python3
"""Run with: uv run --with pyyaml --with kubernetes-validate ops/lbt167/check_manifests.py"""
import io
import pathlib
import subprocess
import tarfile
import tempfile

import kubernetes_validate
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHART = "charts/common-app"
BASELINE = "61024eca832e7651c309eb72bf4a740cfe006b07"
BASE = "environments/local/apps/backend-values.yaml"
STORAGE = "environments/local/apps/backend-harness-storage-values.yaml"
PREPARED = "environments/local/apps/backend-harness-prepared-values.yaml"
ARMED = "environments/local/apps/backend-harness-armed-values.yaml"

def render(files, *, cwd=ROOT, release="backend", extra=(), success=True):
    cmd = ["helm", "template", release, CHART, "-n", "labbit"]
    for f in files:
        cmd += ["-f", f]
    result = subprocess.run(cmd + list(extra), cwd=cwd, capture_output=True, text=True, check=False)
    if not success:
        assert result.returncode != 0, "unsafe C1 input unexpectedly rendered"
        return []
    assert result.returncode == 0, result.stderr
    return [d for d in yaml.safe_load_all(result.stdout) if d]

def deployment(docs):
    return next(d for d in docs if d["kind"] == "Deployment")

def pod(docs):
    return deployment(docs)["spec"]["template"]["spec"]

def retained(docs):
    return [d for d in docs if d["kind"] in ("StorageClass", "PersistentVolumeClaim")]

def main():
    # Compare complete native objects, not selected fields mirrored from the implementation.
    with tempfile.TemporaryDirectory(prefix="lbt167-render-") as tmp:
        archive = subprocess.check_output(["git", "archive", BASELINE], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
            stream.extractall(tmp, filter="data")
        for environment in ("local", "aws-seoul"):
            for name in ("backend", "web"):
                files = ["environments/" + environment + "/apps/" + name + "-values.yaml"]
                assert render(files, release=name) == render(files, release=name, cwd=tmp), environment + "/" + name + " default drift"

    normal = render([BASE])
    storage = render([BASE, STORAGE])
    prepared = render([BASE, STORAGE, PREPARED])
    armed = render([BASE, STORAGE, PREPARED, ARMED])
    assert deployment(normal) == deployment(storage), "storage preparation changed Backend"
    assert retained(storage) == retained(prepared) == retained(armed), "ledger identity changed across stages"
    assert len(retained(armed)) == 2
    assert next(d for d in retained(armed) if d["kind"] == "StorageClass")["reclaimPolicy"] == "Retain"
    for d in retained(armed):
        assert d["metadata"]["annotations"]["argocd.argoproj.io/sync-options"] == "Prune=false,Delete=false"
    assert "strategy" not in deployment(armed)["spec"], "existing RollingUpdate default changed"
    assert deployment(armed)["spec"]["replicas"] == 1
    env = {e["name"]: e for e in pod(armed)["containers"][0]["env"]}
    assert env["LABBIT_C1_POD_UID"]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.uid"
    assert env["LABBIT_C1_HARNESS"]["value"] == "WAIT_FOR_OPERATOR"
    assert not any(e["name"] == "LABBIT_C1_HARNESS" for e in pod(prepared)["containers"][0]["env"])
    empty_env_armed = render([BASE, STORAGE, PREPARED, ARMED], extra=("--set-json", "env=[]"))
    assert pod(empty_env_armed)["containers"][0]["env"] == [
        {"name": "LABBIT_C1_DIRECTORY", "value": "/var/lib/labbit/c1"},
        {"name": "LABBIT_C1_POD_UID", "valueFrom": {"fieldRef": {"fieldPath": "metadata.uid"}}},
        {"name": "LABBIT_C1_HARNESS", "value": "WAIT_FOR_OPERATOR"},
    ]
    volume = next(v for v in pod(armed)["volumes"] if v["name"] == "c1-ledger")
    assert volume["persistentVolumeClaim"]["claimName"] == "backend-c1-ledger"
    assert volume == next(v for v in pod(prepared)["volumes"] if v["name"] == "c1-ledger")

    # Approved rollback removes arm+prepared profiles but retains the SAME storage profile.
    rollback = render([BASE, STORAGE])
    assert deployment(rollback) == deployment(normal), "rollback failed to restore complete original Deployment"
    assert retained(rollback) == retained(armed), "rollback/prune would lose ledger definitions"
    for docs in (normal, storage, prepared, armed, empty_env_armed, rollback):
        for d in docs:
            if d["kind"] != "ServiceMonitor":  # Existing CRD, checked structurally; native objects use strict schema.
                kubernetes_validate.validate(d, "1.36.0", strict=True)
    for files, release, extra in (
        ([BASE, ARMED], "backend", ()),
        ([BASE, PREPARED], "backend", ()),
        ([BASE, STORAGE, PREPARED], "web", ()),
        ([BASE, STORAGE, PREPARED], "backend", ("--set", "replicaCount=2")),
        ([BASE, STORAGE, PREPARED], "backend", ("--set-string", "image.tag=sha-c628031")),
    ):
        render(files, release=release, extra=extra, success=False)
    print("PASS: Backend/web defaults unchanged; strict Kubernetes 1.36 schemas; prepared/armed gates; retained ledger and exact Deployment rollback; unsafe profiles rejected")

if __name__ == "__main__":
    main()

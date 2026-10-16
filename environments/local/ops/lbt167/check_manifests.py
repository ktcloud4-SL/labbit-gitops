#!/usr/bin/env python3
"""Run with: uv run --with pyyaml --with kubernetes-validate environments/local/ops/lbt167/check_manifests.py"""
import copy
import io
import pathlib
import re
import subprocess
import tarfile
import tempfile

import kubernetes_validate
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[4]
CHART = "charts/common-app"
BASELINE = "e9ced84c3554037744e3ccd7447e426d3966f7a3"
BASE = "environments/local/apps/backend-values.yaml"
STORAGE = "environments/local/ops/lbt167/profiles/storage-values.yaml"
PREPARED = "environments/local/ops/lbt167/profiles/prepared-values.yaml"
ARMED = "environments/local/ops/lbt167/profiles/armed-values.yaml"
STAGES = ("normal", "storage", "prepared", "armed")
APPLICATION_FILES = ["../../" + path for path in (BASE, STORAGE, PREPARED, ARMED)]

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

def application_stage(application, baseline):
    actual = copy.deepcopy(application)
    expected = copy.deepcopy(baseline)
    files = actual["spec"]["source"]["helm"].pop("valueFiles")
    expected["spec"]["source"]["helm"].pop("valueFiles")
    assert actual == expected, "Argo Application settings changed outside valueFiles"
    for size, stage in enumerate(STAGES, 1):
        if files == APPLICATION_FILES[:size]:
            return stage, files
    raise AssertionError("Argo valueFiles must be an exact allowed stage prefix")

def render_application(application, baseline, normal):
    stage, files = application_stage(application, baseline)
    docs = render([str((ROOT / CHART / path).resolve()) for path in files])
    if stage == "normal":
        assert docs == normal, "normal Argo render differs from the default Backend"
    else:
        validate_c1(docs, stage)
        if stage == "storage":
            assert deployment(docs) == deployment(normal), "storage stage changed Backend"
    return stage, docs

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
    normal = render([BASE])
    application = yaml.safe_load((ROOT / "apps/backend.yaml").read_text())
    # Compare charts using identical CURRENT values, independently of image delivery.
    with tempfile.TemporaryDirectory(prefix="lbt167-render-") as tmp:
        archive = subprocess.check_output(["git", "archive", BASELINE], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
            stream.extractall(tmp, filter="data")
        for environment in ("local", "aws-seoul"):
            for name in ("backend", "web"):
                files = [str(ROOT / "environments" / environment / "apps" / (name + "-values.yaml"))]
                assert render(files, release=name) == render(files, release=name, cwd=tmp), environment + "/" + name + " default drift"
        baseline_application = yaml.safe_load((pathlib.Path(tmp) / "apps/backend.yaml").read_text())
        actual_stage, actual_docs = render_application(application, baseline_application, normal)

        # A later ordinary image tag update must not become chart regression noise.
        changed_values = yaml.safe_load((ROOT / BASE).read_text())
        changed_values["image"]["tag"] = "sha-lbt167-regression"
        changed_file = pathlib.Path(tmp) / "current-image-values.yaml"
        changed_file.write_text(yaml.safe_dump(changed_values))
        assert render([str(changed_file)]) == render([str(changed_file)], cwd=tmp)

    # Exercise the exact same Application-to-render path for all allowed stages.
    staged = {}
    for size, stage in enumerate(STAGES, 1):
        candidate = copy.deepcopy(application)
        candidate["spec"]["source"]["helm"]["valueFiles"] = APPLICATION_FILES[:size]
        detected, staged[stage] = render_application(candidate, baseline_application, normal)
        assert detected == stage
    assert actual_docs == staged[actual_stage]
    invalid_applications = []
    for files in ([], APPLICATION_FILES[:1] + [APPLICATION_FILES[2]],
                  [APPLICATION_FILES[0], APPLICATION_FILES[2], APPLICATION_FILES[1]],
                  APPLICATION_FILES[:2] + [APPLICATION_FILES[1]],
                  APPLICATION_FILES + ["../../environments/local/ops/lbt167/unapproved.yaml"]):
        candidate = copy.deepcopy(application)
        candidate["spec"]["source"]["helm"]["valueFiles"] = files
        invalid_applications.append(candidate)
    foreign_destination = copy.deepcopy(application)
    foreign_destination["spec"]["destination"]["namespace"] = "other"
    invalid_applications.append(foreign_destination)
    for candidate in invalid_applications:
        try:
            application_stage(candidate, baseline_application)
        except AssertionError:
            pass
        else:
            raise AssertionError("unauthorized Argo Application accepted")

    for path in (ROOT / CHART).rglob("*"):
        if path.is_file():
            assert not re.search(r"backendRouterHarness|LABBIT_C1_|lbt167|c1-ledger|common-app\.c1", path.read_text()), "trial policy leaked into shared chart"

    storage, prepared, armed = (staged[stage] for stage in STAGES[1:])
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
    print(f"PASS: actual Argo stage={actual_stage}; all allowed prefixes and invalid Applications checked; current-value Local/AWS defaults and image-tag regression; strict schemas; empty env; retained ledger and rollback")

if __name__ == "__main__":
    main()

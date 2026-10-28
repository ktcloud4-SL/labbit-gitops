"""Offline assertions for an inert LBT-59 proposal, NOT real DR acceptance.

From repo root: python -m pytest -q environments/aws-osaka/proposals/LBT-59-osaka-delivery/tests
Requires pytest and PyYAML.
"""
from pathlib import Path
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(relative):
    return yaml.safe_load((ROOT / relative).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["backend", "web"])
def test_no_workload_start_or_region_node_assumption(name):
    y = load(f"values/{name}-values.yaml")
    assert y["replicaCount"] == 0
    assert y["nodeSelector"] == {}
    assert y["affinity"] == {}
    assert y["secretFileMounts"] == []


@pytest.mark.parametrize("name", ["backend", "web"])
def test_inert_application_and_unresolved_target(name):
    a = load(f"argocd/{name}-application.yaml")
    assert a["apiVersion"] == "argoproj.io/v1alpha1"
    assert a["kind"] == "Application"
    assert a["metadata"]["name"] == f"osaka-{name}"
    assert a["metadata"]["annotations"]["labbit.io/dr-status"] == "proposal-not-deployable"
    assert "syncPolicy" not in a["spec"]
    assert "finalizers" not in a["metadata"]
    assert a["spec"]["source"]["targetRevision"] == "REPLACE_WITH_APPROVED_SHA"
    assert a["spec"]["destination"]["name"] == "REPLACE_WITH_APPROVED_OSAKA_ARGO_CLUSTER"
    assert a["spec"]["source"]["helm"]["valueFiles"] == [
        f"../../environments/aws-osaka/proposals/LBT-59-osaka-delivery/values/{name}-values.yaml"
    ]
    assert "releaseName" not in a["spec"]["source"]["helm"]


def test_no_argo_name_collision():
    names = [load(f"argocd/{n}-application.yaml")["metadata"]["name"] for n in ("backend", "web")]
    assert len(set(names)) == 2
    assert not set(names) & {"backend", "web", "root-app-seoul"}


def test_backend_denies_origin_and_database_mount_before_data_approval():
    y = load("values/backend-values.yaml")
    env = {e["name"]: e["value"] for e in y["env"]}
    assert env["LABBIT_PUBLIC_ORIGIN"] == "https://unconfigured-dr-host.invalid"
    assert env["LABBIT_DATABASE_DSN_FILE"] == "/var/secrets/labbit/db-dsn"
    assert env["LABBIT_RUNTIME_ROLES"] == "api,realtime"
    assert "worker" not in env["LABBIT_RUNTIME_ROLES"].split(",")
    assert y["secretFileMounts"] == []


def test_no_seoul_configuration_copied():
    for p in ROOT.rglob("*.yaml"):
        s = p.read_text(encoding="utf-8")
        for forbidden in (
            "labbit-seoul-alb", "https://kubernetes.default.svc",
            "automated:", "selfHeal:", "prune:", "kind: Ingress",
            "kind: Job", "kind: Secret", "ap-northeast-2",
        ):
            assert forbidden not in s, (str(p), forbidden)


def test_exact_image_snapshots_are_not_arbitrary():
    # 10/28 Seoul main source snapshot; NOT an approved G5 image/digest.
    assert load("values/backend-values.yaml")["image"]["tag"] == "sha-019ff7e"
    assert load("values/web-values.yaml")["image"]["tag"] == "sha-5a8dd06"


def test_proposal_is_not_linked_from_active_gitops_manifests():
    """Check the actual repository, not subfolders of the proposal itself."""
    repo_root = ROOT.parents[3]
    root_app = (repo_root / "bootstrap/root-app-aws-seoul.yaml").read_text(
        encoding="utf-8"
    )
    assert "path: apps/aws-seoul" in root_app
    assert ROOT == repo_root / "environments/aws-osaka/proposals/LBT-59-osaka-delivery"
    assert not (repo_root / "proposals").exists()
    assert "path: environments/aws-osaka/proposals/" not in root_app
    forbidden = ("environments/aws-osaka/proposals/LBT-59-osaka-delivery", "osaka-backend", "osaka-web")
    # Any reference here could unexpectedly register this draft in a watched root.
    for active in ("bootstrap", "apps"):
        # Argo CD and Kubernetes repositories also use .yml; scan both.
        manifest_paths = sorted(
            set((repo_root / active).rglob("*.yaml"))
            | set((repo_root / active).rglob("*.yml"))
        )
        for manifest in manifest_paths:
            manifest_content = manifest.read_text(encoding="utf-8")
            assert not any(token in manifest_content for token in forbidden), manifest
    # The proposal has not been promoted into a managed Osaka application.
    assert not (repo_root / "apps/aws-osaka").exists()


def test_nonroot_baseline_is_retained():
    for n in ("backend", "web"):
        y = load(f"values/{n}-values.yaml")
        assert y["securityContext"]["allowPrivilegeEscalation"] is False
        assert "ALL" in y["securityContext"]["capabilities"]["drop"]
        assert "kind" not in y


@pytest.mark.parametrize("name", ["backend", "web"])
def test_valuefiles_point_to_existing_proposal_not_future_activation_path(name):
    app = load(f"argocd/{name}-application.yaml")
    values = app["spec"]["source"]["helm"]["valueFiles"]
    assert values == [f"../../environments/aws-osaka/proposals/LBT-59-osaka-delivery/values/{name}-values.yaml"]
    # The actual file is reviewed in this PR; avoid an intentionally missing
    # future active environments/aws-osaka/apps values hiding Helm renderer problems.
    proposal_values = ROOT / "values" / f"{name}-values.yaml"
    repo_root = ROOT.parents[3]
    # Verify the exact relative path from the Argo source chart to values.
    resolved = (repo_root / app["spec"]["source"]["path"] / values[0]).resolve()
    assert resolved == proposal_values.resolve()
    assert resolved.is_file()
    assert load(f"values/{name}-values.yaml")["replicaCount"] == 0


def test_target_sentinels_remain_unresolved_until_explicit_approval():
    for name in ("backend", "web"):
        app = load(f"argocd/{name}-application.yaml")
        assert app["spec"]["source"]["targetRevision"].startswith("REPLACE_")
        assert app["spec"]["destination"]["name"].startswith("REPLACE_")


@pytest.mark.parametrize("name", ["backend", "web"])
def test_serviceaccount_names_do_not_overlap_seoul_resources(name):
    values = load(f"values/{name}-values.yaml")
    assert values["serviceAccount"]["create"] is True
    assert values["serviceAccount"]["name"] == f"osaka-{name}"

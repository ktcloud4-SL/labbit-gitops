"""Reject accidental Argo Osaka activation while LBT-59 remains an inert Draft.

This is a read-only, *source-tree* guard. No AWS, Argo, Kubernetes or live
infrastructure is accessed, and passing does not authorize a G5 deployment.
"""
from copy import deepcopy
from pathlib import Path

import pytest
import yaml


REPO = Path(__file__).resolve().parents[5]
SEOUL_ROOT = Path("bootstrap/root-app-aws-seoul.yaml")
# Include declared Seoul ingress/platform-networking AND the live Helm values
# directories in both environments. The old guard missed these values files,
# allowing unapproved Osaka references without an inert-proposal test failure.
# Registration/sync of any manifest is not implied by this source scan.
ACTIVE_DIRS = (
    "bootstrap",
    "apps",
    "platform/applications",
    "platform/01-networking",
    "environments/aws-seoul/networking",
    "environments/aws-seoul/apps",
    "environments/local/apps",
    # apps/local/backend.yaml references this secondary Helm values overlay.
    # It renders real StorageClass/PVC objects even though it lives outside apps/.
    "environments/local/ops/lbt167/profiles",
)
APPROVED_SOURCE = {
    "repoURL": "git@github.com:ktcloud4-SL/labbit-gitops.git",
    "targetRevision": "main",
    "path": "apps/aws-seoul",
    "directory": {"recurse": True},
}
APPROVED_DESTINATION = {
    "server": "https://kubernetes.default.svc",
    "namespace": "argocd",
}


def read_seoul_root(repo: Path) -> dict:
    doc = yaml.safe_load((repo / SEOUL_ROOT).read_text(encoding="utf-8"))
    assert isinstance(doc, dict)
    return doc


def validate_seoul_root(doc: dict) -> None:
    """One reviewed Seoul source, not merely a matching first source."""
    assert doc.get("apiVersion") == "argoproj.io/v1alpha1"
    assert doc.get("kind") == "Application"
    assert doc.get("metadata", {}).get("name") == "root-app-seoul"
    assert doc.get("metadata", {}).get("namespace") == "argocd"
    spec = doc["spec"]
    assert spec.get("sources") == [APPROVED_SOURCE], (
        "An unapproved Root-App source was added or Seoul was retargeted"
    )
    assert spec.get("source") is None, "Root-App single-source bypass"
    assert spec.get("destination") == APPROVED_DESTINATION, (
        "Root-App destination changed; review the cluster/namespace separately"
    )


def validate_inert_active_tree(repo: Path) -> None:
    """Do not put Osaka apps or values references into active Argo paths."""
    validate_seoul_root(read_seoul_root(repo))
    assert not (repo / "apps/aws-osaka").exists(), (
        "Osaka app files belong only in inert proposals until G5 approval"
    )
    for base in ACTIVE_DIRS:
        folder = repo / base
        if not folder.exists():
            continue
        for path in sorted((*folder.rglob("*.yaml"), *folder.rglob("*.yml"))):
            for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
                if doc is None:
                    continue
                assert isinstance(doc, dict), f"Invalid active manifest: {path}"
                # Inspect parsed values, not comments, so ordinary review notes
                # may mention Osaka without causing a false positive.
                active_values = yaml.safe_dump(doc, allow_unicode=True).lower()
                assert "osaka" not in active_values, (
                    f"Unapproved Osaka reference in active manifest {path.relative_to(repo)}"
                )


def test_current_gitops_tree_contains_no_active_osaka_registration():
    validate_inert_active_tree(REPO)


def test_adding_a_second_root_source_fails_even_if_seoul_is_first():
    root = read_seoul_root(REPO)
    root["spec"]["sources"].append({
        "repoURL": APPROVED_SOURCE["repoURL"],
        "targetRevision": "main",
        "path": "apps/aws-osaka",
        "directory": {"recurse": True},
    })
    with pytest.raises(AssertionError, match="Root-App source"):
        validate_seoul_root(root)


def test_retargeting_root_to_osaka_fails():
    root = read_seoul_root(REPO)
    root["spec"]["sources"][0]["path"] = "apps/aws-osaka"
    with pytest.raises(AssertionError, match="Root-App source"):
        validate_seoul_root(root)


def test_changing_seoul_root_target_revision_fails():
    root = read_seoul_root(REPO)
    root["spec"]["sources"][0]["targetRevision"] = "unreviewed-branch"
    with pytest.raises(AssertionError, match="Root-App source"):
        validate_seoul_root(root)


def test_new_osaka_app_directory_is_rejected(tmp_path: Path):
    (tmp_path / SEOUL_ROOT.parent).mkdir()
    (tmp_path / SEOUL_ROOT).write_text(
        (REPO / SEOUL_ROOT).read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "apps/aws-osaka").mkdir(parents=True)
    with pytest.raises(AssertionError, match="Osaka app files"):
        validate_inert_active_tree(tmp_path)


@pytest.mark.parametrize("location", ["apps/aws-seoul", "platform/applications", "bootstrap"])
def test_active_manifests_cannot_reference_osaka_values(tmp_path: Path, location: str):
    (tmp_path / SEOUL_ROOT.parent).mkdir()
    (tmp_path / SEOUL_ROOT).write_text(
        (REPO / SEOUL_ROOT).read_text(encoding="utf-8"), encoding="utf-8"
    )
    folder = tmp_path / location
    folder.mkdir(parents=True, exist_ok=True)
    doc = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application",
        "metadata": {"name": "backend", "namespace": "argocd"},
        "spec": {"source": {
            "path": "charts/common-app",
            "helm": {"valueFiles": ["../../environments/aws-osaka/proposals/LBT-59-osaka-delivery/values/backend-values.yaml"]},
        }},
    }
    (folder / "accidental.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    with pytest.raises(AssertionError, match="Unapproved Osaka reference"):
        validate_inert_active_tree(tmp_path)

@pytest.mark.parametrize(
    ("location", "filename"),
    [
        ("environments/aws-seoul/apps", "backend-values.yaml"),
        ("environments/aws-seoul/apps", "unreviewed-values.yml"),
        ("environments/local/apps", "backend-values.yaml"),
        ("environments/local/apps", "unreviewed-values.yml"),
    ],
)
def test_active_values_cannot_point_at_osaka_snapshot(
    tmp_path: Path, location: str, filename: str
):
    """A Helm values file can inject an Osaka image/Origin without an Argo App."""
    (tmp_path / SEOUL_ROOT.parent).mkdir()
    (tmp_path / SEOUL_ROOT).write_text(
        (REPO / SEOUL_ROOT).read_text(encoding="utf-8"), encoding="utf-8"
    )
    folder = tmp_path / location
    folder.mkdir(parents=True)
    # A real values-like object, not a contrived Argo Application.
    values = {
        "replicaCount": 1,
        "image": {"repository": "ghcr.io/ktcloud4-sl/osaka-backend"},
        "env": [{"name": "LABBIT_PUBLIC_ORIGIN",
                 "value": "https://unreviewed-osaka.example.invalid"}],
    }
    (folder / filename).write_text(yaml.safe_dump(values), encoding="utf-8")
    with pytest.raises(AssertionError, match="Unapproved Osaka reference"):
        validate_inert_active_tree(tmp_path)


@pytest.mark.parametrize(
    "filename",
    ["storage-values.yaml", "unreviewed-overlay.yml"],
)
def test_active_local_backend_helm_overlay_cannot_reference_osaka(
    tmp_path: Path, filename: str
):
    """Local Backend's second Helm valueFile is an active input, not documentation."""
    (tmp_path / SEOUL_ROOT.parent).mkdir()
    (tmp_path / SEOUL_ROOT).write_text(
        (REPO / SEOUL_ROOT).read_text(encoding="utf-8"), encoding="utf-8"
    )
    folder = tmp_path / "environments/local/ops/lbt167/profiles"
    folder.mkdir(parents=True)
    values = {
        "extraObjects": [{
            "apiVersion": "v1",
            "kind": "Service",
            "metadata": {"name": "unapproved-route"},
            "spec": {"externalName": "osaka-backend.labbit.svc.cluster.local"},
        }],
    }
    (folder / filename).write_text(
        yaml.safe_dump(values), encoding="utf-8"
    )
    with pytest.raises(AssertionError, match="Unapproved Osaka reference"):
        validate_inert_active_tree(tmp_path)


@pytest.mark.parametrize(
    "location",
    ["platform/01-networking", "environments/aws-seoul/networking"],
)
def test_active_network_manifests_cannot_add_osaka_destination(tmp_path: Path, location: str):
    """A new route file must not bypass checks of the known Seoul route file.

    This checks Git declarations only, not actual Argo installation/sync.
    """
    (tmp_path / SEOUL_ROOT.parent).mkdir()
    (tmp_path / SEOUL_ROOT).write_text(
        (REPO / SEOUL_ROOT).read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    folder = tmp_path / location
    folder.mkdir(parents=True)
    new_route = {
        "apiVersion": "networking.istio.io/v1beta1",
        "kind": "VirtualService",
        "metadata": {"name": "unapproved-osaka-route", "namespace": "istio-system"},
        "spec": {
            "hosts": ["labbit.jinnythecloud.cloud"],
            "gateways": ["labbit-gateway"],
            "http": [{
                "match": [{"uri": {"prefix": "/connector/v1"}}],
                "route": [{
                    "destination": {
                        "host": "osaka-backend.labbit.svc.cluster.local",
                        "port": {"number": 8080},
                    }
                }],
            }],
        },
    }
    (folder / "new-connector-route.yaml").write_text(
        yaml.safe_dump(new_route), encoding="utf-8"
    )
    with pytest.raises(AssertionError, match="Unapproved Osaka reference"):
        validate_inert_active_tree(tmp_path)

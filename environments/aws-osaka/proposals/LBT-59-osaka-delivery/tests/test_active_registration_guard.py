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


# Resolve effective Helm valueFiles from active Argo Applications rather than
# maintaining an ever-growing list of hardcoded overlay directories. This
# includes chart-relative values and Argo multi-source "$values/" references.
ACTIVE_APPLICATION_DIRS = ("apps", "platform/applications")
REPO_GIT_URLS = {
    "https://github.com/ktcloud4-SL/labbit-gitops.git",
    "git@github.com:ktcloud4-SL/labbit-gitops.git",
}
# Every local values source must target the same reviewed tree. Otherwise the
# on-disk contents being checked may not be the contents Argo deploys.
REVIEWED_VALUES_REVISION = "main"


def active_helm_values(repo: Path):
    root = repo.resolve()
    for directory in ACTIVE_APPLICATION_DIRS:
        folder = repo / directory
        if not folder.exists():
            continue
        for app_file in sorted((*folder.rglob("*.yaml"), *folder.rglob("*.yml"))):
            for application in yaml.safe_load_all(app_file.read_text(encoding="utf-8")):
                if application is None:
                    continue
                assert isinstance(application, dict), f"Malformed Argo YAML: {app_file}"
                if application.get("kind") != "Application":
                    continue
                spec = application["spec"]
                assert not ("source" in spec and "sources" in spec), (
                    f"Ambiguous Argo source/sources in {app_file}"
                )
                sources = spec.get("sources")
                if sources is None:
                    sources = [spec["source"]] if "source" in spec else []
                assert isinstance(sources, list), f"Invalid sources in {app_file}"
                alias_refs = [
                    source["ref"] for source in sources
                    if isinstance(source, dict) and source.get("ref")
                ]
                assert len(alias_refs) == len(set(alias_refs)), (
                    f"Duplicate Argo values alias in {app_file}"
                )
                aliases = {
                    source["ref"]: source
                    for source in sources
                    if isinstance(source, dict) and source.get("ref")
                }
                for source in sources:
                    assert isinstance(source, dict), f"Invalid source in {app_file}"
                    value_files = (source.get("helm") or {}).get("valueFiles") or []
                    assert isinstance(value_files, list), f"Invalid valueFiles in {app_file}"
                    for value_file in value_files:
                        assert isinstance(value_file, str) and value_file, (
                            f"Invalid Helm valueFile in {app_file}"
                        )
                        if value_file.startswith("$"):
                            alias, separator, relative = value_file.partition("/")
                            provider = aliases.get(alias[1:])
                            assert separator and relative and provider is not None, (
                                f"Unresolved Helm values alias in {app_file}: {value_file}"
                            )
                            assert provider.get("repoURL") in REPO_GIT_URLS, (
                                f"Unreviewed external values source in {app_file}"
                            )
                            assert provider.get("targetRevision") == REVIEWED_VALUES_REVISION, (
                                f"Unreviewed values source revision in {app_file}"
                            )
                            target = (root / relative).resolve()
                        else:
                            assert source.get("repoURL") in REPO_GIT_URLS, (
                                f"Unexpected repo for relative values in {app_file}"
                            )
                            assert source.get("targetRevision") == REVIEWED_VALUES_REVISION, (
                                f"Unreviewed values source revision in {app_file}"
                            )
                            chart_path = source.get("path")
                            assert isinstance(chart_path, str) and chart_path, (
                                f"Missing chart path in {app_file}"
                            )
                            target = (root / chart_path / value_file).resolve()
                        assert target.is_relative_to(root), (
                            f"Helm values escaped repository: {app_file} {value_file}"
                        )
                        assert target.is_file(), (
                            f"Active Argo Helm values file not found: {app_file} {value_file}"
                        )
                        yield app_file, target


def validate_no_unapproved_active_helm_values(repo: Path) -> None:
    for app_file, target in active_helm_values(repo):
        for value_doc in yaml.safe_load_all(target.read_text(encoding="utf-8")):
            if value_doc is None:
                continue
            assert isinstance(value_doc, dict), f"Invalid Helm values: {target}"
            values = yaml.safe_dump(value_doc, allow_unicode=True).lower()
            assert "osaka" not in values, (
                f"Unapproved Osaka reference in Helm values {target.relative_to(repo)} "
                f"(used by {app_file.relative_to(repo)})"
            )


def validate_inert_active_tree(repo: Path) -> None:
    """Reject Osaka paths in active declarations AND effective Helm values."""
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
    # Preserve the original direct-manifest error contract, then traverse all
    # effective Helm valueFiles (including multi-source $values aliases).
    validate_no_unapproved_active_helm_values(repo)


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


def _temp_active_root(tmp_path: Path) -> None:
    (tmp_path / SEOUL_ROOT.parent).mkdir(parents=True, exist_ok=True)
    (tmp_path / SEOUL_ROOT).write_text(
        (REPO / SEOUL_ROOT).read_text(encoding="utf-8"), encoding="utf-8"
    )


@pytest.mark.parametrize("source_kind", ["chart-relative", "multi-source-alias"])
def test_active_argo_source_resolves_unlisted_values_and_rejects_osaka(
    tmp_path: Path, source_kind: str
):
    """Unknown valueFile paths cannot escape review by moving under new dirs."""
    _temp_active_root(tmp_path)
    overlay = tmp_path / "environments/local/ops/other-team/config.yaml"
    overlay.parent.mkdir(parents=True)
    overlay.write_text(
        yaml.safe_dump({"extraEnv": [
            {"name": "LABBIT_ROUTE", "value": "https://unsafe-osaka.example.invalid"}
        ]}), encoding="utf-8"
    )
    if source_kind == "chart-relative":
        app_dir = tmp_path / "apps/local"
        source = {
            "repoURL": "https://github.com/ktcloud4-SL/labbit-gitops.git",
            "path": "charts/common-app",
            "targetRevision": "main",
            "helm": {"valueFiles": [
                "../../environments/local/ops/other-team/config.yaml"
            ]},
        }
        spec = {"source": source}
    else:
        app_dir = tmp_path / "platform/applications"
        spec = {"sources": [
            {"repoURL": "https://example.invalid/helm", "chart": "alloy",
             "helm": {"valueFiles": [
                 "$values/environments/local/ops/other-team/config.yaml"
             ]}},
            {"repoURL": "https://github.com/ktcloud4-SL/labbit-gitops.git",
             "targetRevision": "main", "ref": "values"},
        ]}
    app_dir.mkdir(parents=True)
    (app_dir / "synthetic.yaml").write_text(
        yaml.safe_dump({"kind": "Application", "spec": spec}), encoding="utf-8"
    )
    with pytest.raises(AssertionError, match="Unapproved Osaka reference in Helm values"):
        validate_inert_active_tree(tmp_path)


@pytest.mark.parametrize("broken", ["missing-values", "bad-alias", "escape-root"])
def test_active_argo_helm_reference_fail_closed(tmp_path: Path, broken: str):
    _temp_active_root(tmp_path)
    app_dir = tmp_path / "apps/local"
    app_dir.mkdir(parents=True)
    path = (
        "$unknown/environments/local/values.yaml"
        if broken == "bad-alias" else
        "../../../../../outside.yaml" if broken == "escape-root" else
        "../../environments/local/ops/absent.yaml"
    )
    source = {
        "repoURL": "https://github.com/ktcloud4-SL/labbit-gitops.git",
        "path": "charts/common-app", "targetRevision": "main",
        "helm": {"valueFiles": [path]},
    }
    (app_dir / "synthetic.yaml").write_text(
        yaml.safe_dump({"kind": "Application", "spec": {"source": source}}),
        encoding="utf-8"
    )
    with pytest.raises(AssertionError, match=(
        "Unresolved Helm values alias" if broken == "bad-alias" else
        "escaped repository" if broken == "escape-root" else
        "file not found"
    )):
        validate_inert_active_tree(tmp_path)



@pytest.mark.parametrize(
    ("source_kind", "revision"),
    [
        ("chart-relative", "unreviewed-values-branch"),
        ("chart-relative", None),
        ("multi-source-alias", "unreviewed-values-branch"),
        ("multi-source-alias", None),
    ],
)
def test_argo_values_source_must_match_reviewed_checkout_revision(
    tmp_path: Path, source_kind: str, revision
):
    """A real Argo ref to another revision cannot be validated using this tree."""
    folder = tmp_path / "environments/local/ops/extra"
    folder.mkdir(parents=True)
    (folder / "settings.yaml").write_text(
        yaml.safe_dump({"replicaCount": 0}), encoding="utf-8"
    )
    app_dir = tmp_path / "apps/local"
    app_dir.mkdir(parents=True)
    if source_kind == "chart-relative":
        source = {
            "repoURL": "https://github.com/ktcloud4-SL/labbit-gitops.git",
            "path": "charts/common-app",
            "helm": {"valueFiles": [
                "../../environments/local/ops/extra/settings.yaml"
            ]},
        }
        if revision is not None:
            source["targetRevision"] = revision
        spec = {"source": source}
    else:
        provider = {
            "repoURL": "https://github.com/ktcloud4-SL/labbit-gitops.git",
            "ref": "values",
        }
        if revision is not None:
            provider["targetRevision"] = revision
        spec = {"sources": [
            {"repoURL": "https://example.invalid/helm", "chart": "sample",
             "helm": {"valueFiles": [
                 "$values/environments/local/ops/extra/settings.yaml"
             ]}},
            provider,
        ]}
    (app_dir / "unsafe.yaml").write_text(
        yaml.safe_dump({"kind": "Application", "spec": spec}),
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="Unreviewed values source revision"):
        validate_no_unapproved_active_helm_values(tmp_path)


def test_argo_duplicate_values_alias_fails_instead_of_using_last_source(
    tmp_path: Path,
):
    folder = tmp_path / "apps/local"
    folder.mkdir(parents=True)
    (folder / "unsafe.yaml").write_text(
        yaml.safe_dump({"kind": "Application", "spec": {"sources": [
            {"repoURL": "https://example.invalid/helm", "chart": "sample",
             "helm": {"valueFiles": ["$values/anywhere.yaml"]}},
            {"repoURL": "https://github.com/ktcloud4-SL/labbit-gitops.git",
             "targetRevision": "main", "ref": "values"},
            {"repoURL": "https://github.com/ktcloud4-SL/labbit-gitops.git",
             "targetRevision": "main", "ref": "values"},
        ]}}), encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="Duplicate Argo values alias"):
        validate_no_unapproved_active_helm_values(tmp_path)


def test_argo_source_and_sources_ambiguity_is_rejected(tmp_path: Path):
    folder = tmp_path / "apps/local"
    folder.mkdir(parents=True)
    (folder / "unsafe.yaml").write_text(
        yaml.safe_dump({"kind": "Application", "spec": {
            "source": {"repoURL": "https://github.com/ktcloud4-SL/labbit-gitops.git"},
            "sources": [{"repoURL": "https://example.invalid/helm", "chart": "sample"}],
        }}), encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="Ambiguous Argo source/sources"):
        validate_no_unapproved_active_helm_values(tmp_path)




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

"""Guard the PR-only CI dependency triggers for Osaka DR proposal QA.

The guard itself must rerun when changed inputs would make old PASS evidence
stale. A new merge into main alone does not guarantee rerunning an old PR;
reviewers must synchronize the PR branch and check its latest HEAD.
"""
from fnmatch import fnmatchcase
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[5]
WORKFLOW = REPO / ".github/workflows/lbt59-osaka-render-qa.yml"


def workflow():
    with WORKFLOW.open("r", encoding="utf-8") as stream:
        return yaml.safe_load(stream)


def test_only_pull_request_to_main_can_trigger_this_offline_gate():
    doc = workflow()
    assert list(doc["on"]) == ["pull_request"]
    assert doc["on"]["pull_request"]["branches"] == ["main"]
    assert doc["permissions"] == {"contents": "read"}


@pytest.mark.parametrize(
    "required",
    [
        "environments/aws-osaka/proposals/LBT-59-osaka-delivery/**",
        ".github/workflows/lbt59-osaka-render-qa.yml",
        "charts/common-app/**",
        "environments/aws-seoul/apps/**",
        "environments/local/apps/**",
        "environments/local/ops/lbt167/profiles/**",
        "environments/**",
        "environments/aws-seoul/networking/**",
        "platform/01-networking/**",
        "platform/applications/**",
        "bootstrap/**",
        "apps/**",
        "environments/aws-osaka/**",
    ],
)
def test_changes_to_each_test_dependency_trigger_gate(required):
    patterns = workflow()["on"]["pull_request"]["paths"]
    assert required in patterns



@pytest.mark.parametrize(
    "new_active_file",
    [
        "platform/applications/networking.yaml",
        "platform/applications/new-osaka-backend.yaml",
        "platform/applications/new-osaka-web.yml",
        "platform/applications/additional/accidental.yaml",
        "environments/aws-seoul/apps/new-backend-values.yaml",
        "environments/aws-seoul/apps/custom/unreviewed.yml",
        "environments/local/apps/new-web-values.yaml",
        "environments/local/apps/custom/unreviewed.yml",
        "environments/local/ops/lbt167/profiles/storage-values.yaml",
        "environments/local/ops/lbt167/profiles/unreviewed-overlay.yml",
        "environments/local/ops/other-team/config.yaml",
        "environments/aws-seoul/other-component/new-values.yml",
    ],
)
def test_future_active_argo_files_also_trigger_osaka_guard(new_active_file):
    """Avoid a single-file trigger while active-tree guard scans the whole dir."""
    patterns = workflow()["on"]["pull_request"]["paths"]
    assert any(fnmatchcase(new_active_file, pattern) for pattern in patterns), (
        f"Unreviewed active Argo registration could skip PR QA: {new_active_file}"
    )

def test_ci_still_renders_both_components_and_checks_manifests():
    steps = workflow()["jobs"]["render"]["steps"]
    commands = "\n".join(str(item.get("run", "")) for item in steps)
    assert "pytest -q environments/aws-osaka/proposals/LBT-59-osaka-delivery/tests/" in commands
    assert 'helm lint "$chart" --values "$values"' in commands
    assert 'helm template "osaka-$name" "$chart"' in commands
    assert 'source["helm"]["valueFiles"]' in commands
    assert 'source["path"]' in commands
    assert 'chart / value_files[0]' in commands
    assert 'targetRevision' in commands and 'REPLACE_WITH_APPROVED_SHA' in commands
    assert "verify_helm_render.py" in commands
    assert "verify_virtualservice.py" in commands
    assert "verify_control_only_virtualservice.py" in commands
    assert "virtualservice-control-only-proposal.yaml" in commands
    assert "networking/virtualservice-proposal.yaml" in commands
    assert "kubectl apply" not in commands
    assert "terraform apply" not in commands
    assert "argocd app sync" not in commands


def test_ci_does_not_consume_cloud_credentials():
    doc = workflow()
    serialized = WORKFLOW.read_text(encoding="utf-8")
    assert "aws-actions/configure-aws-credentials" not in serialized
    assert "AWS_ACCESS_KEY_ID" not in serialized
    assert "secrets." not in serialized
    assert all(
        "write" not in str(permission)
        for permission in doc.get("permissions", {}).values()
    )

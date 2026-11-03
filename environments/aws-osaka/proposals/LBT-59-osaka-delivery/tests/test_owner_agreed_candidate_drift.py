"""Offline source-level regression of #89's remaining agreed-name migration.

Never reaches #96 branch or a real cluster. Contrasts local inert YAML
with agreed names and exact selector/route relationships, not deployment.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from check_owner_agreed_candidate_drift import ROOT, inspect

SCRIPT = ROOT / "tests/check_owner_agreed_candidate_drift.py"


def copy_candidate(tmp_path):
    for area in ("handoff-candidates", "argocd", "networking"):
        shutil.copytree(ROOT / area, tmp_path / area)
    return tmp_path


def load(p):
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def save(p, obj):
    p.write_text(yaml.safe_dump(obj, sort_keys=False), encoding="utf-8")


def align_synthetic_copy(tmp_path):
    root = copy_candidate(tmp_path)
    for name in ("backend", "web"):
        value_path = root / "handoff-candidates" / f"{name}-handoff-values.yaml"
        data = load(value_path)
        data["serviceAccount"] = {"create": True, "name": name}
        if name == "backend":
            data["strategy"] = {"type": "Recreate"}
            data.pop("deploymentStrategy", None)
        save(value_path, data)
        app_path = root / "argocd" / f"{name}-application.yaml"
        app = load(app_path)
        app["metadata"]["name"] = name
        # Match the effective Helm input to the audited handoff candidate.
        # The synthetic Application remains unregistered and has a placeholder SHA.
        app["spec"]["source"]["helm"]["valueFiles"] = [
            "../../environments/aws-osaka/proposals/"
            f"LBT-59-osaka-delivery/handoff-candidates/{name}-handoff-values.yaml"
        ]
        save(app_path, app)
    policy_path = root / "networking/networkpolicy-osaka-proposal.yaml"
    policies = list(yaml.safe_load_all(policy_path.read_text(encoding="utf-8")))
    for p in policies:
        instance = p["spec"]["podSelector"]["matchLabels"]["app.kubernetes.io/instance"]
        assert instance.startswith("osaka-")
        p["spec"]["podSelector"]["matchLabels"]["app.kubernetes.io/instance"] = instance[len("osaka-"):]
    policy_path.write_text(yaml.safe_dump_all(policies, sort_keys=False), encoding="utf-8")
    for filename in ("virtualservice-proposal.yaml",
                     "virtualservice-control-only-proposal.yaml"):
        f = root / "networking" / filename
        src = f.read_text(encoding="utf-8")
        assert "osaka-backend.labbit.svc.cluster.local" in src
        src = src.replace("osaka-backend.labbit.svc.cluster.local",
                          "backend.labbit.svc.cluster.local")
        src = src.replace("osaka-web.labbit.svc.cluster.local",
                          "web.labbit.svc.cluster.local")
        f.write_text(src, encoding="utf-8")
    return root


def test_actual_legacy_candidates_are_flagged_hold_not_silently_ready():
    result = inspect(ROOT)
    assert result["status"] == "HOLD_CANDIDATE_MIGRATION"
    for key in (
        "handoff.backend.serviceAccount.create",
        "handoff.backend.serviceAccount.name",
        "handoff.web.serviceAccount.name",
        "handoff.backend.strategy",
        "handoff.backend.legacy_deploymentStrategy",
        "argo.backend.name",
        "argo.web.name",
        "argo.backend.valueFiles",
        "argo.web.valueFiles",
        "networkpolicy.osaka-backend-ingress.podSelector.instance",
        "networkpolicy.osaka-web-egress.podSelector.instance",
        "virtualservice.0.route_destinations",
        "virtualservice.1.route_destinations",
    ):
        assert key in result["mismatches"], (key, result)
    assert result["g5_go"] is False
    assert result["official_pr96_combined_render_checked"] is False


def test_synthetic_owner_aligned_copy_only_source_consistent(tmp_path):
    result = inspect(align_synthetic_copy(tmp_path))
    assert result["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
    assert result["mismatches"] == []
    assert result["activation_authorized"] is False
    assert result["g5_go"] is False
    assert result["actual_aws_checked"] is False
    assert result["official_pr96_combined_render_checked"] is False


@pytest.mark.parametrize(("filepart", "mutator", "expected"), [
    ("handoff-candidates/backend-handoff-values.yaml",
     lambda x: x.update({"replicaCount": 1}), "handoff.backend.replicaCount"),
    ("handoff-candidates/backend-handoff-values.yaml",
     lambda x: x["serviceAccount"].update({"create": False}),
     "handoff.backend.serviceAccount.create"),
    ("handoff-candidates/web-handoff-values.yaml",
     lambda x: x["serviceAccount"].update({"create": False}),
     "handoff.web.serviceAccount.create"),
    ("handoff-candidates/backend-handoff-values.yaml",
     lambda x: x["serviceAccount"].update({"name": "osaka-backend"}),
     "handoff.backend.serviceAccount.name"),
    ("handoff-candidates/backend-handoff-values.yaml",
     lambda x: x.update({"deploymentStrategy": {"type": "Recreate"}}),
     "handoff.backend.legacy_deploymentStrategy"),
    ("handoff-candidates/web-handoff-values.yaml",
     lambda x: x["service"].update({"port": 80}), "handoff.web.service.port"),
    ("handoff-candidates/web-handoff-values.yaml",
     lambda x: x.update({"strategy": {"type": "Recreate"}}),
     "handoff.web.unreviewed_strategy"),
    ("argocd/backend-application.yaml",
     lambda x: x["spec"].update({"syncPolicy": {"automated": {}}}),
     "argo.backend.syncPolicy.must_be_absent"),
    ("argocd/backend-application.yaml",
     lambda x: x["spec"]["source"].update({"targetRevision": "main"}),
     "argo.backend.targetRevision.not_inert"),
    ("argocd/backend-application.yaml",
     lambda x: x["spec"]["source"]["helm"].update({
         "valueFiles": [
             "../../environments/aws-osaka/proposals/LBT-59-osaka-delivery/"
             "values/backend-values.yaml"
         ]
     }), "argo.backend.valueFiles"),
    ("argocd/web-application.yaml",
     lambda x: x["spec"]["source"]["helm"].update({"valueFiles": []}),
     "argo.web.valueFiles"),
    ("argocd/backend-application.yaml",
     lambda x: x["spec"]["source"]["helm"].update({"releaseName": "osaka-backend"}),
     "argo.backend.releaseName"),
])
def test_synthetic_integrated_contract_regressions_hold(tmp_path, filepart, mutator, expected):
    root = align_synthetic_copy(tmp_path)
    path = root / filepart
    doc = load(path)
    mutator(doc)
    save(path, doc)
    result = inspect(root)
    assert result["status"] == "HOLD_CANDIDATE_MIGRATION"
    assert expected in result["mismatches"]
    assert result["activation_authorized"] is False


def test_mismatched_np_selector_and_vs_route_are_hard_mismatches(tmp_path):
    root = align_synthetic_copy(tmp_path)
    path = root / "networking/networkpolicy-osaka-proposal.yaml"
    docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
    docs[0]["spec"]["podSelector"]["matchLabels"]["app.kubernetes.io/instance"] = "osaka-backend"
    path.write_text(yaml.safe_dump_all(docs), encoding="utf-8")
    vs_file = root / "networking/virtualservice-proposal.yaml"
    vs = load(vs_file)
    vs["spec"]["http"][-1]["route"][0]["destination"]["host"] = "osaka-web.labbit.svc.cluster.local"
    save(vs_file, vs)
    result = inspect(root)
    assert "networkpolicy.osaka-backend-ingress.podSelector.instance" in result["mismatches"]
    assert "virtualservice.0.route_destinations" in result["mismatches"]


@pytest.mark.parametrize(("case", "expected"), [
    ("api_to_web", "virtualservice.0.http_contract"),
    ("catchall_first", "virtualservice.0.http_contract"),
    ("control_post", "virtualservice.1.http_contract"),
    ("control_no_deny", "virtualservice.1.http_contract"),
    ("wrong_host", "virtualservice.0.hosts"),
    ("selector_extra", "networkpolicy.osaka-backend-ingress.podSelector.labels"),
    ("open_egress", "networkpolicy.osaka-backend-egress.egress_contract"),
    ("open_ingress", "networkpolicy.osaka-web-ingress.ingress_contract"),
    ("policy_both", "networkpolicy.osaka-web-ingress.policyTypes"),
])
def test_owner_aligned_source_rejects_route_or_policy_relaxation(tmp_path, case, expected):
    root = align_synthetic_copy(tmp_path)
    assert inspect(root)["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
    if case in {"api_to_web", "catchall_first", "wrong_host",
                "control_post", "control_no_deny"}:
        filename = ("virtualservice-control-only-proposal.yaml"
                    if case.startswith("control_") else "virtualservice-proposal.yaml")
        path = root / "networking" / filename
        doc = load(path)
        routes = doc["spec"]["http"]
        if case == "api_to_web":
            # Both endpoints are otherwise approved names and TCP8080; role
            # binding must still prevent API requests reaching the Web pod.
            routes[0]["route"][0]["destination"]["host"] = "web.labbit.svc.cluster.local"
        elif case == "catchall_first":
            routes.insert(0, routes.pop(-1))
        elif case == "control_post":
            routes[0]["match"][0]["method"]["exact"] = "POST"
        elif case == "control_no_deny":
            routes.pop(-1)
        elif case == "wrong_host":
            doc["spec"]["hosts"] = ["unreviewed-osaka.example.invalid"]
        save(path, doc)
    else:
        path = root / "networking/networkpolicy-osaka-proposal.yaml"
        docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        if case == "selector_extra":
            docs[0]["spec"]["podSelector"]["matchLabels"]["other-team"] = "true"
        elif case == "open_egress":
            docs[2]["spec"]["egress"] = [{"to": [{"ipBlock": {"cidr": "0.0.0.0/0"}}]}]
        elif case == "open_ingress":
            docs[1]["spec"]["ingress"] = [{}]
        elif case == "policy_both":
            docs[1]["spec"]["policyTypes"] = ["Ingress", "Egress"]
        path.write_text(yaml.safe_dump_all(docs, sort_keys=False), encoding="utf-8")
    result = inspect(root)
    assert result["status"] == "HOLD_CANDIDATE_MIGRATION"
    assert expected in result["mismatches"], (case, result)
    assert result["activation_authorized"] is False
    assert result["g5_go"] is False



@pytest.mark.parametrize(("case", "expected"), [
    ("parameters", "argo.backend.helm.unreviewed_overrides"),
    ("valuesObject", "argo.backend.helm.unreviewed_overrides"),
    ("inline_values", "argo.backend.helm.unreviewed_overrides"),
    ("fileParameters", "argo.backend.helm.unreviewed_overrides"),
    ("passCredentials", "argo.backend.helm.unreviewed_overrides"),
    ("extra_source", "argo.backend.unexpected_multi_source"),
    ("source_plugin", "argo.backend.unreviewed_source_fields"),
    ("changed_repo", "argo.backend.repoURL"),
    ("live_destination", "argo.backend.destination"),
    ("finalizer", "argo.backend.unreviewed_finalizers"),
    ("wrong_kind", "argo.backend.kind"),
    ("alternate_placeholder", "argo.backend.targetRevision.not_inert"),
])
def test_inert_application_rejects_extra_helm_or_activation_inputs(
        tmp_path, case, expected):
    """Fail closed even when an aligned valueFiles YAML keeps replicas at zero.

    Only a temporary synthetic proposal copy is modified. This is a source
    guard, not an actual Helm render, EKS/Argo run or G5 approval.
    """
    root = align_synthetic_copy(tmp_path)
    assert inspect(root)["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
    path = root / "argocd/backend-application.yaml"
    app = load(path)
    source = app["spec"]["source"]
    helm = source["helm"]
    if case == "parameters":
        helm["parameters"] = [{"name": "replicaCount", "value": "1"}]
    elif case == "valuesObject":
        helm["valuesObject"] = {"replicaCount": 1}
    elif case == "inline_values":
        helm["values"] = "replicaCount: 1"
    elif case == "fileParameters":
        helm["fileParameters"] = [{"name": "secretFileMounts", "path": "/tmp/x"}]
    elif case == "passCredentials":
        helm["passCredentials"] = True
    elif case == "extra_source":
        app["spec"]["sources"] = [{"repoURL": "https://unreviewed.invalid/repo"}]
    elif case == "source_plugin":
        source["plugin"] = {"name": "unreviewed-renderer"}
    elif case == "changed_repo":
        source["repoURL"] = "https://unreviewed.invalid/other.git"
    elif case == "live_destination":
        app["spec"]["destination"] = {
            "server": "https://kubernetes.default.svc", "namespace": "labbit"
        }
    elif case == "finalizer":
        app["metadata"]["finalizers"] = [
            "resources-finalizer.argocd.argoproj.io"
        ]
    elif case == "wrong_kind":
        app["kind"] = "ConfigMap"
    elif case == "alternate_placeholder":
        source["targetRevision"] = "REPLACE_WITH_UNREVIEWED_SHA"
    save(path, app)
    result = inspect(root)
    assert result["status"] == "HOLD_CANDIDATE_MIGRATION", (case, result)
    assert expected in result["mismatches"], (case, result)
    assert result["activation_authorized"] is False
    assert result["g5_go"] is False
    assert result["official_pr96_combined_render_checked"] is False



@pytest.mark.parametrize(("case", "expected"), [
    ("np_kind", "networkpolicy.osaka-backend-ingress.kind"),
    ("np_apiversion", "networkpolicy.osaka-backend-ingress.apiVersion"),
    ("np_finalizer", "networkpolicy.osaka-backend-ingress.unreviewed_finalizers"),
    ("np_match_expression", "networkpolicy.osaka-backend-ingress.podSelector.shape"),
    ("np_extra_spec", "networkpolicy.osaka-backend-ingress.unexpected_spec_fields"),
    ("vs_kind", "virtualservice.0.kind"),
    ("vs_apiversion", "virtualservice.0.apiVersion"),
    ("vs_namespace", "virtualservice.0.namespace"),
    ("vs_name", "virtualservice.0.name"),
    ("vs_finalizer", "virtualservice.0.unreviewed_finalizers"),
    ("vs_extra_tcp", "virtualservice.0.unexpected_spec_fields"),
    ("vs_extra_export_to", "virtualservice.0.unexpected_spec_fields"),
])
def test_np_vs_resource_identity_and_unreviewed_spec_fields(
        tmp_path, case, expected):
    """An unchanged route/selector cannot excuse the wrong resource kind/scope."""
    root = align_synthetic_copy(tmp_path)
    assert inspect(root)["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
    is_np = case.startswith("np_")
    path = root / "networking" / (
        "networkpolicy-osaka-proposal.yaml" if is_np
        else "virtualservice-proposal.yaml")
    docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
    item = docs[0]
    if case in ("np_kind", "vs_kind"):
        item["kind"] = "ConfigMap"
    elif case in ("np_apiversion", "vs_apiversion"):
        item["apiVersion"] = "v1"
    elif case in ("np_finalizer", "vs_finalizer"):
        item["metadata"]["finalizers"] = ["unreviewed.example/finalizer"]
    elif case == "np_match_expression":
        item["spec"]["podSelector"]["matchExpressions"] = [
            {"key": "team", "operator": "Exists"}
        ]
    elif case == "np_extra_spec":
        item["spec"]["unreviewedEgressPolicy"] = [{}]
    elif case == "vs_namespace":
        item["metadata"]["namespace"] = "default"
    elif case == "vs_name":
        item["metadata"]["name"] = "different-route"
    elif case == "vs_extra_tcp":
        item["spec"]["tcp"] = [{"match": [{"port": 8080}]}]
    elif case == "vs_extra_export_to":
        item["spec"]["exportTo"] = ["*"]
    path.write_text(yaml.safe_dump_all(docs, sort_keys=False), encoding="utf-8")
    out = inspect(root)
    assert out["status"] == "HOLD_CANDIDATE_MIGRATION", (case, out)
    assert expected in out["mismatches"], (case, out)
    assert out["activation_authorized"] is False
    assert out["g5_go"] is False


@pytest.mark.parametrize("case", [
    "np_metadata_list", "np_spec_list", "np_selector_list", "np_name_list",
    "vs_metadata_list", "vs_spec_list", "values_list", "argo_source_list",
])
def test_malformed_yaml_document_is_invalid_not_crash_or_pass(tmp_path, case):
    """Malformed but syntactically valid YAML must return a stable fail-closed result."""
    root = align_synthetic_copy(tmp_path)
    if case.startswith("np_"):
        path = root / "networking/networkpolicy-osaka-proposal.yaml"
        docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        if case == "np_metadata_list":
            docs[0]["metadata"] = []
        elif case == "np_spec_list":
            docs[0]["spec"] = []
        elif case == "np_selector_list":
            docs[0]["spec"]["podSelector"] = []
        elif case == "np_name_list":
            docs[0]["metadata"]["name"] = ["osaka-backend-ingress"]
        path.write_text(yaml.safe_dump_all(docs, sort_keys=False), encoding="utf-8")
    elif case.startswith("vs_"):
        path = root / "networking/virtualservice-proposal.yaml"
        doc = load(path)
        doc["metadata" if case == "vs_metadata_list" else "spec"] = []
        save(path, doc)
    elif case == "values_list":
        path = root / "handoff-candidates/backend-handoff-values.yaml"
        save(path, [])
    elif case == "argo_source_list":
        path = root / "argocd/backend-application.yaml"
        doc = load(path)
        doc["spec"]["source"] = []
        save(path, doc)
    out = inspect(root)
    assert out["status"] == "INVALID_SOURCE", (case, out)
    assert "input.invalid_document_structure" in out["mismatches"]
    assert out["activation_authorized"] is False
    assert out["g5_go"] is False



@pytest.mark.parametrize(("area", "name", "append"), [
    ("handoff-candidates", "backend-handoff-values.yaml",
     "replicaCount: 0\n"),
    ("handoff-candidates", "backend-handoff-values.yaml",
     "\"replicaCount\": 0\n"),
    ("handoff-candidates", "web-handoff-values.yaml",
     "serviceAccount:\n  create: true\n  name: web\n"),
    ("argocd", "backend-application.yaml", "kind: Application\n"),
    ("argocd", "web-application.yaml", "metadata:\n  name: web\n"),
    ("networking", "virtualservice-proposal.yaml",
     "kind: VirtualService\n"),
    ("networking", "virtualservice-control-only-proposal.yaml",
     "spec:\n  gateways: [REPLACE_WITH_APPROVED_OSAKA_GATEWAY]\n"),
    ("networking", "networkpolicy-osaka-proposal.yaml",
     "kind: NetworkPolicy\n"),
])
def test_duplicate_yaml_keys_and_hidden_documents_fail_closed(
        tmp_path, area, name, append):
    """A duplicate that preserves the effective value is still ambiguous."""
    root = align_synthetic_copy(tmp_path)
    assert inspect(root)["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
    path = root / area / name
    path.write_text(path.read_text(encoding="utf-8") + "\n" + append,
                    encoding="utf-8")
    out = inspect(root)
    assert out["status"] == "INVALID_SOURCE", (area, name, out)
    assert out["mismatches"] == ["input.missing_or_invalid_yaml"]
    assert out["activation_authorized"] is False
    assert out["g5_go"] is False


@pytest.mark.parametrize(("area", "name", "extra"), [
    ("handoff-candidates", "backend-handoff-values.yaml",
     "---\nreplicaCount: 0\n"),
    ("argocd", "web-application.yaml", "---\nkind: Application\n"),
    ("networking", "virtualservice-proposal.yaml",
     "---\nkind: VirtualService\n"),
    ("networking", "networkpolicy-osaka-proposal.yaml", "---\n"),
])
def test_extra_yaml_documents_or_empty_policy_document_fail_closed(
        tmp_path, area, name, extra):
    root = align_synthetic_copy(tmp_path)
    assert inspect(root)["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
    path = root / area / name
    path.write_text(path.read_text(encoding="utf-8") + "\n" + extra,
                    encoding="utf-8")
    out = inspect(root)
    assert out["status"] == "INVALID_SOURCE", (area, name, out)
    assert out["activation_authorized"] is False
    assert out["g5_go"] is False


@pytest.mark.parametrize(("area", "extra"), [
    ("argocd", "unreviewed.yaml"),
    ("argocd", "extra/nested-application.yml"),
    ("networking", "unreviewed-networkpolicy.yaml"),
    ("networking", ".hidden-manifest.yaml"),
    ("handoff-candidates", "extra-values.yaml"),
    ("handoff-candidates", "owner-aligned/extra-virtualservice.yaml"),
])
def test_unlisted_additional_yaml_files_fail_closed(tmp_path, area, extra):
    root = align_synthetic_copy(tmp_path)
    assert inspect(root)["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
    path = root / area / extra
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("apiVersion: v1\nkind: ConfigMap\n", encoding="utf-8")
    out = inspect(root)
    assert out["status"] == "INVALID_SOURCE", (area, extra, out)
    assert out["activation_authorized"] is False
    assert out["g5_go"] is False


@pytest.mark.parametrize("area", ["argocd", "networking", "handoff-candidates"])
def test_expected_yaml_filename_cannot_be_symlinked_outside_tree(
        tmp_path, area):
    root = align_synthetic_copy(tmp_path)
    filename = {
        "argocd": "backend-application.yaml",
        "networking": "virtualservice-proposal.yaml",
        "handoff-candidates": "backend-handoff-values.yaml",
    }[area]
    path = root / area / filename
    copy = tmp_path / f"original-{area}.yaml"
    copy.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.unlink()
    path.symlink_to(copy)
    out = inspect(root)
    assert out["status"] == "INVALID_SOURCE", (area, out)
    assert out["activation_authorized"] is False
    assert out["g5_go"] is False


def test_expected_inert_namespace_and_owner_snapshots_are_allowed(tmp_path):
    root = align_synthetic_copy(tmp_path)
    out = inspect(root)
    assert out["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
    assert out["activation_authorized"] is False
    assert out["official_pr96_combined_render_checked"] is False


def test_missing_source_is_invalid_not_complete(tmp_path):
    root = copy_candidate(tmp_path)
    (root / "networking/virtualservice-proposal.yaml").unlink()
    result = inspect(root)
    assert result["status"] == "INVALID_SOURCE"
    assert result["g5_go"] is False


def test_cli_on_real_proposal_has_expected_hold_exit2():
    run = subprocess.run([sys.executable, str(SCRIPT), "--root", str(ROOT)],
                         text=True, capture_output=True)
    assert run.returncode == 2, run.stderr
    data = json.loads(run.stdout)
    assert data["status"] == "HOLD_CANDIDATE_MIGRATION"
    assert data["activation_authorized"] is False

"""LBT-59: audit REAL inert #89 candidate against agreed backend/web names.

Reads only the proposal subtree and reports outstanding migration paths.
Does not mutate the candidates or claim #96/#38 merge/live G5 readiness.
In particular a passing standalone proposal Helm render is *not* an integrated
official PR96 Helm render.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ("backend", "web")
AGREED_INSTANCE = {"backend": "backend", "web": "web"}


# Only these review-only YAML paths belong to this audit.  The Namespace and
# owner-aligned snapshots are intentionally allowed but never Argo-registered.
# Extra manifests must not escape source review by living outside the fixed
# files individually opened below.
EXPECTED_YAML = {
    "argocd": {
        "backend-application.yaml", "web-application.yaml",
    },
    "networking": {
        "namespace-osaka-proposal.yaml",
        "networkpolicy-osaka-proposal.yaml",
        "virtualservice-proposal.yaml",
        "virtualservice-control-only-proposal.yaml",
    },
    "handoff-candidates": {
        "backend-handoff-values.yaml", "web-handoff-values.yaml",
        "owner-aligned/networkpolicy-owner-aligned.yaml",
        "owner-aligned/virtualservice-owner-aligned.yaml",
        "owner-aligned/virtualservice-control-only-owner-aligned.yaml",
    },
}


class _UniqueKeyLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys even when YAML is otherwise valid."""

    def construct_mapping(self, node, deep=False):
        if not isinstance(node, yaml.MappingNode):
            raise yaml.constructor.ConstructorError(
                None, None, "expected a YAML mapping", node.start_mark
            )
        self.flatten_mapping(node)
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                if key in mapping:
                    raise yaml.constructor.ConstructorError(
                        "while constructing a mapping", node.start_mark,
                        "duplicate YAML mapping key", key_node.start_mark
                    )
            except TypeError as exc:
                raise yaml.constructor.ConstructorError(
                    "while constructing a mapping", node.start_mark,
                    "unhashable YAML mapping key", key_node.start_mark
                ) from exc
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


def _documents(path):
    # Never follow a symlink outside the audited proposal tree.
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing or symlinked YAML source")
    docs = list(yaml.load_all(
        path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader
    ))
    if not docs or any(doc is None for doc in docs):
        raise ValueError("empty YAML document")
    return docs


def _load(path):
    docs = _documents(path)
    if len(docs) != 1:
        raise ValueError("exactly one YAML document required")
    return docs[0]


def _check_expected_files(root):
    for area, expected in EXPECTED_YAML.items():
        base = root / area
        if not base.is_dir() or base.is_symlink():
            raise ValueError("missing or symlinked audit directory")
        entries = list(base.rglob("*"))
        if any(entry.is_symlink() for entry in entries):
            raise ValueError("symlink in audited proposal directory")
        actual = {
            entry.relative_to(base).as_posix() for entry in entries
            if entry.is_file() and entry.suffix.lower() in {".yaml", ".yml"}
        }
        if actual != expected:
            raise ValueError("unexpected or missing YAML source in audit tree")


def _nested(doc, *keys):
    for k in keys:
        if not isinstance(doc, dict):
            return None
        doc = doc.get(k)
    return doc


def inspect(root):
    """Return a non-authorizing, list-of-paths result for REAL input YAML."""
    problems = []
    try:
        _check_expected_files(root)
        vals = {name: _load(root / "handoff-candidates" /
                            f"{name}-handoff-values.yaml") for name in COMPONENTS}
        apps = {name: _load(root / "argocd" /
                            f"{name}-application.yaml") for name in COMPONENTS}
        policy_docs = _documents(
            root / "networking/networkpolicy-osaka-proposal.yaml"
        )
        virtualservices = [_load(root / "networking" / f) for f in (
            "virtualservice-proposal.yaml",
            "virtualservice-control-only-proposal.yaml",
        )]
    except (OSError, ValueError, yaml.YAMLError):
        return {
            "status": "INVALID_SOURCE",
            "activation_authorized": False,
            "g5_go": False,
            "actual_aws_checked": False,
            "mismatches": ["input.missing_or_invalid_yaml"],
        }

    # Reject malformed document structures before any nested field traversal.
    # Otherwise a list/null metadata or spec may cause TypeError/AttributeError
    # instead of a stable, non-authorizing INVALID_SOURCE decision.
    valid_shapes = (
        all(isinstance(v, dict) for v in vals.values())
        and all(
            isinstance(app, dict)
            and isinstance(app.get("metadata"), dict)
            and isinstance(app.get("spec"), dict)
            and isinstance(app["spec"].get("source"), dict)
            and isinstance(app["spec"]["source"].get("helm"), dict)
            for app in apps.values()
        )
        and all(
            isinstance(d, dict)
            and isinstance(d.get("metadata"), dict)
            and isinstance(d["metadata"].get("name"), str)
            and isinstance(d.get("spec"), dict)
            and isinstance(d["spec"].get("podSelector"), dict)
            and isinstance(d["spec"]["podSelector"].get("matchLabels"), dict)
            for d in policy_docs
        )
        and all(
            isinstance(vs, dict)
            and isinstance(vs.get("metadata"), dict)
            and isinstance(vs.get("spec"), dict)
            for vs in virtualservices
        )
    )
    if not valid_shapes:
        return {
            "status": "INVALID_SOURCE",
            "activation_authorized": False,
            "g5_go": False,
            "actual_aws_checked": False,
            "mismatches": ["input.invalid_document_structure"],
        }

    def check(path, actual, expected):
        if type(actual) is not type(expected) or actual != expected:
            problems.append(path)

    for name, values in vals.items():
        check(f"handoff.{name}.replicaCount",
              _nested(values, "replicaCount"), 0)
        check(f"handoff.{name}.serviceAccount.create",
              _nested(values, "serviceAccount", "create"),
              False if name == "backend" else True)
        check(f"handoff.{name}.serviceAccount.name",
              _nested(values, "serviceAccount", "name"), name)
        check(f"handoff.{name}.service.port",
              _nested(values, "service", "port"), 8080)
        check(f"handoff.{name}.service.targetPort",
              _nested(values, "service", "targetPort"), 8080)
        if name == "backend":
            check("handoff.backend.strategy", _nested(values, "strategy"),
                  {"type": "Recreate"})
            if "deploymentStrategy" in values:
                problems.append("handoff.backend.legacy_deploymentStrategy")
        else:
            if "strategy" in values or "deploymentStrategy" in values:
                problems.append("handoff.web.unreviewed_strategy")

        app = apps[name]
        # A ValueFiles-only inspection is insufficient: Argo/Helm may override
        # replicaCount, runtime roles or SA via parameters/valuesObject/values.
        # Review the entire inert Application input, not merely the YAML path.
        check(f"argo.{name}.kind", _nested(app, "kind"), "Application")
        check(f"argo.{name}.namespace",
              _nested(app, "metadata", "namespace"), "argocd")
        if _nested(app, "metadata", "finalizers") is not None:
            problems.append(f"argo.{name}.unreviewed_finalizers")
        if _nested(app, "spec", "sources") is not None:
            problems.append(f"argo.{name}.unexpected_multi_source")
        source = _nested(app, "spec", "source")
        if not isinstance(source, dict) or (
                set(source) - {"repoURL", "targetRevision", "path", "helm"}):
            problems.append(f"argo.{name}.unreviewed_source_fields")
        check(f"argo.{name}.repoURL",
              _nested(app, "spec", "source", "repoURL"),
              "git@github.com:ktcloud4-SL/labbit-gitops.git")
        check(f"argo.{name}.destination",
              _nested(app, "spec", "destination"),
              {"name": "REPLACE_WITH_APPROVED_OSAKA_ARGO_CLUSTER",
               "namespace": "labbit"})
        helm = _nested(app, "spec", "source", "helm")
        if not isinstance(helm, dict) or (
                set(helm) - {"valueFiles", "releaseName"}):
            problems.append(f"argo.{name}.helm.unreviewed_overrides")
        check(f"argo.{name}.name", _nested(app, "metadata", "name"), name)
        # These are isolated, no-activation Argo examples. Never require a
        # live destination, targetRevision=main, or any sync policy here.
        if _nested(app, "spec", "syncPolicy") is not None:
            problems.append(f"argo.{name}.syncPolicy.must_be_absent")
        check(f"argo.{name}.chart",
              _nested(app, "spec", "source", "path"), "charts/common-app")
        # Do not accept a correctly aligned handoff YAML when the inert Argo
        # example still points to the older values/ snapshot. The effective
        # Helm input, not just the audited file, must be the reviewed candidate.
        # This is still a placeholder revision and NOT an active Application.
        expected_values = (
            "../../environments/aws-osaka/proposals/"
            f"LBT-59-osaka-delivery/handoff-candidates/{name}-handoff-values.yaml"
        )
        check(f"argo.{name}.valueFiles",
              _nested(app, "spec", "source", "helm", "valueFiles"),
              [expected_values])
        release_name = _nested(app, "spec", "source", "helm", "releaseName")
        if release_name is not None and release_name != name:
            problems.append(f"argo.{name}.releaseName")
        if _nested(app, "spec", "source", "targetRevision") != (
                "REPLACE_WITH_APPROVED_SHA"):
            problems.append(f"argo.{name}.targetRevision.not_inert")

    expected_policies = {f"osaka-{name}-{direction}" for name in COMPONENTS
                         for direction in ("ingress", "egress")}
    actual_names = [_nested(d, "metadata", "name") for d in policy_docs]
    if len(policy_docs) != 4 or len(set(actual_names)) != 4 or set(actual_names) != expected_policies:
        problems.append("networkpolicy.names_or_count")
    for d in policy_docs:
        n = _nested(d, "metadata", "name")
        if n not in expected_policies:
            continue
        name = "backend" if n.startswith("osaka-backend") else "web"
        check(f"networkpolicy.{n}.apiVersion",
              _nested(d, "apiVersion"), "networking.k8s.io/v1")
        check(f"networkpolicy.{n}.kind", _nested(d, "kind"), "NetworkPolicy")
        if "finalizers" in d["metadata"]:
            problems.append(f"networkpolicy.{n}.unreviewed_finalizers")
        expected_selector = {
            "matchLabels": {"app.kubernetes.io/name": "common-app",
                            "app.kubernetes.io/instance": AGREED_INSTANCE[name]}
        }
        check(f"networkpolicy.{n}.podSelector.shape",
              _nested(d, "spec", "podSelector"), expected_selector)
        allowed_spec_fields = ({"podSelector", "policyTypes", "ingress"}
                               if n.endswith("-ingress")
                               else {"podSelector", "policyTypes", "egress"})
        if set(d["spec"]) - allowed_spec_fields:
            problems.append(f"networkpolicy.{n}.unexpected_spec_fields")
        check(f"networkpolicy.{n}.podSelector.instance",
              _nested(d, "spec", "podSelector", "matchLabels",
                      "app.kubernetes.io/instance"), AGREED_INSTANCE[name])
        check(f"networkpolicy.{n}.namespace",
              _nested(d, "metadata", "namespace"), "labbit")
        # The agreed Release.Name must be the only workload selector.
        # A partial/empty selector could silently select other workloads.
        check(f"networkpolicy.{n}.podSelector.labels",
              _nested(d, "spec", "podSelector", "matchLabels"),
              {"app.kubernetes.io/name": "common-app",
               "app.kubernetes.io/instance": AGREED_INSTANCE[name]})
        direction = "Ingress" if n.endswith("-ingress") else "Egress"
        check(f"networkpolicy.{n}.policyTypes",
              _nested(d, "spec", "policyTypes"), [direction])
        if direction == "Ingress":
            expected_ingress = [{
                "from": [{
                    "namespaceSelector": {"matchLabels":
                        {"kubernetes.io/metadata.name": "istio-system"}},
                    "podSelector": {"matchLabels": {"istio": "ingressgateway"}},
                }],
                "ports": [{"protocol": "TCP", "port": 8080}],
            }]
            check(f"networkpolicy.{n}.ingress_contract",
                  _nested(d, "spec", "ingress"), expected_ingress)
            if "egress" in d.get("spec", {}):
                problems.append(f"networkpolicy.{n}.unreviewed_egress")
        else:
            expected_egress = [
                {"to": [{
                    "namespaceSelector": {"matchLabels":
                        {"kubernetes.io/metadata.name": "kube-system"}},
                    "podSelector": {"matchLabels": {"k8s-app": "kube-dns"}},
                }], "ports": [
                    {"protocol": "UDP", "port": 53},
                    {"protocol": "TCP", "port": 53},
                ]},
                {"to": [{
                    "namespaceSelector": {"matchLabels":
                        {"kubernetes.io/metadata.name": "istio-system"}},
                    "podSelector": {"matchLabels": {"app": "istiod"}},
                }], "ports": [{"protocol": "TCP", "port": 15012}]},
            ]
            check(f"networkpolicy.{n}.egress_contract",
                  _nested(d, "spec", "egress"), expected_egress)
            if "ingress" in d.get("spec", {}):
                problems.append(f"networkpolicy.{n}.unreviewed_ingress")

    for i, vs in enumerate(virtualservices):
        check(f"virtualservice.{i}.apiVersion",
              _nested(vs, "apiVersion"), "networking.istio.io/v1beta1")
        check(f"virtualservice.{i}.kind", _nested(vs, "kind"), "VirtualService")
        check(f"virtualservice.{i}.namespace",
              _nested(vs, "metadata", "namespace"), "istio-system")
        check(f"virtualservice.{i}.name", _nested(vs, "metadata", "name"),
              ("osaka-labbit-route-proposal" if i == 0
               else "osaka-control-only-route-proposal"))
        if "finalizers" in vs["metadata"]:
            problems.append(f"virtualservice.{i}.unreviewed_finalizers")
        if set(vs["spec"]) - {"hosts", "gateways", "http"}:
            problems.append(f"virtualservice.{i}.unexpected_spec_fields")
        routes = _nested(vs, "spec", "http")
        if not isinstance(routes, list):
            problems.append(f"virtualservice.{i}.routes")
            continue
        all_hosts = []
        for route in routes:
            destinations = route.get("route") if isinstance(route, dict) else None
            if destinations is None:
                continue  # explicit deny response is not a destination
            if not isinstance(destinations, list):
                problems.append(f"virtualservice.{i}.destinations")
                continue
            for destination in destinations:
                host = _nested(destination, "destination", "host")
                port = _nested(destination, "destination", "port", "number")
                all_hosts.append(host)
                if host not in ("backend.labbit.svc.cluster.local",
                                "web.labbit.svc.cluster.local") or port != 8080:
                    problems.append(f"virtualservice.{i}.route_destinations")
        if not all_hosts:
            problems.append(f"virtualservice.{i}.missing_backend_or_web_route")
        # Host membership alone is insufficient: Web could accidentally receive
        # /api or catch-all could precede protected Control GET, yet both hosts
        # and port 8080 would appear individually valid. Compare exact ordered
        # routing contracts, including method and final 503 denial.
        backend_dest = {"host": "backend.labbit.svc.cluster.local",
                        "port": {"number": 8080}}
        web_dest = {"host": "web.labbit.svc.cluster.local",
                    "port": {"number": 8080}}
        if i == 0:
            expected_http = [
                {"name": n, "match": [{"uri": {"prefix": prefix}}],
                 "route": [{"destination": dest}]}
                for n, prefix, dest in (
                    ("backend-api", "/api/v1", backend_dest),
                    ("backend-connector", "/connector/v1", backend_dest),
                    ("backend-realtime", "/realtime/v1", backend_dest),
                    ("frontend-web", "/", web_dest),
                )
            ]
            expected_annotations = {"labbit.io/dr-status":
                                    "proposal-not-deployable"}
        else:
            expected_http = [
                {"name": "recovery-connector-control-only",
                 "match": [{"uri": {"exact": "/connector/v1/control"},
                            "method": {"exact": "GET"}}],
                 "route": [{"destination": backend_dest}]},
                {"name": "recovery-deny-other-traffic",
                 "match": [{"uri": {"prefix": "/"}}],
                 "directResponse": {"status": 503}},
            ]
            expected_annotations = {
                "labbit.io/dr-status": "proposal-not-deployable",
                "labbit.io/dr-phase": "control-only-draft",
            }
        check(f"virtualservice.{i}.http_contract", routes, expected_http)
        check(f"virtualservice.{i}.hosts",
              _nested(vs, "spec", "hosts"), ["labbit.jinnythecloud.cloud"])
        check(f"virtualservice.{i}.inert_annotations",
              _nested(vs, "metadata", "annotations"), expected_annotations)
        # These must remain proposal-only; no operational Gateway reference.
        gateways = _nested(vs, "spec", "gateways")
        if gateways != ["REPLACE_WITH_APPROVED_OSAKA_GATEWAY"]:
            problems.append(f"virtualservice.{i}.non_inert_gateway")

    return {
        "status": ("HOLD_CANDIDATE_MIGRATION" if problems
                   else "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"),
        "target_owner_contract": "Infra-Backend-SA-PodIdentity-SPC-Namespace; GitOps-Web-SA; Chart-strategy",
        "activation_authorized": False,
        "g5_go": False,
        "actual_aws_checked": False,
        "official_pr96_combined_render_checked": False,
        "mismatches": sorted(set(problems)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    result = inspect(args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["status"] == "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"
                     else 2 if result["status"] == "HOLD_CANDIDATE_MIGRATION" else 1)


if __name__ == "__main__":
    main()

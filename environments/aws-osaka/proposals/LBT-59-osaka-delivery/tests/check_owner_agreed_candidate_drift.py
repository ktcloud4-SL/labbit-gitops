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


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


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
        vals = {name: _load(root / "handoff-candidates" /
                            f"{name}-handoff-values.yaml") for name in COMPONENTS}
        apps = {name: _load(root / "argocd" /
                            f"{name}-application.yaml") for name in COMPONENTS}
        policy_docs = [
            d for d in yaml.safe_load_all(
                (root / "networking/networkpolicy-osaka-proposal.yaml")
                .read_text(encoding="utf-8")) if d is not None
        ]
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

    def check(path, actual, expected):
        if type(actual) is not type(expected) or actual != expected:
            problems.append(path)

    for name, values in vals.items():
        check(f"handoff.{name}.replicaCount",
              _nested(values, "replicaCount"), 0)
        check(f"handoff.{name}.serviceAccount.create",
              _nested(values, "serviceAccount", "create"), True)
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
        if not str(_nested(app, "spec", "source", "targetRevision") or "").startswith(
                "REPLACE_WITH_"):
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
        check(f"networkpolicy.{n}.podSelector.instance",
              _nested(d, "spec", "podSelector", "matchLabels",
                      "app.kubernetes.io/instance"), AGREED_INSTANCE[name])
        check(f"networkpolicy.{n}.namespace",
              _nested(d, "metadata", "namespace"), "labbit")

    for i, vs in enumerate(virtualservices):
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
        # These must remain proposal-only; no operational Gateway reference.
        gateways = _nested(vs, "spec", "gateways")
        if gateways != ["REPLACE_WITH_APPROVED_OSAKA_GATEWAY"]:
            problems.append(f"virtualservice.{i}.non_inert_gateway")

    return {
        "status": ("HOLD_CANDIDATE_MIGRATION" if problems
                   else "CANDIDATE_SOURCE_CONSISTENT_NOT_DEPLOY_APPROVED"),
        "target_owner_contract": "GitOps-SA-backend/web; Infra-SPC-Namespace; Chart-strategy",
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

"""Offline LBT-59 cross-PR review: official #96 source + Helm output.

Read a separately checked-out, SHA-pinned PR #96 tree, not the local #89
common-app Chart. Never calls AWS/Kubernetes/Argo or obtains secrets. Passing
means only that the source, local Helm renders and #89 network handoff agree.
It never authorizes Osaka Activation, G5, Single Writer, or a real DR Drill.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml

from verify_owner_aligned_render import check_files
from check_owner_agreed_candidate_drift import _documents


OWNER_GIT_URL = "git@github.com:ktcloud4-SL/labbit-gitops.git"
SOURCE_CHART = "charts/common-app"
OWNER_COMPONENTS = ("backend", "web")
REQUIRED_GATEWAY_SENTINEL = "REPLACE_WITH_APPROVED_OSAKA_GATEWAY"


def parse_single(path: Path) -> dict:
    # Reject symlinks, duplicate YAML keys and empty documents before checking
    # the pinned owner's contract. A second document must never be ignored.
    docs = _documents(path)
    assert len(docs) == 1 and isinstance(docs[0], dict), (
        f"Expected exactly one YAML object: {path}"
    )
    return docs[0]



def verify_official_product_images(owner: Path) -> None:
    """Ensure the pinned G5 candidate has one source-level Product revision.

    This compares declared tags, NOT image digests, GHCR availability, live
    Pod images, DB schema compatibility, or an approved Product freeze.
    A deliberate region-specific revision requires an explicit new review.
    """
    image_refs = {}
    for name in OWNER_COMPONENTS:
        expected_repo = f"ghcr.io/ktcloud4-sl/{name}"
        for region in ("aws-seoul", "aws-osaka"):
            path = owner / f"environments/{region}/apps/{name}-values.yaml"
            values = parse_single(path)
            image = values.get("image")
            assert isinstance(image, dict), f"{region}/{name}: image missing"
            assert image.get("repository") == expected_repo, (
                f"{region}/{name}: unexpected image repository"
            )
            tag = image.get("tag")
            assert isinstance(tag, str) and re.fullmatch(r"sha-[0-9a-f]{7,40}", tag), (
                f"{region}/{name}: tag must be a pinned SHA-like revision"
            )
            image_refs[(region, name)] = f"{expected_repo}:{tag}"
        assert image_refs[("aws-seoul", name)] == image_refs[("aws-osaka", name)], (
            f"{name}: Seoul/Osaka Product image revision drift"
        )

    migration = parse_single(
        owner / "environments/aws-seoul/apps/migration-job.yaml"
    )
    assert migration.get("apiVersion") == "batch/v1"
    assert migration.get("kind") == "Job"
    assert migration.get("metadata", {}).get("name") == "labbit-db-migration"
    assert migration.get("metadata", {}).get("namespace") == "labbit"
    pod = migration.get("spec", {}).get("template", {}).get("spec", {})
    assert pod.get("serviceAccountName") == "backend", (
        "Migration Job service account drift"
    )
    containers = pod.get("containers")
    assert isinstance(containers, list) and len(containers) == 1, (
        "Migration Job containers changed"
    )
    assert containers[0].get("name") == "migrate"
    assert containers[0].get("image") == image_refs[("aws-seoul", "backend")], (
        "Migration Job must use the selected Seoul Backend image"
    )

def verify_official_networking(owner: Path) -> None:
    """Check the actual #96 networking child Application, Gateway and VS.

    A matching source tree is not live Argo registration, DNS or Gateway
    admission. Reject unreviewed resources rather than silently accepting
    a broad policy, external route or extra GitOps SecretProviderClass.
    """
    app = parse_single(owner / "apps/aws-osaka/networking.yaml")
    assert app.get("apiVersion") == "argoproj.io/v1alpha1"
    assert app.get("kind") == "Application"
    assert app.get("metadata") == {
        "name": "networking", "namespace": "argocd",
        "finalizers": ["resources-finalizer.argocd.argoproj.io"],
    }, "Osaka networking Application metadata drifted"
    assert app.get("spec") == {
        "project": "default",
        "source": {
            "repoURL": OWNER_GIT_URL, "targetRevision": "main",
            "path": "environments/aws-osaka/networking",
        },
        "destination": {
            "server": "https://kubernetes.default.svc",
            "namespace": "istio-system",
        },
        "syncPolicy": {"syncOptions": ["ServerSideApply=true"]},
    }, "Osaka networking Application source/sync/namespace changed"

    folder = owner / "environments/aws-osaka/networking"
    actual = {p.name for p in folder.iterdir() if p.is_file() or p.is_symlink()}
    assert actual == {"gateway.yaml", "virtualservice.yaml"}, (
        "Osaka networking has unreviewed resource, symlink or policy"
    )
    gateway = parse_single(folder / "gateway.yaml")
    assert gateway == {
        "apiVersion": "networking.istio.io/v1beta1",
        "kind": "Gateway",
        "metadata": {"name": "labbit-gateway", "namespace": "istio-system"},
        "spec": {
            "selector": {"istio": "ingressgateway"},
            "servers": [{
                "port": {"number": 80, "name": "http", "protocol": "HTTP"},
                "hosts": ["labbit.jinnythecloud.cloud"],
            }],
        },
    }, "Osaka Gateway scope/host/port drifted"

    def route(name, prefix, service):
        return {
            "name": name, "match": [{"uri": {"prefix": prefix}}],
            "route": [{"destination": {
                "host": f"{service}.labbit.svc.cluster.local",
                "port": {"number": 8080},
            }}],
        }

    vs = parse_single(folder / "virtualservice.yaml")
    assert vs == {
        "apiVersion": "networking.istio.io/v1beta1",
        "kind": "VirtualService",
        "metadata": {
            "name": "labbit-virtualservice", "namespace": "istio-system",
        },
        "spec": {
            "hosts": ["labbit.jinnythecloud.cloud"],
            "gateways": ["labbit-gateway"],
            "http": [
                route("backend-api", "/api/v1", "backend"),
                route("backend-connector", "/connector/v1", "backend"),
                route("backend-realtime", "/realtime/v1", "backend"),
                route("frontend-web", "/", "web"),
            ],
        },
    }, "Osaka VirtualService routes, ordering or port drifted"


def verify_official_inputs(owner: Path) -> None:
    """Verify the Argo->Helm values contract in the pinned #96 source tree."""
    owner = owner.resolve()
    assert (owner / SOURCE_CHART / "Chart.yaml").is_file(), (
        "PR96 chart missing"
    )
    root = parse_single(owner / "bootstrap/root-app-aws-osaka.yaml")
    assert root.get("kind") == "Application"
    assert root.get("metadata", {}).get("name") == "root-app-osaka"
    assert root.get("metadata", {}).get("namespace") == "argocd"
    assert root.get("apiVersion") == "argoproj.io/v1alpha1"
    spec = root["spec"]
    assert set(spec) == {"project", "sources", "destination", "syncPolicy"}, (
        "Osaka Root contains unreviewed application spec fields"
    )
    assert spec["project"] == "default"
    assert spec["destination"] == {
        "server": "https://kubernetes.default.svc", "namespace": "argocd"
    }
    assert spec["syncPolicy"] == {"syncOptions": ["CreateNamespace=true"]}, (
        "Osaka Root sync options changed; owner review required"
    )
    assert "automated" not in spec.get("syncPolicy", {}), (
        "Osaka Root unexpectedly auto-syncs"
    )
    assert len(spec.get("sources", [])) == 1, "Osaka Root sources not reviewed"
    source = spec["sources"][0]
    assert set(source) == {"repoURL", "targetRevision", "path", "directory"}, (
        "Osaka Root source contains unreviewed renderer or Helm inputs"
    )
    assert source.get("repoURL") == OWNER_GIT_URL
    assert source.get("targetRevision") == "main"
    assert source.get("path") == "apps/aws-osaka"
    assert source.get("directory") == {"recurse": True}

    chart = (owner / SOURCE_CHART / "templates/deployment.yaml").read_text(
        encoding="utf-8"
    )
    assert "{{- with .Values.strategy }}" in chart, (
        "PR96 optional Recreate template not present"
    )
    for name in OWNER_COMPONENTS:
        app = parse_single(owner / f"apps/aws-osaka/{name}.yaml")
        assert app.get("kind") == "Application"
        assert app.get("metadata", {}).get("name") == name
        assert app.get("metadata", {}).get("namespace") == "argocd"
        assert app.get("apiVersion") == "argoproj.io/v1alpha1"
        app_spec = app["spec"]
        assert set(app_spec) == {
            "project", "source", "destination", "syncPolicy"
        }, f"{name}: unreviewed Argo spec inputs"
        assert app_spec["project"] == "default"
        assert app_spec["syncPolicy"] == {
            "syncOptions": ["ServerSideApply=true"]
        }, f"{name}: unreviewed sync options"
        assert "automated" not in app_spec.get("syncPolicy", {}), (
            f"{name} unexpectedly auto-syncs"
        )
        assert app_spec["destination"] == {
            "server": "https://kubernetes.default.svc", "namespace": "labbit"
        }
        src = app_spec["source"]
        assert set(src) == {"repoURL", "targetRevision", "path", "helm"}, (
            f"{name}: unreviewed source renderer/parameters"
        )
        assert src["repoURL"] == OWNER_GIT_URL
        assert src["targetRevision"] == "main"
        assert src["path"] == SOURCE_CHART
        helm = src["helm"]
        assert isinstance(helm, dict) and set(helm) <= {
            "releaseName", "valueFiles"
        }, f"{name}: unreviewed Helm overrides"
        assert helm.get("releaseName", name) == name
        path = f"../../environments/aws-osaka/apps/{name}-values.yaml"
        assert helm["valueFiles"] == [path]
        resolved = (owner / SOURCE_CHART / path).resolve()
        assert resolved.is_relative_to(owner)
        assert resolved == (owner / f"environments/aws-osaka/apps/{name}-values.yaml").resolve()
        values = parse_single(resolved)
        assert type(values.get("replicaCount")) is int and values["replicaCount"] == 0
        assert values.get("serviceAccount") == {"create": True, "name": name}
        assert values.get("service") == {
            "type": "ClusterIP", "port": 8080, "targetPort": 8080
        }
        assert values.get("imagePullSecrets") == [{"name": "ghcr-secret"}]
        assert values.get("podSecurityContext", {}).get("runAsNonRoot") is True
        assert values.get("securityContext", {}).get("allowPrivilegeEscalation") is False
        assert values.get("securityContext", {}).get("capabilities", {}).get("drop") == ["ALL"]
        if name == "backend":
            assert values.get("metrics", {}).get("enabled") is True
            assert values.get("metrics", {}).get(
                "serviceMonitor", {}).get("enabled") is False, (
                "Unexpected ServiceMonitor in Osaka standby"
            )
            assert values.get("metrics", {}).get("port") == 9090
            assert values.get("strategy") == {"type": "Recreate"}
            assert "deploymentStrategy" not in values
            assert values.get("secretFileMounts") == [{
                "name": "db-dsn-volume",
                "mountPath": "/var/secrets/labbit",
                "readOnly": True,
                "csi": {
                    "driver": "secrets-store.csi.k8s.io",
                    "readOnly": True,
                    "volumeAttributes": {
                        "secretProviderClass": "labbit-db-secret-provider"
                    },
                },
            }]
            env = {e["name"]: e.get("value") for e in values["env"]}
            assert len(values["env"]) == len(env), "duplicate Backend env"
            assert env["LABBIT_RUNTIME_ROLES"] == "api,realtime"
            assert env["LABBIT_DATABASE_DSN_FILE"] == "/var/secrets/labbit/db-dsn"
            assert env["OTEL_TRACES_EXPORTER"] == "none"
        else:
            assert "strategy" not in values and "deploymentStrategy" not in values

    # 2026-11-03 confirmed owner: Infra owns the SecretProviderClass.
    # Reject a stale GitOps-owned SPC; old pinned PR96 had one, current e85f0755
    # deliberately removed it. Never treat its absence as missing CSI wiring.
    spc = owner / "environments/aws-osaka/apps/secret-provider-class.yaml"
    assert not spc.exists() and not spc.is_symlink(), (
        "duplicate GitOps SecretProviderClass is forbidden: Infra owns SPC"
    )
    verify_official_product_images(owner)
    verify_official_networking(owner)


def verify_official_render(owner: Path, backend_render: Path, web_render: Path) -> None:
    """Check the owner values against rendered strategy, SA, CSI and zero replicas."""
    from verify_owner_aligned_render import docs

    for name, path in (("backend", backend_render), ("web", web_render)):
        # Parse the actual Helm output strictly, including duplicate keys.
        # A known Service/Deployment contract does not exclude hidden Jobs,
        # privileged workloads, extra ServiceAccounts or additional objects.
        items = _documents(path)
        assert all(isinstance(d, dict) and isinstance(d.get("metadata"), dict)
                   for d in items), f"{name}: malformed rendered resource"
        expected = {
            ("apps/v1", "Deployment", name),
            ("v1", "ServiceAccount", name),
            ("v1", "Service", name),
        }
        if name == "backend":
            expected.add(("v1", "Service", "backend-metrics"))
        observed = [
            (d.get("apiVersion"), d.get("kind"), d["metadata"].get("name"))
            for d in items
        ]
        assert len(items) == len(expected) and set(observed) == expected, (
            f"{name}: unreviewed, duplicated or missing Helm resource: "
            f"{observed}"
        )
        assert all(d["metadata"].get("namespace") in (None, "labbit")
                   for d in items), f"{name}: resource escaped labbit namespace"
        sa = [d for d in items if d.get("kind") == "ServiceAccount"]
        assert len(sa) == 1 and sa[0]["metadata"]["name"] == name, (
            f"{name}: expected exactly one matching owner-chart ServiceAccount"
        )
        # GitOps is the confirmed SA creator; Infra owns Namespace, SPC and
        # Pod Identity association. Static render is not live IAM verification.
        deployment = [d for d in items if d.get("kind") == "Deployment"]
        services = [d.get("metadata", {}).get("name") for d in items
                    if d.get("kind") == "Service"]
        assert len(deployment) == 1
        assert sorted(services) == (["backend", "backend-metrics"]
                                    if name == "backend" else ["web"]), (
            f"{name}: unexpected extra or missing official Service: {services}"
        )
        spec = deployment[0]["spec"]
        assert spec.get("replicas") == 0
        assert spec["template"]["spec"]["serviceAccountName"] == name
        if name == "backend":
            assert spec.get("strategy") == {"type": "Recreate"}
            pod = spec["template"]["spec"]
            volumes = pod.get("volumes", [])
            assert len([v for v in volumes
                        if v.get("csi", {}).get("volumeAttributes", {}).get(
                            "secretProviderClass") == "labbit-db-secret-provider"]) == 1
            containers = pod["containers"]
            assert len(containers) == 1
            assert {"name": "db-dsn-volume", "mountPath": "/var/secrets/labbit",
                    "readOnly": True} in containers[0]["volumeMounts"]
        else:
            assert "strategy" not in spec, "Web should keep default RollingUpdate"
    # Reuse independent #89 NetworkPolicy/VS checks on these ACTUAL #96
    # owner Chart/values renders, rather than #89's local Helm Chart.
    check_files(backend_render, web_render)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--owner-tree", type=Path, required=True)
    p.add_argument("--backend-render", type=Path, required=True)
    p.add_argument("--web-render", type=Path, required=True)
    args = p.parse_args()
    verify_official_inputs(args.owner_tree)
    verify_official_render(args.owner_tree, args.backend_render, args.web_render)
    print(json.dumps({
        "status": "PINNED_PR96_SOURCE_HELM_NETWORK_PARITY_ONLY",
        "g5_go": False, "activation_authorized": False,
        "aws_or_drill_executed": False, "infra_pr38_integrated": False,
        "unresolved": [
            "Infra PR38 PodIdentity/SA trust and namespace runtime unverified",
            "Infra-owned SPC existence/mount and CSI runtime unverified",
            "RDS5432 Egress, live CNI, approved Gateway/TLS/DNS",
            "Fencing/Single Writer, G4/G5 owner approval and drill evidence"
        ],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Offline synthetic negative tests for the pinned PR #96 input/render gate."""
from copy import deepcopy

import pytest
import yaml

from verify_owner96_source_and_render import (
    verify_official_inputs, verify_official_render,
)
from test_owner_aligned_render import fake_render, backend_metrics_service


def write_yaml(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def fixture(tmp_path):
    root = tmp_path / "owner"
    chart = root / "charts/common-app"
    chart.joinpath("templates").mkdir(parents=True)
    write_yaml(chart / "Chart.yaml", {"apiVersion": "v2", "name": "common-app",
                                      "version": "0.1.0"})
    (chart / "templates/deployment.yaml").write_text(
        "{{- with .Values.strategy }}\nstrategy:\n{{- end }}", encoding="utf-8"
    )
    write_yaml(root / "bootstrap/root-app-aws-osaka.yaml", {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application", "metadata": {"name": "root-app-osaka", "namespace": "argocd"},
        "spec": {
            "project": "default",
            "destination": {"server": "https://kubernetes.default.svc",
                            "namespace": "argocd"},
            "sources": [{"repoURL": "git@github.com:ktcloud4-SL/labbit-gitops.git",
                         "targetRevision": "main", "path": "apps/aws-osaka",
                         "directory": {"recurse": True}}],
            "syncPolicy": {"syncOptions": ["CreateNamespace=true"]},
        },
    })
    for name in ("backend", "web"):
        write_yaml(root / f"apps/aws-osaka/{name}.yaml", {
            "apiVersion": "argoproj.io/v1alpha1",
            "kind": "Application",
            "metadata": {"name": name, "namespace": "argocd"},
            "spec": {
                "project": "default",
                "source": {"repoURL": "git@github.com:ktcloud4-SL/labbit-gitops.git",
                           "targetRevision": "main", "path": "charts/common-app",
                           "helm": {"valueFiles": [
                               f"../../environments/aws-osaka/apps/{name}-values.yaml"
                           ]}},
                "destination": {"server": "https://kubernetes.default.svc",
                                "namespace": "labbit"},
                "syncPolicy": {"syncOptions": ["ServerSideApply=true"]},
            },
        })
        values = {
            "replicaCount": 0,
            "serviceAccount": {"create": True, "name": name},
            "service": {"type": "ClusterIP", "port": 8080, "targetPort": 8080},
            "imagePullSecrets": [{"name": "ghcr-secret"}],
            "podSecurityContext": {"runAsNonRoot": True},
            "securityContext": {"allowPrivilegeEscalation": False,
                                "capabilities": {"drop": ["ALL"]}},
        }
        if name == "backend":
            values["metrics"] = {"enabled": True, "port": 9090,
                                 "serviceMonitor": {"enabled": False}}
            values["strategy"] = {"type": "Recreate"}
            values["secretFileMounts"] = [{
                "name": "db-dsn-volume",
                "mountPath": "/var/secrets/labbit",
                "readOnly": True,
                "csi": {"driver": "secrets-store.csi.k8s.io",
                        "readOnly": True,
                        "volumeAttributes": {
                            "secretProviderClass": "labbit-db-secret-provider"}},
            }]
            values["env"] = [
                {"name": "LABBIT_RUNTIME_ROLES", "value": "api,realtime"},
                {"name": "LABBIT_DATABASE_DSN_FILE",
                 "value": "/var/secrets/labbit/db-dsn"},
                {"name": "OTEL_TRACES_EXPORTER", "value": "none"},
            ]
        values["image"] = {"repository": f"ghcr.io/ktcloud4-sl/{name}",
                           "tag": "sha-1234567"}
        write_yaml(root / f"environments/aws-osaka/apps/{name}-values.yaml", values)
        write_yaml(root / f"environments/aws-seoul/apps/{name}-values.yaml", values)
    write_yaml(root / "environments/aws-seoul/apps/migration-job.yaml", {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": "labbit-db-migration", "namespace": "labbit"},
        "spec": {"template": {"spec": {
            "serviceAccountName": "backend",
            "containers": [{"name": "migrate",
                            "image": "ghcr.io/ktcloud4-sl/backend:sha-1234567"}],
        }}},
    })
    # Latest official #96 has no GitOps SecretProviderClass; Infra owns it.
    write_yaml(root / "apps/aws-osaka/networking.yaml", {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application",
        "metadata": {
            "name": "networking", "namespace": "argocd",
            "finalizers": ["resources-finalizer.argocd.argoproj.io"],
        },
        "spec": {
            "project": "default",
            "source": {"repoURL": "git@github.com:ktcloud4-SL/labbit-gitops.git",
                       "targetRevision": "main", "path": "environments/aws-osaka/networking"},
            "destination": {"server": "https://kubernetes.default.svc",
                            "namespace": "istio-system"},
            "syncPolicy": {"syncOptions": ["ServerSideApply=true"]},
        },
    })
    write_yaml(root / "environments/aws-osaka/networking/gateway.yaml", {
        "apiVersion": "networking.istio.io/v1beta1",
        "kind": "Gateway",
        "metadata": {"name": "labbit-gateway", "namespace": "istio-system"},
        "spec": {"selector": {"istio": "ingressgateway"},
                 "servers": [{"port": {"number": 80, "name": "http", "protocol": "HTTP"},
                              "hosts": ["labbit.jinnythecloud.cloud"]}]},
    })
    write_yaml(root / "environments/aws-osaka/networking/virtualservice.yaml", {
        "apiVersion": "networking.istio.io/v1beta1",
        "kind": "VirtualService",
        "metadata": {"name": "labbit-virtualservice", "namespace": "istio-system"},
        "spec": {
            "hosts": ["labbit.jinnythecloud.cloud"], "gateways": ["labbit-gateway"],
            "http": [
                {"name": label, "match": [{"uri": {"prefix": prefix}}],
                 "route": [{"destination": {
                     "host": f"{service}.labbit.svc.cluster.local",
                     "port": {"number": 8080}}}]}
                for label, prefix, service in (
                    ("backend-api", "/api/v1", "backend"),
                    ("backend-connector", "/connector/v1", "backend"),
                    ("backend-realtime", "/realtime/v1", "backend"),
                    ("frontend-web", "/", "web"),
                )
            ],
        },
    })
    return root


def test_extra_gitops_network_resource_is_rejected(tmp_path):
    root = fixture(tmp_path)
    write_yaml(root / "environments/aws-osaka/networking/secret-provider-class.yaml", {
        "kind": "SecretProviderClass", "metadata": {
            "name": "labbit-db-secret-provider", "namespace": "labbit",
        },
    })
    with pytest.raises(AssertionError, match="unreviewed resource"):
        verify_official_inputs(root)


def test_extra_gitops_secret_provider_class_is_rejected(tmp_path):
    root = fixture(tmp_path)
    write_yaml(root / "environments/aws-osaka/apps/secret-provider-class.yaml", {
        "kind": "SecretProviderClass",
        "metadata": {"name": "labbit-db-secret-provider", "namespace": "labbit"},
    })
    with pytest.raises(AssertionError, match="duplicate GitOps SecretProviderClass"):
        verify_official_inputs(root)


def test_synthetic_owner96_inputs_only_source_not_activation(tmp_path):
    root = fixture(tmp_path)
    verify_official_inputs(root)


@pytest.mark.parametrize(("path", "mutation"), [
    ("bootstrap/root-app-aws-osaka.yaml",
     lambda x: x["spec"]["syncPolicy"].update({"automated": {"prune": True}})),
    ("apps/aws-osaka/backend.yaml",
     lambda x: x["spec"]["source"]["helm"].update({
         "valueFiles": ["../../environments/aws-seoul/apps/backend-values.yaml"]})),
    ("apps/aws-osaka/web.yaml",
     lambda x: x["spec"]["syncPolicy"].update({"automated": {}})),
    ("environments/aws-osaka/apps/backend-values.yaml",
     lambda x: x["serviceAccount"].update({"name": "osaka-backend"})),
    ("apps/aws-osaka/networking.yaml",
     lambda x: x["spec"]["source"].update({"path": "unapproved-networking"})),
    ("environments/aws-osaka/networking/virtualservice.yaml",
     lambda x: x["spec"]["http"][0]["route"][0]["destination"].update({
         "host": "osaka-backend.labbit.svc.cluster.local"})),
    ("environments/aws-osaka/networking/gateway.yaml",
     lambda x: x["spec"]["servers"][0].update({"hosts": ["*.unapproved.example"]})),
    ("environments/aws-osaka/apps/backend-values.yaml",
     lambda x: x.update({"replicaCount": 1})),
    ("environments/aws-osaka/apps/backend-values.yaml",
     lambda x: x.update({"strategy": {"type": "RollingUpdate"}})),
    ("environments/aws-osaka/apps/backend-values.yaml",
     lambda x: x["secretFileMounts"][0]["csi"]["volumeAttributes"].update({
         "secretProviderClass": "unreviewed"})),
    ("environments/aws-osaka/apps/web-values.yaml",
     lambda x: x.update({"strategy": {"type": "Recreate"}})),
 ])
def test_official_contract_source_drift_is_rejected(tmp_path, path, mutation):
    root = fixture(tmp_path)
    p = root / path
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    mutation(data)
    write_yaml(p, data)
    with pytest.raises(AssertionError):
        verify_official_inputs(root)



@pytest.mark.parametrize("case", [
    "backend_duplicate_replica",
    "web_duplicate_service_account",
    "backend_additional_document",
    "web_empty_document",
    "root_additional_document",
    "backend_values_symlink",
    "backend_helm_parameters",
    "backend_helm_values_object",
    "web_helm_file_parameters",
    "web_helm_inline_values",
    "backend_helm_pass_credentials",
    "web_source_plugin",
    "backend_source_directory",
    "backend_app_extra_spec",
    "root_extra_helm_source",
    "root_extra_spec",
    "root_sync_prune",
    "backend_sync_create_namespace",
])
def test_official_source_rejects_unreviewed_helm_and_yaml(tmp_path, case):
    """Valid pinned-style inputs with a hidden second source must fail closed.

    Only local synthetic files are modified. These tests never accept G5 GO.
    """
    root = fixture(tmp_path)
    verify_official_inputs(root)
    backend_v = root / "environments/aws-osaka/apps/backend-values.yaml"
    web_v = root / "environments/aws-osaka/apps/web-values.yaml"
    root_app = root / "bootstrap/root-app-aws-osaka.yaml"
    backend_app = root / "apps/aws-osaka/backend.yaml"
    web_app = root / "apps/aws-osaka/web.yaml"

    if case == "backend_duplicate_replica":
        backend_v.write_text(
            backend_v.read_text(encoding="utf-8") + "\nreplicaCount: 0\n",
            encoding="utf-8",
        )
    elif case == "web_duplicate_service_account":
        web_v.write_text(
            web_v.read_text(encoding="utf-8") +
            "\nserviceAccount:\n  create: true\n  name: web\n",
            encoding="utf-8",
        )
    elif case == "backend_additional_document":
        backend_v.write_text(
            backend_v.read_text(encoding="utf-8") + "\n---\nkind: ConfigMap\n",
            encoding="utf-8",
        )
    elif case == "web_empty_document":
        web_v.write_text(
            web_v.read_text(encoding="utf-8") + "\n---\n",
            encoding="utf-8",
        )
    elif case == "root_additional_document":
        root_app.write_text(
            root_app.read_text(encoding="utf-8") + "\n---\nkind: Application\n",
            encoding="utf-8",
        )
    elif case == "backend_values_symlink":
        source = tmp_path / "shadow-values.yaml"
        source.write_text(backend_v.read_text(encoding="utf-8"), encoding="utf-8")
        backend_v.unlink()
        backend_v.symlink_to(source)
    else:
        path = root_app if case.startswith("root_") else (
            web_app if case.startswith("web_") else backend_app
        )
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if case == "backend_helm_parameters":
            data["spec"]["source"]["helm"]["parameters"] = [
                {"name": "replicaCount", "value": "1"}
            ]
        elif case == "backend_helm_values_object":
            data["spec"]["source"]["helm"]["valuesObject"] = {"replicaCount": 1}
        elif case == "web_helm_file_parameters":
            data["spec"]["source"]["helm"]["fileParameters"] = [
                {"name": "replicaCount", "path": "/tmp/values"}
            ]
        elif case == "web_helm_inline_values":
            data["spec"]["source"]["helm"]["values"] = "replicaCount: 1"
        elif case == "backend_helm_pass_credentials":
            data["spec"]["source"]["helm"]["passCredentials"] = True
        elif case == "web_source_plugin":
            data["spec"]["source"]["plugin"] = {"name": "unreviewed"}
        elif case == "backend_source_directory":
            data["spec"]["source"]["directory"] = {"recurse": True}
        elif case == "backend_app_extra_spec":
            data["spec"]["ignoreDifferences"] = [{"group": "*", "kind": "*"}]
        elif case == "root_extra_helm_source":
            data["spec"]["sources"][0]["helm"] = {"values": "replicaCount: 1"}
        elif case == "root_extra_spec":
            data["spec"]["ignoreDifferences"] = [{"group": "*", "kind": "*"}]
        elif case == "root_sync_prune":
            data["spec"]["syncPolicy"]["syncOptions"].append("Prune=true")
        elif case == "backend_sync_create_namespace":
            data["spec"]["syncPolicy"]["syncOptions"].append("CreateNamespace=true")
        else:
            raise AssertionError(f"Unhandled test mutation: {case}")
        write_yaml(path, data)
    with pytest.raises((AssertionError, ValueError, yaml.YAMLError)):
        verify_official_inputs(root)


def fake_official_render(name):
    out = deepcopy(fake_render(name))
    pod = out[1]["spec"]["template"]["spec"] = {
        "serviceAccountName": name,
        "containers": [{"volumeMounts": []}],
    }
    # The pinned official #96 Chart has serviceAccount.create: true for both
    # components. Include it in synthetic renders so missing/extra SA checks
    # cannot accidentally pass against an unrealistic fixture.
    out.append({
        "apiVersion": "v1",
        "kind": "ServiceAccount",
        "metadata": {"name": name, "namespace": "labbit"},
    })
    if name == "backend":
        out.append(backend_metrics_service())
        out[1]["spec"]["strategy"] = {"type": "Recreate"}
        pod["volumes"] = [{
            "name": "db-dsn-volume",
            "csi": {"volumeAttributes": {
                "secretProviderClass": "labbit-db-secret-provider"}},
        }]
        pod["containers"][0]["volumeMounts"] = [{
            "name": "db-dsn-volume", "mountPath": "/var/secrets/labbit",
            "readOnly": True,
        }]
    # Synthetic test manifests must carry the real chart's apiVersions.
    for item in out:
        if item["kind"] == "Deployment":
            item["apiVersion"] = "apps/v1"
        elif item["kind"] == "Service":
            item["apiVersion"] = "v1"
    return out


def write_render(path, documents):
    path.write_text(yaml.safe_dump_all(documents, sort_keys=False),
                    encoding="utf-8")



@pytest.mark.parametrize(("component", "mutation"), [
    ("backend", "unexpected_job"),
    ("web", "unexpected_cronjob"),
    ("backend", "unexpected_configmap"),
    ("web", "unexpected_secret"),
    ("backend", "unexpected_deployment"),
    ("web", "unexpected_pod"),
    ("backend", "unexpected_rolebinding"),
    ("web", "unexpected_networkpolicy"),
    ("backend", "duplicate_sa"),
    ("web", "missing_sa"),
    ("backend", "wrong_sa_name"),
    ("web", "wrong_sa_namespace"),
    ("backend", "wrong_sa_api_version"),
    ("web", "extra_service"),
    ("backend", "duplicate_yaml_key"),
])
def test_official_helm_manifest_inventory_fails_closed(
        tmp_path, component, mutation):
    """Review-only render guard: no live Pod, ServiceAccount or DR execution."""
    root = fixture(tmp_path)
    backend, web = fake_official_render("backend"), fake_official_render("web")
    items = backend if component == "backend" else web
    sa = next(d for d in items if d.get("kind") == "ServiceAccount")
    if mutation.startswith("unexpected_"):
        kind = {
            "unexpected_job": "Job",
            "unexpected_cronjob": "CronJob",
            "unexpected_configmap": "ConfigMap",
            "unexpected_secret": "Secret",
            "unexpected_deployment": "Deployment",
            "unexpected_pod": "Pod",
            "unexpected_rolebinding": "RoleBinding",
            "unexpected_networkpolicy": "NetworkPolicy",
        }[mutation]
        items.append({
            "apiVersion": "v1", "kind": kind,
            "metadata": {"name": "unreviewed", "namespace": "labbit"},
        })
    elif mutation == "duplicate_sa":
        items.append(deepcopy(sa))
    elif mutation == "missing_sa":
        items.remove(sa)
    elif mutation == "wrong_sa_name":
        sa["metadata"]["name"] = "osaka-backend"
    elif mutation == "wrong_sa_namespace":
        sa["metadata"]["namespace"] = "default"
    elif mutation == "wrong_sa_api_version":
        sa["apiVersion"] = "other/v1"
    elif mutation == "extra_service":
        items.append({
            "apiVersion": "v1", "kind": "Service",
            "metadata": {"name": "unreviewed-service", "namespace": "labbit"},
        })
    b, w = tmp_path / "b.yaml", tmp_path / "w.yaml"
    write_render(b, backend)
    write_render(w, web)
    if mutation == "duplicate_yaml_key":
        with w.open("a", encoding="utf-8") as handle:
            # A valid second declaration of the *same* property would have
            # silently replaced the first under yaml.safe_load_all.
            handle.write("\n---\nkind: Service\nkind: Service\n")
    with pytest.raises((AssertionError, ValueError, yaml.YAMLError)):
        verify_official_render(root, b, w)


def test_valid_synthetic_official_render_matches_inert_network(tmp_path):
    root = fixture(tmp_path)
    b, w = tmp_path / "b.yaml", tmp_path / "w.yaml"
    write_render(b, fake_official_render("backend"))
    write_render(w, fake_official_render("web"))
    verify_official_render(root, b, w)


@pytest.mark.parametrize("drift", [
    "backend_strategy", "backend_sa", "backend_csi", "web_strategy",
    "web_release", "backend_scale", "backend_metrics_missing",
    "backend_metrics_port",
])
def test_official_render_drift_rejected(tmp_path, drift):
    root = fixture(tmp_path)
    backend, web = fake_official_render("backend"), fake_official_render("web")
    if drift == "backend_strategy":
        backend[1]["spec"]["strategy"] = {"type": "RollingUpdate"}
    elif drift == "backend_sa":
        backend[1]["spec"]["template"]["spec"]["serviceAccountName"] = "osaka-backend"
    elif drift == "backend_csi":
        backend[1]["spec"]["template"]["spec"]["volumes"][0]["csi"][
            "volumeAttributes"]["secretProviderClass"] = "missing"
    elif drift == "web_strategy":
        web[1]["spec"]["strategy"] = {"type": "Recreate"}
    elif drift == "web_release":
        web[0]["metadata"]["name"] = "osaka-web"
    elif drift == "backend_scale":
        backend[1]["spec"]["replicas"] = 1
    elif drift == "backend_metrics_missing":
        backend.pop()
    elif drift == "backend_metrics_port":
        backend[3]["spec"]["ports"][0]["port"] = 8080
    b, w = tmp_path / "b.yaml", tmp_path / "w.yaml"
    write_render(b, backend)
    write_render(w, web)
    with pytest.raises(AssertionError):
        verify_official_render(root, b, w)



@pytest.mark.parametrize("case", [
    "osaka_backend_stale", "seoul_backend_stale",
    "osaka_web_stale", "seoul_web_stale",
    "migration_stale", "osaka_backend_repo_drift",
    "seoul_web_tag_unpinned", "migration_sa_drift",
])
def test_product_image_or_migration_revision_drift_is_rejected(tmp_path, case):
    """Synthetic mutations must fail before anyone treats G5 product as frozen."""
    root = fixture(tmp_path)
    if case == "migration_stale" or case == "migration_sa_drift":
        path = root / "environments/aws-seoul/apps/migration-job.yaml"
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        pod = doc["spec"]["template"]["spec"]
        if case == "migration_stale":
            pod["containers"][0]["image"] = "ghcr.io/ktcloud4-sl/backend:sha-7654321"
        else:
            pod["serviceAccountName"] = "osaka-backend"
    else:
        region, component = case.split("_", 2)[:2]
        path = root / f"environments/aws-{region}/apps/{component}-values.yaml"
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if case == "osaka_backend_repo_drift":
            doc["image"]["repository"] = "ghcr.io/unreviewed/backend"
        elif case == "seoul_web_tag_unpinned":
            doc["image"]["tag"] = "latest"
        else:
            doc["image"]["tag"] = "sha-7654321"
    write_yaml(path, doc)
    with pytest.raises(AssertionError):
        verify_official_inputs(root)

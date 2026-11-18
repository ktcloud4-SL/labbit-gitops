"""Render the actual root/overlay and chart; no cloud or credential access."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[3]
AWS = ROOT / "environments/aws-seoul"
REPOSITORY = "git@github.com:ktcloud4-SL/labbit-gitops.git"


class KubernetesLoader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    """Kubernetes YAML treats the CRD enum value = as a scalar string."""


KubernetesLoader.add_constructor("tag:yaml.org,2002:value", lambda loader, node: loader.construct_scalar(node))


def render():
    return list(yaml.safe_load_all(subprocess.check_output(
        ["kubectl", "kustomize", str(AWS / "observability-gitops")], text=True)))


class GitOpsBootstrap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = render()
        cls.apps = [x for x in cls.resources if x["kind"] == "Application"]
        cls.kps = next(x for x in cls.apps if x["metadata"]["name"].endswith("kube-prometheus-stack"))

    def test_overlay_is_registered_by_a_child_app_inside_the_root_directory(self):
        # The root file is applied by hand, possibly from a stale checkout; it must only name apps/aws-seoul.
        root = yaml.safe_load((ROOT / "bootstrap/root-app-aws-seoul.yaml").read_text())
        self.assertEqual([s["path"] for s in root["spec"]["sources"]], ["apps/aws-seoul"])
        self.assertTrue(root["spec"]["sources"][0]["directory"]["recurse"])
        self.assertTrue(root["spec"]["syncPolicy"]["automated"]["selfHeal"])
        child = yaml.safe_load((ROOT / "apps/aws-seoul/observability.yaml").read_text())
        self.assertEqual((child["kind"], child["metadata"]["name"], child["metadata"]["namespace"]),
                         ("Application", "platform-observability", "argocd"))
        self.assertEqual(child["spec"]["source"], {
            "repoURL": REPOSITORY, "targetRevision": "main", "path": "environments/aws-seoul/observability-gitops"})
        self.assertEqual(child["spec"]["destination"],
                         {"server": "https://kubernetes.default.svc", "namespace": "argocd"})
        self.assertEqual(child["spec"]["syncPolicy"]["automated"], {"prune": True, "selfHeal": True})
        # Deleting the registration must never cascade into PVCs or the child Applications.
        self.assertNotIn("finalizers", child["metadata"])
        # It must not collide with the children it registers or with the other root children.
        names = {a["metadata"]["name"] for a in self.apps}
        self.assertNotIn(child["metadata"]["name"], names)
        others = [yaml.safe_load(f.read_text()) for f in sorted((ROOT / "apps/aws-seoul").glob("*.yaml"))
                  if f.name != "observability.yaml"]
        self.assertNotIn(child["metadata"]["name"], {o["metadata"]["name"] for o in others})

    def test_all_four_children_reconcile_main_using_registered_ssh_credentials(self):
        self.assertEqual(len(self.apps), 4)
        for app in self.apps:
            for source in app["spec"]["sources"][1:]:
                self.assertEqual(source["repoURL"], REPOSITORY)
                self.assertEqual(source["targetRevision"], "main")
            self.assertEqual(app["spec"]["syncPolicy"]["automated"], {"selfHeal": True, "prune": False})
            self.assertEqual(app["spec"]["syncPolicy"]["retry"]["limit"], 5)
            self.assertNotIn("finalizers", app["metadata"])
            self.assertIn("ServerSideDiff=true", app["metadata"]["annotations"]["argocd.argoproj.io/compare-options"])

    def test_namespace_and_storage_exist_before_children_and_are_not_auto_deleted(self):
        for kind in ["Namespace", "StorageClass"]:
            resource = next(x for x in self.resources if x["kind"] == kind)
            annotations = resource["metadata"]["annotations"]
            self.assertLess(int(annotations["argocd.argoproj.io/sync-wave"]), -10)
            self.assertIn("Delete=false", annotations["argocd.argoproj.io/sync-options"])
            self.assertIn("Prune=false", annotations["argocd.argoproj.io/sync-options"])
        sc = next(x for x in self.resources if x["kind"] == "StorageClass")
        self.assertEqual((sc["provisioner"], sc["reclaimPolicy"], sc["volumeBindingMode"]),
                         ("ebs.csi.aws.com", "Delete", "WaitForFirstConsumer"))

    def test_secret_is_pod_identity_file_only_without_kubernetes_secret_replication(self):
        self.assertNotIn("Secret", [x["kind"] for x in self.resources])
        spcs = [x for x in self.resources if x["kind"] == "SecretProviderClass"]
        self.assertEqual(sorted(x["metadata"]["name"] for x in spcs), ["alertmanager-slack", "grafana-admin"])
        for each in spcs:
            self.assertNotIn("secretObjects", each["spec"])
            self.assertEqual(each["spec"]["parameters"]["usePodIdentity"], "true")
        spc = next(x for x in spcs if x["metadata"]["name"] == "grafana-admin")
        objects = yaml.safe_load(spc["spec"]["parameters"]["objects"])
        self.assertEqual(objects[0]["objectName"], "labbit/seoul/grafana-admin")
        self.assertEqual(objects[0]["jmesPath"][0]["path"], '\"admin-password\"')
        grafana = self.kps["spec"]["sources"][0]["helm"]["valuesObject"]["grafana"]
        self.assertEqual(grafana["admin"]["existingSecret"], "")
        self.assertEqual(grafana["env"]["GF_SECURITY_ADMIN_PASSWORD"], "$__file{/etc/grafana/admin/admin-password}")
        self.assertNotIn("GF_SECURITY_ADMIN_PASSWORD__FILE", grafana["env"])
        self.assertTrue(grafana["extraVolumeMounts"][0]["readOnly"])

    def test_control_pods_free_observability_slots_and_do_not_disable_collectors(self):
        values = self.kps["spec"]["sources"][0]["helm"]["valuesObject"]
        self.assertEqual(values["kube-state-metrics"]["nodeSelector"], {"labbit.io/node-role": "service"})
        self.assertEqual(values["prometheusOperator"]["nodeSelector"], {"labbit.io/node-role": "platform"})
        self.assertEqual(values["prometheusOperator"]["strategy"], {"type": "Recreate"})
        self.assertEqual(values["prometheusOperator"]["admissionWebhooks"]["patch"]["nodeSelector"], {"labbit.io/node-role": "service"})
        self.assertNotIn("prometheus-node-exporter", values)
        self.assertNotIn("prometheus", values)

    def test_only_grafana_internal_route_is_managed_without_shared_ingress_changes(self):
        self.assertFalse({"Ingress", "Gateway", "NetworkPolicy"} & {x["kind"] for x in self.resources})
        routes = [x for x in self.resources if x["kind"] == "VirtualService"]
        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0]["spec"]["hosts"], ["grafana.jinnythecloud.cloud"])
        destination = routes[0]["spec"]["http"][0]["route"][0]["destination"]
        self.assertEqual(destination, {"host": "kube-prometheus-stack-grafana.observability.svc.cluster.local", "port": {"number": 80}})

    def test_backend_can_retry_until_monitoring_crds_exist(self):
        backend = yaml.safe_load((ROOT / "apps/aws-seoul/backend.yaml").read_text())
        self.assertIn("SkipDryRunOnMissingResource=true", backend["spec"]["syncPolicy"]["syncOptions"])
        self.assertEqual(backend["spec"]["syncPolicy"]["retry"]["limit"], 5)

    def test_alertmanager_slack_webhooks_are_csi_files_from_one_seoul_secret(self):
        spc = next(x for x in self.resources if x["kind"] == "SecretProviderClass" and
                   x["metadata"]["name"] == "alertmanager-slack")
        self.assertEqual(spc["metadata"]["namespace"], "observability")
        self.assertEqual(spc["spec"]["parameters"]["region"], "ap-northeast-2")
        objects = yaml.safe_load(spc["spec"]["parameters"]["objects"])
        self.assertEqual([o["objectName"] for o in objects], ["labbit/seoul/alertmanager-slack"])
        self.assertEqual(sorted(j["objectAlias"] for j in objects[0]["jmesPath"]), ["critical-url", "warning-url"])
        self.assertEqual(self.kps["spec"]["sources"][0]["helm"]["valueFiles"], [
            "$values/platform/02-observability/alerting/alertmanager-values.yaml",
            "$values/platform/02-observability/alerting/labbit-alerts-values.yaml",
            "$values/environments/aws-seoul/platform/kube-prometheus-stack-values.yaml",
        ])

    def test_real_helm_grafana_has_no_dangling_bootstrap_secret_reference(self):
        chart = os.environ.get("LABBIT_KPS_CHART")
        if not chart:
            self.fail("LABBIT_KPS_CHART must point to the pinned kube-prometheus-stack 91.8.0 chart")
        with tempfile.TemporaryDirectory() as directory:
            overrides = Path(directory) / "override.yaml"
            overrides.write_text(yaml.safe_dump(self.kps["spec"]["sources"][0]["helm"]["valuesObject"]))
            output = subprocess.check_output([
                "helm", "template", "kube-prometheus-stack", chart, "--namespace", "observability",
                "--kube-version", "1.36.0", "--include-crds", "-f",
                str(AWS / "platform/kube-prometheus-stack-values.yaml"), "-f", str(overrides),
            ], text=True, timeout=60)
            docs = list(yaml.load_all(output, Loader=KubernetesLoader))
        deployment = next(x for x in docs if x and x.get("kind") == "Deployment" and
                          x["metadata"]["name"] == "kube-prometheus-stack-grafana")
        pod = deployment["spec"]["template"]["spec"]
        self.assertEqual(pod["serviceAccountName"], "kube-prometheus-stack-grafana")
        self.assertEqual(next(v for v in pod["volumes"] if v["name"] == "grafana-admin")["csi"]["volumeAttributes"]["secretProviderClass"], "grafana-admin")
        for container in pod.get("initContainers", []):
            env = {v["name"]: v.get("value") for v in container.get("env", [])}
            if env.get("METHOD") == "WATCH":
                self.assertEqual(container.get("restartPolicy"), "Always", "A WATCH process must not block main-container startup")
                self.assertEqual(container["startupProbe"]["httpGet"]["path"], "/healthz")
                self.assertEqual(str(container["startupProbe"]["httpGet"]["port"]), env["HEALTH_PORT"])
        for container in pod["containers"] + pod.get("initContainers", []):
            for env in container.get("env", []):
                self.assertNotIn("secretKeyRef", env.get("valueFrom", {}), container["name"])
        self.assertFalse(any(x and x.get("kind") == "Secret" and
                            x["metadata"]["name"] == "kube-prometheus-stack-grafana" for x in docs))
        self.assertGreater(len([x for x in docs if x and x.get("kind") == "CustomResourceDefinition"]), 0)
        for suffix in ["operator", "kube-state-metrics"]:
            workload = next(x for x in docs if x and x.get("kind") == "Deployment" and x["metadata"]["name"].endswith(suffix))
            role = "platform" if suffix == "operator" else "service"
            pod_spec = workload["spec"]["template"]["spec"]
            self.assertEqual(pod_spec["nodeSelector"], {"labbit.io/node-role": role})
            affinity = pod_spec["affinity"]["podAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][0]
            exporter = next(x for x in docs if x and x.get("kind") == "DaemonSet" and x["metadata"]["name"].endswith("prometheus-node-exporter"))
            labels = exporter["spec"]["template"]["metadata"]["labels"]
            self.assertTrue(all(labels.get(k) == v for k, v in affinity["labelSelector"]["matchLabels"].items()))
            self.assertEqual(affinity["topologyKey"], "kubernetes.io/hostname")


if __name__ == "__main__":
    unittest.main()

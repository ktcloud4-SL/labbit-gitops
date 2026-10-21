"""Offline AWS observability contract checks. Never connects to Kubernetes/AWS.

Requires PyYAML and unpacked, pinned Helm charts in LABBIT_CHART_DIR.
Set LABBIT_VERIFY_BINARIES=1 for config-only checks using pre-pulled images.
"""

import copy
import json
import os
from pathlib import Path
import subprocess
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[3]
AWS = ROOT / "environments/aws-seoul"
VERSIONS = {
    "loki": "18.13.7",
    "tempo": "3.1.0",
    "alloy": "1.13.0",
    "kube-prometheus-stack": "91.8.0",
}
BUCKETS = {
    "loki": "labbit-seoul-loki-ktcloud4-sl",
    "tempo": "labbit-seoul-tempo-ktcloud4-sl",
}


def run(argv, **kwargs):
    return subprocess.check_output(argv, text=True, timeout=90, **kwargs)


def load(path):
    return yaml.safe_load(path.read_text())


def require_manual_application(app):
    spec = app["spec"]
    assert "automated" not in spec.get("syncPolicy", {}), "candidate must stay manual"
    assert not app["metadata"].get("finalizers"), "candidate must not cascade-delete"
    assert spec["destination"] == {
        "server": "https://kubernetes.default.svc",
        "namespace": "observability",
    }


def require_native_s3(config, bucket):
    s3 = config["common"]["storage"]["object_store"]["s3"]
    assert config["storage_config"]["use_thanos_objstore"] is True
    assert s3["bucket_name"] == bucket
    assert s3["native_aws_auth_enabled"] is True
    assert s3["insecure"] is False
    assert s3["region"] == "ap-northeast-2"
    assert not s3.get("access_key_id") and not s3.get("secret_access_key")


class AWSObservability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        chart_dir = os.environ.get("LABBIT_CHART_DIR")
        if not chart_dir:
            raise RuntimeError("Set LABBIT_CHART_DIR to the unpacked pinned charts directory")
        cls.chart_dir = Path(chart_dir)
        cls.documents = {}
        for chart, version in VERSIONS.items():
            metadata = load(cls.chart_dir / chart / "Chart.yaml")
            if str(metadata["version"]) != version:
                raise RuntimeError(f"{chart}: expected chart {version}")
            rendered = run([
                "helm", "template", chart, str(cls.chart_dir / chart),
                "--namespace", "observability", "--kube-version", "1.36.0",
                "-f", str(AWS / "platform" / f"{chart}-values.yaml"),
            ])
            cls.documents[chart] = [d for d in yaml.safe_load_all(rendered) if d]

    def config(self, chart, key):
        return next(
            d["data"][key] for d in self.documents[chart]
            if d["kind"] == "ConfigMap" and key in d.get("data", {})
        )

    def test_strict_lint(self):
        for chart in VERSIONS:
            with self.subTest(chart=chart):
                run([
                    "helm", "lint", str(self.chart_dir / chart), "--strict",
                    "--kube-version", "1.36.0", "-f",
                    str(AWS / "platform" / f"{chart}-values.yaml"),
                ])

    def test_manual_candidate_applications(self):
        for chart, version in VERSIONS.items():
            app = load(AWS / "observability-applications" / f"{chart}.yaml")
            require_manual_application(app)
            source = app["spec"]["sources"][0]
            self.assertEqual(source["targetRevision"], version)
            self.assertEqual(source["helm"]["releaseName"], chart)
            self.assertEqual(source["helm"]["valueFiles"], [
                f"$values/environments/aws-seoul/platform/{chart}-values.yaml"
            ])
        root = load(ROOT / "bootstrap/root-app-aws-seoul.yaml")
        self.assertEqual([s["path"] for s in root["spec"]["sources"]], ["apps/aws-seoul"])

    def test_internal_services_and_no_local_storage_or_keys(self):
        for chart, docs in self.documents.items():
            text = yaml.safe_dump(docs)
            for forbidden in ["seaweedfs", "local-path", "s3-credentials", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"]:
                self.assertNotIn(forbidden, text, chart)
            for doc in docs:
                if doc["kind"] == "Service":
                    self.assertEqual(doc["spec"].get("type", "ClusterIP"), "ClusterIP")
                self.assertNotIn(doc["kind"], ["Ingress", "Gateway", "HTTPRoute"])

    def test_placement_and_single_replica_candidates(self):
        for docs in self.documents.values():
            for doc in docs:
                if doc["kind"] in ["Deployment", "StatefulSet", "Prometheus", "Alertmanager"]:
                    spec = doc["spec"]
                    pod = spec if doc["kind"] in ["Prometheus", "Alertmanager"] else spec["template"]["spec"]
                    self.assertEqual(pod["nodeSelector"], {"labbit.io/node-role": "observability"})
                    self.assertEqual(spec.get("replicas", 1), 1)
        # node-exporter remains a DaemonSet on all eligible nodes, not only observability.
        daemon = next(d for d in self.documents["kube-prometheus-stack"] if d["kind"] == "DaemonSet")
        self.assertNotIn("labbit.io/node-role", daemon["spec"]["template"]["spec"].get("nodeSelector", {}))

    def test_pod_identity_service_accounts(self):
        for chart in ["loki", "tempo"]:
            docs = self.documents[chart]
            account = next(d for d in docs if d["kind"] == "ServiceAccount" and d["metadata"]["name"] == chart)
            self.assertEqual(account["metadata"]["name"], chart)
            self.assertNotIn("eks.amazonaws.com/role-arn", account["metadata"].get("annotations", {}))
            workload = next(d for d in docs if d["kind"] == "StatefulSet")
            pod = workload["spec"]["template"]["spec"]
            self.assertEqual(pod["serviceAccountName"], chart)
            container = next(c for c in pod["containers"] if c["name"] == chart)
            env = {v["name"]: v.get("value") for v in container.get("env", [])}
            self.assertEqual(env["AWS_EC2_METADATA_DISABLED"], "true")
            # Pod Identity credentials are admission-injected; absent here is expected.
            self.assertNotIn("AWS_CONTAINER_CREDENTIALS_FULL_URI", env)

    def test_loki_s3(self):
        config = yaml.safe_load(self.config("loki", "config.yaml"))
        require_native_s3(config, BUCKETS["loki"])
        self.assertEqual(config["common"]["replication_factor"], 1)
        self.assertEqual(config["schema_config"]["configs"][0]["object_store"], "s3")
        invalid = copy.deepcopy(config)
        invalid["common"]["storage"]["object_store"]["s3"]["native_aws_auth_enabled"] = False
        with self.assertRaises(AssertionError):
            require_native_s3(invalid, BUCKETS["loki"])

    def test_tempo_s3_and_resources(self):
        config = yaml.safe_load(self.config("tempo", "tempo.yaml"))
        storage = config["storage"]["trace"]
        self.assertEqual(storage["backend"], "s3")
        self.assertEqual(storage["s3"]["bucket"], BUCKETS["tempo"])
        self.assertIs(storage["s3"]["insecure"], False)
        self.assertEqual(storage["wal"]["path"], "/var/tempo/wal")
        statefulset = next(d for d in self.documents["tempo"] if d["kind"] == "StatefulSet")
        self.assertEqual(statefulset["spec"]["template"]["spec"]["containers"][0]["resources"]["requests"]["memory"], "256Mi")

    def test_persistent_claims(self):
        claims = []
        for docs in self.documents.values():
            for d in docs:
                if d["kind"] == "PersistentVolumeClaim":
                    claims.append(d["spec"])
                if d["kind"] == "StatefulSet":
                    claims.extend(c["spec"] for c in d["spec"].get("volumeClaimTemplates", []))
                if d["kind"] in ["Prometheus", "Alertmanager"]:
                    claims.append(d["spec"]["storage"]["volumeClaimTemplate"]["spec"])
        self.assertEqual(len(claims), 5)
        self.assertEqual(sorted(c["resources"]["requests"]["storage"] for c in claims), ["10Gi", "1Gi", "2Gi", "5Gi", "5Gi"])
        for c in claims:
            self.assertEqual(c["storageClassName"], "gp3")
            self.assertEqual(c["accessModes"], ["ReadWriteOnce"])

    def test_alloy_contract_and_namespace_scoped_rbac(self):
        config = self.config("alloy", "config.alloy")
        for expected in ['cluster = "aws-seoul"', 'environment = "production"', 'regex = "common-app"', 'replacement = "backend"', 'names = ["labbit"]', 'http://tempo.observability.svc.cluster.local:4318']:
            self.assertIn(expected, config)
        for identifier in ["trace_id", "operation_id", "connector_id", "user_id"]:
            self.assertNotIn(f'target_label = "{identifier}"', config)
        for doc in self.documents["alloy"]:
            self.assertNotIn(doc["kind"], ["ClusterRole", "ClusterRoleBinding"])
        role = next(d for d in self.documents["alloy"] if d["kind"] == "Role" and d["metadata"]["name"] == "alloy-labbit-logs")
        self.assertEqual(role["metadata"]["namespace"], "labbit")
        self.assertEqual(role["rules"][1]["resources"], ["pods/log"])
        self.assertEqual(role["rules"][1]["verbs"], ["get"])
        app = load(AWS / "apps/backend-values.yaml")
        self.assertIn("4318/v1/traces", json.dumps(app))

    def test_prometheus_grafana_and_shared_dashboard(self):
        docs = self.documents["kube-prometheus-stack"]
        prom = next(d for d in docs if d["kind"] == "Prometheus")
        self.assertEqual(prom["spec"]["serviceMonitorSelector"], {"matchLabels": {"monitoring.labbit.io/enabled": "true"}})
        self.assertEqual(prom["spec"]["retention"], "15d")
        grafana = next(d for d in docs if d["kind"] == "Deployment" and d["metadata"]["name"].endswith("-grafana"))
        container = next(c for c in grafana["spec"]["template"]["spec"]["containers"] if c["name"] == "grafana")
        password = next(e for e in container["env"] if e["name"] == "GF_SECURITY_ADMIN_PASSWORD")
        self.assertEqual(password["valueFrom"]["secretKeyRef"]["name"], "grafana-admin-credentials")
        self.assertFalse(any(d["kind"] == "Secret" and d["metadata"]["name"] == "grafana-admin-credentials" for d in docs))
        datasource = next(d["data"]["datasource.yaml"] for d in docs if d["kind"] == "ConfigMap" and "datasource.yaml" in d.get("data", {}))
        config = yaml.safe_load(datasource)
        self.assertEqual({d["uid"] for d in config["datasources"]}, {"prometheus", "alertmanager", "loki", "tempo"})
        self.assertIn('cluster="aws-seoul",environment="production"', datasource)
        self.assertIn('$${__trace.traceId}', datasource)
        dashboard = run(["kubectl", "kustomize", str(ROOT / "platform/02-observability/dashboards")])
        cm = yaml.safe_load(dashboard)
        contents = json.loads(cm["data"]["labbit-application.json"])
        self.assertEqual(contents["uid"], "labbit-application")
        self.assertNotIn("172.16.8.", json.dumps(contents))

    def test_automated_sync_regression_is_rejected(self):
        app = load(AWS / "observability-applications/loki.yaml")
        app["spec"]["syncPolicy"]["automated"] = {"prune": True}
        with self.assertRaises(AssertionError):
            require_manual_application(app)

    @unittest.skipUnless(os.environ.get("LABBIT_VERIFY_BINARIES") == "1", "opt-in offline container config validation")
    def test_pinned_binary_config_validation(self):
        # stdin avoids writing extracted configs. No network, mounts or host credentials.
        for chart, key, args in [
            ("loki", "config.yaml", ["-config.file=/dev/stdin", "-verify-config=true"]),
            ("tempo", "tempo.yaml", ["-config.file=/dev/stdin", "-config.verify=true"]),
            ("alloy", "config.alloy", ["validate", "/dev/stdin"]),
        ]:
            with self.subTest(chart=chart):
                image = next(c["image"] for d in self.documents[chart] if d["kind"] in ["StatefulSet", "Deployment"] for c in d["spec"]["template"]["spec"]["containers"] if c["name"] == chart)
                result = subprocess.run([
                    "docker", "run", "--rm", "--pull=never", "--network", "none",
                    "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                    "-i", image, *args,
                ], input=self.config(chart, key), text=True, capture_output=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()

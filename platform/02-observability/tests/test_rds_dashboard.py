"""AWS-only dashboard/source contracts; live authorization/query checks are separate."""
import json
import os
from pathlib import Path
import subprocess
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[3]
AWS = ROOT / "environments/aws-seoul"
BOARD = AWS / "observability-dashboards/labbit-rds.json"


class RDSDashboard(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("LABBIT_CHART_DIR"), "pinned Helm chart required")
    def test_rendered_service_account_and_sdk_env(self):
        chart = Path(os.environ["LABBIT_CHART_DIR"]) / "kube-prometheus-stack"
        rendered = subprocess.check_output(["helm", "template", "kube-prometheus-stack", str(chart),
            "--namespace", "observability", "--kube-version", "1.36.0", "-f",
            str(AWS / "platform/kube-prometheus-stack-values.yaml")], text=True, timeout=60)
        docs = list(yaml.safe_load_all(rendered))
        pod = next(d for d in docs if d and d["kind"] == "Deployment" and
            d["metadata"]["name"] == "kube-prometheus-stack-grafana")["spec"]["template"]["spec"]
        self.assertEqual(pod["serviceAccountName"], "kube-prometheus-stack-grafana")
        container = next(c for c in pod["containers"] if c["name"] == "grafana")
        env = {e["name"]: e.get("value") for e in container["env"]}
        self.assertEqual(env["AWS_EC2_METADATA_DISABLED"], "true")
        self.assertFalse(set(env) & {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"})

    def test_default_sdk_no_static_credentials_and_stable_service_account(self):
        values = yaml.safe_load((AWS / "platform/kube-prometheus-stack-values.yaml").read_text())["grafana"]
        source = next(s for s in values["additionalDataSources"] if s["uid"] == "cloudwatch-seoul")
        self.assertEqual(source["type"], "cloudwatch")
        self.assertEqual(source["jsonData"], {"authType": "default", "defaultRegion": "ap-northeast-2"})
        self.assertNotIn("secureJsonData", source)
        self.assertIs(source["editable"], False)
        self.assertEqual(values["env"], {"AWS_EC2_METADATA_DISABLED": "true"})
        self.assertEqual(values["serviceAccount"], {"create": True, "name": "kube-prometheus-stack-grafana"})

    def test_dashboard_scope_units_periods_and_no_zero_fill(self):
        d = json.loads(BOARD.read_text())
        self.assertEqual(d["uid"], "labbit-rds-seoul")
        self.assertEqual(len(d["panels"]), 14)
        self.assertEqual(d["refresh"], "1m")
        self.assertIs(d["editable"], False)
        self.assertIn("not SQL", d["description"])
        for panel in d["panels"]:
            self.assertEqual(panel["datasource"], {"type": "cloudwatch", "uid": "cloudwatch-seoul"})
            self.assertEqual(panel["fieldConfig"]["defaults"]["noValue"], "No data")
            self.assertFalse(panel.get("transformations"))
            for target in panel["targets"]:
                self.assertEqual(target["namespace"], "AWS/RDS")
                self.assertEqual(target["region"], "ap-northeast-2")
                self.assertEqual(target["dimensions"], {"DBInstanceIdentifier": ["labbit-seoul-rds"]})
                self.assertIs(target["matchExact"], True)
                self.assertEqual(target["period"], "300" if "Credit" in target["metricName"] else "60")
                if "Latency" in target["metricName"]:
                    self.assertEqual(panel["fieldConfig"]["defaults"]["unit"], "s")

    def test_aws_render_has_both_boards_but_common_and_local_do_not(self):
        rendered = subprocess.check_output(["kubectl", "kustomize", str(AWS / "observability-dashboards")], text=True, timeout=30)
        docs = list(yaml.safe_load_all(rendered))
        self.assertEqual({d["metadata"]["name"] for d in docs},
                         {"labbit-application-dashboard", "labbit-rds-dashboard", "labbit-observability-health-dashboard",
                          "labbit-logs-traces-dashboard"})
        for doc in docs:
            self.assertEqual(doc["metadata"]["namespace"], "observability")
            self.assertEqual(doc["metadata"]["labels"]["grafana_dashboard"], "1")
        common = subprocess.check_output(["kubectl", "kustomize", str(ROOT / "platform/02-observability/dashboards")], text=True, timeout=30)
        self.assertNotIn("labbit-rds", common)
        self.assertNotIn("labbit-observability-health", common)  # Seoul-only (LBT-203)
        local = yaml.safe_load((ROOT / "environments/local/platform/kube-prometheus-stack-values.yaml").read_text())
        self.assertNotIn("cloudwatch-seoul", json.dumps(local))


if __name__ == "__main__":
    unittest.main()

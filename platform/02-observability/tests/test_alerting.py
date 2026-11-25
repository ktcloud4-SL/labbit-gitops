"""LBT-200 Alertmanager -> Slack and labbit-alerts contracts (static + real pinned helm render).

No cluster, AWS or Slack access. amtool/promtool checks: tests/alerting/run_offline_checks.sh.
"""
import base64
import os
from pathlib import Path
import re
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[3]
ALERTING = ROOT / "platform/02-observability/alerting"
WEBHOOK = re.compile(r"hooks\.slack\.com|xox[abpr]-|T[0-9A-Z]{8,}/B[0-9A-Z]{8,}", re.I)
ENVS = {"seoul": "aws-seoul", "osaka": "aws-osaka"}


def load(path):
    return yaml.safe_load(Path(path).read_text())


class AlertingValues(unittest.TestCase):
    def setUp(self):
        self.am = load(ALERTING / "alertmanager-values.yaml")["alertmanager"]
        self.rules = load(ALERTING / "labbit-alerts-values.yaml")["additionalPrometheusRulesMap"]["labbit-alerts"]

    def test_no_webhook_value_anywhere_in_alerting_or_env_values(self):
        paths = list(ALERTING.rglob("*")) + [ROOT / f"environments/{e}/platform/kube-prometheus-stack-values.yaml" for e in ENVS.values()]
        paths += list((ROOT / "environments/aws-osaka/observability-candidate").glob("*"))
        paths.append(ROOT / "environments/aws-seoul/observability-gitops/alertmanager-slack-secret-provider.yaml")
        for path in paths:
            if path.is_file():
                self.assertIsNone(WEBHOOK.search(path.read_text()), path)

    def test_receivers_read_url_files_and_send_resolved(self):
        receivers = {r["name"]: r for r in self.am["config"]["receivers"]}
        self.assertEqual(set(receivers), {"null", "slack-critical", "slack-warning"})
        for name, key in [("slack-critical", "critical-url"), ("slack-warning", "warning-url")]:
            (slack,) = receivers[name]["slack_configs"]
            self.assertEqual(slack["api_url_file"], f"/etc/alertmanager/slack/{key}")
            self.assertNotIn("api_url", slack)
            self.assertTrue(slack["send_resolved"])
        self.assertEqual(receivers["slack-critical"]["slack_configs"][0]["channel"], "#labbit-alerts-critical")

    def test_route_grouping_and_csi_mount(self):
        route = self.am["config"]["route"]
        self.assertEqual(route["receiver"], "slack-warning")
        self.assertEqual(route["group_by"], ["alertname", "namespace", "region"])
        self.assertEqual((route["group_wait"], route["group_interval"], route["repeat_interval"]), ("30s", "5m", "4h"))
        self.assertEqual(self.am["serviceAccount"]["name"], "kube-prometheus-stack-alertmanager")
        (volume,) = self.am["alertmanagerSpec"]["volumes"]
        self.assertEqual(volume["csi"]["volumeAttributes"]["secretProviderClass"], "alertmanager-slack")
        self.assertNotIn("secrets", self.am["alertmanagerSpec"])

    def test_rules_have_no_id_labels_and_document_the_temporary_threshold(self):
        rules = {r["alert"]: r for g in self.rules["groups"] for r in g["rules"]}
        self.assertEqual(set(rules), {"BackendNotReady", "BackendMetricsTargetDown", "WorkerOperationStuck",
                                      "WorkerOperationFailed"})
        self.assertEqual({a: r["labels"]["severity"] for a, r in rules.items()},
                         {"BackendNotReady": "critical", "BackendMetricsTargetDown": "warning", "WorkerOperationStuck": "warning",
                          "WorkerOperationFailed": "warning"})
        self.assertEqual({a: r["for"] for a, r in rules.items()},
                         {"BackendNotReady": "5m", "BackendMetricsTargetDown": "5m", "WorkerOperationStuck": "20m",
                          "WorkerOperationFailed": "0m"})
        for rule in rules.values():
            self.assertEqual(set(rule["labels"]), {"severity"})
            self.assertNotIn("operation_id", rule["expr"])
            self.assertTrue({"summary", "description", "runbook_url"} <= set(rule["annotations"]))
        self.assertIn("kube_deployment_spec_replicas", rules["BackendNotReady"]["expr"])
        self.assertIn("TEMPORARY", rules["WorkerOperationStuck"]["annotations"]["description"])

    def test_worker_failed_alert_counts_only_real_failures(self):
        rules = {r["alert"]: r for g in self.rules["groups"] for r in g["rules"]}
        expr = rules["WorkerOperationFailed"]["expr"]
        # deferred is the normal hand-back by a non-owner pod (2 replicas) and cancel is user-driven.
        self.assertEqual(expr.count('result=~"failed|error|unknown"'), 3)
        self.assertNotIn("deferred", expr)
        self.assertNotIn("cancel", expr)
        self.assertNotIn('result!=', expr)
        # increase() misses the first increment of a newly created series; the unless/offset branch covers it.
        self.assertIn("unless", expr)
        self.assertIn("offset 15m", expr)
        self.assertIn("sum by (namespace, operation_type, result)", expr)

    def test_region_external_label_per_environment(self):
        for region, env in ENVS.items():
            values = load(ROOT / f"environments/{env}/platform/kube-prometheus-stack-values.yaml")
            self.assertEqual(values["prometheus"]["prometheusSpec"]["externalLabels"]["region"], region)

    def test_osaka_candidate_is_not_registered_by_any_root(self):
        for root in (ROOT / "bootstrap").glob("root-app-*.yaml"):
            sources = load(root)["spec"]["sources"]
            self.assertFalse(any("observability-candidate" in s.get("path", "") for s in sources), root)
        app = load(ROOT / "environments/aws-osaka/observability-candidate/kube-prometheus-stack.yaml")
        self.assertNotIn("automated", app["spec"].get("syncPolicy", {}))
        self.assertNotIn("finalizers", app["metadata"])
        osaka = load(ROOT / "environments/aws-osaka/platform/kube-prometheus-stack-values.yaml")
        self.assertFalse(osaka["grafana"]["enabled"])
        self.assertNotIn("storageSpec", osaka["prometheus"]["prometheusSpec"])
        self.assertNotIn("storage", osaka["alertmanager"]["alertmanagerSpec"])


@unittest.skipUnless(os.environ.get("LABBIT_KPS_CHART"), "pinned kube-prometheus-stack 91.8.0 chart required")
class RenderedAlerting(unittest.TestCase):
    def test_rendered_rule_is_selected_and_config_secret_has_no_webhook(self):
        for env in ENVS.values():
            out = subprocess.check_output([
                "helm", "template", "kube-prometheus-stack", os.environ["LABBIT_KPS_CHART"],
                "--namespace", "observability", "--kube-version", "1.36.0",
                "-f", str(ALERTING / "alertmanager-values.yaml"), "-f", str(ALERTING / "labbit-alerts-values.yaml"),
                "-f", str(ROOT / f"environments/{env}/platform/kube-prometheus-stack-values.yaml")], text=True, timeout=60)
            docs = [d for d in yaml.safe_load_all(out) if d]
            rule = next(d for d in docs if d["kind"] == "PrometheusRule" and d["metadata"]["name"] == "kube-prometheus-stack-labbit-alerts")
            self.assertEqual(rule["metadata"]["labels"]["monitoring.labbit.io/enabled"], "true")
            secret = next(d for d in docs if d["kind"] == "Secret" and d["metadata"]["name"] == "alertmanager-kube-prometheus-stack-alertmanager")
            config = base64.b64decode(secret["data"]["alertmanager.yaml"]).decode()
            self.assertIn("api_url_file: /etc/alertmanager/slack/critical-url", config)
            self.assertIsNone(WEBHOOK.search(config))
            self.assertIn("labbit-slack.tmpl", secret["data"])
            am = next(d for d in docs if d["kind"] == "Alertmanager")
            self.assertEqual(am["spec"]["serviceAccountName"], "kube-prometheus-stack-alertmanager")


if __name__ == "__main__":
    unittest.main()

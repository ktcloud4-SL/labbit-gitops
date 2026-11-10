"""LBT-202 (split): Loki/Tempo/Alloy self-metrics scraping and kube-state-metrics node labels.

Static values contracts always run; the rendered ServiceMonitor check needs the pinned charts
(LABBIT_CHART_DIR). No cluster access.
"""
import os
from pathlib import Path
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[3]
PLATFORM = ROOT / "environments/aws-seoul/platform"
LABEL = {"monitoring.labbit.io/enabled": "true"}


def load(path):
    return yaml.safe_load(Path(path).read_text())


class StackScrapeValues(unittest.TestCase):
    def test_loki_tempo_alloy_service_monitors_use_the_prometheus_selector_label(self):
        loki = load(PLATFORM / "loki-values.yaml")["monitoring"]["serviceMonitor"]
        self.assertTrue(loki["enabled"])
        self.assertEqual(loki["labels"], LABEL)
        for chart in ["tempo", "alloy"]:
            monitor = load(PLATFORM / f"{chart}-values.yaml")["serviceMonitor"]
            self.assertTrue(monitor["enabled"], chart)
            self.assertEqual(monitor["additionalLabels"], LABEL, chart)

    def test_node_label_allowlist_is_explicit_and_bounded(self):
        (allow,) = load(PLATFORM / "kube-prometheus-stack-values.yaml")["kube-state-metrics"]["metricLabelsAllowlist"]
        self.assertTrue(allow.startswith("nodes=["))
        self.assertNotIn("*", allow)
        for key in ["labbit.io/node-role", "topology.kubernetes.io/zone", "topology.kubernetes.io/region"]:
            self.assertIn(key, allow)


@unittest.skipUnless(os.environ.get("LABBIT_CHART_DIR"), "pinned Loki/Tempo/Alloy charts required")
class RenderedStackMonitors(unittest.TestCase):
    PORTS = {"loki": "http-metrics", "tempo": "tempo-prom-metrics", "alloy": "http-metrics"}

    def test_each_component_has_one_selected_service_with_the_metrics_port(self):
        for chart, port in self.PORTS.items():
            out = subprocess.check_output([
                "helm", "template", chart, str(Path(os.environ["LABBIT_CHART_DIR"]) / chart),
                "--namespace", "observability", "--kube-version", "1.36.0",
                "-f", str(PLATFORM / f"{chart}-values.yaml")], text=True, timeout=60)
            docs = [d for d in yaml.safe_load_all(out) if d]
            (monitor,) = [d for d in docs if d["kind"] == "ServiceMonitor"]
            self.assertEqual(monitor["metadata"]["labels"]["monitoring.labbit.io/enabled"], "true", chart)
            self.assertEqual([e["port"] for e in monitor["spec"]["endpoints"]], [port], chart)
            selector = monitor["spec"]["selector"]
            selected = []
            for svc in (d for d in docs if d["kind"] == "Service"):
                labels = svc["metadata"].get("labels", {})
                if not all(labels.get(k) == v for k, v in selector.get("matchLabels", {}).items()):
                    continue
                if any(e["operator"] == "NotIn" and labels.get(e["key"]) in e["values"]
                       for e in selector.get("matchExpressions", [])):
                    continue
                if any(p.get("name") == port for p in svc["spec"]["ports"]):
                    selected.append(svc["metadata"]["name"])
            self.assertEqual(selected, [chart], f"{chart}: exactly one scrape target Service")


if __name__ == "__main__":
    unittest.main()

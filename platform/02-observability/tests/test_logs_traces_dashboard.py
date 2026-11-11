"""LBT-203 follow-up: Labbit / Logs & Traces dashboard contracts (offline, no cluster)."""
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[3]
BOARDS = ROOT / "environments/aws-seoul/observability-dashboards"
JSON_PATH = BOARDS / "labbit-logs-traces.json"
SEOUL_VALUES = ROOT / "environments/aws-seoul/platform/kube-prometheus-stack-values.yaml"
ALLOY_VALUES = ROOT / "environments/aws-seoul/platform/alloy-values.yaml"


def load_builder():
    spec = importlib.util.spec_from_file_location("logs_traces_builder", BOARDS / "build_logs_traces.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LogsTracesDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = json.loads(JSON_PATH.read_text(encoding="utf-8"))
        cls.panels = cls.board["panels"]

    def test_committed_json_is_exactly_the_generator_output(self):
        generated = json.dumps(load_builder().build(), ensure_ascii=False, indent=2) + "\n"
        self.assertEqual(JSON_PATH.read_text(encoding="utf-8"), generated,
                         "regenerate with build_logs_traces.py --output labbit-logs-traces.json")

    def test_identity_and_layout(self):
        self.assertEqual(self.board["uid"], "labbit-logs-traces")
        self.assertFalse(self.board["editable"])
        ids = [p["id"] for p in self.panels]
        self.assertEqual(len(ids), len(set(ids)))
        for p in self.panels:
            g = p["gridPos"]
            self.assertLessEqual(g["x"] + g["w"], 24, p["title"])

    def test_datasources_match_provisioned_grafana_uids(self):
        provisioned = {d["uid"]: d["type"] for d in
                       yaml.safe_load(SEOUL_VALUES.read_text())["grafana"]["additionalDataSources"]}
        for p in self.panels:
            if p["type"] in ("row", "text"):
                continue
            ds = p["datasource"]
            self.assertEqual(provisioned.get(ds["uid"]), ds["type"], p["title"])
            for t in p["targets"]:
                self.assertEqual(t["datasource"], ds, p["title"])

    def test_log_queries_use_labels_alloy_actually_sets(self):
        alloy = ALLOY_VALUES.read_text()
        # Labels written by the Seoul Alloy pipeline (loki.write external_labels + relabel rules).
        for needle in ['cluster = "aws-seoul"', 'replacement = "backend"', 'loki.source.kubernetes_events']:
            self.assertIn(needle, alloy)
        exprs = [t["expr"] for p in self.panels for t in p.get("targets", []) if t["datasource"]["type"] == "loki"]
        self.assertTrue(exprs)
        for e in exprs:
            self.assertIn('cluster="aws-seoul"', e)
            self.assertTrue('service="backend"' in e or 'job="loki.source.kubernetes_events"' in e, e)

    def test_trace_queries_scope_to_backend_service(self):
        queries = [t["query"] for p in self.panels for t in p.get("targets", []) if t["datasource"]["type"] == "tempo"]
        self.assertEqual(len(queries), 3)
        for q in queries:
            self.assertTrue(q.startswith('{resource.service.name="labbit-server"'), q)
        self.assertIn("labbit-server", (ROOT / "environments/aws-seoul/apps/backend-values.yaml").read_text())

    def test_variables_have_safe_defaults(self):
        variables = {v["name"]: v for v in self.board["templating"]["list"]}
        self.assertEqual(variables["search"]["current"]["value"], "")
        self.assertEqual(variables["slow"]["current"]["value"], "500ms")
        self.assertEqual(variables["event_namespace"]["allValue"], "labbit|observability")

    def test_kustomize_ships_it_as_a_grafana_sidecar_configmap(self):
        docs = list(yaml.safe_load_all(subprocess.check_output(["kubectl", "kustomize", str(BOARDS)], text=True)))
        cm = next(d for d in docs if d["metadata"]["name"] == "labbit-logs-traces-dashboard")
        self.assertEqual(cm["metadata"]["namespace"], "observability")
        self.assertEqual(cm["metadata"]["labels"]["grafana_dashboard"], "1")
        self.assertEqual(json.loads(cm["data"]["labbit-logs-traces.json"])["uid"], "labbit-logs-traces")


if __name__ == "__main__":
    unittest.main()

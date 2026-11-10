"""LBT-203 Labbit / Observability Health dashboard contracts (offline, no cluster)."""
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[3]
BOARDS = ROOT / "environments/aws-seoul/observability-dashboards"
JSON_PATH = BOARDS / "labbit-observability-health.json"
STACK_METRICS = ("loki_", "tempo_", "alloy_", "http_client_request_duration_seconds", "kubelet_volume_stats")


def load_builder():
    spec = importlib.util.spec_from_file_location("builder", BOARDS / "build_observability_health.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def walk(panels):
    for panel in panels:
        yield panel
        yield from walk(panel.get("panels", []))


class ObservabilityHealthDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = json.loads(JSON_PATH.read_text(encoding="utf-8"))
        cls.panels = list(walk(cls.board["panels"]))

    def test_committed_json_is_exactly_the_generator_output(self):
        generated = json.dumps(load_builder().build(), ensure_ascii=False, indent=2) + "\n"
        self.assertEqual(JSON_PATH.read_text(encoding="utf-8"), generated,
                         "regenerate with build_observability_health.py --output labbit-observability-health.json")

    def test_identity_layout_and_datasource(self):
        self.assertEqual(self.board["uid"], "labbit-observability-health")
        self.assertFalse(self.board["editable"])
        ids = [p["id"] for p in self.panels]
        self.assertEqual(len(ids), len(set(ids)))
        for p in self.panels:
            g = p["gridPos"]
            self.assertLessEqual(g["x"] + g["w"], 24, p["title"])
            if p["type"] not in ("row", "text"):
                self.assertEqual(p["datasource"], {"type": "prometheus", "uid": "prometheus"}, p["title"])
                self.assertTrue(p["targets"], p["title"])

    def test_merged_dr_live_panels_present_and_run_specific_snapshot_absent(self):
        titles = {p["title"] for p in self.panels}
        for required in ["Pod → Node 배치 (실시간)", "노드 목록 (Ready = 1)", "노드별 Pod 슬롯 사용률", "노드별 CPU",
                         "노드별 메모리", "경보 발생 구간", "Backend·Web Ready replicas", "Alertmanager 전송 결과 (integration별)",
                         "Loki 수신·저장", "Alloy → Loki 로그 전송", "Alloy → Tempo Trace 전송", "PVC 사용률 (observability)"]:
            self.assertIn(required, titles)
        text = JSON_PATH.read_text(encoding="utf-8")
        self.assertNotIn("canvas", {p["type"] for p in self.panels})
        for stale in ["d3d10dbe", "RUN_ID", "inventory", "RTO"]:
            self.assertNotIn(stale, text)

    def test_stack_queries_are_scoped_and_missing_is_not_zero(self):
        for p in self.panels:
            for t in p.get("targets", []):
                expr = t["expr"]
                if any(m in expr for m in STACK_METRICS):
                    self.assertIn('namespace="observability"', expr, p["title"])
                self.assertNotIn("vector(0)", expr, p["title"])
                if " or on() " in expr:
                    self.assertTrue(expr.endswith("or on() (0 * count(up))"), p["title"])

    def test_placement_uses_allowlisted_node_labels(self):
        table = next(p for p in self.panels if p["title"] == "Pod → Node 배치 (실시간)")
        expr = table["targets"][0]["expr"]
        self.assertIn("kube_node_labels", expr)
        # kube-state-metrics 2.x drops kube_node_labels without a nodes allowlist; rows must not vanish.
        self.assertIn("kube_node_labels or on(node) kube_node_info", expr)
        for title in ["노드 목록 (Ready = 1)", "node-role별 Pod 수"]:
            panel = next(p for p in self.panels if p["title"] == title)
            self.assertIn("or on(node) kube_node_info", panel["targets"][0]["expr"], title)
        # The allowlist ships separately (LBT-202). Before it is merged the role/zone columns are empty,
        # not wrong; once present it must expose exactly the labels this table reads.
        values = yaml.safe_load((ROOT / "environments/aws-seoul/platform/kube-prometheus-stack-values.yaml").read_text())
        allow = values.get("kube-state-metrics", {}).get("metricLabelsAllowlist")
        for key, label in [("labbit.io/node-role", "label_labbit_io_node_role"),
                           ("topology.kubernetes.io/zone", "label_topology_kubernetes_io_zone")]:
            self.assertIn(label, expr)
            if allow:
                self.assertIn(key, allow[0])

    def test_placement_tree_is_a_nested_table_per_node(self):
        self.assertNotIn("nodeGraph", {p["type"] for p in self.panels})
        tree = next(p for p in self.panels if p["title"].startswith("노드별 Pod 배치"))
        self.assertEqual(tree["type"], "table")
        (t,) = tree["targets"]
        self.assertEqual((t["format"], t["instant"]), ("table", True))
        self.assertIn("$namespace", t["expr"])
        self.assertIn("kube_node_labels or on(node) kube_node_info", t["expr"])
        self.assertIn('phase=~"Running|Pending"', t["expr"])
        steps = {s["id"]: s["options"] for s in tree["transformations"]}
        self.assertEqual(list(steps), ["sortBy", "organize", "groupToNestedTable"])
        fields = steps["groupToNestedTable"]["fields"]
        self.assertEqual([k for k, v in fields.items() if v["operation"] == "groupby"], ["zone", "node", "node-role"])
        # The count aggregates the always-1 sample value so pod/namespace/owner remain in the nested rows.
        self.assertEqual(fields["Pod 수"], {"operation": "aggregate", "aggregations": ["sum"]})
        for kept in ["pod", "namespace", "created_by_kind"]:
            self.assertIn(kept, steps["organize"]["includeByName"])
            self.assertNotIn(steps["organize"]["renameByName"].get(kept, kept), fields)

    def test_kustomize_ships_it_as_a_grafana_sidecar_configmap(self):
        docs = list(yaml.safe_load_all(subprocess.check_output(["kubectl", "kustomize", str(BOARDS)], text=True)))
        cm = next(d for d in docs if d["metadata"]["name"] == "labbit-observability-health-dashboard")
        self.assertEqual(cm["metadata"]["namespace"], "observability")
        self.assertEqual(cm["metadata"]["labels"]["grafana_dashboard"], "1")
        self.assertEqual(json.loads(cm["data"]["labbit-observability-health.json"])["uid"], "labbit-observability-health")

    def test_preserved_dr_snapshot_is_not_deployed(self):
        evidence = ROOT / "platform/02-observability/evidence/2026-11-06-LBT-60-dr-overview"
        self.assertTrue((evidence / "labbit-dr-overview.json").exists())
        self.assertFalse((evidence / "kustomization.yaml").exists())
        self.assertFalse((ROOT / "environments/aws-seoul/observability-dr-dashboard").exists())


if __name__ == "__main__":
    unittest.main()

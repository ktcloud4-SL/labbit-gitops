"""Offline Helm render tests; does not connect to Kubernetes or AWS."""

import copy
from pathlib import Path
import subprocess
import unittest

import yaml


CHART = Path(__file__).resolve().parents[1]
ROOT = CHART.parents[1]
ROLE = "labbit.io/node-role"
FIELDS = {"nodeSelector", "affinity", "tolerations"}


def render(values=None, override=None):
    command = ["helm", "template", "scheduling-test", str(CHART),
               "--kube-version", "1.36.0"]
    if values:
        command.extend(["-f", str(values)])
    command.extend(["-f", "-"])
    result = subprocess.run(command, input=yaml.safe_dump(override or {}),
                            text=True, capture_output=True, check=True, timeout=30)
    return [doc for doc in yaml.safe_load_all(result.stdout) if doc]


def pod_spec(documents):
    return next(doc["spec"]["template"]["spec"] for doc in documents
                if doc["kind"] == "Deployment")


class Scheduling(unittest.TestCase):
    def test_default_is_opt_in(self):
        self.assertFalse(FIELDS.intersection(pod_spec(render())))

    def test_aws_apps_select_service_without_other_manifest_changes(self):
        for name in ("backend", "web"):
            with self.subTest(app=name):
                path = ROOT / f"environments/aws-seoul/apps/{name}-values.yaml"
                before = render(path, {"nodeSelector": None})
                after = render(path)
                self.assertEqual(pod_spec(after)["nodeSelector"], {ROLE: "service"})
                stripped = copy.deepcopy(after)
                del pod_spec(stripped)["nodeSelector"]
                self.assertEqual(stripped, before)

    def test_local_values_do_not_gain_aws_placement(self):
        paths = sorted((ROOT / "environments/local").rglob("*-values.yaml"))
        paths = [path for path in paths if path.name in
                 ("backend-values.yaml", "web-values.yaml")]
        self.assertTrue(paths, "Local app values must be checked")
        for path in paths:
            with self.subTest(path=str(path.relative_to(ROOT))):
                values = yaml.safe_load(path.read_text())
                pod = pod_spec(render(path))
                self.assertEqual(pod.get("nodeSelector", {}),
                                 values.get("nodeSelector", {}))
                self.assertNotEqual(pod.get("nodeSelector", {}).get(ROLE), "service")

    def test_all_scheduling_fields_render_at_pod_level(self):
        settings = {
            "nodeSelector": {ROLE: "fixture", "kubernetes.io/os": "linux"},
            "affinity": {"nodeAffinity": {
                "preferredDuringSchedulingIgnoredDuringExecution": [{
                    "weight": 50, "preference": {"matchExpressions": [{
                        "key": "topology.kubernetes.io/zone", "operator": "In",
                        "values": ["fixture-zone"],
                    }]},
                }],
            }},
            "tolerations": [{"key": "fixture", "operator": "Equal",
                             "value": "fixture", "effect": "NoSchedule"}],
        }
        documents = render(override=settings)
        for key, expected in settings.items():
            self.assertEqual(pod_spec(documents)[key], expected)
        for doc in documents:
            if doc["kind"] == "Deployment":
                self.assertFalse(FIELDS.intersection(doc["spec"]))

    def test_aws_migration_already_uses_service_role(self):
        job = yaml.safe_load((ROOT /
            "environments/aws-seoul/apps/migration-job.yaml").read_text())
        self.assertEqual(job["spec"]["template"]["spec"]["nodeSelector"],
                         {ROLE: "service"})

    def test_strict_lint(self):
        for name in (None, "backend", "web"):
            command = ["helm", "lint", str(CHART), "--strict",
                       "--kube-version", "1.36.0"]
            if name:
                command.extend(["-f", str(ROOT /
                    f"environments/aws-seoul/apps/{name}-values.yaml")])
            with self.subTest(app=name):
                subprocess.run(command, text=True, capture_output=True,
                               check=True, timeout=30)


if __name__ == "__main__":
    unittest.main()

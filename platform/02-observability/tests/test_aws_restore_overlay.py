"""Offline contract for the manually restored Applications; no cloud calls."""
from pathlib import Path
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[3]
AWS = ROOT / "environments/aws-seoul"
REVISION = "c8be219c2a8a343cc7399e0fca028c5089b250c2"
REPOSITORY = "git@github.com:ktcloud4-SL/labbit-gitops.git"


def render(name):
    output = subprocess.check_output(
        ["kubectl", "kustomize", str(AWS / name)], text=True, timeout=30
    )
    return list(yaml.safe_load_all(output))


class RestoreOverlay(unittest.TestCase):
    def test_only_repository_transport_and_git_revision_change(self):
        before = render("observability-grafana")
        after = render("observability-restore")
        self.assertEqual(len(after), 4)
        old_by_name = {a["metadata"]["name"]: a for a in before}
        for new in after:
            old = old_by_name[new["metadata"]["name"]]
            for source in old["spec"]["sources"][1:]:
                source["repoURL"] = REPOSITORY
                source["targetRevision"] = REVISION
            self.assertEqual(old, new)

    def test_manual_history_remains_secure_without_auto_sync(self):
        apps = render("observability-restore")
        for app in apps:
            self.assertEqual(app["kind"], "Application")
            self.assertNotIn("finalizers", app["metadata"])
            self.assertNotIn("automated", app["spec"]["syncPolicy"])
            self.assertEqual(app["spec"]["destination"]["namespace"], "observability")
            for source in app["spec"]["sources"][1:]:
                self.assertEqual(source["targetRevision"], REVISION)
                self.assertEqual(source["repoURL"], REPOSITORY)
        kps = next(a for a in apps if a["metadata"]["name"].endswith("kube-prometheus-stack"))
        helm = kps["spec"]["sources"][0]["helm"]
        self.assertEqual(helm["parameters"], [{"name": "grafana.enabled", "value": "true"}])
        ini = helm["valuesObject"]["grafana"]["grafana.ini"]
        self.assertEqual(ini["server"]["root_url"], "https://grafana.jinnythecloud.cloud/")
        self.assertIs(ini["security"]["cookie_secure"], True)
        self.assertIs(ini["auth.anonymous"]["enabled"], False)
        self.assertIs(ini["users"]["allow_sign_up"], False)
        root = yaml.safe_load((ROOT / "bootstrap/root-app-aws-seoul.yaml").read_text())
        self.assertEqual([s["path"] for s in root["spec"]["sources"]], ["apps/aws-seoul"])
        child = yaml.safe_load((ROOT / "apps/aws-seoul/observability.yaml").read_text())
        self.assertEqual(child["spec"]["source"]["path"], "environments/aws-seoul/observability-gitops")


if __name__ == "__main__":
    unittest.main()

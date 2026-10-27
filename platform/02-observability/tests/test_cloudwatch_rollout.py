"""Pinned manual rollout and metrics-only health caveat regression checks."""
from pathlib import Path
import copy
import subprocess
import unittest
import yaml

ROOT=Path(__file__).resolve().parents[3]
AWS=ROOT/'environments/aws-seoul'
SHA='7df9ce97dd77564838b2e5f3a09dc187d07d04bb'

def render(path):
    return {d['metadata']['name']:d for d in yaml.safe_load_all(subprocess.check_output(['kubectl','kustomize',str(path)],text=True)) if d}

class CloudWatchRollout(unittest.TestCase):
    def test_only_kps_revision_and_dashboard_path_change(self):
        before=render(AWS/'observability-restore');after=render(AWS/'observability-cloudwatch')
        self.assertEqual(set(before),set(after))
        name='platform-seoul-kube-prometheus-stack'
        expected=copy.deepcopy(before)
        sources=expected[name]['spec']['sources']
        sources[1]['targetRevision']=sources[2]['targetRevision']=SHA
        sources[2]['path']='environments/aws-seoul/observability-dashboards'
        self.assertEqual(expected,after)

    def test_manual_no_secret_and_no_new_root(self):
        for doc in render(AWS/'observability-cloudwatch').values():
            self.assertEqual(doc['kind'],'Application')
            self.assertNotIn('automated',doc['spec']['syncPolicy'])
            self.assertNotIn('finalizers',doc['metadata'])
            self.assertNotIn('operation',doc)
        readme=(AWS/'observability-cloudwatch/README.md').read_text()
        self.assertIn('logs:DescribeLogGroups',readme)
        self.assertIn('HTTP 400',readme)
        self.assertIn('prune=false',readme)

if __name__=='__main__':unittest.main()

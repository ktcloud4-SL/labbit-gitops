"""Non-cloud LBT-60 gate preflight regression / mutation checks."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from check_g5_preflight import CHECKPOINTS, review  # noqa: E402


def template():
    return json.loads((ROOT / "g5-review-template.json").read_text(encoding="utf-8"))


def complete():
    doc = template()
    for name in CHECKPOINTS:
        doc["checkpoints"][name] = {
            "state": "EVIDENCED", "owner": "fixture-reviewer",
            "evidence_ref": "https://github.com/ktcloud4-SL/labbit-gitops/pull/95"
        }
    for k in doc["measurement_plan"]:
        doc["measurement_plan"][k] = "explicit fixture definition for manual owner review"
    doc["cost_cleanup"] = {
        "estimated_cost_krw": 100, "remaining_approved_budget_krw": 1000,
        "budget_review_evidence_ref": "https://github.com/ktcloud4-SL/labbit-gitops/pull/95",
        "planned_hours": 1,
        "cleanup_owner": "fixture-cleanup-reviewer",
        "cleanup_targets": ["fixture-resource-not-a-real-ARN"],
    }
    doc["known_risks_evidence_ref"] = "https://github.com/ktcloud4-SL/labbit-gitops/pull/95"
    return doc


class TestG5InertPreflight(unittest.TestCase):
    def test_equivalent_placeholder_hosts_and_invalid_ports_hold(self):
        for url in ("https://example.com./ref", "https://LOCALHOST./ref",
                    "https://[::1]/ref", "https://[::ffff:127.0.0.1]/ref",
                    "https://github.com:invalid/ref", "https://github.com:65536/ref",
                    "https://github.com:0/ref"):
            with self.subTest(url=url):
                doc = complete()
                doc["checkpoints"]["seoul_g4_baseline"]["evidence_ref"] = url
                status, missing, unsafe = review(doc)
                self.assertEqual(status, "HOLD")
                self.assertIn("checkpoints.seoul_g4_baseline.evidence_ref", missing)
                self.assertFalse(unsafe)
        doc = complete()
        doc["checkpoints"]["seoul_g4_baseline"]["evidence_ref"] = "https://github.com:443/ktcloud4-SL/labbit-gitops/pull/95"
        self.assertEqual(review(doc)[0], "INPUT_COMPLETE_NOT_GATE_GO")

    def test_documentation_subdomains_and_nonpublic_ip_references_hold(self):
        # These are placeholder or non-shareable references, never G5 evidence.
        urls = (
            "https://foo.example.com/evidence",
            "https://sub.example.org./record",
            "https://team.example.net/check",
            "https://192.168.0.42/report",
            "https://10.0.0.5/health",
            "https://169.254.169.254/latest",
            "https://[fd00::abcd]/record",
            "https://[::ffff:10.0.0.1]/record",
            "https://0.0.0.0/report",
        )
        for url in urls:
            with self.subTest(url=url):
                doc = complete()
                doc["checkpoints"]["osaka_infra_data_and_secret"]["evidence_ref"] = url
                status, missing, unsafe = review(doc)
                self.assertEqual(status, "HOLD")
                self.assertIn("checkpoints.osaka_infra_data_and_secret.evidence_ref", missing)
                self.assertFalse(unsafe)
        # Public, syntactically valid link remains only INPUT_COMPLETE,
        # never a real evidence or G5 approval claim.
        doc = complete()
        doc["checkpoints"]["osaka_infra_data_and_secret"]["evidence_ref"] = (
            "https://github.com/ktcloud4-SL/labbit-gitops/pull/95")
        self.assertEqual(review(doc)[0], "INPUT_COMPLETE_NOT_GATE_GO")

    def test_incomplete_original_is_hold(self):
        status, missing, unsafe = review(template())
        self.assertEqual(status, "HOLD")
        self.assertFalse(unsafe)
        self.assertIn("checkpoints.seoul_g4_baseline.evidence", missing)
        self.assertIn("measurement_plan.rto_start_event", missing)
        self.assertIn("cost_cleanup.estimated_cost_krw", missing)

    def test_complete_synthetic_never_authorizes_drill(self):
        status, missing, unsafe = review(complete())
        self.assertEqual(status, "INPUT_COMPLETE_NOT_GATE_GO")
        self.assertEqual(missing, [])
        self.assertEqual(unsafe, [])

    def test_obvious_placeholder_metadata_never_counts_as_complete(self):
        for field, value in (
            ("rto_start_event", "REPLACE_WITH_REAL_START"),
            ("rto_end_event", "TBD later"),
            ("rpo_method_and_data_markers", "예시-미정"),
            ("failure_stop_rule", "PENDING approval"),
        ):
            with self.subTest(field=field):
                doc = complete()
                doc["measurement_plan"][field] = value
                self.assertIn("measurement_plan." + field, review(doc)[1])

    def test_synthetic_or_unsafe_evidence_url_holds(self):
        for url in (
            "https://example.invalid/fake",
            "https://example.com/reference",
            "https://localhost/evidence",
            "https://127.0.0.1/evidence",
            "http://github.com/evidence",
            "https://fixture.test/evidence",
            "https://user:password@github.com/record",
            "REPLACE_WITH_REAL_URL",
            "https://github.com/a b",
        ):
            with self.subTest(url=url):
                doc = complete()
                doc["checkpoints"]["seoul_g4_baseline"]["evidence_ref"] = url
                self.assertIn("checkpoints.seoul_g4_baseline.evidence_ref", review(doc)[1])

    def test_budget_and_known_risk_urls_are_not_exempt(self):
        for field, section in (
            ("budget_review_evidence_ref", "cost_cleanup"),
            ("known_risks_evidence_ref", None),
        ):
            with self.subTest(field=field):
                doc = complete()
                if section:
                    doc[section][field] = "https://example.invalid/synthetic"
                    expected = section + "." + field
                else:
                    doc[field] = "https://example.invalid/synthetic"
                    expected = field
                self.assertIn(expected, review(doc)[1])

    def test_placeholder_owner_and_cleanup_are_not_complete(self):
        doc = complete()
        doc["checkpoints"]["delivery_failback_definition"]["owner"] = "TBD"
        doc["cost_cleanup"]["cleanup_owner"] = "REPLACE_WITH_REAL_OWNER"
        doc["cost_cleanup"]["cleanup_targets"] = ["PENDING-CLEANUP"]
        gaps = review(doc)[1]
        for key in ("checkpoints.delivery_failback_definition.owner",
                    "cost_cleanup.cleanup_owner", "cost_cleanup.cleanup_targets"):
            self.assertIn(key, gaps)

    def test_missing_one_evidence_reference_holds(self):
        doc = complete()
        doc["checkpoints"]["delivery_failback_definition"]["evidence_ref"] = ""
        self.assertEqual(review(doc)[0], "HOLD")

    def test_evidence_owner_required(self):
        doc = complete()
        doc["checkpoints"]["seoul_g4_baseline"]["owner"] = "PENDING"
        self.assertIn("checkpoints.seoul_g4_baseline.owner", review(doc)[1])

    def test_unreviewed_http_link_does_not_count(self):
        doc = complete()
        doc["checkpoints"]["budget_cleanup"]["evidence_ref"] = "http://example.invalid/fixture"
        self.assertEqual(review(doc)[0], "HOLD")

    def test_critical_writing_fencing_cannot_be_missing(self):
        doc = complete()
        del doc["checkpoints"]["single_writer_fencing_and_unknown_reconciliation"]
        self.assertIn("checkpoints.keys", review(doc)[2])

    def test_missing_rpo_definition_holds(self):
        doc = complete()
        doc["measurement_plan"]["rpo_method_and_data_markers"] = None
        self.assertIn("measurement_plan.rpo_method_and_data_markers", review(doc)[1])

    def test_cost_cleanup_does_not_accept_zero_or_missing_targets(self):
        for key, bad in (
            ("estimated_cost_krw", 0),
            ("remaining_approved_budget_krw", None),
            ("budget_review_evidence_ref", "http://example.invalid/unsafe"),
            ("planned_hours", -1),
            ("cleanup_targets", []),
            ("cleanup_owner", None),
        ):
            with self.subTest(key=key):
                doc = complete()
                doc["cost_cleanup"][key] = bad
                self.assertIn("cost_cleanup." + key, review(doc)[1])

    def test_cost_greater_than_remaining_approved_budget_holds(self):
        doc = complete()
        doc["cost_cleanup"]["estimated_cost_krw"] = 1200
        doc["cost_cleanup"]["remaining_approved_budget_krw"] = 1000
        self.assertIn("cost_cleanup.exceeds_approved_remaining_budget", review(doc)[1])

    def test_declared_remaining_budget_above_total_cap_is_rejected(self):
        doc = complete()
        doc["cost_cleanup"]["remaining_approved_budget_krw"] = 150001
        self.assertIn("cost_cleanup.remaining_approved_budget_krw", review(doc)[1])

    def test_forged_go_or_recorded_drill_is_invalid(self):
        for key, bad in (
            ("gate_decision", "GO"),
            ("activation_authorized", True),
            ("g6_drill_executed", True),
            ("observed_rto_seconds", 42),
            ("observed_rpo_seconds", 0),
            ("numeric_target_status", "APPROVED"),
        ):
            with self.subTest(key=key):
                doc = complete()
                doc[key] = bad
                self.assertEqual(review(doc)[0], "INVALID_INERT_CONTRACT")

    def test_bad_json_shape_not_accidentally_complete(self):
        for bad in (None, "ready", [], {}, {"schema": "wrong"}):
            with self.subTest(bad=bad):
                self.assertEqual(review(bad)[0], "INVALID_INERT_CONTRACT")

    def test_reordered_or_extra_step_rejected(self):
        doc = complete()
        doc["drill_sequence"].reverse()
        self.assertIn("drill_sequence.unreviewed", review(doc)[2])

    def test_arbitrary_checkpoint_state_cannot_claim_pass(self):
        doc = complete()
        doc["checkpoints"]["seoul_g4_baseline"]["state"] = "PASS"
        self.assertEqual(review(doc)[0], "INVALID_INERT_CONTRACT")

    def test_cli_template_returns_hold_2_and_no_go(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "check_g5_preflight.py"),
             str(ROOT / "g5-review-template.json")],
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(proc.returncode, 2, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "HOLD")
        self.assertFalse(report["g5_go"])
        self.assertFalse(report["g6_pass"])
        self.assertFalse(report["activation_authorized"])
        self.assertFalse(report["aws_or_drill_executed"])

    def test_cli_synthetic_complete_is_only_input_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "fixture.json"
            file.write_text(json.dumps(complete()), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(ROOT / "check_g5_preflight.py"),
                                   str(file)], text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["status"], "INPUT_COMPLETE_NOT_GATE_GO")
            self.assertFalse(report["g5_go"])
            self.assertFalse(report["activation_authorized"])

    def test_duplicate_json_key_rejected_instead_of_later_value_winning(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "bad.json"
            file.write_text('{"schema":"ok","schema":"evil"}', encoding="utf-8")
            proc = subprocess.run([sys.executable, str(ROOT / "check_g5_preflight.py"),
                                   str(file)], text=True, capture_output=True)
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(json.loads(proc.stdout)["status"], "INVALID_INERT_CONTRACT")

    def test_no_shell_or_cloud_execution_in_checker(self):
        source = (ROOT / "check_g5_preflight.py").read_text(encoding="utf-8")
        for forbidden in ("subprocess.", "boto3", "os.system(", "kubectl", "terraform apply",
                          "argocd app sync", "aws eks", "requests."):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()

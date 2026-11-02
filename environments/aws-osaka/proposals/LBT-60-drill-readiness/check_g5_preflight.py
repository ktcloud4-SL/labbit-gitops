"""LBT-60 G5 review-only evidence preflight; NEVER executes DR or authorizes GO.

It validates user-supplied, non-sensitive *references* and plans. It neither
queries Jira/AWS nor verifies that linked evidence is true/current. Even an
input-complete result is NOT G5 approval or a G6 drill PASS.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
from pathlib import Path
from urllib.parse import urlsplit

SCHEMA = "labbit-g5-drill-preflight/v1"
CHECKPOINTS = (
    "seoul_g4_baseline",
    "warm_standby_decision_and_capacity",
    "detection_operator_and_stop",
    "osaka_infra_data_and_secret",
    "delivery_failback_definition",
    "single_writer_fencing_and_unknown_reconciliation",
    "drill_scope_and_validation",
    "budget_cleanup",
)
ORDER = (
    "detection_and_operator_decision",
    "primary_writer_and_provider_fence",
    "osaka_db_promote_and_data_check",
    "osaka_compute_application_recovery",
    "private_health_and_api_wss",
    "traffic_cutover",
    "connector_reconnect_and_reconciliation",
    "failback_data_resync_and_writer_guard",
    "failback_application_and_traffic",
    "cleanup_and_cost_reconciliation",
)
PLAN_FIELDS = (
    "rto_start_event", "rto_end_event", "rpo_method_and_data_markers",
    "clock_source_and_sync", "failure_stop_rule", "failback_stop_rule",
)
COST_FIELDS = ("estimated_cost_krw", "remaining_approved_budget_krw", "budget_review_evidence_ref",
               "planned_hours", "cleanup_owner", "cleanup_targets")


PLACEHOLDER_PREFIXES = (
    "TBD", "PENDING", "UNKNOWN", "TODO", "REPLACE_", "PLACEHOLDER",
    "EXAMPLE", "SAMPLE", "N/A", "NOT_", "미정", "예시", "작성 예정",
)
INVALID_EVIDENCE_HOSTS = {
    "localhost", "example.com", "example.org", "example.net",
}


def _text(v):
    if not isinstance(v, str) or not v.strip():
        return False
    value = v.strip()
    return not value.upper().startswith(PLACEHOLDER_PREFIXES) and not (
        value.startswith("<") or value.startswith("{{")
    )


def _https_evidence(v):
    """Reject obvious placeholder/unsafe URLs; does not retrieve or trust them."""
    if not _text(v) or any(ch.isspace() for ch in v):
        return False
    try:
        url = urlsplit(v)
        host = (url.hostname or "").lower().rstrip(".")
        port = url.port  # Access validates malformed and out-of-range ports.
    except ValueError:
        return False
    if (url.scheme != "https" or not host or url.username is not None
            or url.password is not None or not url.netloc or port == 0):
        return False
    if (host in INVALID_EVIDENCE_HOSTS
            or any(host.endswith("." + name) for name in INVALID_EVIDENCE_HOSTS)
            or host.startswith("127.")
            or host.endswith((".invalid", ".test", ".example", ".localhost", ".local"))):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None  # Hostnames are not resolved by this offline tool.
    if address is not None:
        mapped = getattr(address, "ipv4_mapped", None)
        # Even without network calls, an RFC1918/link-local/unspecified
        # address is not a shareable independent audit evidence reference.
        # Check the mapped IPv4 too (e.g., ::ffff:10.0.0.1).
        if not address.is_global or (mapped is not None and not mapped.is_global):
            return False
    return True


def _dict(v):
    return v if isinstance(v, dict) else {}


def review(doc):
    """Return (status, missing_paths, unsafe_paths), never a GO/approval result."""
    missing, unsafe = [], []
    if not isinstance(doc, dict):
        return "INVALID_INERT_CONTRACT", [], ["root.not_object"]
    if doc.get("schema") != SCHEMA:
        unsafe.append("schema")
    if doc.get("scope") != "LBT-60-PRE-G5-REVIEW":
        unsafe.append("scope")
    if doc.get("gate_decision") != "HOLD":
        unsafe.append("gate_decision.must_remain_HOLD")
    if doc.get("activation_authorized") is not False:
        unsafe.append("activation_authorized.must_be_false")
    if doc.get("g6_drill_executed") is not False:
        unsafe.append("g6_drill_executed.must_be_false")
    if doc.get("observed_rto_seconds") is not None:
        unsafe.append("observed_rto_seconds.must_be_null_before_drill")
    if doc.get("observed_rpo_seconds") is not None:
        unsafe.append("observed_rpo_seconds.must_be_null_before_drill")
    # Exact order is a PRE-DRILL PLAN, not an executable command sequence.
    if doc.get("drill_sequence") != list(ORDER):
        unsafe.append("drill_sequence.unreviewed")
    checkpoints = _dict(doc.get("checkpoints"))
    if set(checkpoints) != set(CHECKPOINTS):
        unsafe.append("checkpoints.keys")
    for name in CHECKPOINTS:
        entry = checkpoints.get(name)
        if not isinstance(entry, dict):
            missing.append("checkpoints." + name)
            continue
        state = entry.get("state")
        if state not in ("PENDING", "EVIDENCED"):
            unsafe.append("checkpoints." + name + ".state")
            continue
        if state == "PENDING":
            missing.append("checkpoints." + name + ".evidence")
        else:
            if not _text(entry.get("owner")):
                missing.append("checkpoints." + name + ".owner")
            # This only validates reference syntax; does NOT open links.
            link = entry.get("evidence_ref")
            if not _https_evidence(link):
                missing.append("checkpoints." + name + ".evidence_ref")
    measurement = _dict(doc.get("measurement_plan"))
    for field in PLAN_FIELDS:
        if not _text(measurement.get(field)):
            missing.append("measurement_plan." + field)
    # RPO <=1m / RTO <=30m are still *candidate* thresholds, not SLAs.
    if doc.get("numeric_target_status") != "CANDIDATE_NOT_APPROVED":
        unsafe.append("numeric_target_status")
    cost = _dict(doc.get("cost_cleanup"))
    for field in COST_FIELDS:
        val = cost.get(field)
        if field in ("estimated_cost_krw", "planned_hours", "remaining_approved_budget_krw"):
            if (isinstance(val, bool) or not isinstance(val, (int, float))
                    or not (0 <= val <= 150000 if field == "remaining_approved_budget_krw"
                            else 0 < val < 1e9)):
                missing.append("cost_cleanup." + field)
        elif field == "budget_review_evidence_ref":
            if not _https_evidence(val):
                missing.append("cost_cleanup." + field)
        elif field == "cleanup_targets":
            if not isinstance(val, list) or not val or any(not _text(x) for x in val):
                missing.append("cost_cleanup." + field)
        elif not _text(val):
            missing.append("cost_cleanup." + field)
    # The official AWS paid-test ceiling is KRW 150,000 *for the project*.
    # Do not assume its current remainder or silently accept excess spend.
    estimate = cost.get("estimated_cost_krw")
    remaining = cost.get("remaining_approved_budget_krw")
    if (type(estimate) in (int, float) and type(remaining) in (int, float)
            and 0 <= remaining <= 150000 and estimate > remaining):
        missing.append("cost_cleanup.exceeds_approved_remaining_budget")
    if not _https_evidence(doc.get("known_risks_evidence_ref")):
        missing.append("known_risks_evidence_ref")
    if unsafe:
        return "INVALID_INERT_CONTRACT", sorted(set(missing)), sorted(set(unsafe))
    if missing:
        return "HOLD", sorted(set(missing)), []
    return "INPUT_COMPLETE_NOT_GATE_GO", [], []


def _no_duplicate_keys(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k] = v
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Non-sensitive G5 review inputs, NOT Terraform/Secret")
    args = parser.parse_args()
    try:
        doc = json.loads(args.plan.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_keys)
        status, missing, unsafe = review(doc)
    except (OSError, ValueError, UnicodeError):
        status, missing, unsafe = "INVALID_INERT_CONTRACT", [], ["input.invalid_json_or_unreadable"]
    print(json.dumps({
        "status": status,
        "g5_go": False, "g6_pass": False, "activation_authorized": False,
        "aws_or_drill_executed": False,
        "missing_paths": missing, "unsafe_paths": unsafe,
        "notice": "Offline reference and plan syntax only; owner must review original evidence and separately authorize G5."
    }, ensure_ascii=False, indent=2))
    raise SystemExit(0 if status == "INPUT_COMPLETE_NOT_GATE_GO" else
                     2 if status == "HOLD" else 1)


if __name__ == "__main__":
    main()

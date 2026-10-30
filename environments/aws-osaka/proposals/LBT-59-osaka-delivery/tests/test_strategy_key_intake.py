"""LBT-59: detect common-app opt-in strategy key drift before PR #96 intake.

The currently unmerged #96 implements .Values.strategy, while our inert
handoff candidate still contains deploymentStrategy. When shared Chart
support lands, silently treating that stale key as "pending" would mask a
real integration failure. This test must fail closed until the owner-reviewed
candidate is migrated. No live cluster, merge, or deployment is performed.
"""
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[5]
CHART = REPO / "charts/common-app/templates/deployment.yaml"
BACKEND = ROOT / "handoff-candidates/backend-handoff-values.yaml"
WEB = ROOT / "handoff-candidates/web-handoff-values.yaml"


def strategy_state(chart_source, backend, web):
    """Return a review state; invalid key combinations are hard errors."""
    assert backend.get("replicaCount") == web.get("replicaCount") == 0, (
        "All Osaka handoff candidates must remain replicaCount=0"
    )
    assert "deploymentStrategy" not in web and "strategy" not in web, (
        "Web must retain Kubernetes default RollingUpdate until owner review"
    )
    assert not ("strategy" in backend and "deploymentStrategy" in backend), (
        "Competing backend strategy keys cannot both be present"
    )
    supports_opt_in = ".Values.strategy" in chart_source
    if supports_opt_in:
        assert "deploymentStrategy" not in backend, (
            "CHART_STRATEGY_KEY_DRIFT: common-app supports .Values.strategy, "
            "but backend still carries ignored legacy deploymentStrategy"
        )
        assert backend.get("strategy") == {"type": "Recreate"}, (
            "CHART_STRATEGY_KEY_DRIFT: backend opt-in Recreate value missing"
        )
        return "STRATEGY_KEY_READY_STATIC_RENDER_STILL_REQUIRED"
    assert "strategy" not in backend, (
        "CHART_STRATEGY_NOT_SUPPORTED: candidate uses strategy before Chart support"
    )
    assert backend.get("deploymentStrategy") == {"type": "Recreate"}, (
        "PENDING_CHART has to track the reviewed legacy Recreate intent"
    )
    return "PENDING_CHART_OWNER"


def test_live_repo_only_checks_inert_chart_candidate_contract():
    chart = CHART.read_text(encoding="utf-8")
    backend = yaml.safe_load(BACKEND.read_text(encoding="utf-8"))
    web = yaml.safe_load(WEB.read_text(encoding="utf-8"))
    status = strategy_state(chart, backend, web)
    assert status in ("PENDING_CHART_OWNER", "STRATEGY_KEY_READY_STATIC_RENDER_STILL_REQUIRED")
    # A successful strategy key check is never render, rollout, or G5 approval.
    assert backend["replicaCount"] == web["replicaCount"] == 0


@pytest.mark.parametrize(("source", "backend", "web", "expected"), [
    ("spec:\n  replicas: {{ .Values.replicaCount }}\n",
     {"replicaCount": 0, "deploymentStrategy": {"type": "Recreate"}},
     {"replicaCount": 0}, "PENDING_CHART_OWNER"),
    ("{{- with .Values.strategy }}\nstrategy:\n{{- end }}",
     {"replicaCount": 0, "strategy": {"type": "Recreate"}},
     {"replicaCount": 0}, "STRATEGY_KEY_READY_STATIC_RENDER_STILL_REQUIRED"),
])
def test_only_explicitly_reviewable_transition_states(source, backend, web, expected):
    assert strategy_state(source, backend, web) == expected


@pytest.mark.parametrize(("source", "backend", "web"), [
    ("{{- with .Values.strategy }}",
     {"replicaCount": 0, "deploymentStrategy": {"type": "Recreate"}}, {"replicaCount": 0}),
    ("{{- with .Values.strategy }}",
     {"replicaCount": 0}, {"replicaCount": 0}),
    ("{{- with .Values.strategy }}",
     {"replicaCount": 0, "strategy": {"type": "RollingUpdate"}}, {"replicaCount": 0}),
    ("{{- with .Values.strategy }}",
     {"replicaCount": 0, "strategy": {"type": "Recreate"},
      "deploymentStrategy": {"type": "Recreate"}}, {"replicaCount": 0}),
    ("spec: {replicas: 0}",
     {"replicaCount": 0, "strategy": {"type": "Recreate"}}, {"replicaCount": 0}),
    ("spec: {replicas: 0}",
     {"replicaCount": 0, "deploymentStrategy": {"type": "RollingUpdate"}}, {"replicaCount": 0}),
    ("{{- with .Values.strategy }}",
     {"replicaCount": 1, "strategy": {"type": "Recreate"}}, {"replicaCount": 0}),
    ("{{- with .Values.strategy }}",
     {"replicaCount": 0, "strategy": {"type": "Recreate"}}, {"replicaCount": 1}),
    ("{{- with .Values.strategy }}",
     {"replicaCount": 0, "strategy": {"type": "Recreate"}},
     {"replicaCount": 0, "strategy": {"type": "Recreate"}}),
])
def test_key_drift_early_activation_or_unreviewed_web_strategy_fail_closed(source, backend, web):
    with pytest.raises(AssertionError):
        strategy_state(source, backend, web)

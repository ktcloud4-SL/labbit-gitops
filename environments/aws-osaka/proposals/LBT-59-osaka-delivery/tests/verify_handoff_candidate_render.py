"""Assert nondeployed Infra PR38 handoff candidate Helm output; no AWS/K8s.

This verifies SA ownership, CSI volume wiring, nodeSelector, Istio annotations,
resources, replicaCount=0 and the pending optional Recreate chart dependency.
It NEVER checks actual Secret existence, PodIdentity, old writer fencing or G5 GO.
"""
import argparse
from pathlib import Path

import yaml

from verify_helm_render import validate


class RecreatePendingError(AssertionError):
    """Only missing opt-in Chart strategy qualifies as pending (exit 3)."""


def recreate_gate(strategy, require_recreate=False):
    """Explicit future Chart-owner handoff gate, never an activation GO.

    Ordinary inert PR review records missing strategy as PENDING.
    A later approved Chart revision must pass require_recreate=True before
    Delivery may claim the opt-in strategy is actually rendered.
    """
    if strategy is None:
        if require_recreate:
            raise RecreatePendingError(
                "PENDING_CHART: Backend spec.strategy missing; "
                "do not claim Recreate is rendered"
            )
        return "PENDING_CHART"
    assert strategy == {"type": "Recreate"}, (
        "Unexpected Backend rollout strategy", strategy
    )
    return "RECREATE_RENDERED_STATIC_ONLY"


def verify(backend_path, web_path, require_recreate=False):
    pending_strategy = False
    for name, path in (("backend", backend_path), ("web", web_path)):
        # Reuse the inert guard with only explicit PR38 profile exceptions.
        # Service wiring, exact env/probes/security and unexpected objects must
        # fail before a missing Chart strategy can be classified as pending.
        validate(str(path), name, handoff=True)
        docs = [doc for doc in yaml.safe_load_all(Path(path).read_text(encoding="utf-8")) if doc is not None]
        deployment = next(d for d in docs if d["kind"] == "Deployment")
        strategy = deployment["spec"].get("strategy")
        if name == "backend":
            strategy_state = recreate_gate(strategy)
            pending_strategy = strategy_state == "PENDING_CHART"
        else:
            # Missing strategy is Kubernetes default RollingUpdate.
            assert strategy is None or (
                isinstance(strategy, dict) and strategy.get("type") == "RollingUpdate"
            ), ("Web Recreate/unreviewed rollout strategy", strategy)
    # Validate BOTH manifests before classifying an unimplemented Chart as
    # a benign pre-G5 dependency: otherwise a malformed Web render is hidden.
    if require_recreate and pending_strategy:
        recreate_gate(None, require_recreate=True)
    if pending_strategy:
        print("PENDING_CHART: Backend spec.strategy missing; not Recreate acceptance")
    else:
        print("RECREATE_RENDERED_STATIC_ONLY: Seoul regression and approvals still pending")
    print("OK: Candidate Helm values validated at 0 replicas; unregistered and NOT deploy approved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Validate nondeployed Osaka handoff Helm renders only"
    )
    parser.add_argument("backend", type=Path)
    parser.add_argument("web", type=Path)
    parser.add_argument(
        "--require-recreate", action="store_true",
        help="For a future approved common-app Chart revision; fail when "
             "Backend spec.strategy.type=Recreate is absent. Not deploy approval.",
    )
    opts = parser.parse_args()
    try:
        verify(opts.backend, opts.web, require_recreate=opts.require_recreate)
    except RecreatePendingError as exc:
        print(str(exc))
        raise SystemExit(3) from None


> **보존본 (LBT-203).** 2026-11-06 G6 DR 회차에 수동 적용했던 `labbit-dr-overview` 대시보드 원본입니다. 커밋되지 않은 채 남아 있던 것을 기록으로 옮겼습니다.
> 실시간 패널(노드·Pod 배치·경보·Ready replica)은 `environments/aws-seoul/observability-dashboards/`의 **Labbit / Observability Health**로 합쳤습니다.
> 지역 Canvas, RTO/RPO, RUN_ID 기록은 teardown된 11/06 환경의 고정값이라 상시 대시보드에 넣지 않고 여기에만 남깁니다. 이 경로는 어떤 kustomization에도 포함되지 않습니다.

# LBT-60 DR overview — manually provisioned Seoul dashboard

This standalone path is not referenced by any root/Application. Discord notification
work is deferred by the user. It contains no receiver, webhook, new alert rule,
Prometheus installation, IAM resource, or failover action.

## Views and data boundaries

- **Live first:** Ready nodes, desired/Ready Backend, Ready Web, healthy Prometheus
  targets, alerts, replica history, node CPU/memory, active Pod slot utilization and
  the Pod-to-Node table. Historical HTTP/Realtime and Seoul RDS charts follow.
  Completed Jobs are excluded from current Pod slot usage.
- **Expandable regional Canvas:** dated AWS EKS/RDS describe snapshot. It is a summary,
  not an automatically discovered EC2/Pod map, mesh graph, SQL Writer test or live
  failover status. The timestamp remains visible. Refresh the input before reusing.
- **Actual Seoul telemetry:** current Prometheus datasource `prometheus`; Pod/Node
  placement table, Ready replica history, request rates, connections and `ALERTS`.
- **Osaka Kubernetes:** explicitly unconnected/unknown until actual collection is
  available. Seoul series are never relabeled as Osaka. No entire Osaka monitoring
  stack is deployed by this proposal.
- **Regional RDS:** datasource `cloudwatch-seoul` with explicit region and instance
  dimensions. Its name does not prove IAM permission or available Osaka datapoints;
  verify both after import. Connections are not Writer/replication safety evidence.
- **DR evidence:** team Timeline, RUN_ID and owner-reported events. The current
  input references Confluence Timeline v10: manual procedure validation, fault
  injection/detection outside this run's scope, official RTO not measured and RPO
  not verified. Missing values are not zero. Numeric owner results require an
  explicit source and remain labeled OWNER REPORTED, not independent verification.
- **Annotations:** operator events tagged `labbit-dr` and the real `run:<RUN_ID>`.
  No historical events are published automatically and notification receipt time
  is not reconstructed from Prometheus alert activation time.

Canvas, Node Graph and Kiali solve different problems. A dynamic region/AZ/node/pod
graph needs explicit inventory relationships (`nodes`/`edges`) and maintained
collection; installing a panel does not discover the relationships. Kiali is for
Istio mesh communication, not an AWS resource placement inventory. Grafana Cloud
Kubernetes Monitoring is a separate product from this self-hosted Grafana setup.

## Inputs and build

`inventory.snapshot.json` is a non-secret EKS/RDS metadata snapshot from authenticated
AWS reads, refreshed at 2026-11-06 05:29:56 UTC. Seoul Kubernetes reads succeeded:
six Ready nodes, Backend 0/0 (deliberately stopped for DR), Web 2/2. Osaka
Kubernetes management access and telemetry remain unverified.
`evidence.intake.json` contains public team evidence references and owner reports;
it contains no client credentials, ACK rows or DB endpoints.

From this repository root:

```sh
python3 environments/aws-seoul/observability-dr-dashboard/build_dashboard.py \
  --inventory environments/aws-seoul/observability-dr-dashboard/inventory.snapshot.json \
  --evidence environments/aws-seoul/observability-dr-dashboard/evidence.intake.json \
  --output environments/aws-seoul/observability-dr-dashboard/labbit-dr-overview.json
kubectl kustomize environments/aws-seoul/observability-dr-dashboard
```

The second command renders a single ConfigMap. It does not apply anything.
After authorized cluster access and live diff review, an operator may apply this
standalone ConfigMap to the existing `observability` namespace. The existing
Grafana sidecar discovers label `grafana_dashboard=1`. No Grafana restart or new
Pod is needed for dashboard-only provisioning. Application source ownership must
be agreed before adding this path to a shared Argo Application; none is changed
here. `labbit-dr-overview` is a new UID; existing dashboards are not overwritten.

## Deployment and remaining checks — 2026-11-06

- After the user updated the Seoul EKS API allowlist, authenticated cluster reads
  succeeded. Osaka API access was not changed or treated as restored.
- Grafana Ingress and VirtualService existed. Its ALB source-IP condition still
  referenced the previous location. Only the Grafana-specific condition was
  replaced with the verified current Mac IPv4 /32. HTTPS login and health now
  return HTTP200. DNS, shared app/Preview rules and all other annotations were
  preserved.
- Applied this single dashboard ConfigMap. Grafana API confirms new UID
  `labbit-dr-overview`, provisioned=true. The revised layout has 18 operating panels
  and one collapsed row containing eight reference panels. No Pod or chart restart.
- [Dashboard](https://grafana.jinnythecloud.cloud/d/labbit-dr-overview/labbit-dr-overview)
- Live Prometheus queries succeeded. Backend scrape is absent while Backend is
  intentionally stopped; missing/pending series are not converted into zero.
  Pod labels are expanded and merged into table columns explicitly.
- Separately queried regional RDS panels: Seoul CloudWatch query succeeded;
  Osaka returned AccessDenied for GetMetricData. No IAM grant was added. Osaka
  remains unverified until scoped permission and real datapoints are confirmed.
- Native browser interaction was stopped to leave the user's browser available.
  A separate Codex browser then logged in and verified live values, Pod slot/CPU
  bars and historical HTTP curves. The original Canvas and Pod table rendering
  were also inspected. Screenshot and API evidence are kept separate.
- Discord integration remains deferred because the user cannot create a webhook.

This path is still outside shared Argo Application sources. Coordinate its final
GitOps ownership before adding it to a shared Application. No cluster allowlist,
SG, DNS, Argo Sync, workload, DB or alert rule was changed by this dashboard work.
The dashboard and Grafana-specific access condition are the only cluster writes.
No RTO/RPO values, annotations, notifications or alerts were emitted.

## Application dashboard No data investigation

The Backend was deliberately set to 0/0. Prometheus had 35 healthy infrastructure
targets but no current Backend target or `labbit_*` series. All existing app
queries returned historical series over six hours; collection was not generally
broken. The old 30-minute default and namespace variable based on the disappearing
Backend target made the empty current view difficult to interpret.

The common Application dashboard now defaults to six hours, obtains namespaces
from Deployment metadata, and displays desired/Ready replicas and the last actual
Backend scrape timestamp. Current statistics remain current; historical samples
are not used as live values. Empty current values are neutral, and historical
curves do not bridge missing scrape intervals. Only the AWS ConfigMap was patched;
the Local cluster was not changed. Source updates are still uncommitted here.

## Checks before calling the deployed view complete

1. Check JSON import/Canvas rendering in the actual Grafana version.
2. Confirm Prometheus queries return real metrics and distinguish stopped replicas,
   absent targets, stale data and datasource failure.
3. Check actual CloudWatch Osaka read access and dimensions.
4. Check Pod placement table fields against actual Prometheus table frames.
5. Compare imported evidence/times with owner originals, clock bounds and approved
   measurement definitions. This dashboard is not an acceptance/GO authority.
6. Keep independent ACK/Timeline evidence: Grafana is currently hosted in Seoul
   and can be unavailable during a Seoul outage.

References:

- https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/canvas/
- https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/node-graph/
- https://kiali.io/docs/features/topology/
- https://samsunglions.atlassian.net/wiki/spaces/SL/pages/57311259

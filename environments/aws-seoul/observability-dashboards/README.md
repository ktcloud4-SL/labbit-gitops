# AWS RDS CloudWatch dashboard

This AWS-only Kustomization includes the existing common app dashboard and one RDS board.
It is not added to the Local/shared dashboard path or existing root Application.
Pinned/manual AWS kube-prometheus-stack rollout must explicitly select this path.

Prerequisite: Infra's dedicated Pod Identity role for
`observability/kube-prometheus-stack-grafana`, limited to Seoul `GetMetricData`/`ListMetrics`.
The Grafana default SDK provider uses those injected credentials; IMDS fallback is disabled.
No static keys, exported AWS profile, DB password, extra exporter Pod or paid monitoring feature.

Dashboard UID: `labbit-rds-seoul`. Datasource UID: `cloudwatch-seoul`.
Native RDS metrics cover CPU, DB connections, available memory/Swap, free storage,
disk I/O latency/IOPS/queue depth and CPU/gp2 credits. Data is 60s, credit data 300s.
I/O latency is not SQL latency, connections are not web sessions, No data is not zero.
The fixed RDS dimension is a query filter, not an IAM boundary: the role can read this
account's metrics in Seoul because CloudWatch does not support per-metric resource scoping.
EC2/tag dropdowns, alarms, CloudWatch logs and Performance Insights are intentionally not authorized.

Rollout changes Grafana's Pod env and requires a restart to inject Pod Identity. The existing
Recreate strategy/PVC/admin Secret stay unchanged. App/DB/other collectors are not restarted.
Verify rendered diff first, then role association, datasource health, actual panel queries and
existing Prometheus/Loki/Tempo health. Operator CLI success does not prove Grafana authentication.

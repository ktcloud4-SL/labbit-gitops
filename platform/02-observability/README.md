# Observability platform configuration

This directory documents the observability platform components. Local
environment overrides live under `environments/local/platform/`; upstream
charts are not vendored into this repository.

## Pinned charts

| Component | Repository | Chart | Version |
| --- | --- | --- | --- |
| Metrics API | `https://kubernetes-sigs.github.io/metrics-server/` | `metrics-server` | `3.14.0` |
| Cluster monitoring | `https://prometheus-community.github.io/helm-charts` | `kube-prometheus-stack` | `91.8.0` |

The values target Kubernetes `1.36.x` and the Local node label contract:

```text
labbit.io/environment=local
labbit.io/node-role=observability
```

Central monitoring components are scheduled on the Observability node. The
node exporter remains a DaemonSet on every Linux node.

## Current storage boundary

Prometheus, Grafana, and Alertmanager explicitly request the `local-path`
StorageClass defined under `platform/01-storage`. The requested capacities are
10 GiB, 2 GiB, and 1 GiB respectively.

These volumes are node-local and are not replicated. The current components
are pinned to the Observability node, so Pod restart persistence is supported
on that node, but node or disk loss remains a data-loss boundary.

## Control-plane targets

The current kubeadm scheduler, controller-manager, etcd, and kube-proxy metrics
endpoints listen on loopback only. Their ServiceMonitors are disabled to avoid
known-down targets. Re-enable them only after their secure metrics exposure is
designed and validated.

## Local rendering

```bash
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

helm template metrics-server metrics-server/metrics-server \
  --namespace observability \
  --version 3.14.0 \
  -f environments/local/platform/metrics-server-values.yaml

helm template kube-prometheus-stack \
  prometheus-community/kube-prometheus-stack \
  --namespace observability \
  --version 91.8.0 \
  -f environments/local/platform/kube-prometheus-stack-values.yaml
```

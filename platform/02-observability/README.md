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

## Local 로그 저장과 AWS 이전 경계

Local 로그는 Loki(단일 인스턴스, TSDB)에서 S3 호환 SeaweedFS의 `loki` 버킷으로
저장된다. 배포 설정은 [`loki-values.yaml`](../../environments/local/platform/loki-values.yaml)과
[`seaweedfs-values.yaml`](../../environments/local/platform/seaweedfs-values.yaml)에 있다.
Loki의 5 GiB PVC는 로컬 작업 데이터에, SeaweedFS의 10 GiB PVC는 Local S3 객체에
사용된다. 둘 다 `local-path`를 사용하므로 Observability 노드나 디스크가 손실되면
데이터도 손실될 수 있다.

Local에서 SeaweedFS는 `seaweedfs-s3-config` Secret을 읽고, Loki는
`loki-s3-credentials` Secret을 `/etc/loki/aws/credentials`에 읽기 전용으로
마운트한다. Git에는 Secret 이름과 마운트 설정만 있으며 자격 증명 값은 없다.
S3 저장·조회, 로그 수집·조회, 객체 생성, 재시작 후 확인 결과는
[SeaweedFS 이슈](https://samsunglions.atlassian.net/browse/LBT-88)와
[Loki 이슈](https://samsunglions.atlassian.net/browse/LBT-89)에 기록되어 있다.

AWS로 이전할 때는 Loki의 TSDB 스키마와 S3 객체 저장 방식은 유지하고,
SeaweedFS 엔드포인트와 Local 버킷을 Amazon S3 설정으로 바꾼다. 정적 S3 자격 증명
Secret, `AWS_SHARED_CREDENTIALS_FILE` 환경 변수, 해당 볼륨 마운트는 제거하고
EKS Pod Identity와 IAM으로 Loki ServiceAccount에 버킷 접근 권한을 부여한다.
이 플랫폼 저장소 자격 증명은 애플리케이션 Secret과 별개다. 애플리케이션의
Secret 파일 경로는 [`CONTRIBUTING.md`](../../CONTRIBUTING.md)의 Runtime Contract를
따라 환경이 바뀌어도 유지한다.

현재의 소량 테스트 로그만으로 장기 보관 기간은 정하지 않는다. 실제 로그량과
대상 환경의 저장 용량을 확인한 뒤 설정한다.

## Local Tempo 저장 경계 (LBT-103)

[`platform-tempo`](../applications/tempo.yaml)는 단일 Tempo Pod를 Observability
노드에 배치한다. Trace backend는 SeaweedFS의 별도 `tempo` 버킷이며,
[`tempo-values.yaml`](../../environments/local/platform/tempo-values.yaml)에 S3
endpoint와 5 GiB `local-path` WAL PVC를 설정한다. Alloy와 실제 Application
연동은 후속 작업 LBT-104/105에서 진행한다.

Argo CD 동기화 전에 `tempo` 버킷을 생성하고, 버킷에 접근할 수 있는 AWS shared
credentials 형식의 파일을 Kubernetes Secret으로 등록한다. 파일에는 `[default]`
프로필과 `aws_access_key_id`, `aws_secret_access_key`가 필요하다. 실제 값은
Git, Helm values, 이 문서에 넣지 않는다. 다음 명령은 Secret 내용을 출력하지 않는다.

```bash
# 별도 터미널에서 SeaweedFS S3 API를 로컬로 전달한다.
kubectl -n observability port-forward svc/seaweedfs-all-in-one 8333:8333

# 이미 안전하게 보관 중인 Tempo용 credential 파일 경로를 지정한다.
export AWS_SHARED_CREDENTIALS_FILE=/secure/path/tempo-credentials
aws --endpoint-url http://127.0.0.1:8333 s3 mb s3://tempo
kubectl -n observability create secret generic tempo-s3-credentials \
  --from-file=credentials="$AWS_SHARED_CREDENTIALS_FILE" \
  --dry-run=client -o yaml | kubectl apply -f -
unset AWS_SHARED_CREDENTIALS_FILE
```

Argo CD에서 `platform-tempo`가 Synced/Healthy인지 확인하고,
`kubectl -n observability rollout status statefulset/tempo`로 Pod 기동을 확인한다.
Tempo의 조회 API는 ClusterIP `tempo.observability.svc.cluster.local:3200`, 테스트용
OTLP HTTP 입력은 같은 Service의 `4318` 포트다. 최소 Trace를 OTLP로 전송한 뒤
`/api/traces/<trace_id>` 조회, `tempo` 버킷 객체 생성, Tempo Pod 재시작 후 같은
Trace 재조회를 차례로 기록한다. 버킷 객체가 생성되기 전에 재시작하면 WAL에만
남아 있을 수 있으므로 먼저 객체를 확인한다. 이 단계의 테스트 Trace는 실제
Application Trace 완료 증거로 사용하지 않는다.

AWS로 전환할 때 S3 backend와 OTLP/조회 API 계약은 유지한다. SeaweedFS endpoint,
`insecure`, `forcepathstyle`, Local 버킷과 정적 credential Secret/마운트는 제거하고
Amazon S3 버킷·Region 및 EKS Pod Identity/IAM 접근으로 교체한다. Tempo 1 replica
구성은 유지하며, 실제 요구가 확인되기 전에는 분산/HA 또는 장기 보관 설정을 추가하지
않는다.

## Grafana administrator credentials

Grafana references the pre-created `grafana-admin-credentials` Secret in the
`observability` namespace. Do not commit the administrator password or a
plaintext Secret manifest to this repository. Create the Secret before the
Argo CD application is synchronized:

```bash
read -rsp "Grafana admin password: " GRAFANA_ADMIN_PASSWORD; echo
printf '%s' "$GRAFANA_ADMIN_PASSWORD" | \
  kubectl -n observability create secret generic grafana-admin-credentials \
    --from-literal=admin-user=admin \
    --from-file=admin-password=/dev/stdin \
    --dry-run=client -o yaml | kubectl apply -f -
unset GRAFANA_ADMIN_PASSWORD
```

The Secret initializes a new Grafana database, but changing the Secret does
not update an administrator password already stored in Grafana's persistent
database. After an intentional password rotation, reset the database password
once from the current Secret value:

```bash
password=$(kubectl -n observability get secret grafana-admin-credentials \
  -o jsonpath='{.data.admin-password}' | base64 -d)
kubectl -n observability exec deploy/kube-prometheus-stack-grafana \
  -c grafana -- grafana cli admin reset-admin-password "$password"
unset password
```

Verify that the Secret and Grafana database agree without printing the
credential:

```bash
user=$(kubectl -n observability get secret grafana-admin-credentials \
  -o jsonpath='{.data.admin-user}' | base64 -d)
password=$(kubectl -n observability get secret grafana-admin-credentials \
  -o jsonpath='{.data.admin-password}' | base64 -d)
curl -sS -o /dev/null -w '%{http_code}\n' -u "$user:$password" \
  http://127.0.0.1:30300/api/user
unset password
```

An HTTP `200` confirms that the credential is synchronized; `401` indicates a
Secret and Grafana database mismatch.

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

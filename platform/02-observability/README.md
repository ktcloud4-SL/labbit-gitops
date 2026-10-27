# Observability platform configuration

AWS Seoul의 2026-10-27 복구 상태는
[`observability-restore`](../../environments/aws-seoul/observability-restore/README.md)와
[실제 실행 증거](evidence/2026-10-27-AWS-observability-restore.md)를 참고한다.
과거 초기 배포 기록과 현재 수동 Application source revision을 구분한다.

This directory documents the observability platform components. Local
environment overrides live under `environments/local/platform/`; upstream
charts are not vendored into this repository.

## Pinned charts

| Component | Repository | Chart | Version |
| --- | --- | --- | --- |
| Metrics API | `https://kubernetes-sigs.github.io/metrics-server/` | `metrics-server` | `3.14.0` |
| Cluster monitoring | `https://prometheus-community.github.io/helm-charts` | `kube-prometheus-stack` | `91.8.0` |
| Telemetry collector | `https://grafana.github.io/helm-charts` | `alloy` | `1.13.0` |

The values target Kubernetes `1.36.x` and the Local node label contract:

```text
labbit.io/environment=local
labbit.io/node-role=observability
```

Central monitoring components are scheduled on the Observability node. The
node exporter remains a DaemonSet on every Linux node.

## Application metrics discovery

Applications opt in to Prometheus scraping through the `common-app` chart's
`metrics` values. When enabled, the chart creates a separate internal
`<release>-metrics` ClusterIP Service and a ServiceMonitor. The ServiceMonitor
must carry the shared discovery label:

```yaml
monitoring.labbit.io/enabled: "true"
```

The Backend local environment exposes its admin listener on port `9090` and
serves `/metrics`. This port is cluster-internal only and must not be added to
the Istio Gateway or public VirtualService.

## Application dashboard

Application dashboard 구성과 배포 방법은
[`dashboards/README.md`](dashboards/README.md)를 참고한다.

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

## Local Trace 저장과 AWS 이전 경계

Local Tempo는 단일 인스턴스로 실행하고 SeaweedFS의 별도 `tempo` 버킷에 Trace를
저장한다. [`tempo-values.yaml`](../../environments/local/platform/tempo-values.yaml)은
SeaweedFS S3 endpoint와 버킷을 지정한다. Tempo의 5 GiB `local-path` PVC는 WAL
작업 공간이다. SeaweedFS의 10 GiB PVC와 마찬가지로 Observability 노드 또는
디스크 손실 시 데이터가 사라질 수 있다.

배포 전에 `tempo` 버킷과 `observability/tempo-s3-credentials` Secret을 준비한다.
Secret의 `credentials` 키는 AWS shared credentials 파일이며, Tempo는 이를
`/etc/tempo/aws/credentials`에 읽기 전용으로 마운트한다. 실제 자격 증명 값은 Git에
저장하지 않는다. 테스트 Trace의 입력·조회, 버킷 객체 확인, Tempo 재시작 후
재조회 결과는 [LBT-103](https://samsunglions.atlassian.net/browse/LBT-103)에 기록한다.

AWS로 이전할 때는 Tempo의 S3 backend와 `tempo` 버킷 계약을 유지하고 SeaweedFS
endpoint 및 Local Secret 파일 마운트를 제거한다. Amazon S3 버킷과 IAM 권한을
준비하고 EKS Pod Identity로 Tempo ServiceAccount에 접근 권한을 준다. 애플리케이션은
저장소 설정을 알 필요 없이 후속 Alloy의 OTLP endpoint 계약만 사용한다.

## Local Alloy 수집 경로

[`alloy-values.yaml`](../../environments/local/platform/alloy-values.yaml)은 관측 노드에
단일 Alloy Deployment를 실행한다. SaaS Trace는 OTLP HTTP/protobuf
`http://alloy.observability.svc.cluster.local:4318/v1/traces`로 수신해 Tempo로
전달한다. 애플리케이션은 Tempo와 SeaweedFS 주소를 사용하지 않는다.

같은 Alloy가 `observability`와 `labbit` Namespace의 Kubernetes Event를 API에서
읽어 Loki로 보낸다. Event 읽기 권한은 두 Namespace에만 부여한다. `labbit`
Event 수집은 Scheduling, ImagePull, Probe 장애 확인에 사용한다.

같은 Alloy가 `labbit` Namespace의 `app.kubernetes.io/instance=backend` Pod에서
`common-app` 컨테이너의 stdout/stderr만 Kubernetes API로 읽어 Loki에 보낸다.
Istio sidecar와 다른 Namespace 로그는 이 경로의 대상이 아니다. Alloy의 Pod 및
Pod 로그 읽기 권한은 `labbit` Namespace의 Role/RoleBinding으로 제한한다.
명시적으로 추가하는 Loki 출처 label은 `cluster`, `environment`, `namespace`,
`service`다. 수집기가 생성하는 `job`, `instance` 등도 실제 stream에 존재하므로
전체 label 목록은 Evidence에서 별도로 확인한다. `trace_id`와 `operation_id`
같은 요청별 값은 JSON 본문에 남긴다.

실환경에서는 Backend Pod 라벨과 컨테이너 이름을 먼저 확인하고 Alloy 동기화 후
Pod 발견, 권한, Loki 조회를 순서대로 확인한다.

```bash
kubectl -n labbit get pods -l app.kubernetes.io/instance=backend --show-labels
kubectl auth can-i get pods/log -n labbit \
  --as=system:serviceaccount:observability:alloy
kubectl auth can-i list pods -n labbit \
  --as=system:serviceaccount:observability:alloy
```

실제 Backend 요청 또는 시작 로그를 Loki에서
`{cluster="local",environment="local",namespace="labbit",service="backend"}`로
조회하고 `| json`을 붙여 구조화 필드를 확인한다. 대표 JSON 로그에 credential,
token, Authorization, Terminal/Live 본문이 없는지 확인한다. 실제 요청에
correlation 값이 존재할 때만 `trace_id` 등의 조회를 검증한다. 앱 로그와 실제
요청 Trace의 E2E 완료는 별도로 판정한다.

2026-10-15 Local 인계 재검증 결과와 실제 업무 로그·Trace 연결의 남은 조건은
[`LBT-90/105 Evidence`](evidence/2026-10-15-LBT-90-105-handoff.md)에 기록한다.

Grafana에는 Loki(`loki`)와 Tempo(`tempo`) 데이터소스를
[`kube-prometheus-stack-values.yaml`](../../environments/local/platform/kube-prometheus-stack-values.yaml)에
선언한다. Grafana Explore에서 Event 로그와 Trace ID를 조회할 수 있다. Log→Trace
derived field와 Trace→Log custom query는 설정되어 있다. 실제 업무 로그에
`trace_id`가 들어온 뒤 동일 ID의 Trace와 양방향 탐색을 검증한다. 링크 설정과
datasource API 조회 성공만으로 실제 업무 correlation을 완료로 판정하지 않는다.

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

이 검증은 관리자 노드에서 내부 ClusterIP로 수행한다. 팀원의 운영 화면 접근에는 Tailscale 주소를 사용한다.

```bash
user=$(kubectl -n observability get secret grafana-admin-credentials \
  -o jsonpath='{.data.admin-user}' | base64 -d)
password=$(kubectl -n observability get secret grafana-admin-credentials \
  -o jsonpath='{.data.admin-password}' | base64 -d)
grafana_ip=$(kubectl -n observability get service kube-prometheus-stack-grafana \
  -o jsonpath='{.spec.clusterIP}')
curl -sS -o /dev/null -w '%{http_code}\n' -u "$user:$password" \
  "http://${grafana_ip}:80/api/user"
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

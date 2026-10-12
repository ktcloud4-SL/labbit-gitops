# LBT-107 Application Metric 수집·Dashboard 검증

검증일: 2026-10-12 (KST)

## 적용 상태

- GitOps PR #35의 `14bed4c` revision으로 Backend Application이 Synced 상태.
- `labbit/backend-metrics` ClusterIP Service와 `labbit/backend` ServiceMonitor 생성 확인.
- Prometheus `service="backend-metrics"` Target: `health="up"`, `lastError=""`.
- `labbit-application-dashboard` ConfigMap을 현재 클러스터에 적용해 기존 Grafana
  sidecar의 파일 provisioning 경로 검증. ConfigMap은 이 PR의 Kustomize 결과와 동일.
- 이 PR의 추가 Argo source는 서버 측 dry-run 통과. main 병합 후 기존
  `platform-kube-prometheus-stack` Application의 source로 자동 관리될 예정.
- Dashboard UID `labbit-application`, 제목 `Labbit / Application Metrics`,
  실제 데이터 패널 18개, Grafana API의 `meta.provisioned=true` 확인.

## Runtime 검증 결과

Grafana의 `prometheus` datasource proxy를 통해 패널의 20개 PromQL을 조회했다.
Namespace는 `labbit`, Pod는 전체 Backend로 설정하고 rate interval은 `5m`으로
대체해 검증했으며, 전부 `status="success"`이고 실제 series가 반환됐다.

| 검증 | 관측 결과 |
| --- | --- |
| Scrape Target UP | 1 |
| HTTP 401 계측 | 비인증 `GET /api/v1/me` 5회 → 모두 401 |
| 요청 Counter 변화 | 첫 5회 수집 후 추가 5회 요청. 4xx Counter `5 → 10` (`+5`) |
| HTTP 요청률 | 0보다 큰 rate 확인 |
| HTTP 5xx 비율 | 실제 요청 표본이 있는 구간에서 0% |
| HTTP Histogram | p50/p95/p99 반환. 401 요청의 bucket 표본이며 제품 latency 기준선이 아님 |
| WS 연결 Gauge | browser_terminal / connector_terminal / browser_live 모두 0 |
| 재연결·거절·Draining | 현재 idle 상태의 실제 0 값 조회 |
| Backend CPU·Memory | 현재 Backend Target에 매칭한 Pod에서만 실제 값 조회 |
| Scrape 시간·표본 수 | 실제 scrape 시간과 27개 표본 조회 |

이번 API 접근에서 Grafana Secret은 프로세스 내부에서 읽어 Basic 인증에 사용했다.
자격정보 원문은 보고서·저장소·명령줄 인자에 남기지 않았다.

## 재현 확인

```bash
kubectl -n labbit get svc backend-metrics
kubectl -n labbit get servicemonitor backend
kubectl -n observability get cm labbit-application-dashboard
kubectl -n argocd get application backend platform-kube-prometheus-stack
```

Grafana Explore 또는 Prometheus에서 확인할 수 있는 기본 쿼리:

```promql
up{namespace="labbit",service="backend-metrics"}

sum(labbit_http_requests_total{namespace="labbit",service="backend-metrics",route="/api/v1/me",status_class="4xx"})

sum by (channel) (labbit_realtime_connections{namespace="labbit",service="backend-metrics"})
```

## 아직 검증하지 않은 완료 조건

- 정상 인증·Class 조회에 따른 2xx HTTP Metric 변화.
- Browser → Connector → 실제 VM Terminal 연결·종료에 따른 Gauge 증감.
- 성공한 resumed attachment의 reconnect Counter 변화.
- 종료 전 drain 과정 및 drain 값 1 관측.
- Prometheus/Collector 장애 중 Application liveness/readiness 유지.
- Worker 실제 실행 경로 및 Metric (현재 미구현).
- 이 PR main 병합 후 Argo CD의 Dashboard ConfigMap 관리 상태.

따라서 수집 경로·Grafana 조회·HTTP 401 계측은 런타임에서 검증됐지만,
LBT-107 전체 완료 또는 다중 Replica 세션 안전성·Autoscaling 검증을 의미하지 않는다.

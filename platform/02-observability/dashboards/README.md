# Labbit Application Metrics dashboard

`labbit-application.json`은 실제 Backend Metric 계약을 사용하는 Grafana
대시보드다. Prometheus datasource UID는 `prometheus`, dashboard UID는
`labbit-application`이다. Namespace와 Backend Pod 필터를 제공한다.

## 패널 구성

| 영역 | 패널 |
| --- | --- |
| 요약 | Target UP, HTTP 요청률, HTTP 5xx 비율, p95, 활성 WS 연결, 처리 중 HTTP |
| HTTP | 경로별 요청률, 상태별 요청률, 응답 시간 p50/p95/p99 |
| Terminal / Live | 채널별·Pod별 활성 연결, 재연결률, 거절 사유별 발생률, Pod별 drain |
| Backend / Scrape | CPU, 메모리 working set, scrape 시간, scrape 표본 수 |

Backend 자원 패널은 `backend-metrics` Target의 Pod와 매칭해 Web 컨테이너가
합산되지 않도록 한다. 요청률은 Counter에 `rate()`를 적용한 후 합산하고,
응답 시간은 Histogram bucket을 합산한 뒤 `histogram_quantile()`로 계산한다.

## 배포

`platform-kube-prometheus-stack` Argo CD Application의 추가 source로 이
디렉터리를 읽는다. Kustomize는 고정 이름의 `labbit-application-dashboard`
ConfigMap을 생성한다. 기존 Grafana dashboard sidecar가
`grafana_dashboard: "1"` label을 발견해 JSON 파일을 로드한다.
기존 플랫폼 차트, 기본 대시보드, datasource는 그대로 사용한다.

```bash
kubectl kustomize platform/02-observability/dashboards
```

Grafana에서는 **Labbit / Application Metrics** 또는
`/d/labbit-application`으로 찾을 수 있다. Git의 JSON이 수정 원본이며
Grafana UI에서만 변경한 내용은 재프로비저닝 시 유지되지 않는다.

## 해석 및 검증 범위

- `labbit_realtime_connections`는 Browser Terminal·Connector Terminal·Live의
  연결 수다. 고유 학생 수나 Connector가 소유한 PTY 세션 수가 아니다.
- 인증되지 않은 `/api/v1/me` 요청은 실제 401/4xx 계측 검증에 사용할 수 있다.
  정상 인증·Class 조회와 실제 Terminal 왕복 검증을 대신하지 않는다.
- 요청 표본이 없으면 HTTP Counter/Histogram series가 아직 없을 수 있다.
  Target이 없거나 scrape가 실패한 경우도 있으므로 `No data`를 정상 0으로
  치환하지 않는다. 요청률이 0이면 오류율·분위수는 정의되지 않는다.
- Counter rate는 최소 두 scrape 표본을 필요로 한다. 기본 scrape 주기는
  30초이므로 새 series에 요청을 보낸 직후 rate 패널은 비어 있을 수 있다.
- WS 0과 drain 0은 idle 상태의 실제 계측값이다. 연결·재연결·drain 변화와
  다중 Replica 라우팅의 정상 동작은 별도 시나리오로 검증해야 한다.
- Worker 처리 경로·Metric은 이번 대시보드에 포함하지 않는다.
- `scrape_samples_scraped`는 scrape 표본 수이며 사용자 수가 아니다.
- 오류율 임계치나 latency SLO는 아직 설정하지 않는다. LBT-45의 부하
  기준선 확인 후 알림·Autoscaling 기준과 함께 정한다.

참고: [Grafana dashboard provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/#dashboards),
[Prometheus query functions](https://prometheus.io/docs/prometheus/latest/querying/functions/).

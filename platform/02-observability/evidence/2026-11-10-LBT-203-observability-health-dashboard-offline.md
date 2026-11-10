# Labbit / Observability Health 대시보드 — 로컬 렌더링 검증

검증일: 2026-11-10 KST. 관련 작업: LBT-203 (선행 LBT-200, LBT-202 / 통합 대상 LBT-60 DR 대시보드 초안).

**판정: 로컬 Grafana에서 29개 패널이 모두 렌더링되고, 31개 쿼리가 모두 실행됨(1개는 drop이 없어 정상적으로 빈 결과). 실클러스터 배포와 실데이터 확인은 미검증.**
kube-state-metrics, node-exporter, kubelet 값은 **합성 데이터**다. 해당 패널은 쿼리, join, 표 변환 로직만 확인한 것이고 실제 노드나 Pod 상태가 아니다.

## 기준

- 브랜치 `feat/LBT-203-observability-health-dashboard`. **main(`34be7ae`) 기준으로 분리**해 #107·#108과 독립적으로 merge할 수 있다. 대시보드는 Slack이나 Secret이 필요 없다.
- 로컬 검증은 처음에 LBT-202 브랜치 위에서 했다(Prometheus에 LBT-200/202 Rule을 로드). 분리할 때 대시보드 파일은 바뀌지 않았다.
- 실행 환경: macOS / arm64, Python 3.14.6, PyYAML 6.0.3, Docker Engine 28.3.3, kubectl kustomize
- Grafana `grafana/grafana:13.2.2` `sha256:ac461fb3…38a0`. 운영 차트 이미지는 `13.2.2-distroless`라서 tag는 같지만 이미지 변형이 다르다.
- Prometheus `prom/prometheus:v3.15.0`, Alertmanager `prom/alertmanager:v0.34.1`, Loki `3.7.8`, Tempo `3.1.0`, Alloy `v1.20.0`(LBT-202와 같은 digest), 합성 exporter `python:3.12-alpine` `sha256:e064671c…0fc7`
- 산출물: `labbit-observability-health.json` 39,564 bytes, SHA256 `90a26f10ac04d37a…`

## 변경

- `environments/aws-seoul/observability-dashboards/`
  - `build_observability_health.py`: 대시보드 생성기. JSON을 손으로 고치지 않고 생성기에서 다시 만든다(테스트가 둘이 같은지 확인).
  - `labbit-observability-health.json`(uid `labbit-observability-health`), `kustomization.yaml`에 ConfigMap 추가(`grafana_dashboard: "1"`, sidecar로 로드).
- `platform/02-observability/dashboards/labbit-application.json`: 11/06 DR 회차에 Seoul 클러스터에만 직접 적용하고 커밋하지 않았던 개선을 가져왔다(기본 범위 6시간, namespace 변수를 Deployment 기준으로, desired/Ready, 마지막 수집 시각). main은 그 뒤로 이 파일을 바꾸지 않아 충돌이 없다.
- `platform/02-observability/evidence/2026-11-06-LBT-60-dr-overview/`: DR 대시보드 초안 원본 보존(배포 경로 아님).
- `platform/02-observability/tests/dashboards/check_dashboard_queries.py`: 대시보드 쿼리를 Prometheus API로 실행하는 읽기 전용 검사기. 배포 후 port-forward로 실클러스터에도 쓸 수 있다.

### DR 대시보드에서 합친 것 / 뺀 것

| 구분 | 내용 |
| --- | --- |
| 합침 | Ready nodes, Backend 설정/Ready, Web Ready, 발생 중 경보, 경보 발생 구간, Backend·Web Ready 이력, Pod → Node 배치 표, 노드별 Pod 슬롯·CPU·메모리, Osaka 미연결 안내 |
| 새로 추가 | 수집 대상 DOWN, Alertmanager 전송 결과(slack/webhook), Watchdog, 노드 목록(role/zone/region/instance/capacity), node-role별 Pod 수, job별 UP 비율, Prometheus 수집·Rule 평가, PVC 사용률, Loki·Alloy·Tempo 패널, 한계 안내 |
| 링크로 대체 | API 응답 추이, Terminal·Live 연결(Application Metrics에 있음), RDS Connections(RDS 대시보드에 있음) |
| 뺌(증거로만 보존) | 지역 Canvas(11/06 AWS describe 스냅샷), RTO/RPO 텍스트, RUN_ID 사건 기록. teardown된 환경의 고정값이라 상시 화면에 두면 현재 상태로 오해할 수 있다 |

원칙은 DR 초안에서 그대로 가져왔다. **빈 값은 0이 아니라 미수집**이다. 0은 Prometheus가 응답할 때만 `or on() (0 * count(up))`로 표시한다.

## 로컬 검증 환경

isolated docker network에 Prometheus, Alertmanager, Grafana, Loki, Tempo, Alloy를 올렸다.
- Loki·Tempo·Alloy는 LBT-202 probe 설정을 그대로 썼다(S3·전송 대상 없음).
- Alertmanager의 slack receiver는 존재하지 않는 sink를 가리킨다(실제 Slack URL 아님).
- Prometheus Rule로 렌더링된 `labbit-alerts`와 로컬 Watchdog을 로드했다. Grafana datasource uid는 운영과 같은 `prometheus`이고, 대시보드는 파일 provisioning으로 로드했다.
- 합성 데이터: Seoul README의 배치를 본뜬 6노드(observability 1, platform 2, service 2, gitops 1)와 39개 Pod. 과거 2시간은 promtool로 backfill했고 현재 값은 합성 exporter가 제공했다. 라벨 이름은 kube-state-metrics 규칙(`label_<키>`)을 따랐다.

## 수행 결과

| 검증 | 결과 | 범위/한계 |
| --- | --- | --- |
| Grafana provisioning 로드 | PASS (provisioned=true, 패널 29) | Grafana 13.2.2 |
| `check_dashboard_queries.py` | 31개 쿼리 모두 실행. 결과 있음 30, 빈 결과 1(drop 없음, 의도) | 합성 데이터 패널은 로직만 확인 |
| 화면 확인 | 상태 요약·알림 전달·Pod 배치·관측 스택 4개 행 모두 렌더링 | 스크린샷은 로컬에만 있음 |
| Pod 표 join | 39행, 각 행에 node-role·zone 값 | 운영에서는 LBT-202 allowlist 배포 후에 채워짐 |
| 화면 확인 후 수정 | ① 경보 timeline 범례에 noValue 문구가 섞여 범례를 껐다 ② Pod 표 노드명을 IP 형태로 줄였다 ③ Ready 이력을 `max by (deployment)`로 합쳤다(로컬에서는 backfill과 실시간 수집의 라벨 차이로 중복 표시) ④ 18개 integration이 모두 0으로 나와 slack·webhook만 남겼다 ⑤ drop은 실제 발생한 reason만 표시 | |
| `labbit-application.json` 쿼리 | 24개 문법 오류 0(앱 지표가 없어 대부분 빈 결과) | 실데이터 미확인 |
| unittest (main 기준) | 41개 중 40 PASS. FAIL 1건은 origin/main부터 있던 `test_manual_candidate_applications`. LBT-202 위에서도 51개 중 50 PASS 확인 | 신규 7개, `test_rds_dashboard`에서 대시보드 목록 기대값 갱신 |
| kustomize / `git diff --check` | PASS | |

### 덤: LBT-200/202 Rule이 실제 컴포넌트로 동작함

같은 로컬 환경에서 실제 Loki·Tempo·Alloy 실패 상황에 대해 Rule 상태를 조회했다.

| Alert | 상태 | 근거 |
| --- | --- | --- |
| AlloyLogEntriesDropped | firing (`reason=ingester_error`) | Alloy가 재시도를 소진하고 실제로 로그를 버림 |
| BackendMetricsTargetDown | firing | 존재하지 않는 backend target |
| LokiChunkFlushFailing / AlloyLogDeliveryFailing / AlloyTraceExportFailing | pending | 조건은 충족했고 `for: 10m` 대기 중 |
| Alertmanager | slack 전송 시도 18회 (sink가 없어 실패) | 대시보드 "Alertmanager 전송 결과"에 표시 |

## 배포 후 확인 (실행하지 않음)

```bash
kubectl --context <seoul> -n observability port-forward svc/kube-prometheus-stack-prometheus 9090:9090
python3 platform/02-observability/tests/dashboards/check_dashboard_queries.py --url http://127.0.0.1:9090 \
  environments/aws-seoul/observability-dashboards/labbit-observability-health.json \
  platform/02-observability/dashboards/labbit-application.json
```

- Grafana에서 `/d/labbit-observability-health`가 열리는지, Pod 표의 node-role·zone이 채워지는지, PVC 이름이 실제 PVC와 맞는지 확인한다.
- 빈 패널이 있으면 "미수집"인지(Target 없음) 쿼리 문제인지 구분해 기록한다.

## 남은 조건

- 이 PR은 먼저 merge해도 된다. 다만 #108(ServiceMonitor, 노드 라벨 allowlist)이 들어오기 전에는 Loki·Tempo·Alloy 패널과 Pod 표의 node-role·zone 열이 '미수집'으로 보인다. #108이 merge되면 다시 배포할 필요 없이 채워진다.
- 'Alert Runbook' 링크는 #107의 `RUNBOOK.md`를 가리키므로 #107 merge 전에는 404이다.
- Osaka 패널은 안내 문구뿐이다(LBT-204). 관측 스택 전체 장애는 이 대시보드로 볼 수 없고 LBT-201이 담당한다.

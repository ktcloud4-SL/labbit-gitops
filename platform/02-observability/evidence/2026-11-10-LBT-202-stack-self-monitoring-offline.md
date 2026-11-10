# 관측 스택 자체 감시 (Loki·Tempo·Alloy) — 오프라인 검증

검증일: 2026-11-10 KST. 관련 작업: LBT-202 (선행 LBT-200, 후속 LBT-203).

**판정: 렌더링·Rule 단위 검증 PASS, 지표 이름은 고정 이미지 실측으로 확인. 클러스터 적용, 실제 Target UP, S3·Pod Identity 실패 상황의 실환경 재현은 미검증.**

> **2026-11-10 갱신:** 아래 '변경'의 ServiceMonitor 3개와 kube-state-metrics allowlist는 #107 의존이 없어 ktcloud4-SL/labbit-gitops#110으로 먼저 merge했다. 이 브랜치에는 `labbit-observability` Rule, Runbook, probe, 단위 테스트만 남는다. 아래 실측·검증 기록은 당시 그대로 둔다.

## 기준

- 브랜치 `feat/LBT-202-observability-self-monitoring`. LBT-200 브랜치 `cb19a34` 위에 쌓았다(PR #107이 먼저 merge돼야 함).
- 실행 환경: macOS / arm64, Python 3.14.6, PyYAML 6.0.3, Helm 4.2.3, Docker Engine 28.3.3
- 차트: Loki 18.13.7 / Tempo 3.1.0 / Alloy 1.13.0 / kube-prometheus-stack 91.8.0
- 실측 이미지(차트 렌더 결과와 같은 tag, 2026-10-21 증적과 같은 digest):
  - `grafana/loki:3.7.8` `sha256:1107dd5274e0ada47e42472b7a7e71f3b2a2fe878878108f3e2f9e51528f0193`
  - `grafana/tempo:3.1.0` `sha256:3076b8dcdfb32fd6bc5ccef85e7b7313e6199b9cb84366257fc17ecb696db5fd`
  - `grafana/alloy:v1.20.0` `sha256:f111cce835516c5f99166342be7038496b52ced16667be5a11e19258a3e4cd30`
  - 검증 도구: `prom/prometheus:v3.15.0`, `prom/alertmanager:v0.34.1`, `curlimages/curl:8.11.1`

## 변경

- Seoul `loki-values.yaml`의 `monitoring.serviceMonitor`, `tempo-values.yaml`·`alloy-values.yaml`의 `serviceMonitor`를 켜고 `monitoring.labbit.io/enabled: "true"` 라벨을 붙였다.
- `kube-prometheus-stack-values.yaml`: kube-state-metrics `metricLabelsAllowlist`에 노드 라벨 5개를 명시했다(node-role, zone, region, instance-type, capacityType). `*`는 쓰지 않았다. Pod 배치 시각화(LBT-203)용이다.
- `labbit-alerts-values.yaml`에 `labbit-observability` 그룹 6개 Rule을 추가했다(모두 warning). `RUNBOOK.md`에 대응 절차를 추가했다.

## 지표 이름 실측 (stack-metric-probe)

`tests/alerting/stack-metric-probe/probe.sh`로 세 이미지를 `--network none`으로 띄웠다. 저장소와 전송 대상은 존재하지 않는 로컬 포트(127.0.0.1:9)로 지정하고 dummy 자격증명을 썼으며, AWS는 호출하지 않았다. 로그 10건과 span 10건을 보낸 뒤 `/metrics`를 저장했다.

| 대상 | 관측 결과 | Rule에 반영 |
| --- | --- | --- |
| Loki (S3 접근 불가) | 수신 10건 204. `loki_ingester_chunks_flush_failures_total` 4, `loki_ingester_chunks_flush_requests_total` 4 | LokiChunkFlushFailing |
| Alloy `loki.write` (대상 없음) | 약 2.5분 동안 `loki_write_batch_retries_total` 8, `loki_write_sent_entries_total` 0, `loki_write_dropped_entries_total`은 모든 reason에서 0(재시도 중이라 아직 drop 없음) | AlloyLogDeliveryFailing(재시도 증가 + 전송 0), AlloyLogEntriesDropped |
| Alloy `otelcol.exporter.otlphttp` (대상 없음) | `otelcol_exporter_send_failed_*`는 노출되지 않음(재시도 소진 전). `http_client_request_duration_seconds_count{component_id="otelcol.exporter.otlphttp.tempo",error_type="net.OpError"}`가 기록됨 | AlloyTraceExportFailing |
| Alloy controller | `alloy_component_controller_running_components{health_type="healthy"}` 4 (gauge) | AlloyComponentUnhealthy (`health_type!="healthy"`) |
| Tempo (S3 접근 불가) | **기동 단계에서 종료**: `failed to create store: unexpected error from ListObjects`. 실환경에서는 CrashLoopBackOff가 되며 기존 `KubePodCrashLooping`이 잡는다 | 별도 Rule 없음 |
| Tempo (local backend) | 수신 10건, `tempo_receiver_accepted_spans` 10, `tempo_receiver_refused_spans` counter 존재 | TempoRefusingSpans |

`/metrics` SHA256: loki `cffd5441…688d`, tempo `b6f3172e…027c`, alloy `fc91e412…f9ed8`, Tempo S3 종료 로그 `83c771db…e3c7`. 원본은 로컬 scratch에만 있고 레포에는 재현 스크립트만 둔다.

**한계:** Loki probe는 `use_thanos_objstore: false`로 실행했다(운영은 true). flush 실패 지표는 ingester에서 나오므로 두 설정에서 같다고 판단했지만 운영 설정으로 확인한 것은 아니다. Tempo가 실행 중에 S3 쓰기에 실패하는 경우는 재현하지 못했다(local backend로만 실행).

## 수행 결과

| 검증 | 결과 | 범위/한계 |
| --- | --- | --- |
| ServiceMonitor 렌더 | 3/3. 차트별 ServiceMonitor 1개, 라벨 일치, 실제 선택되는 Service 1개(Loki/Tempo headless는 `prometheus.io/service-monitor: "false"`로 제외, loki-memberlist는 metrics 포트 없음) | Target UP은 실환경에서 확인해야 함 |
| Helm strict lint | Loki/Tempo/Alloy 3/3 PASS | |
| ksm allowlist 렌더 | `--metric-labels-allowlist=nodes=[...]` 인자 확인 | 실제 노드 라벨 값은 미확인 |
| `promtool check rules` | labbit-alerts 9 rules, 전체 렌더 229 rules PASS(전체는 `--lint=none`) | |
| `promtool test rules` `labbit-observability.promtest.yaml` | 6개 그룹 PASS: 발생 시점, 정상 시 미발생, 전송 중 일시적 재시도 무시, exporter가 아닌 component 제외, healthy 시계열 제외 | 입력 시계열 형태는 probe에서 관측한 라벨을 따름 |
| 처음 test 실패 3건 | 기대값 오류였다(Prometheus는 빈 라벨을 제거함, Tempo 증가량 계산 실수). Rule은 바꾸지 않고 기대값만 수정 | |
| `run_offline_checks.sh` | exit 0. route 16/16 (LokiChunkFlushFailing → slack-warning 추가), amtool/promtool 전부 PASS, webhook 패턴 없음 | |
| unittest | 44개 중 43 PASS. FAIL 1건은 origin/main부터 있던 `test_manual_candidate_applications` | 신규: values 계약, 렌더된 ServiceMonitor 대상 |
| kustomize / `git diff --check` | PASS | |

## 재현

```bash
platform/02-observability/tests/alerting/stack-metric-probe/probe.sh <output-dir>
LABBIT_KPS_CHART=<charts>/kube-prometheus-stack platform/02-observability/tests/alerting/run_offline_checks.sh <workdir>
LABBIT_CHART_DIR=<charts> LABBIT_KPS_CHART=<charts>/kube-prometheus-stack python -m unittest discover -s platform/02-observability/tests -p 'test_*.py' -v
```

## 남은 조건

- LBT-200(PR #107) merge와 Slack 연동이 먼저다. 이 Rule들은 그 receiver로 전달된다.
- 실환경: Prometheus Target에서 loki(`job="observability/loki"`), tempo, alloy가 UP인지, 지표 값과 `kube_node_labels`의 라벨 값을 확인해야 한다.
- 실패 상황(S3 권한 해제, Loki 중지)을 실환경에서 재현하는 것은 승인된 시험창에서만 하고, 이번에는 실행하지 않았다.
- Loki ruler 기반 로그 알림, Tempo 실행 중 S3 쓰기 실패 Rule은 범위 밖이다.

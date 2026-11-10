# Labbit Alert Runbook (1차)

LBT-200. `labbit-alerts-values.yaml` Rule의 `runbook_url`이 가리키는 문서다. Slack 메시지 제목의 region(`seoul`/`osaka`)으로 대상 클러스터를 먼저 고른다.
아래 명령은 조회 전용이다. 재시작, scale, rollback은 담당자 판단과 승인이 있은 뒤에 한다.

## BackendNotReady

`labbit/backend`의 available replicas가 desired보다 5분 이상 적다. severity는 critical이다.
Osaka Warm Standby는 desired가 0이면 조건에서 제외되므로, Osaka에서 울렸다면 Failover 등으로 replica가 올라간 상태다.

1. `kubectl -n labbit get deploy backend -o wide`, `kubectl -n labbit get pods -l app.kubernetes.io/instance=backend`
2. `kubectl -n labbit describe pod <pod>`: Pending(노드 슬롯·Spot 회수), CrashLoopBackOff, Readiness `/readyz` 실패 중 무엇인지 구분한다.
3. DB DSN CSI 마운트(`labbit-db-secret-provider`) 실패나 이미지 pull 실패는 Event에서 확인한다.
4. 최근 이미지 태그 자동 업데이트 커밋(`chore(backend): [LBT-32]`)과 시점이 겹치는지 확인한다.

## BackendMetricsTargetDown

Prometheus가 `labbit/backend-metrics`(`:9090/metrics`)를 5분 이상 scrape하지 못한다. severity는 warning이다.
같은 시점에 BackendNotReady가 함께 울리면 그쪽을 먼저 본다. critical이 울리면 같은 alertname/namespace의 warning은 inhibit된다.

1. Prometheus `Status → Targets`에서 `backend-metrics`의 lastError를 확인한다.
2. `kubectl -n labbit get endpoints backend-metrics`, ServiceMonitor `backend`의 label(`monitoring.labbit.io/enabled=true`)
3. Pod는 Ready인데 scrape만 실패한다면 NetworkPolicy·Istio 변경 이력을 확인한다.

## WorkerOperationStuck

`labbit_worker_active_operations > 0`이 20분간 지속됐다. severity는 warning이다. **임시 기준**이다. 정상 부하가 길게 이어져도 울릴 수 있다.

1. Grafana `Labbit / Application Metrics`에서 active operations와 `labbit_worker_operations_processed_total` 증가 여부를 함께 본다. 처리 수가 늘고 있으면 부하이고, 정체돼 있으면 stuck이다.
2. Backend 로그(Loki `{namespace="labbit",service="backend"}`)에서 worker 오류를 확인한다. operation ID는 metric label에 없으므로 로그와 DB에서 찾는다.
3. 기준값 조정은 LBT-188/LBT-190에서 측정한 결과를 근거로 한다.

## 관측 스택 자체 (LBT-202)

Pod가 죽거나 재시작을 반복하는 경우는 차트 기본 Rule(KubePodCrashLooping, KubePodNotReady 등)이 잡는다. Tempo는 기동할 때 S3에 접근하지 못하면 바로 종료되므로 이 경우에 해당한다.
아래 Rule은 **Pod는 살아 있는데 데이터가 저장되거나 전달되지 않는 경우**를 잡는다. 공통으로 먼저 확인할 것: `kubectl -n observability logs <pod>`, Pod Identity 연결(`loki`·`tempo` SA), S3 버킷 접근, NetworkPolicy·Istio 변경 이력.

### LokiChunkFlushFailing

Loki가 chunk를 S3에 쓰지 못한다. 그동안 로그는 메모리와 WAL에 쌓이고, 재시작하면 일부가 사라질 수 있다. 로그에서 S3 오류(AccessDenied, timeout)를 확인하고, `labbit-seoul-loki-s3-policy`와 Pod Identity association을 확인한다.

### AlloyLogDeliveryFailing

Alloy가 로그 batch를 재시도만 하고, 10분 동안 하나도 보내지 못했다. Loki Pod 상태와 `loki.observability.svc:3100` 접근, Loki가 쓰기를 거절하는지(4xx/5xx)를 확인한다. 재시도 한도를 넘으면 AlloyLogEntriesDropped가 이어서 울린다.

### AlloyLogEntriesDropped

로그가 실제로 버려졌다. `reason` 값을 본다: `ingester_error`(재시도 소진), `rate_limited`/`stream_limited`(Loki limits), `queue_is_full`, `batch_too_large`. 버려진 로그는 복구되지 않는다.

### AlloyTraceExportFailing

Alloy가 Tempo로 Trace를 보내는 요청이 계속 실패한다. `tempo.observability.svc:4318` 접근과 Tempo Pod 상태를 확인한다. 실패가 계속되면 Trace는 큐에 쌓였다가 버려진다.

### AlloyComponentUnhealthy

Alloy 설정의 일부 component가 unhealthy이다. Alloy UI(`:12345`, port-forward)나 로그에서 해당 component 오류를 확인한다. 설정 변경 직후라면 values의 Alloy 설정 문법과 RBAC를 확인한다.

### TempoRefusingSpans

Tempo가 수신한 span을 거절하고 있다(ingestion limit이나 내부 backpressure). Tempo 로그에서 limit 관련 메시지를 확인한다. 부하 시험 중이라면 시험 강도와 함께 기록한다.

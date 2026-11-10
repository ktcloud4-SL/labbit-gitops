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

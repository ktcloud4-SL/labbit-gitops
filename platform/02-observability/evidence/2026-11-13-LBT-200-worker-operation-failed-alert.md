# WorkerOperationFailed 알림 추가 — 오프라인 검증과 운영 데이터 재현

검증일: 2026-11-13 KST. 관련 작업: LBT-200 후속(#107에서 보류한 항목), 계기는 LBT-189.

**판정: 오프라인 검증(amtool, promtool, unittest) 통과. 운영 Prometheus 데이터에 같은 식을 조회해 오늘 실패 두 번이 모두 잡히는 것을 확인. 운영 반영과 실제 Slack 수신 확인은 merge 후.**
클러스터는 조회만 했다(port-forward, 읽기 API).

## 배경

2026-11-13 LBT-189 시험에서 Provision이 두 번 FAILED로 끝났지만 알림 규칙이 없었다. 기존 `WorkerOperationStuck`은 진행 중 상태가 20분 이상 이어질 때만 울리는데, 두 실패는 약 14분과 약 6초 만에 끝났다. #107에서는 LBT-188 검증 뒤 추가하기로 하고 보류했다.

## 규칙

`labbit_worker_operations_processed_total`의 `result`가 `failed`, `error`, `unknown`인 건수가 최근 15분 안에 늘면 warning으로 울린다.

- `deferred`와 `cancel`은 제외했다. `deferred`는 Backend 2 replica에서 Connector를 갖지 않은 pod가 Item을 넘기는 정상 동작이다. 오늘 1회차에서만 약 18건이 나왔다.
- `increase()`만 쓰면 pod 재시작 뒤 첫 실패를 놓친다. 실패 series는 첫 실패 때 값 1로 처음 생기는데, `increase()`는 직전 표본이 없으면 증가를 계산하지 못한다. 그래서 "15분 전에는 없었고 지금은 있는 series"를 따로 더했다.
- pod label은 합쳐서 `namespace`, `operation_type`, `result`만 남겼다. metric에 실패 사유는 없다.

## 검증

| 검증 | 결과 |
| --- | --- |
| `run_offline_checks.sh` (Seoul·Osaka) | amtool check-config, route 8건씩 PASS(WorkerOperationFailed → slack-warning 포함), promtool check rules 4개, promtool test rules SUCCESS, secret pattern scan PASS |
| promtool 신규 테스트 3건 | 기존 series 증가 시 발생 후 15분 뒤 해제 / pod 재시작 뒤 첫 실패(series가 1로 생성) 시 발생 / `deferred`·`cancel`·`succeeded`만 늘면 미발생 |
| unittest | 61개 중 60 PASS(1 skip 포함). FAIL 1건은 origin/main부터 있던 `test_manual_candidate_applications` |
| 운영 Prometheus에 같은 식을 range 조회(09:30~13:00 KST) | PROVISION/failed 1개 series가 10:43~11:03, 11:43~11:57 두 구간에서 조건 충족. 오늘 실패 두 번과 일치 |
| 운영 counter 값 | `backend-74c7b4d4b-jh6th` PROVISION failed = 4. 1회차 2건 + 2회차 2건 |

작성 중 첫 식(`increase(...) or (...)`)은 promtool 테스트에서 실패했다. 기존 series의 `increase()`가 0을 돌려주면 `or`가 그 0을 택해 둘째 조건을 가렸기 때문이다. `increase(...) > 0`으로 먼저 걸러 고쳤다.

## 한계

- 실제 Slack 수신은 확인하지 않았다. merge 뒤 다음 실패가 생기거나 별도 시험을 해야 확인된다.
- 건수는 `increase()` 보간 때문에 정수가 아닐 수 있고, 새로 생긴 series에서 같은 구간에 추가 증가가 있으면 실제보다 적게 나온다. 알림 본문에는 "About N"으로 표기했다.
- 알림에는 실패 사유가 없다. Runbook에 확인 순서를 적었다.
- LBT-188(Worker metric 검증)은 아직 승인 전이다. 이 규칙이 쓰는 `result` 값 중 `failed`, `deferred`, `succeeded`는 오늘 운영에서 관측했고, `error`, `unknown`은 `labbit-app` 소스(`metrics.go`, `worker.go`) 기준이다.
- Osaka는 Backend ServiceMonitor가 꺼져 있어 series가 없고, 알림도 울리지 않는다.

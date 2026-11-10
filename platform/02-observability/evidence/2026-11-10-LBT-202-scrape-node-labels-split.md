# LBT-202 분리분: 관측 스택 수집·노드 라벨 + Pod 배치 패널 보정

검증일: 2026-11-10 KST. 관련 작업: LBT-202, LBT-203.

**판정: 오프라인 PASS. 운영 대시보드에서 "Pod 배치 데이터 없음"이 나오는 원인을 로컬에서 재현했고, 수정본으로 해소됨을 확인했다. 실클러스터 반영은 merge 후 확인 필요.**

## 배경

- LBT-202 PR(#108)은 알림 Rule 때문에 #107(Slack 연동) 위에 쌓여 있어서, infra 적용과 Webhook 발급을 기다려야 한다.
- 그런데 #108에 함께 들어 있던 **Loki·Tempo·Alloy ServiceMonitor와 kube-state-metrics 노드 라벨 allowlist**는 #107이 필요 없다. 이 부분만 main 기준으로 떼어 먼저 반영한다. Rule 6개는 #108에 남는다.
- #109로 배포된 Observability Health 대시보드에서 Pod 배치 패널이 "데이터 없음"으로 보인다는 보고가 있었다(2026-11-10).

## 원인

kube-state-metrics 2.20(kube-prometheus-stack 91.8.0)은 nodes용 `--metric-labels-allowlist`가 없으면 `kube_node_labels`를 내보내지 않는다. 운영 main에는 allowlist가 없어서, `kube_node_labels`와 join하는 패널 3개(Pod → Node 표, 노드 목록, node-role별 Pod 수)가 모두 빈 결과가 됐다. join하지 않는 노드별 Pod 슬롯·CPU·메모리 패널은 정상이었다.

## 수정

1. **allowlist 추가**(`kube-prometheus-stack-values.yaml`): `nodes=[labbit.io/node-role, topology.kubernetes.io/zone, topology.kubernetes.io/region, node.kubernetes.io/instance-type, eks.amazonaws.com/capacityType]`. `*`는 쓰지 않았다.
2. **대시보드 join 보정**(`build_observability_health.py`): 노드 정보를 `max by (node, <라벨들>) (kube_node_labels or on(node) kube_node_info)`로 만든다. `kube_node_info`는 항상 있으므로, allowlist가 빠져도 행이 사라지지 않고 role·zone 칸만 비어 보인다. 노드마다 둘 중 하나만 쓰기 때문에 중복 행이 생기지 않는다.
3. **Loki·Tempo·Alloy ServiceMonitor**: LBT-202 원본과 같다(각 차트에서 선택되는 Service 1개).

## 로컬 재현 (Prometheus v3.15.0 + 합성 kube-state-metrics)

합성 데이터는 6노드·39 Pod로 쿼리 로직만 확인한다. 실제 클러스터 값이 아니다.

| 패널 | main 대시보드, 라벨 없음 (현재 운영) | 수정본, 라벨 없음 | 수정본, 라벨 있음 (이 PR 배포 후) |
| --- | --- | --- | --- |
| Pod → Node 배치 | **비어 있음** | 39행 (role·zone 빈 칸) | 39행, role·zone 채워짐, 중복 0 |
| 노드 목록 | **비어 있음** | 6행 | 6행 |
| node-role별 Pod 수 | **비어 있음** | 막대 1개(이름 없음) | 4개 role |
| 노드별 Pod 슬롯 사용률 | 6 | 6 | 6 |

처음 재현 때 합성 생성기의 `continue`가 노드 Ready·allocatable 지표까지 건너뛰어 일부 패널이 비었다. 생성기 문제라서 고친 뒤 다시 측정했고, 위 표는 수정 후 결과다.

## 검증

| 검증 | 결과 |
| --- | --- |
| helm lint --strict (Loki/Tempo/Alloy) | 3/3 PASS |
| 렌더된 ServiceMonitor(차트별 1개, 대상 Service 1개, metrics 포트) | PASS (`test_stack_scrape.py`) |
| 대시보드 JSON = 생성기 출력, join fallback 계약 | PASS (`test_observability_health_dashboard.py`) |
| unittest (main 기준) | 44개 중 43 PASS. FAIL 1건은 origin/main부터 있던 `test_manual_candidate_applications` |
| kustomize, `git diff --check` | PASS |

## merge 후 확인

- Prometheus Target에 loki(`job="observability/loki"`), tempo, alloy가 UP인지 확인한다.
- `kube_node_labels`에 `label_labbit_io_node_role` 값이 들어오는지 확인한다.
- 대시보드 Pod 배치 패널 4개에 데이터와 role·zone 열이 채워지는지 확인한다.
- kube-state-metrics Pod는 인자가 바뀌어 한 번 재시작된다(rolling update, replica 1이라 수십 초 동안 수집 공백).

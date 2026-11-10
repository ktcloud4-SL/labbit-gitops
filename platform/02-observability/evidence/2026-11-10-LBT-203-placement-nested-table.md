# Pod 배치 Node Graph → 노드별 펼침 표 교체 — 로컬 렌더링 검증

검증일: 2026-11-10 KST. 관련 작업: LBT-203 후속(#111 대체).

**판정: 로컬 Grafana 13.2.2에서 노드 행 표시, 행 펼침, namespace 필터 동작 확인. 실클러스터 확인은 merge 후.**
노드·Pod 값은 합성 kube-state-metrics 데이터(6노드, 39 Pod)이며 쿼리와 변환 로직만 확인했다.

## 배경

#111로 배포한 Node Graph(AZ → 노드 → Pod, force 배치)는 원이 흩어져 읽기 어렵다는 의견이 있었다(2026-11-10). 트리 형태 시안 두 개를 로컬에서 비교했다.

| 시안 | 결과 |
| --- | --- |
| V1. Node Graph layered, Pod를 노드별 namespace로 묶음 | 왼쪽→오른쪽 트리가 되지만 세로로 길어져, 패널에 맞추면 글자가 작아 확대·스크롤이 필요 |
| **V2. 노드별 펼침 표** | 노드 6행, 행을 펼치면 Pod 목록. 글자 크기가 일정하고 Pod가 늘어도 노드 행 수는 그대로. **채택** |

## 구성

- 위치: "Pod 배치 · 노드" 행 맨 위(전체 폭, 높이 10). Node Graph 패널은 제거했다. 기존 'Pod → Node 배치 (실시간)' 표와 막대 그래프는 그대로다.
- 쿼리 1개(instant, table): `kube_pod_info`(Running·Pending, `$namespace` 적용) × 노드 정보(`kube_node_labels or on(node) kube_node_info`, #110과 같은 fallback). node는 IP 형태로 바꾼다.
- 변환: `sortBy`(node) → `organize`(zone, node, node-role, namespace, pod, owner, Pod 수) → Grafana 기본 "Group to nested tables".
  - 상위 행: zone, node, node-role로 묶고 Pod 수는 `kube_pod_info` 값(항상 1)의 합.
  - 펼친 행: namespace, pod, owner.
  - Pod 수를 `pod` 필드의 count로 집계하면 펼친 행에서 pod 칸이 사라져서, 값 필드의 sum으로 집계했다.
- 열 이름 "Pod 수 (sum)"은 override로 "Pod 수"로 표시한다.

## 검증

| 검증 | 결과 |
| --- | --- |
| 쿼리 (`check_dashboard_queries.py`) | 39행 |
| 상위 행 | 노드 6행, node 순 정렬, Pod 수 합계 39 |
| 행 펼침 | 10.20.1.11 행에서 Pod 7개(namespace, pod, owner) 표시 |
| namespace 필터 `labbit`+`observability` | 노드별 Pod 수가 필터에 맞게 줄어듦(7/2/4/1/2/1) |
| unittest (main 기준) | 45개 중 44 PASS. FAIL 1건은 origin/main부터 있던 `test_manual_candidate_applications` |

## 한계

- 그림이 아니라 표다. AZ는 열로만 보인다.
- 노드 라벨이 없으면 zone, node-role 칸이 비고 노드 행은 그대로 나온다.
- Osaka는 수집 경로가 없어 표시되지 않는다(LBT-204).

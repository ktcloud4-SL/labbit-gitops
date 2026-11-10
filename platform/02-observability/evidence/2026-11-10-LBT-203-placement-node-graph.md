# Pod 배치 Node Graph (AZ → 노드 → Pod) — 로컬 렌더링 검증

검증일: 2026-11-10 KST. 관련 작업: LBT-203 후속.

> 2026-11-10: 이 Node Graph는 노드별 펼침 표로 교체했다(`2026-11-10-LBT-203-placement-nested-table.md`).

**판정: 로컬 Grafana 13.2.2에서 그림이 렌더링되고 노드 통계가 표시됨을 확인. 실클러스터 확인은 merge 후.**
노드·Pod 값은 합성 kube-state-metrics 데이터(6노드, 39 Pod)이며 쿼리와 변환 로직만 확인했다.

## 배경

배포된 Observability Health의 Pod 배치는 표와 막대 그래프뿐이어서, 그림으로 보고 싶다는 요청이 있었다(2026-11-10). Grafana 기본 Node Graph 패널을 사용하므로 플러그인 설치는 필요 없다.

## 구성

- 위치: "Pod 배치 · 노드" 행 맨 위, 전체 폭.
- 쿼리 5개(instant, table):
  - A: AZ(`zone:<zone>`, 노드 수)
  - B: 노드(id=노드명, 제목=IP 형태, 부제=node-role, Pod 슬롯 사용률 %)
  - C: Pod(`namespace/pod`, Running·Pending만, `$namespace` 변수 적용)
  - D: AZ→노드 연결
  - E: 노드→Pod 연결
- 노드 정보는 `kube_node_labels or on(node) kube_node_info`이다(#110과 같은 fallback). 라벨이 없으면 AZ가 하나의 "zone 미확인"으로 묶인다(로컬에서 확인).
- 레이아웃은 `force`로 했다. 기본 layered는 Pod 39개를 한 줄로 세워 읽기 어려웠다.

## 시행착오 (설정에 반영한 이유)

| 시도 | 결과 | 조치 |
| --- | --- | --- |
| Organize로 `Value #B`를 `mainstat`으로 rename | 노드 원 안이 비어 있음 | rename은 표시 이름만 바꾸고 Node Graph는 실제 필드 이름으로 찾는다 |
| merge 뒤 calculateField에 refId 필터 | 필드가 생기지 않음 | merge된 frame에는 refId가 없다 |
| 필터 없이 calculateField | edges frame에도 필드가 생겨 그림이 깨짐 | — |
| **merge 전에 쿼리별(A, B) calculateField로 `mainstat`·`secondarystat` 생성** | 노드 "29.41 %", AZ "3.00 노드" 표시 | 채택 |
| 필드 unit·decimals override | 무시됨 | Node Graph는 "값(소수 2자리) + 단위 문자열"로 출력한다. 단위는 패널 옵션 `%`, `노드`로 지정 |
| 문자열로 변환해 정수로 표시 | 빈 값이 `undefined`로 표시됨 | 숫자 유지 |

## 검증

| 검증 | 결과 |
| --- | --- |
| 쿼리 5개 결과 수 | A 2(AZ), B 6(노드), C 39(Pod), D 6, E 39 |
| 라벨 없는 경우 A | `zone:` 1개, 제목 "zone 미확인", 노드 6 |
| 화면 | AZ → 노드 → Pod 연결 표시, 노드 "%", AZ "노드" 표시, Pod는 이름과 namespace |
| unittest (main 기준) | 45개 중 44 PASS. FAIL 1건은 origin/main부터 있던 `test_manual_candidate_applications` |

## 한계

- 숫자는 소수 2자리로 표시된다(Node Graph 고정 동작).
- Pod가 많으면 화면이 복잡해진다. 상단 'Pod 배치 namespace'로 걸러 보고, 정확한 값은 아래 표를 본다.
- Osaka는 수집 경로가 없어 그려지지 않는다(LBT-204).

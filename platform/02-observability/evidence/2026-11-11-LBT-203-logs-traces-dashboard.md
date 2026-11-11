# Labbit / Logs & Traces 대시보드 — 운영 데이터 기준 검증

검증일: 2026-11-11 KST. 관련 작업: LBT-203 후속.

**판정: 운영 Seoul Loki·Tempo에 연결한 로컬 Grafana 13.2.2에서 모든 패널 쿼리가 오류 없이 동작함을 확인. 운영 Grafana 반영 확인은 merge 후.**
클러스터는 조회만 했다(port-forward, 읽기 API). 설정·리소스 변경은 없다.

## 배경

로그와 Trace는 Grafana Explore에서 LogQL·TraceQL을 직접 써야만 볼 수 있었다. 장애 때 다른 팀원도 바로 볼 수 있도록 대시보드로 만든다.

## 운영 데이터 실측 (최근 24시간)

추정하지 않고 운영 Loki·Tempo API로 라벨과 필드를 먼저 확인했다.

| 대상 | 실측 |
| --- | --- |
| Loki 라벨 | `cluster`, `environment`, `instance`, `job`, `namespace`, `service`, `service_name` |
| 로그 출처 | `job=loki.source.kubernetes.backend`(Backend 컨테이너), `job=loki.source.kubernetes_events`(labbit·observability 이벤트) 두 가지뿐 |
| Backend 로그 | JSON(`level`, `message`, `component`, `connector_id`, `session_id`, `error` 등). 약 165줄, 대부분 `component=bootstrap` INFO, WARN 1건 |
| K8s 이벤트 | JSON(`type`, `reason`, `kind`, `name`, `msg`, `sourcehost`). Warning: FailedScheduling 16, Unhealthy 11, FailedDaemonPod 5, NodeShutdown 3 |
| Tempo | `resource.service.name=labbit-server` 1개. span 속성 `http.route`, `http.response.status_code`, `labbit.request_id`. 약 25 span/일, 대부분 `/api/v1/me` 401과 `unmatched` |
| 로그 ↔ Trace | Backend 로그에 `trace_id` 0건. Grafana의 로그→Trace 링크 설정은 있으나 동작하지 않는다 |

## 구성

생성 스크립트 `build_logs_traces.py` → `labbit-logs-traces.json`(uid `labbit-logs-traces`) → ConfigMap(`grafana_dashboard: "1"`).
데이터소스는 운영 Grafana에 provision된 uid `loki`, `tempo`를 그대로 쓴다.

| 행 | 패널 |
| --- | --- |
| Backend 로그 | WARN·ERROR 수, level별 로그 양, WARN·ERROR 로그, 전체 로그(검색어 필터) |
| Kubernetes 이벤트 | Warning 이벤트 reason별 추이, Warning 이벤트 목록 |
| Backend Trace | 느린 요청(기준 선택), 서버 오류(5xx), 최근 요청, 볼 수 없는 것 안내 |

변수: 로그 검색어(빈 값이면 전체), 이벤트 namespace, 느린 요청 기준(기본 500ms).

## 검증

| 검증 | 결과 |
| --- | --- |
| 운영 Loki·Tempo API로 패널 쿼리 9개 직접 실행 | 모두 success. 로그·이벤트 패널은 데이터 있음, 느린 요청·5xx는 0건(해당 요청 없음) |
| TraceQL 필터 동작 | `duration > 100us` 1건, `status_code >= 400` 20건으로 필터가 동작함을 확인. 현재 요청은 0.1ms 안팎이라 500ms 기준에서는 비어 있다 |
| 로컬 Grafana 13.2.2 + 운영 Loki·Tempo | 데이터소스 health OK. 화면에서 level별 막대, WARN 로그, Warning 이벤트(오늘 12:31 LBT-198 배포 때 Backend FailedScheduling 포함) 표시 확인 |
| Grafana `/api/ds/query`로 Trace 표 | 최근 요청 20행, 느린 요청·5xx 0행, 오류 없음 |
| unittest | 60개 중 59 PASS(1 skip 포함). FAIL 1건은 origin/main부터 있던 `test_manual_candidate_applications` |

## 한계

- 요청 단위 로그가 없고, 로그에 `trace_id`가 없어 로그 → Trace 이동이 안 된다(앱 로그 변경 필요).
- Web·Istio Gateway 로그는 수집하지 않는다.
- Trace route 이름 상당수가 `unmatched`다.
- 트래픽이 적어 Trace 패널은 평소 비어 있을 수 있다.
- WARN·ERROR 수 패널은 Loki가 응답하지 않아도 0으로 보인다. level별 로그 양에 INFO 막대가 있는지 함께 본다.
- Osaka는 대상이 아니다.

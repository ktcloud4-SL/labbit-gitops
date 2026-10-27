# 2026-10-27 AWS Seoul RDS / Grafana 실행 증거

범위: 승인된 CloudWatch 읽기 권한 추가, Grafana 선택 배포, 실제 메트릭 조회.
AWS 실제 결과이며 Local/Mock 결과를 대체 근거로 사용하지 않았다.

## 소스 / 적용

- Infra [PR #32](https://github.com/ktcloud4-SL/labbit-infra/pull/32), merge `675a84555afee7bcb973e4d1357e3597e73ca264`.
- GitOps [PR #86](https://github.com/ktcloud4-SL/labbit-gitops/pull/86), merge `7df9ce97dd77564838b2e5f3a09dc187d07d04bb`.
- main merge 후 기존 03-data backend에서 전체 plan 재실행: init/validate 성공,
  Grafana용 IAM Role/Policy/Attachment/Pod Identity association **4 create / 0 update / 0 delete**.
- 기존 resource의 계획 action은 모두 no-op. 15개 refresh 차이는 null/empty 표현,
  실제 관리 중인 IAM attachment 계산값 등 명시적으로 검토한 정규화였음.
- 해당 saved plan apply 종료 0. RDS·기존 Loki/Tempo IAM·노드 변경 없음.
- 적용 후 전체 plan 재실행 종료 0 / 관리 리소스 변경 0개(no-op).
  실제 IAM policy readback도 검토한 두 action·리전 조건과 일치.
- KPS Application은 reviewed SHA 고정·수동 sync 유지. datasource ConfigMap,
  RDS dashboard ConfigMap, Grafana Deployment만 선택 sync. prune/force 미사용.
- Argo 최종 Synced / Healthy / operation Succeeded. Grafana rollout 성공.
- 후속 수동 overlay 회귀 테스트를 포함해 GitOps 26개 중 25 PASS,
  opt-in container config 검증 1 SKIP. 이는 런타임 결과와 구분한 로컬 검증임.

## 실제 확인 — 2026-10-27 11:40–11:42 KST

| 항목 | 결과 |
| --- | --- |
| Grafana Pod Identity credential env 주입 | 확인 |
| EC2 metadata credential fallback 차단 | `AWS_EC2_METADATA_DISABLED=true` |
| 정적 AWS credential env | 없음 |
| 기존 관리자 Secret으로 Grafana API 인증 | HTTP 200, Secret 변경 없음 |
| RDS dashboard | HTTP 200, UID `labbit-rds-seoul`, 패널 14개 |
| RDS panel query 17개 | 전부 HTTP/result 200, 오류 없음, 실제 numeric point 존재 |
| CloudWatch metrics health sub-check | 성공 |
| CloudWatch 종합 datasource health | HTTP 400: 미허용 `logs:DescribeLogGroups` 검사 거부 |
| Prometheus / Loki / Tempo datasource health | 각각 HTTP 200 |
| Prometheus scrape Target | 37/37 UP |
| Application metric series | 194개, 해당 시점 값 |
| 다른 앱·수집기 Pod 17개 | 배포 전후 UID와 restart count 동일 |
| 임시 포트포워드 | localhost 전용, 검증 후 종료 |

Query는 Grafana API의 실제 CloudWatch datasource를 경유했다. 운영자 CLI로만 읽은
결과가 아니므로 Grafana Pod 역할의 메트릭 조회 경로를 입증한다. 최근 1시간 CPU,
connection, freeable memory, storage, disk I/O latency/IOPS/queue, Swap, credit,
gp2 balance를 확인했다. 60초 시계열, CPU credit은 300초 해상도다.

## 한계 / 유지 / 정리

- 메트릭 전용 권한이라 종합 health의 로그 검사는 거부됨. 해당 Known Risk는
  [공식 문서](https://grafana.com/docs/grafana/latest/datasources/aws-cloudwatch/troubleshooting/)와 일치.
- CloudWatch IAM은 서울 리전 메트릭 단위다. DB dimension filter는 한 DB만 허용하는
  IAM 경계가 아님. 쓰기·CloudWatch Logs·Secrets/KMS·다른 리전 권한 추가 없음.
- DB disk I/O latency는 SQL execution/pool latency가 아니며 DB connection은 웹 세션 수가 아님.
- 새 exporter Pod, RDS 유료 monitoring 기능, 신규 VM은 추가하지 않음.
- IAM 4개와 RDS dashboard/datasource는 요청한 관측 기능을 위해 유지.
  기존 Secret/PVC는 보존. 원본 plan/state/로그·계정 정보·내부 식별자는 공유하지 않음.
- HTTP 반복 부하, Terminal E2E, scale-out/in, DR/failover 성공은 이 기록의 결과가 아님.

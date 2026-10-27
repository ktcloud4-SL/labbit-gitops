# 2026-10-27 AWS Seoul HTTP 읽기 반복 부하 / 관측

## 범위와 환경

실행 시각 **2026-10-27 11:44:42–12:20:29 KST**. AWS 공개 HTTPS 앱에
기존 시험 계정의 독립 세션으로 `/api/v1/me`, `/api/v1/classes`를 조회했다.
로그인/로그아웃의 세션 metadata 외 Class/Lab/VM/Operation/Terminal 변경 없음.

- Backend: `ghcr.io/ktcloud4-sl/backend:sha-ff3d0cf`, 2 replica.
  Pod request 100m/128Mi, memory limit 256Mi.
- Web: `ghcr.io/ktcloud4-sl/web:sha-ba2c923`, 2 replica.
  Pod request 50m/64Mi, memory limit 128Mi.
- 시험 시작·종료 시 이미지/replica/resources 동일. 진행 중에도 이미지/replica 재확인.
- 외부 Mac Docker k6 2.3.0, 1 CPU/512MiB. EKS에 생성기 Pod를 추가하지 않음.
- generator image digest: `sha256:9c2dee7f8ed74d317e4027c06a10f169b625638189de8d4555d0b3486a5aeb34`.
- 시험 script SHA-256: `6fd90088ed4c5aaad27fc38816ff457168ff5578d1216a7b98b2688b4845bc26`.
- 유휴 10분 → 2 VU 워밍업 2분 → 회복 2분 → 10 VU/5분 × 3회,
  각 회차 뒤 회복 2분. 한 계정의 독립 세션이며 서로 다른 사용자/로그인 폭주 시험은 아님.

## 실제 결과

| 구간 | 실제 읽기 수 | 유효 RPS | p50 ms | p95 ms | p99 ms | 예상 외 응답 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 워밍업 2 VU | 468 | 3.867 | 13.16 | 17.58 | 39.67 | 0% |
| 10 VU 1회 | 5,838 | 19.334 | 12.66 | 16.57 | 33.05 | 0% |
| 10 VU 2회 | 5,840 | 19.353 | 12.89 | 16.79 | 21.52 | 0% |
| 10 VU 3회 | 5,838 | 19.323 | 12.68 | 16.40 | 32.76 | 0% |

3회 합계 읽기 **17,516건**. k6는 각 회차 종료 0, 경로별 p95<1초 등
설정한 threshold 통과. 이는 이 입력의 초기 목표 통과이며 제품의 최종 SLO가 아님.
운영자 중단 guard와 k6 누적 guard를 함께 사용했다.

## 관측 교차 확인

- 실제 App HTTP counter 증가 **18,144**, k6 HTTP 요청 합계 **18,144**, 정확히 일치.
  워밍업·setup·logout 후 401 검증을 포함한 수치로 읽기 수와 구분한다.
- 시험 동안 App Ready 최소 4/4, 재시작/OOM/노드 Pressure 없음, Prometheus 37/37 UP 유지.
- Backend CPU 1분 rate 합산 표본 최대 **26.78m**, Pod working-set 표본 최대 **80.20MiB**.
- 노드 CPU 1분 평균 표본 최대 **11.85%**, 메모리 최대 **58.95%**.
- 생성기 CPU 표본 최대 **3.45%**, 메모리 제한 사용 최대 **4.38%**.
  순간 peak를 보장하는 값은 아니며 생성기 bottleneck 징후는 관측되지 않음.

### RDS — 각 부하 구간과 겹치는 1분 bucket

| 구간 | CPU max % | Connections max | Freeable memory min MiB | Read latency avg max ms | Write latency avg max ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1회 | 6.46 | 8 | 151.84 | 4.00 | 27.59 |
| 2회 | 6.12 | 8 | 146.32 | 0.55 | 29.89 |
| 3회 | 5.84 | 8 | 144.39 | 0.75 | 22.80 |

CloudWatch native metrics를 같은 시간대로 다시 조회했다. 수집 지연과 60초 bucket
겹침이 있으며 disk I/O latency는 SQL execution/pool latency가 아니다.
shared DB의 background I/O를 포함하므로 write latency를 읽기 요청의 인과적 지연으로 해석하지 않는다.
DB 연결 수는 Browser 세션 수가 아니며 연결 상한·SQL 포화점을 측정한 결과도 아니다.

## Cleanup / 유지 / 미검증

- 워밍업 2개 + 반복 시험 30개 = **32개 세션** 모두 logout 204,
  동일 Cookie `/me` 401로 서버측 폐기 확인. 부하 컨테이너와 임시 포트포워드 종료.
- 기존 앱·노드·RDS·관측 설정 유지. replica/배포/자동 확장 정책은 시험 중 변경하지 않음.
- 원본 k6 summary·aggregate sample·RDS 시계열은 실행자의 Git-ignored 결과 디렉터리에 보관.
  Cookie/Password/token/raw 응답·PTY·개인 이름·내부 자원 식별자는 공유 기록에 포함하지 않음.
- 1초 대기의 closed-loop 읽기 시험이다. 최대 처리량·최대 사용자 수·Terminal/Worker·
  autoscaling/drain·HA·DR 성공을 주장하지 않는다.

### Terminal 준비 상태 — 별도 읽기 전용 확인

12:20:35 KST에 제공된 시험 계정의 조직 범위로 조회했다. 강사 LabSpec 0개,
강사·학생 본인 READY LabInstance 0개, 관리자에게 보이는 Connector 등록 0개였다.
조회에 사용한 3개 로그인 세션도 각각 logout과 기존 Cookie 401로 폐기 확인했다.

이는 다른 조직/환경의 Connector가 없다는 뜻이 아니며 Terminal 기능 코드 미완성이라는
판정도 아니다. 해당 시험 조직에 사용할 Connector/Provider 및 LabSpec 준비가 추가로 필요하다.
현재 계약의 신규 LabExecution은 최소 학생 1명 + 시작 강사의 LabInstance를 생성하므로
새 실습은 단순 PTY 1개 생성과 다르다. 생성 자원/Quota/정리 범위 확인 전 Provider VM은 생성하지 않았다.

## 관련 증거

- [RDS Grafana 실배포](2026-10-27-AWS-rds-cloudwatch.md)
- [Infra PR #32](https://github.com/ktcloud4-SL/labbit-infra/pull/32)
- [GitOps PR #86](https://github.com/ktcloud4-SL/labbit-gitops/pull/86)
- 관련 Acceptance: LBT-45 / LBT-55 / LBT-107. 이 기록만으로 Jira나 G3/G4 최종 Gate를 Done 처리하지 않음.

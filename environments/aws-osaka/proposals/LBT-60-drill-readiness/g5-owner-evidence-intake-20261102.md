# LBT-60 · 2026-11-02 G5 Owner Evidence 인수표 (비배포·검토용)

> **판정 범위:** GitHub PR/Confluence/Jira에 2026-11-02 확인된 근거를 바탕으로 한 **인수 준비 상태**다. 공식 광근 PM의 G5 GO/No-Go, 리소스 실제 상태·AWS 비용 또는 인프라 API/DB 검증을 대신하지 않는다. 이 문서는 계획·증거 URL을 정리할 뿐 서버·DB·Argo·Route53에 접근하지 않는다. `activation_authorized=false`, `g5_go=false`, `g6_pass=false`, `aws_or_drill_executed=false`.

## Source of Truth · 판정 기준

- [공식 AWS G5 Entry **7개 조건**](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398877): Seoul 기준선, DR 전략/Resource, Detection/운영 판단, Osaka Infra/Data IaC, DR Delivery/Failback, Drill 계획, Cost/Cleanup. **G5 준비 조건은 G6 실험 결과와 다르다.**
- [Sprint 03 Final](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/46202881): 11/02~11/06, G3/G4만을 위한 별도 재구축·재시험 없음. DR에 필요한 고정 Seoul Product/DB/Delivery 기준선과 Known Issue를 인수. 유료 자원·DB/DNS 변경은 별도 승인.
- [D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749): Osaka **Warm Standby 전략 확정**. 평시 리소스·비용·실행은 별도. `RPO ≤1분 / RTO ≤30분`은 검토 후보이지 승인된 보장값·실측이 아니다.
- **책임:** 희철=LBT-60 실행·Evidence **조율 DRI**; 광근=최종 Scope·G5/G6 판정; 서빈=Infra/Data/Failback; 진욱=GitOps Chart/Delivery; 주희=Security/CNI; 진희=Data source·보존/비용; 경훈=Measurement/기존 운영 증거. 기술 증거 없이 PM 결재만으로 자동 PASS 아님.

## 공식 G5 Entry 7개 조건과 미수령 입력

| 공식 조건 | 현재 검토 상태 (실증과 분리) | 확인한 근거 | 다음에 필요한 비민감 인수값 / 확인 Owner |
| --- | --- | --- | --- |
| **1. Seoul G4 기준선** | **부분 증거 있음 · DR 고정 기준선 미확인**. G4 전체 PASS가 반드시 선행인 것은 아니지만 DR 차단 Known Issue 해소가 필요 | [LBT-49](https://samsunglions.atlassian.net/browse/LBT-49) IaC 완료, [LBT-51](https://samsunglions.atlassian.net/browse/LBT-51) Seoul Delivery 완료. [LBT-55](https://samsunglions.atlassian.net/browse/LBT-55) 기존 G4 인수 중, [LBT-197](https://samsunglions.atlassian.net/browse/LBT-197) 미완료·[App Draft #172](https://github.com/ktcloud4-SL/labbit-app/pull/172) 최종 수정본 실환경/CI 미완결 | **광근+진욱+서빈/진희:** 복구할 Product·Backend/Web/Connector image SHA/digest와 Argo/DB revision, DR 차단 결함 해결 또는 승인된 Known Issue 범위, **현재 존재하는 source DB/backup/fixture 상태** 및 데이터·State 보존 증거. 옛 ARN이나 이전 운영 화면의 존재 추정 금지 |
| **2. DR 전략/Resource** | **전략은 확정; Standby/Active 규격·승인 비용 미인수**. `replicaCount:0`는 비활성 후보이며 실행 중 Warm Standby가 아님 | [D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749), [Infra Draft #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) 정적 용량과 Mock plan, [GitOps PR #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) Backend/Web 공식 values·replicas0 | **서빈+진욱+광근/진희:** G5에서 채택할 실제 Standby/Active App/Worker 역할·replicas/Node/AZ, image, ALB/CSI/Origin 범위, 가동 시간·비용·Stop 조건, 성능/용량 한계와 승인 기록 |
| **3. Detection/운영 판단** | **사전설계 근거 있음**. LBT-58 Done; 실제 Alarm·장애 주입이나 GO 승인과 혼동 금지 | [LBT-58](https://samsunglions.atlassian.net/browse/LBT-58) · [DR Detection/Alert](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/29589510)에서 Signal/지속조건/Alert→운영자 판단 계획 | **광근+지은/경훈:** 실제 Drill 시 사용할 Signal, 원본 Alert/Canary/Health 관측 위치, fault 시작·감지·declare 시각 수집 책임, STOP/재시작 중단 권한과 G5 실행 승인자 |
| **4. Osaka Infra/Data** | **IaC Draft·Mock 검증 있음 / 실제 source·plan/apply 증거 미인수**. G5 Entry는 실행 가능한 IaC/순서를 요구하며 사전 실 Resource 상시가동을 필수로 하지 않음 | [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) 진행 중, [Infra PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) 분리 state·Mock plan·선택형 DB SG 격리·보안/Capacity 테스트 및 cleanup runbook. PR 설명에 **실제 AWS Plan/Apply/DB 격리/Replica·Single Writer 미검증** 명시 | **서빈+진희:** G5 실행에 사용할 승인된 VPC/EKS/DB Terraform root 및 실제 환경 입력/plan 검토, source DB가 종료된 경우 **snapshot restore vs 승인 신규 fixture** 선택·보존/가용성/KMS·Backup·Replica/PITR 경로/복구 marker, 실제 Plan/Outputs 확보 시 위치. 비밀·DB DSN 원문 대신 ID/해시/권한별 소유자 |
| **5. DR Delivery/Failback** | **설계·별도 정적 렌더 근거 있음; Owner 결합 후보 미승인** | [LBT-152](https://samsunglions.atlassian.net/browse/LBT-152) Review·[LBT-56](https://samsunglions.atlassian.net/browse/LBT-56) 설계 Done, [비배포 GitOps Draft #89](https://github.com/ktcloud4-SL/labbit-gitops/pull/89) 오프라인 QA, [공식 GitOps PR #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) Chart. #89 QA [539 pytest + 7 subtests](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41371526488) PASS는 미배포 증거 | **서빈+진욱+희철+주희:** `backend` vs `osaka-backend` ServiceAccount 이름·단일 생성 Owner/Pod Identity Trust·Association; Infra/GitOps SPC 파일 소유·actual CSI DB DSN, Backend DB5432 Egress·CNI/NP, Web/Backend Helm image/port/selector/strategy, Argo manual-sync·Gateway/TLS/DNS 승인 및 Failback re-protection. **현재 SA 충돌/중복 생성 정의 HOLD** |
| **6. Drill 계획** | **사전설계·오프라인 형식 검사 근거 있음; 실행 조건/최종 측정 승인 미인수** | [LBT-153](https://samsunglions.atlassian.net/browse/LBT-153) Review, [LBT-60 GitOps Draft #95](https://github.com/ktcloud4-SL/labbit-gitops/pull/95) [24 unittest PASS](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41373036848), 개인 [Evidence PR #19](https://github.com/wkfkeha784-pixel/KT-cloud-study/pull/19) [107 unittest PASS](https://github.com/wkfkeha784-pixel/KT-cloud-study/actions/runs/41373186366). 둘 다 synthetic/형식 확인만 | **희철+광근+서빈+경훈:** 인수할 순서 Detection/판단→서울 전체 Write/Worker/Provider/Connector accepted·UNKNOWN Fencing→DB/복제 marker→App/API/WSS/Terminal→Traffic→Reconciliation→Failback·Reprotect; RTO 시작/종료 및 RPO ACK Ledger/시계 동기화, 관측자·Evidence ID·중단/대체 시나리오·테스트 Ledger 및 기능 범위 **시험 전에 서면 고정** |
| **7. Cost/Cleanup** | **총 유료 테스트 예산 근거 있음 / 승인된 잔액·회차별 예상비용·보존/정리 미인수** | [공식 G5 Gate](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398877) 프로젝트 유료 테스트 총 150,000원(해당 회차 Osaka 전용 가용금액 아님). [LBT-194](https://samsunglions.atlassian.net/browse/LBT-194) 기존 종료 후 보존 조사. [Infra PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) Cleanup 순서·정적 비용 후보 | **광근+진희+서빈+희철:** 실제 승인 **잔여 예산**, Osaka 적용 비용·상한·시간 창, 비용 Owner·중지/재시도 승인권·resource exact-ID/유지·삭제 범위 및 snapshot/backup/terraform state/DR evidence 보존 Owner와 종료 확인 방법. 월 $110 Budget Alert와 150,000원 테스트 예산은 별개 |

## G5 사전 준비 vs 실제 G5/G6 실행 중 안전 Gate — 추가 승인 없이는 실행 금지

| 실행 시 독립 검증(공식 7개 Entry 항목을 늘린 것이 아님) | 미해결·증거 필요 | Owner |
| --- | --- | --- |
| **서울 old Writer/Worker/API/Job/Provider 작업 전체 Fencing** | Worker-off·DNS 전환만으로 모든 쓰기 차단 아님. 기존·기수락/UNKNOWN 작업, 재접속/재시작·지연된 Connector Result/lease, 실제 DB writer session·SG 차단을 **각각** 독립 확인. 격리 코드만으로 보증 불가 | 광근 Backend + 서빈 Infra/Data + Connector |
| **Osaka 유일 Writer + 승격 후 data consistency** | Replica/PITR 복구 실행 전 복제 계보·WAL/Schema·test ledger marker 및 구 DB 재연결 차단, 실제 DB commit/readback·ProviderResource UUID/generation Reconciliation. `ReplicaLag=0` 단독으로 PASS 불가 | 서빈+광근+희철 |
| **Control-only와 일반 업무 개방 분리** | Gateway/VS가 사전에 준비되어도 Backend API·WSS deny-by-default, Reconciliation-only, 신규 Mutation Claim deny 실 구현/검증 없이 Traffic 개방 불가; 503/WSS101 자체는 Fencing·정상 서비스 증거 아님 | 광근+진욱/희철+주희 |
| **Failback·Cleanup 안전성** | Osaka 쓰기 Freeze·기수락/UNKNOWN 처리→Seoul 복제/WAL·ledger consistency→Seoul Promote/Single Writer→App/Traffic→Osaka 재보호. Promote 후 DNS만 되돌리는 무조건 rollback 금지 | 서빈+광근+희철 |
| **실측/승인** | 운영자 G5 GO, 시험창, 실계정/실 DB/Revision, 비용, 중단/복구 권한을 실행 전 확인. 이후 실제 API/WSS/Connector/Terminal/Worker, RTO/RPO, 재보호, 자원 및 비용을 G6 Evidence로 남김 | 광근 최종 판정 · 희철 증거 조율 · 기술 Owner 검증 |

## 다음 Owner 확인 순서 (추가 환경을 만들지 않는 선행 인수)

1. **서빈·진희** — 종료된 source DB의 실제 보존본/snapshot·복원 가능 여부, 신규 fixture 대안, 예정 Terraform root/입력·예상 리소스·예산, SA=backend/PodIdentity/SPC 최종 단일 생성 경계 회신.
2. **광근·Backend/Connector** — G5 실행 전에 막아야 할 old Writer/Worker/API/Provider accepted·UNKNOWN 및 Reconciliation-only 구현·검증 책임/승인자 지정. LBT-197은 채택된 Product 기준선에서 차단하는지 별도 판단.
3. **진욱·주희·희철** — 공식 Chart/values와 NetworkPolicy RDS5432·CNI/Admission/CSI·Gateway/Traffic 경계의 정적 인수표를 합의한 뒤, **별도 통합 QA**. 이는 실제 배포와 구분.
4. **광근·희철·경훈** — 승인된 Drill 기능/실행창·종료 목표·예산 잔액 및 RTO/RPO 관측 기준과 G5 Entry 7개 확인. **미입력·이견은 HOLD**로 남김.

**현 시점 결론:** 전략 확정·Detection/Failback/Drill 설계 존재·정적 CI 성공을 인정하되, G5 필수 Owner 입력·고정 Source·SA/SPC·비용/실행 승인 **미인수**. Jira 상태 [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) 진행 중, [LBT-59](https://samsunglions.atlassian.net/browse/LBT-59) 진행 중, [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 해야 할 일. **오프라인 검토 권고: HOLD**, 공식 PM GO/No-Go 결정을 대신하지 않는다. 실제 AWS/EKS/DB/Argo/Route53·Failover/Failback·RTO/RPO는 **NOT VERIFIED**.

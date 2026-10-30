# LBT-59 · Warm Standby 실행 계약 인계 초안 (2026-10-29)

> **제안 / 승인 전 / 실행 불가.** 이 문서는 [공식 D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)의 **Osaka Warm Standby 전략 확정**을 실제 Delivery/Backend/Infra 계약으로 나누어 확인하기 위한 체크리스트입니다. 정식 Backend/Infra 보안 정책, 승인된 Runbook, 새 G5 GO나 운영 배포를 대체하지 않습니다. 새 파일은 PR #89의 **비배포 proposals 경로 안에만** 있습니다.

## 0. 변하지 않은 사실과 실제 장애 근거

### 10/29 오후 실측: 강사 최초 Terminal PASS / idle WSS FAIL — DR WSS 수용 조건 분리

- **새 실제 결과:** [LBT-197 #10924](https://samsunglions.atlassian.net/browse/LBT-197?focusedCommentId=10924) 16:32–16:49 KST 승인된 **1회 Provision/2VM**, 강사·학생 READY, 강사 첫 Terminal HTTP **201**, WSS **101** 및 TERMINAL_ATTACHED, 명시적 종료 **204** 확인. 공식 Cleanup 후 새 Provider 추적 10건 exact-ID 잔여 0, 기존 baseline/held CIDR reservation·intent 보존. **최소 기능·정리 PASS**이나 **LBT-197 Done은 Owner 판단 대기**.
- **독립 실패:** 같은 trial의 별도 60초 PTY 무입력/WS ping 미전송 WebSocket idle hold에서 예상 밖 연결 종료, k6 exit 99·hold FAIL. Backend/Web/Connector 동작을 모두 PASS로 오인하지 않는다. ALB connection idle timeout 60초와 시각이 겹치지만 close code/종료 주체가 확인되지 않아 **ALB가 원인이라고 단정 금지**. [LBT-189 #10925](https://samsunglions.atlassian.net/browse/LBT-189?focusedCommentId=10925)는 단계 부하 1→2→5→10 **0건/미실행**이고 전체 시험은 PARTIAL.
- **LBT-59 Delivery/60 Drill 후속 Acceptance (승인 이후):** 단순 WSS Upgrade 101·1회 attach와 **연속 유지/heartbeat·idle boundary·연결 단절 후 복구**를 별도 시나리오로 측정. ALB/Gateway/Envoy/Backend/Connector 각 timeout·ping/traffic 정책의 실제 책임, close code/elapsed, Web/API/Terminal reconnect 결과를 기록. 특히 Osaka ALB 신규 구성의 timeout이 Seoul과 같다는 가정 금지. **Recreate 배포·단일 Spot 회수·DNS cutover 전후에는 WSS 단절을 원인별로 분류**하고, 실제 안전한 연결 복구 근거 없이는 RTO/G5/G6 PASS로 삼지 않는다.
- **운영 가드:** 60초 실패 때문에 서울 ALB idle timeout을 임의 확대하거나 실환경 재시험·새 VM 생성/DR 장애주입을 실행하지 않는다. Gateway/Backend/Tester/ALB Owner 및 LBT-189 승인된 시험 범위에서 정책/원인 검증. 이번 PR은 **비배포 문서 변경**이지 활성화 허가가 아니다.



- **전략 확정:** Seoul Primary Multi-AZ / Osaka **Warm Standby** / PostgreSQL Cross-Region Replica·PITR. 하지만 평시 최소 Node/Pod/LB/NAT/DB 용량, 비용, 장애 전환·복귀 자동화 범위, 실제 G5 실행 승인 등은 **미확정**입니다. 복제 지연이 가능하므로 RPO=0으로 쓰지 않습니다. D-24의 RPO≤1분/RTO≤30분은 **검토 후보이지 보장 또는 실측 PASS가 아닙니다.**
- **절대 혼동 금지:** 이 PR의 `replicaCount: 0`·미등록 Root·미해결 Argo Cluster/Revision·invalid Origin·비어 있는 CSI/Secret 연결은 **Warm Standby가 구동 중이라는 증거가 아니라 오동작을 막기 위한 의도적 미배포 Sentinel**입니다. D-24의 Warm Standby는 승인 후 **축소된 실제 서비스 경로의 최소 상시 유지 용량**이 요구됩니다. 단순히 이 Draft의 Replica만 1로 바꿔 배포해서는 안 됩니다.
- **10/29 오전 Seoul 증거(이후 오후 재시험으로 보완됨):** [LBT-55 #10891](https://samsunglions.atlassian.net/browse/LBT-55?focusedCommentId=10891) 05:35 Backend/Web Ready 및 Argo Healthy. [LBT-191 #10897](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10897) 09:15~09:31 **실제** 승인된 2-VM 시험에서 학생 READY, 다른 VM Provision 중 학생 Terminal HTTP 201(690.83ms), 재연결·종료, 정식 Cleanup 및 신규 자원 10개 exact-ID 잔여 0 **부분 PASS**. 강사 VM `ERR_VM_BOOT_TIMEOUT` 실패/강사 READY·Terminal **미검증**, 전체 G4/부하 Gate·G5 GO **미승인**. 다만 [LBT-191 #10903](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10903)는 동시 Provision 중 **학생 Terminal 본래 Functional Acceptance를 충족**했고, 강사 Readiness 실패는 [LBT-197](https://samsunglions.atlassian.net/browse/LBT-197) High/Backend로 별도 분리됐습니다. [LBT-189](https://samsunglions.atlassian.net/browse/LBT-189) 부하/강사 단일 Terminal은 미검증이며 재시도는 해당 Owner Gate를 따릅니다. 이전 05:54의 READY 0·유효 세션 0은 당시 snapshot일 뿐 이 실험을 부정하거나 시험 뒤 현재 상태를 확정하는 지표가 아닙니다.

## 1. Backend 실제 코드로 확인한 경계

| 확인 대상 | 현재 코드/계약상 확인 | DR 제한 단계의 남은 구현/승인 |
| --- | --- | --- |
| `GET /connector/v1/control` | [App `app.go`](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/app/app.go)에서 해당 GET을 Connector Control Handler로 연결. [Control `handler.go`](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/connectorwss/handler.go)는 `IsWebSocketUpgrade` 확인·Bearer Connector 인증을 Upgrade 전에 수행 | **이 GET 경로를 라우팅하는 것**은 **어떤 Control 메시지라도 승인하는 것과 다름**. 임시 WSS 라우팅 및 Backup/Failover 경로별 Credentials/Role/Origin/TLS/ACL은 Owner 증거 필요 |
| Provider Mutation / Reconciliation | [Router `router.go`](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/connector/router.go): `SendOperationCommand`는 OPERATION_COMMAND를, `SendReconcileRequest`는 RECONCILE_REQUEST를 전송. `pending`은 durable DB Operation이 아닌 **프로세스 메모리 상태** | Control WSS가 열려 있어도 **신규 Mutation Claim/Dispatch 거부, 기존 accepted/UNKNOWN의 정리, 단일 Writer 보장**이 별도로 필요. 재기동·재접속만으로 오래된 Provider 작업의 부작용이 사라졌다고 간주 금지 |
| `worker` 역할 | [Control stack `control_stack.go`](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/app/control_stack.go)는 `Worker=true`에서 Executor 생성. Osaka Draft 역할은 `api,realtime`로 Worker 부재 | Worker off만으로 API가 새 Operation을 등록하는 것, 다른 Process/Region의 Accepted dispatch, Control을 통한 명령 발송 전부 차단을 증명하지 못함. Backend의 **Phase/Mutation admission Gate** 별도 필요 |
| Reconciliation-only | 기존 Reconciliation/Lease DB 쓰기 계약은 정상 Worker에 묶여 있음. 작업 분류의 실제 권위는 OpenStack Provider UUID/상태와 DB 소유권/Operation 대조 | Osaka Replica read-only 시점에 기존 Worker Reconciliation 경로를 그대로 호출하여 성공 주장 금지. **승격 후 단일 Writer + 새 Mutation off**에서 승인된 Provider 조회·DB 반영 경계를 Backend Owner가 설계·검증해야 함 |

## 2. 상태별 인수·허용/차단 제안 (정식 정책 미확정)

| 단계 | 반드시 확인할 상태 / 허용 | 차단 유지 / GO 판단·증거 소유 |
| --- | --- | --- |
| **S0 · Warm Standby 평시** | Infra: 승인된 최소 Node/Pod/Private Health/Replica Lag·비용 자료, 상시 Warm 경로의 실제 Ready/Fail-safe 증거. **구체적 숫자는 정식 승인 전 미기입.** | Public Browser API/WSS·Provider mutations·임의 DB writes 금지. 현재 0 Replica Draft는 **S0 완료 상태 아님** |
| **S1 · Seoul 사고 판단/Freeze** | 운영자 판단·승인 ID/타임스탬프, Seoul DB/Worker/Provider Fencing, 진행 중/기수락/UNKNOWN 작업 목록 및 확인 | DNS 먼저 전환, Connector reconnect만으로 Fencing PASS 처리, 불명확한 작업 자동 재시도 금지 |
| **S2 · Osaka 제한적 Recovery** | 승인된 Cross-Region DB Promote 후 **하나의 Writer**, 실제 DB RW/Schema/Session·Backend DSN/Pool 복구를 **Operator-only route**로 점검. `virtualservice-control-only-proposal.yaml`은 **GET Control WSS 경로만** Backend에 전달하고 나머지 URL 503으로 막는 정적 후보 | API·Realtime·Terminal/File/Preview Data WSS 및 신규 Provider Mutation 계속 차단. **Control WSS 내부의 HELLO/Heartbeat/기수락 결과/RECONCILE 요청 허용 목록과 차단 구현**은 Backend·Connector Owner가 결정·테스트. 경로 503만으로 안전 입증 불가 |
| **S3 · Reconciliation-only** | 승인된 시점부터 Provider UUID/generation/exact-ID를 DB Operation·ProviderResource와 비교, 고아/누락/UNKNOWN을 관찰 가능한 Evidence로 분류 | 새 Provision/Reset/Cleanup Claim/Dispatch 및 Blind Replay 중단 유지; Operator 확인 전 미해결 작업 재시도·삭제 금지 |
| **S4 · Business open (분리 승인)** | 인증된 Login→Class, Terminal/Live/File/Preview 범위별 기능, Connector Data WSS, 정상 HTTP/WSS 순서대로 별도 GO & 회귀 확인 | 기존 범용 `virtualservice-proposal.yaml`은 **S4 승인 이후에만 검토 대상**. S2 Control-only VS와 두 후보를 같은 Host/Gateway에서 동시에 활성화하지 않음. Worker/Provider Mutation은 더 늦은 별도 GO |
| **S5 · Failback/재보호** | Osaka 신규 쓰기/Provider 작업 Freeze와 accepted-inflight 완료/UNKNOWN 분류 → 마지막 WAL/Schema/ledger & 복제 일치 → Seoul Promote, 단일 Writer, 제한적 기능→전체 기능 증거→재보호 | Osaka/Seoul 동시 Writer, DNS만 변경한 뒤 복구 선언, 기존 CIDR completion/retired 원장 무검증 바이너리 단순 Rollback 금지 |

## 3. 실제 실행 전 필수 인수자료와 책임 협의

1. **Infra/Data 서빈님 LBT-57:** Osaka Region VPC/EKS/Worker·Node/LoadBalancer/NAT·ACM·DB/Replica·Pod Identity/Secret/CSI·ALB/DNS·관측/비용/주기적 Cleanup의 **Plan과 민감정보 제거한 Output**, 평시 최소 상시용량, 중단 조건, 생성/제거 순서. 추가로 **기존 Seoul Primary DB 접근 차단·리전 격리·단일 Writer를 보장할 인프라 수단**을 준비하기로 10/29 회신. DB Promote 또는 Seoul Writer 차단을 실제 실행했다는 뜻은 아닙니다. 현재 Jira *아이디어*, 구현·검증 미완료.
2. **Backend 광근님 / Connector 협업:** 광근님이 **기존 Backend 코드에서 가능한 DR 안전 제어를 먼저 점검하고 부족한 부분만 최소 구현**, 별도 작업 필요시 본인이 Jira 분리하기로 10/29 팀 회신. 이 인수 항목은 (a) 업무 API 쓰기 제한, (b) 신규 Mutation Claim/Dispatch 차단, (c) 승인된 단일 Writer 이후의 Reconciliation-only, (d) 상태·메시지 허용/거부와 테스트 증거입니다. **이미 수락한 Provider Operation 및 UNKNOWN 결과 확인은 Connector 관련 Owner와 협업**합니다. 일반 LBT-18/179 완료 또는 Control-only VS로 DR 전용 기능 완료 판정 불가.
3. **Delivery/GitOps LBT-59:** Owner가 제공한 승인된 Cluster/Revision, Helm Role/DSN/Secret/CSI, 실제 Gateway/ALB/ACM·Host, 승인된 배포 방법, `kubectl diff`/Argo Diff 및 수동 Sync/rollback 단계. **PR #89의 sentinel·0 Replica를 임의로 교체하지 않음.**
4. **Drill LBT-60/PM·관측/보안:** G4 최신 시점 Baseline (Back+Web image digest·Pod Ready·placement/Argo·제품 E2E), G5 입장 승인 `evidence_id`/`approved_at`, 각 Freeze·single Writer·reconciliation·failback·Cleanup 증거, 실 RTO/RPO. 개인 [Evidence v1.6.7](https://github.com/wkfkeha784-pixel/KT-cloud-study/pull/16)는 **오프라인 메타데이터 검사(88/88)**만 하며 실제 Gate 승인 불가.

## 4. 범위 및 다음 검토 항목

- **제안 검토 1:** Warm Standby 최소 상시 자원이 무엇인지 및 평시 유료 비용·절감·자동 종료 조건을 누가 승인하는가?
- **제안 검토 2:** 허용된 Control 메시지의 *종류*와, 이미 받아 실행·대기·UNKNOWN인 `OPERATION_COMMAND` 결과를 누가 안전하게 정리하는가? WSS 연결 허용은 승인 명령 허용이 아님.
- **제안 검토 3:** 강사 `ERR_VM_BOOT_TIMEOUT`는 [LBT-197](https://samsunglions.atlassian.net/browse/LBT-197)로 **Backend(gg) 소유·진행 중**임. [LBT-191 #10903](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10903)의 동시 Provision 중 학생 Terminal **기능 성공**을 다시 시험하지 않고, [LBT-189 #10902](https://samsunglions.atlassian.net/browse/LBT-189?focusedCommentId=10902)의 별도 강사 단일 Terminal 사전검증/부하 재개 Gate와 G4 전체 수용을 구분.
- **제안 검토 4:** 잠재적 Istio Header/Upgrade/Host/Route 동작은 실제 Gateway/ALB+Authenticator WSS 핸드셰이크의 허용·거절 실험으로 검증. 소스 YAML/Helm PASS를 실제 Envoy 보안 정책 PASS로 격상하지 말 것.

**현재 결론:** D-24 **전략 선택은 완료**, 그러나 인프라·용량·비용·G4 전체 및 **G5 운영 실행 승인·Backend Phase/Fencing 구현**이 남아 있습니다. 소스·비배포 Draft만 작업했으며 AWS/KT Cloud/VM/DB/DNS/Route53·개인 인증정보·비용 변경 없음.


## 5. LBT-57 Terraform 실제 저장소 인수 갭 (읽기 전용 대조 · 2026-10-29)

**확인한 GitHub `labbit-infra/main` 실물:** Osaka용 `aws/terraform/environments/osaka/{01-network,02-cluster,03-data}` 세 스택 **디렉터리 자체는 존재**합니다. 각각의 `provider.tf`는 `region = "ap-northeast-3"`과 `Environment = "osaka"` 태그를 선언합니다. 그러나 해당 세 스택의 **`main.tf`, `outputs.tf`, `backend.tf`, `variables.tf`는 모두 0바이트**입니다. 따라서 이 경로만으로는 VPC/EKS/Replica를 **정의·생성·연결했다고 판단할 수 없으며**, 승인된 Plan/State/Output이 제공된 것도 아닙니다. 담당자 [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57)은 계속 *아이디어* 상태입니다.

| 담당 Stack (현재 실물) | Seoul에 실제 존재하는 출력 계약 (참고용) | LBT-59가 Osaka에서 인수해야 하는 계약 / 검증 |
| --- | --- | --- |
| [Osaka `01-network`](https://github.com/ktcloud4-SL/labbit-infra/tree/main/aws/terraform/environments/osaka/01-network) | [Seoul outputs.tf](https://github.com/ktcloud4-SL/labbit-infra/blob/main/aws/terraform/environments/seoul/01-network/outputs.tf): `vpc_id`, `public_subnets`, `private_subnets`, `database_subnets`, `database_subnet_group_name`, `private_route_table_ids`, `s3_vpc_endpoint_id` | Osaka VPC/서브넷/AZ별 Route/NAT/Endpoint·DB subnet group **실제 존재 여부와 식별자**. 명칭·CIDR·AZ 수는 Infra 승인 전 임의 복제 금지. 기본 provider만 있고 출력 미정 |
| [Osaka `02-cluster`](https://github.com/ktcloud4-SL/labbit-infra/tree/main/aws/terraform/environments/osaka/02-cluster) | [Seoul outputs.tf](https://github.com/ktcloud4-SL/labbit-infra/blob/main/aws/terraform/environments/seoul/02-cluster/outputs.tf): `route53_name_servers`, `route53_zone_id`, `acm_certificate_arn`, `waf_web_acl_arn`, `eks_kms_admin_role_arn`. **이 목록은 EKS API/Argo 등록/CSI 설정을 전부 제공하는 것은 아님** | Osaka EKS Cluster ARN/endpoint/접근 방식, 대상 Argo CD가 클러스터를 관리할 주체/실제 Cluster name, NodeGroup 최소·최대/배치, Pod Identity/CSI/Secret/Ingress Gateway, **Osaka 지역 ACM 인증서와 ALB DNS**, 승인된 Git SHA. Global Route53 Zone과 리전별 Certificate는 혼동 금지 |
| [Osaka `03-data`](https://github.com/ktcloud4-SL/labbit-infra/tree/main/aws/terraform/environments/osaka/03-data) | [Seoul outputs.tf](https://github.com/ktcloud4-SL/labbit-infra/blob/main/aws/terraform/environments/seoul/03-data/outputs.tf): `rds_endpoint`, `loki_s3_bucket_name`, `tempo_s3_bucket_name` | Osaka PostgreSQL Cross-Region Read Replica의 **식별자·endpoint·복제 지연 관측·Promote 후 단일 Writer 증거**, Secret DSN 연계/비용·재보호 절차. Seoul `rds_endpoint`를 복사해 **Osaka DB가 존재한다는 뜻으로 쓰지 않음** |

**연결·승인 체크포인트(Infra Owner가 출력 제공 전까지 전부 미충족):**

1. 세 Stack의 `backend.tf`가 0바이트이므로 **Osaka Terraform Remote State key/lock/소유 범위 미정**. Seoul은 Network→Cluster 의존 시 `terraform_remote_state.network.outputs.vpc_id/private_subnets`를 사용합니다. Osaka용 `remote_state`와 조직이 승인한 state 접근 IAM 및 참조 키를 **Infra Owner가** 결정해야 함. Seoul state를 Osaka state로 오인하거나 덮어쓰기 금지.
2. Osaka `main.tf` / `outputs.tf`가 비어 있으므로 **현재 빈 provider-only Terraform 파일만으로 VPC/Cluster/Replica를 만든다는 주장이나 RDS Cross-Region 복제 완료 판정 금지**. `terraform init -backend=false`·`validate` 통과만으로 자원 존재/복제 구성/비용·권한이 검증되지는 않음.
3. 민감정보 제외 **출력 표**에 실행한 `region/account`, Stack 경로와 커밋, Plan 검토 및 Apply 여부, VPC/Subnet, EKS/Argo, DB Replica/lag/Promote, ALB/ACM/Gateway, CSI/Secret Provider 식별자, 통상 비용과 Cleanup/유지 승인자를 분리. 비밀번호·Private Key·DSN 원문/Session Token/TF state 원문은 인수 문서에 복사하지 않음.
4. **실제 Warm Standby 평시 최소 자원 계획**(복제 상태·Backend/Web 가용성·Node/AZ 및 Private health·ALB/NAT 비용)을 먼저 선택. 현재 GitOps 비배포 0 Replica는 Warm Standby를 이미 구현했다는 주장의 근거가 될 수 없음.
5. LBT-59 Delivery는 승인된 실물 출력이 도착하면 **새 활성화 PR에서** Argo Cluster/Gateway/Service/CSI/DSN/Revision을 연결해 `diff`→승인된 Apply/수동 Sync→독립 검증. 이 Draft를 Merge/등록/Scale하는 방식으로 대체하지 않음.

**담당 경계:** 위 항목은 현재 저장소 코드에서 확인한 **빈 스택과 Seoul 유사 출력에 기반한 요구 인터페이스 제안**입니다. Osaka 운영 자원을 조회·생성·수정하거나 Terraform Plan/Apply를 실행하지 않았으며, 출력의 새 키 이름·실제 리소스 수·비용·구성 결정을 대신하지 않습니다.


## 6. 10/29 팀 회신 확정 책임에 따른 **인수/통합검증 매핑** (비배포)

> 아래는 10/29 Discord에서 서빈님·광근님이 답한 책임 **방향**을 인수 경계로 옮긴 것입니다. Backend 추가 Jira는 광근님이 **기존 코드를 먼저 검토한 뒤 필요시 직접 분리**하고, Infra·Backend 완성을 희철님이 대신 요구/승인하지 않습니다. 팀 D-24와 LBT-56의 실행정책은 그대로 우선합니다.

| 필요한 안전 성질 / 장애 시 중단 조건 | 구현·결과 제공 담당 | 희철님 LBT-59·60에서 인수 후 검증할 증거 | 현재 |
| --- | --- | --- | --- |
| **업무 API 쓰기 및 신규 Mutation Claim/Dispatch deny** (Reconciliation 중 신규 작업이 실행되면 즉시 HOLD) | **광근님 Backend**, 기존 구현 재사용 여부 먼저 확인 | DR Phase별 읽기/쓰기 대표 API와 Worker Claim·Dispatch의 **허용·거부 결과**, 실제 운영 승인 후 정해진 로깅/Operation 추적, 상태 전환 전후 음성 경로. 네트워크 503만으로 Backend Mutation Gate PASS 금지 | 설계 합의, 구현/실측 미확인 |
| **이전 Seoul Primary의 DB 접근·쓰기 실질 차단 + Osaka 단일 Writer** (동시에 쓰기 가능하면 HOLD) | **서빈님 LBT-57 Infra/Data**; Backend 접근 정책은 광근님과 연계 | **기존 Primary에서 쓰기 시도 거부**, 승격된 새 Writer의 **승인된 쓰기 성공**, 각 증거의 독립 시간·대상 Region/DB endpoint/Role/인증·접속 시점 및 DB 복제 방향을 정식 실행 결과로 확인. **자격정보·DSN 원문·쓰기 변경 내용은 공개 증거로 남기지 않음** | 도구·승인/실측 미확정 |
| **기수락·결과 불명 Provider Operation 안전한 분류** (Blind Retry/불명확한 자원 삭제는 HOLD) | **Connector 관련 담당 협력 + 광근님 Backend** | Operation ID/Generation/ProviderResource exact UUID와 Provider 조회 결과, accepted-inflight/UNKNOWN 목록 및 완료/보류·무재전송 증거. 현재 연결을 재수립했단 이유만으로 완료 판단 금지 | 구현 인계 전 |
| **Reconciliation-only 단계 진입/탈출** (새 Mutation이 실행되면 HOLD) | **광근님 Backend** | 이전 Writer 차단 이후 승인된 DB Promote/안전 단계에서만 Provider Reconciliation 동작, 신규 Provision/Reset/Cleanup Claim·Dispatch 차단 및 권한 확인, Owner 승인 후 단계적 재개. DR 전용 코드를 만드는지는 광근님 검토 후 결정 | 구현 인계 전 |
| **Gateway/Traffic/Application 복구·Failback** | **희철님 LBT-59** | 오사카 GitOps/Argo Root·Gateway·Host·Route·TLS/ACM·DSN/CSI 연결은 Infra/Backend 승인된 출력값으로만 구성. Dry-run diff 및 후속 별도 활성화 PR, 승인 전 자동 Sync/DB Promote/DNS 전환 금지 | PR #89 Draft/Replica0·미배포 |
| **실제 Failover/Failback 및 RTO·RPO** | **희철님 LBT-60**, Detection/Infra/Backend/Connector Owner 협력 | G4 직전 Primary 기준선과 Osaka **장애 이전 Warm 운영·Replica 관측 증거**, 승인 ID, 각 단계 Fencing/Writer/Reconciliation/Traffic/복귀 시각과 독립 성공·실패 관측. 수집·검증은 실제 실행 후 판단, 가공/모의수치 금지 | G5/G6 미실행 |

### 현재 할 수 있는 것과 기다려야 하는 것

- **현재 수행 가능:** D-24·LBT-56·LBT-152/153 설계 간 역할 정합성, PR #89의 비배포 Helm/Route 차단 검증, 승인될 인수/증거 형식 준비. **광근님 신규 Jira 생성이나 서빈님 Terraform 작업 완료 시점을 독촉할 필요 없음**.
- **Owner 인계 뒤 가능:** Backend의 **실제 Admission Gate 동작**, LBT-57의 **이전 Writer 차단 수단**과 승인된 Osaka Plan/Output을 받으면 LBT-59 Delivery 호환성 재검토. 안전조건이 구현/승인되면 별도 실환경 G5/G6로 통합검증.
- **D-24 / LBT-57 순서 유의:** D-24의 Warm Standby는 *평시 최소 서비스 경로 상시 가동 상태*를 뜻하지만 LBT-57은 G5 이전에 코드/Plan, G5 승인 후 실제 리소스 Apply를 계획합니다. **실제 G5 이전에 Warm Standby가 이미 운영됐다고 기록하면 안 됨**. 장애 직전 관측은 그 당시 실제 상시 운영 실물에서만 수집하며, 승인되지 않은 유료 인프라 사전 구동은 하지 않음.
- **G4 구분:** LBT-191의 학생 동시성 PASS는 보존, LBT-197의 강사 BootTimeout/강사 Terminal과 LBT-189 부하, LBT-55 전체 Gate는 별도로 남음. G4/DR 실행 승인 없는 추가 VM 생성·장애 주입/Failover 불가.


## 7. 시험 중 Web 롤아웃과 실행 윈도 보호 (2026-10-29 · 실제 증거)

**확인한 운영 변경과 독립적인 VM 실패를 분리한다.**

- **11:28:39 KST** [Web PR #168](https://github.com/ktcloud4-SL/labbit-app/pull/168) Squash Merge(App main `cd8a7f1`). [main push Web Delivery #40806575010](https://github.com/ktcloud4-SL/labbit-app/actions/runs/40806575010)는 11:28:41 시작→11:29:19 SUCCESS. [GitOps 커밋 `9d730f8`](https://github.com/ktcloud4-SL/labbit-gitops/commit/9d730f8086f86862aec318bb1e2c849a175ae3a9)은 11:29:13 Local·AWS Seoul Web `sha-cd8a7f1` 목표로 갱신. 현재 두 values에서 동일 태그 확인. **이번 갱신의 목표 태그 역행은 없음**, 실제 Pod 적용과는 별개의 주장.
- 같은 시간 [LBT-197 #10908](https://samsunglions.atlassian.net/browse/LBT-197?focusedCommentId=10908) **11:27~11:49 승인된 강사 Provision 시험 중** 새 Web `sha-cd8a7f1` Pod 생성 11:30:53, Web 롤아웃 중 Service Pod **Ready 3/4**를 11:30:54 관측하여 시험 Health Gate HOLD. 새 Pod Ready 시각은 11:31:07·11:31:16. **Web 배포와 시험 중단이 겹친 실측**이나 새 Web 코드가 결함이 있거나 Provider BootTimeout을 일으켰다는 뜻은 아님.
- 별개 강사 VM Server 11:34:23 생성→11:39:23.872 `ERR_VM_BOOT_TIMEOUT`(300.872초), 실패 직후 BUILD, Provider `launched_at` 11:39:49 / ACTIVE 첫 관측 11:40:00.362. **ACTIVE 대기 Timeout 경계에 관한 강한 증거**지만 내부 상세 stage/하위 원인은 여전히 미확인. LBT-197 Owner의 구현·재시험 판단에 속하며 무단 Timeout 수정·추가 VM 생성 금지.
- 같은 시험의 Cloud 자원 9개 **exact-ID 잔여 0**, 기존 Provider baseline 보존 확인. 그러나 **강사 CIDR reservation 1·intent 1 잔존**. Cloud Cleanup PASS와 운영 원장 회수는 별도. **[LBT-197 #10911](https://samsunglions.atlassian.net/browse/LBT-197?focusedCommentId=10911)의 후속 독립 검토**에서 이 유효한 기존 예약은 무조건적인 신규 시험 HOLD 원인이 아니라, active/UNKNOWN 작업·LOCK 부재, Owner·Generation/Provider exact-ID 정합성, 비중첩 free pair와 보존 baseline을 **Owner가 확인하는 조건**에서 잔류시킨 채 다른 Pair의 새 Instance 경로를 시험할 수 있다고 정리함. Fixture(-race) PASS는 실제 승인/Cloud 재시험이 아님. CIDR 파일/intent를 임의 삭제·회수하지 않음.

**LBT-59 Delivery / LBT-60 Drill에서 독립적으로 준비할 실행 전/중 확인 절차** (새로운 공식 G5 Entry Gate가 아님):

1. 승인된 실제 Drill·G4 테스트 윈도에서 **Web/Backend/Connector 이미지 변경, GitOps/Argo Sync, Node·Migration 등 서비스 가용성에 영향 주는 배포와 충돌하는지 운영·CD·실행 DRI가 사전 조율**. 승인 없이 팀 `main` 병합/CI 워크플로/Auto-sync를 임의로 동결·변경하지 않음.
2. **시험 시작 직전 시점별 증거 고정:** App main commit, GitOps revision 및 Local/Seoul desired Web tag, 실제 Argo Sync/Health, Deployment observedGeneration·desired/updated/ready/available, Pod image digest/노드·rollout 상태, Connector version, active Operations·Sessions, CIDR reservation/intent 및 기존 baseline. GitHub Actions SUCCESS/목표 tag 최신만으로 실제 Pod Running/제품 기능 PASS 주장 금지.
3. **시험 중 단계 경계마다 읽기 전용으로 재확인:** Provision/Traffic/Failback 전에 미승인 Web/Backend rollout, Pod 부족·revision mismatch, **CIDR 예약/intent의 현재 Owner·Generation·Provider 참조/LOCK·중복 CIDR 충돌**, active/UNKNOWN 작업을 점검. **잔류 예약이 있다는 사실만으로 자동 HOLD하지 않음.** 기존 예약이 유효하고 보존 가능하며 새 Instance가 **검증된 다른 비중첩 free pair**를 사용하는 조건을 Owner가 확인하면 운영 승인을 별도로 받아 진행 가능. 반면 원장 유효성 불확실, 잘못된 Owner/Generation, LOCK/진행 중·UNKNOWN 작업, Provider 자원 불일치, 중복 Pair, 새 할당여유/승인 불명은 **HOLD**. 기존 작업은 Owner가 승인한 정식 종료/Cleanup만 사용. 시험 중단·회복 시간을 Timeline에 남기고 Provider BootTimeout과 원인 혼동 금지.
4. **재개 판단:** Rollout 후 실제 Pod 정상화 및 인증된 제품 핵심기능, DB/Connector 원장 유효성(잔류 예약이 있다면 별도 Baseline으로 보존)과 승인·자원/비용 상한을 Owner가 다시 확인한 후 재개. 이미 중단된 시험에 **사후 정상 스냅샷을 소급 적용해 PASS 선언 금지**. DR RTO/RPO는 실제 시험 당시의 변화와 중단을 숨기지 않고 기록.

**책임/범위:** 운영 배포 정책은 [LBT-51](https://samsunglions.atlassian.net/browse/LBT-51) CD 담당 소유, 강사 BootTimeout 및 CIDR 잔존 처리는 [LBT-197](https://samsunglions.atlassian.net/browse/LBT-197) 원 담당과 협력. LBT-59·60은 사전 조율·중단·독립 증거 검증을 맡음. 팀 코드/운영 AWS/EKS/DB/KT Provider/VM/DNS·배포 설정 변경 없음.

## 8. 10/30 Sprint 02 Seoul AWS 종료 → Sprint 03 DR 재개 인수 (2026-10-29, 비배포)

> **신규 업무 일정·실행 경계이며 G5/G6 승인 조건을 추가로 확정한 것이 아닙니다.** [Sprint 02 Review 작업표](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/49971201), [LBT-55 운영 인계 #10922](https://samsunglions.atlassian.net/browse/LBT-55?focusedCommentId=10922), 팀장 10/29 공지 기준. **10/30은 LBT-197 승인된 강사 VM 실증, LBT-111 Allow/Deny 대표 증거를 우선한 뒤 승인된 AWS 자원 종료**를 계획합니다. 실제 테스트 성공, Teardown 수행, 데이터 보존 여부는 내일 증거 확인 전에는 미정입니다.

### 종료 전 담당자 결과에서 반드시 인계받을 사실

| 10/30 증거 출처 | LBT-59 Delivery / LBT-60 Drill에 필요한 입력 | 오해·자동 진행 금지 |
| --- | --- | --- |
| [LBT-197](https://samsunglions.atlassian.net/browse/LBT-197)·[LBT-55](https://samsunglions.atlassian.net/browse/LBT-55) | 실험의 PASS/FAIL/HOLD, Backend/Web/Connector **실제** tag·digest/ready/Argo revision, E2E와 Cleanup 시각·exact-ID; held CIDR Owner/Generation·LOCK/UNKNOWN·Provider 기준선 | PR #169 Merge/Connector v0.1.3 배포·Pod Ready를 강사 Terminal/G4 전체 PASS로 대신하지 않음. 기존 CIDR reservation/intent 무단 회수 금지 |
| [LBT-111](https://samsunglions.atlassian.net/browse/LBT-111)·[LBT-40](https://samsunglions.atlassian.net/browse/LBT-40) | AWS NetworkPolicy 실제 Allow/Deny 한 경로씩의 조건·증거, Local 잔여 검증의 Sprint 03 인계 | HTTP 401/403을 네트워크 DROP 증거로 오인하거나 LBT-40 전체 Done으로 승격 금지 |
| AWS 종료 DRI (진희/진욱/Infra 협업) | **종료/보존 자원 목록과 승인 범위**, Region·Terraform State/원격 잠금 유지, RDS 데이터·Snapshot/PITR·복원 방식, Secret/CSI·IAM·EKS/ALB/DNS/ACM/Argo·Git SHA 재현에 필요한 *비민감 참조*, 실제 Teardown 시각, 남은 리소스·비용 확인 | Snapshot/State의 이름만으로 복원 성공 주장 금지. Credential/DSN/State 원문을 PR이나 공개 증거에 저장하지 않음. 운영 종료·계정 접근·비용 승인 결정을 Delivery가 대행하지 않음 |
| Sprint Review 담당 (희철) | Jira Sprint 68/69 **실제** 이월 상태, Sprint Review의 확인된 합격/미달성, G4/HOLD 판단, 승인된 Sprint 03 재실행·비용/리소스 유지 계획 링크 | 31/32 Jira 완료 비율은 G4 Exit PASS가 아님; Sprint 종료가 G5 GO/DR 실행 허가가 아님 |

### 다음 Sprint DR 진입 전 실물 기준선 재확인

1. **종료가 실제로 일어났는지부터 조회:** AWS Seoul Primary가 일부/전체 종료됐다면 과거 10/29 Pod Ready·RDS/Connector 조회와 통과한 테스트는 **시점이 고정된 이력**이며, 11/02 현재 실행 가능한 Primary/Writer/ALB 또는 Cross-Region Replica가 남았다는 증거가 아닙니다. 보존된 것과 삭제된 것을 자원별로 구분합니다.
2. **Seoul 복구 가능성·새 Primary 기준선:** Infra/Data Owner가 승인한 Terraform state/restore/DB schema·migration, endpoint/role·writer fencing, GitOps/Argo revision·Pod digest, HTTPS/WSS/Provider Operation 정합성을 **재생성 또는 재가동 뒤 다시 검증**해야 합니다. 기존 AWS 비용/승인 상한을 넘어선 리소스 재생성을 이 PR에서 실행하지 않습니다.
3. **Warm Standby의 시간 순서:** 실제 Osaka 상시 최소 경로와 Replica가 **장애 발생 전에 활성·관측**되어 있었는지(각 원본 시각·lag·readiness)와 실제 장애·전환/복귀를 구별합니다. Sprint 종료 후 새로 만든 Osaka를 과거 시점부터 Warm 상태였다고 소급하지 않으며, 서울이 삭제된 상태에서 수행한 단순 Restore를 Seoul→Osaka **운영 Failover Drill**이라고 명명하지 않습니다.
4. **Activation 보류:** LBT-57 승인된 Osaka Output/Plan, Backend DR Phase 및 이전 Writer 차단·Single Writer/UNKNOWN, G4 새 실물 기준선과 운영·비용 GO가 모이기 전까지 **PR #89 Draft / Root 미등록 / Replica 0 / 센티넬 유지**. 별도 승인된 활성화 PR에서만 구성 반영 및 재검증. 복구 상태나 보존 증거가 불명확하면 인수 결과를 **HOLD/NOT VERIFIED**로 기록하고 통합 Drill은 실행하지 않습니다.

**이 절의 범위:** 팀장 공지와 LBT-55 인계에서 발생한 새 선후관계만 반영. AWS/KT Cloud/DB/Secrets/DNS 변경, 실제 Resource 정리, G5/G6 판정 또는 새 Gate 정책 승인 없음.

## 9. LBT-57 로컬 용량 제안 → LBT-59/60 Delivery·Drill 연결 (10/29 사전 리뷰)

> **출처/권위:** 서빈님이 10/29 Discord에서 공유한 LBT-57 **로컬 코드 및 로컬 테스트 제안**. AWS 적용·실제 DR 실행·G5 운영 승인은 아직 없음. 아래는 인수 조건과 책임 분리이며, 승인된 배포 설정이 아니다. 이 PR의 0 Replica, Argo Root 미등록, 미해결 Gateway/Revision/Origin, 비어 있는 Secret mount 및 Draft 상태를 그대로 유지한다.

### 제안 vs 실제 원격 선언 (인수 시 반드시 재검증)

| 항목 | 서빈님 로컬 제안 | 현재 확인된 원격 LBT-59/공통 Chart | 후속 Owner / 결정 |
| --- | --- | --- | --- |
| Node/AZ/비용 | t3.medium Platform·GitOps·Service 각 1대(3대), 앞의 2대 On-Demand·Service Spot; 네트워크 2AZ, Node 1AZ | Osaka EKS/노드 실제 인수 Output 없음; Pod 0 | **서빈·진희 Infra/Data:** NodeGroup, 실제 allocatable·taint/label, Spot 회수·단일 AZ 중단 허용, 상시 비용 및 종료 조건. **Network 2AZ ≠ Compute Multi-AZ** |
| Backend 예약 | CPU 1000m, Memory request 384Mi / limit 512Mi | Draft requests 100m/128Mi, memory limit 256Mi. Helm/static guard는 현재 기존 값으로 pin됨 | **서빈+광근:** 실제 CPU/Memory·스케줄링/프로브 예산·Load 검토; **진욱+희철:** 별도 승인된 배포 활성화 PR에서만 값/렌더 Guard 정합화. 로컬 24작업 묶음·72항목 PASS를 AWS 실측 PASS로 해석 금지 |
| 배포 전략 | Backend Recreate, API/WSS 중단 허용 | 10/29 원격 공통 charts/common-app/templates/deployment.yaml은 .Values.strategy 또는 spec.strategy 렌더링 **미구현**. Draft에서 Recreate 설정도 없음 | **진욱:** 공통 Chart의 선택형 Recreate 및 Seoul 기본 RollingUpdate 회귀 확인 선행. **희철:** 변경 반영 후 Osaka-only Helm 렌더 검증; 즉시 기존 Draft values 변경/활성화 금지 |
| 진입 경로 | Osaka ALB → Istio Gateway, 동일 공용 FQDN | Control-only VS exact GET /connector/v1/control 외 503; 범용 VS는 S4 전용. Gateway sentinel, Origin invalid | **서빈·진희:** 지역 ALB/ACM/TLS·Istio Gateway 및 Namespace, 외부 DNS/TLS 소유권. **진욱+희철:** actual Host/SNI/Origin/Forwarded headers, HTTP vs WSS handshake, Service/Selector/port/sidecar injection과 라우팅. 두 VS 동시 등록 금지 |
| Secrets·보안 | Observability·Kyverno·EBS CSI 제외, PSA/VAP | ServiceAccount osaka-backend/web(미승인 명칭), automount token false. Backend env에는 DSN 파일 경로가 있지만 secretFileMounts=[] | **진희·서빈·보안:** EBS CSI(영속 PV)와 **Secrets Store CSI(DSN 파일 주입)**는 별개. Pod Identity/SA·KMS/SecretProviderClass 또는 승인된 다른 주입방식, PSA/VAP, Istio injection·NetworkPolicy, imagePullSecret 실제 적합성 확인 |
| Worker·Recovery | 평시 api,realtime / Worker OFF. 승인된 Failover 시 api,realtime,worker 검토 | Draft api,realtime / Replica 0. Worker OFF는 API writes·기수락 Provider Mutation을 차단하지 않음 | **광근:** Backend DR Phase read/write/Claim/Dispatch deny, old Seoul Worker/Connector·Provider accepted/UNKNOWN Fencing, 승인된 Reconciliation-only 및 restart 정책. **희철:** 기능/운영 증거 없이 Route/DNS/Worker ON 금지 |

### 승인 후 구현/실증 절차 (지금 실행하지 않음)

1. **입력 확보:** 서빈 LBT-57 로컬 변경을 리뷰 가능한 PR/commit·비밀값 제거 Terraform Plan/Output으로 인수. 진희가 Seoul 7일 자동백업 **차기 재생성**·Osaka Replica/PITR/Single Writer·Secret/Pod Identity/KMS 계약 검토. 진욱이 선택형 Recreate Chart와 Seoul 회귀 증거 확보. 광근이 DR Phase API/Worker/Provider Fencing 코드와 금지/허용 테스트 증거 제공. 10/30 AWS 종료 전후의 실제 Seoul Primary 보존/재구축 승인도 별도 확인.
2. **배포 가능 후보 별도 PR:** 희철+진욱은 기존 비배포 PR #89을 직접 Root에 묶지 않고, 새 승인 PR에 승인된 Argo destination/commit SHA, Node scheduling/ServiceAccount·CSI/Secret·Istio injection, Gateway/ALB/TLS/Origin, Backend resources·Recreate 구현을 결합. Helm template + Argo diff + 실제 권한/배포 승인 순서로 검토. 승인되지 않은 CIDR/비밀정보·State 원문은 기록 금지.
3. **정상 Warm 기준선:** 최소 Pod/DB/ALB/Ingress가 장애 발생 **전부터** 실제 구동·관측되는지 측정. Replica 0 또는 로컬 예산 계산은 Warm PASS가 아님. Backend write/Mutation deny 및 Worker OFF는 별도 실제 음성 테스트. 1AZ Compute와 단일 Spot 서비스 노드의 회수/중단 위험은 Owner가 별도 승인.
4. **Recreate의 영향 통제:** Backend Pod 교체 시 API/WSS 연결 공백을 예상. 시험·DR Cutover 시간에는 새 rollout을 중지하도록 DRI 협의(임의 GitOps 설정 변경 금지), active/UNKNOWN/세션·Provider 작업을 사전 관측, Connector 재연결/Terminal 회복을 독립 확인. Backend in-memory Router pending은 재시작 시 사라지지만 Provider 기수락 작업은 취소된 것이 아니므로 blind retry 금지. 이미지 rollback만으로 DB/Operation/Connector 상태가 원복된다고 판단 금지.
5. **S1→S3 제한 복구:** Operator 승인 → Seoul Old Writer/Worker/Provider Dispatch·Accepted/UNKNOWN Fencing → DB Promote 및 Osaka **유일 Writer** 실증 → 새 Mutation OFF 유지, 최소 허가된 Control WSS·Reconciliation-only의 메시지 단위 안전 검증. GET 경로 라우팅·WSS 101 자체가 Mutation 차단 증거는 아님. DR 기준선 또는 기존 CIDR 소유·Generation/LOCK 불명확하면 HOLD.
6. **S4 Business·Worker 별도 GO:** TLS/Origin/HTTP 및 실제 WSS·Auth/Class·Terminal 복구와 경로 승인, DNS cutover 후 **별도** Worker ON. Worker 활성화는 광근 Backend Owner/운영 승인자가 old Worker·Provider Fencing, accepted/UNKNOWN 정합, single writer 및 phase Gate 결과를 확인한 후에만. DNS INSYNC/Ready만으로 자동 실행 금지.
7. **S5 Failback/Rollback:** Osaka Writer/Worker/Accepted/UNKNOWN Freeze → 복제·Schema·Ledger 정합 → Seoul Single Writer 복원, Traffic/Connector 및 주요 E2E 확인, Osaka 재보호. 재배포나 DNS 역전만으로 데이터/작업 rollback 완료 주장 금지. Recreate 중단·Spot 회수·복구 지연을 실제 RTO Timeline에 포함, 목표 RTO/RPO를 실측 성공으로 표기 금지.

### 10/30 서울 RDS 종료 / Osaka PostgreSQL Replica 전환 주의 — 공식 AWS 동작 확인

- **현 시점 실제 상태는 미확인:** 내일 AWS 종료·데이터 백업 보존과 LBT-57의 **장래 RDS Cross-Region Replica 구성**을 같은 사실로 취급하지 않는다. 서빈님이 제안한 **차기 서울 생성 시 자동 백업 보존 7일**은 10/30 기존 RDS의 최종 Snapshot·자동 백업 보존 여부를 소급 보장하지 않는다. DB 종료 DRI(진희)는 **현재** 엔진/인스턴스 유형, 삭제 대상·복제본 존재 여부, PITR/retained automated backup/final/manual snapshot 정책, KMS/복원 가능성·유효기간·비용을 승인 문서와 실제 종료 전후 조회로 확인. [AWS 자동 백업 삭제·보존 공식 문서](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html).
- **PostgreSQL 엔진에 한정된 중요한 차이:** AWS 공식 [Cross-Region Read Replica 고려사항](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.XRgn.html)에 따르면 PostgreSQL의 *Cross-Region* Replica가 존재할 때 소스 DB를 삭제하면 해당 Replica의 복제 상태가 **terminated**가 되며 **자동 승격되지 않는다**. 승격하려면 운영자의 별도 수동 Promote와 DB Writer/Lease/Provider Fencing·Single Writer 확인이 필요하다. *이미 복제본이 있다는 증거는 아직 없으므로*, 이번 내용은 조건부 사전 경고다.
- **DR Acceptance 차이:** 복제본 생성은 기존 Source가 준비되어야 하며 Cross-Region 복제에는 생성 시간/lag/비용이 든다. 10/30 Seoul 종료 뒤 11/02 복원한 DB와 새로 구성한 Osaka Replica를 **장애 전부터 가동된 Warm Standby**로 소급하거나, Snapshot 복원을 RPO ≤1분/RTO ≤30분 Failover 실측으로 대체하지 않는다. 비용·복구 가능성·전환 절차 승인 없으면 **HOLD**. [AWS Cross-Region Replica](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.XRgn.html).
- **DR 운영상 노드 계약:** 현재 제안은 2AZ Network이지만 1AZ Compute + Service Spot 1대라 AZ/Spot 단절 시 상시 Warm 서비스 가용성을 보장하지 않는다. [AWS EKS는 Spot 가용성을 위해 여러 Instance Type/Node Group 사용을 권고](https://docs.aws.amazon.com/eks/latest/userguide/managed-node-groups.html). 이 선택을 금지하는 것이 아니라 서빈/진희의 비용·복구 허용시간/회수 시 대응·실제 관측/Go 기록이 필요한 **의식된 위험 수용**으로 둔다.

### 담당자별 최소 요청·남은 근거

- **서빈 LBT-57:** 로컬 PR/커밋과 Plan/Output, 노드 Label/Taint/실제 allocatable, Spot·1AZ 리스크 승인, 상시 비용·종료 기준·ALB/Argo/DB 인수 포인트. **로컬 제안은 아직 원격 검증 불가능**.
- **진욱 CD/플랫폼:** 선택형 Recreate Chart PR 및 Seoul 미영향 테스트, 승인된 Osaka Argo Application/revision/네트워크/TLS 경계.
- **진희 Infra/Data:** Seoul 7일 백업 재생성 시 적용 여부, Osaka Replica/Restore·DB Single Writer, KMS/Pod Identity/Secret/CSI 구현·검증 소유권.
- **광근 Backend:** DR Phase 쓰기 차단·Claim/Dispatch·Connector accepted/UNKNOWN 안전성과 Recreate 재시작 전후 처리, Worker ON 승인 시각 및 금지 케이스.
- **희철 LBT-59/60:** 위 입력을 수신하면 Activation PR 생성·라우트/CSI/SA·Istio/TLS/Origin/배포·Rollback 검증과 실제 Drill 타임라인을 연결. 이번 인수 자체로 AWS Apply/Argo Sync/Route53·DB Promote/Worker ON 허가 아님.

**테스트 결과 구분:** 서빈 공유의 24 작업 묶음·72 항목 성공은 **서빈의 로컬 Worker ON 테스트 보고**. 이 PR의 GitOps 정적 QA PASS는 **비배포 렌더/가드 검증**. 서로 다른 시험이고, AWS 실제 리소스/DR/G5·G6 PASS는 모두 NOT VERIFIED.

## 10. 10/29 서빈·팀장 후속 회신 — 최소 변경 DR 실행·책임 분리 (아직 제안/미승인)

> **출처:** 사용자가 전달한 10/29 Discord 순차 회신(①서빈 LBT-57, ②팀장 Backend/DR 검토). 승인된 Terraform/Backend PR, 운영 Runbook 또는 G5 GO가 아님. 이전 §9에 기재된 Warm Standby 3노드/1AZ/Service Spot 설정은 서빈님의 **현 제안 유지**이며 아직 AWS 미적용. 팀장님은 전략 방향 동의 및 *기존 lease fencing·Reconciliation 재사용 우선*을 검토하겠다는 뜻이지, 실제 쓰기 차단 구현·실측 통과를 선언한 것이 아니다.

### 10-1. 서빈님의 장애 대응 타이머: 제안값만 기록

| 상황/시점 | 서빈님 제안 | LBT-60 타임라인에 남길 독립 증거 | 자동 GO/HOLD |
| --- | --- | --- | --- |
| Service Spot 장애 **확인 시점 T_confirm** | T_confirm 이후 **5분 이내 원인 확인** | Detection 시작 시각, 최초 알림 시각, 운영자 확인 시각, 노드/Pod/EC2 및 EKS 이벤트·Spot 상태, 원인 확인된 시각을 별개 기록 | 원인 불명 또는 증거 부족이면 *원인 확인 미달*; 5분은 서비스 복구 완료/자동 Fencing 타이머가 아님 |
| 동일 장애, T_confirm + **10분**에도 미복구 | **수동 대응으로 전환** 제안 | 실제 서비스 회복 여부, 수동 판단/호출 담당·시각, 승인 요청/회신·다음 점검 및 비용 기록 | 10분이 자동 On-Demand 생성·DNS 전환·Writer Promote 또는 RTO 달성 판정 아님. 아직 운영 승인 전 |
| Osaka 서비스 실제 제공 중 Spot 상실 | 별도 **승인 후** 임시 On-Demand 대체 우선 검토 | 인프라 DRI가 준비된 후보 노드·가용 instance type/AZ·배치·용량·가격 및 승인자·한도·Apply 주체 확인 | 승인 없이 노드 생성·Scale/ASG 변경 금지. Service 한 대가 유일한 Spot일 때 Pod Ready 공백/복구 지연이 발생할 수 있음 |
| Compute AZ 장애 | **즉시** 다른 AZ 복구 가능성 판단 | VPC Subnet 2AZ 여부와 **실제** 다른 AZ NodeGroup/Pod scheduling·Storage/ALB/DB 가능 여부 분리 | Network 2AZ는 Compute Multi-AZ가 아님. 기존 제안 Node 1AZ이면 다른 AZ 대체가 바로 실행 가능하다는 보장 없음 |
| DB·기수락 작업 또는 이전 Writer 상태 불명확 | **Worker와 신규 Mutation HOLD 유지** | Phase/Writer/Lease·in-flight/accepted/UNKNOWN Provider Operation, 실제 차단·Reconciliation 결과, Operator 수용 ID와 시각 | 어떤 5/10분 시점에도 HOLD 자동 해제 금지. 승인·정합 증거 확보 전 Worker on/Provider dispatch 금지 |

**시계 해석:** 5분·10분은 서빈님이 제안한 **확인 이후 운영 대응 기준**이며 실제 RTO의 출발점·도착점과 같지 않다. DR RTO/RPO 목표·측정 시각은 공식 Gate/Drill Protocol에서 별도로 정하고, Detection 지연·수동 승인·노드 생성 및 Recreate·DNS/Terminal 복구 시간을 숨기지 않는다. 첫 승인된 AWS Drill 후 실제 결과에 따라 제안 타이머를 재검토한다.

**서울 DB 종료 입력:** 진희 Data Owner가 현재 데이터를 재사용할지 먼저 분류: 초기화 허용 테스트 데이터면 별도 삭제 승인을 검토, 보존 필요 시 **삭제 전 Snapshot/복원 검증 계획**. 차기 생성 시 백업 7일은 기존 DB 보존과 독립. 어떤 경우에도 무단 RDS 삭제/복제본 승격 금지. 실제 Seoul 삭제 후 Osaka가 예전부터 Warm이었다고 소급 금지(§8–9).

### 10-2. 팀장 검토 요청 3축 → Delivery에서 가능한 범위와 Backend 필수 증거

| 검토 축 | GitOps/Ingress/Delivery가 할 수 있는 최소 변경 | **GitOps만으로 입증할 수 없는 것** / 담당 |
| --- | --- | --- |
| **(1) Standby 접근 제한** | §2의 S2 control-only VS 예시: 오직 GET exact /connector/v1/control만 backend로 전달, 그 외 Public API·Realtime·Connector Data WSS·Web는 **명시적 503**. 평시 Standby S0는 공용 DNS/외부 접근 미승인, 별도 activation PR에서 실제 ALB→Istio 적용 및 HTTP GET/POST, WSS Upgrade 허용/거부 시험 | 특정 경로만 허용해도 Control WSS 내부 **COMMAND vs RECONCILE** 권한이나 API/Worker DB 쓰기, 내부/직접 우회 포트·Pod-to-Pod 접근, 기존 서울 Worker/Provider의 기수락 작업은 차단되지 않음. **팀장/Backend DRI와 보안·Infra**가 Phase별 Mutation Admission, 인증/권한·NetworkPolicy/내부 Egress·Control 메시지 증거 제공 |
| **(2) Failover 안전성** | Fencing 완료 전 **Public traffic 변경/범용 VS·Worker 역할 ON 보류**, 승인 후 Control-only→Business-open 단일 후보 VS, TLS/Origin·DNS·Service/SA·Gateway 정합, 실제 경로별 증거 기록 | **서울 DB Old Writer fencing, Seoul Worker lease/Claim/Dispatch 중지, Connector Accepted/UNKNOWN 작업과 Provider 상태, Osaka Single Writer**는 Backend·Infra/Data·Connector DRI 실제 차단·승인·증거가 필요. Route53만 변경한 뒤 DR GO 금지 |
| **(3) Reconciliation·Recreate** | 진욱님의 공통 Chart **선택형 Recreate**가 승인·반영되면 Osaka에만 적용; 드레인/배포창·Pod 종료/새 Ready, API/WSS 유휴/연결/재연결 및 rollback 시각 기록. Seoul 기본 Strategy 미변경·정적 테스트 유지 | 역할은 **LABBIT_RUNTIME_ROLES 환경변수**로 프로세스 시작 시 해석되므로 worker 추가는 단순 네트워크 토글이 아니라 Backend 새 시작/rollout 필요. 그 전에 **pending/in-flight/accepted/UNKNOWN** 상태를 정확히 고정·대조하고, 기존 Worker lease fencing·Reconciliation 경로 재사용/부족함을 Backend DRI가 검증. Recreate·Pod 재시작 또는 이미지 rollback만으로 기수락 Provider 작업 종료·DB 원복 입증 불가 |

**중요한 Phase 구분:** S0 Standby Worker OFF와 외부 접근 차단, S2 제한적 Control-only Recovery, S4 Public Business Open, 그리고 **Worker ON/신규 Mutation 재개**는 각각 별도의 승인·증거가 있는 단계. 현재 control-only VS는 **미등록 정적 후보**이고, 테스트가 통과해도 Envoy 런타임/Backend 허용·거부 검증은 아직 아니다. 내부 API 호출·Connector Control 메시지·DB Writer 같은 Ingress 우회 경로는 반드시 별도 음성 테스트가 필요하다.

### 10-3. Sprint 03에서 내가 검증할 최소 인수·드릴 케이스

1. **LBT-57 서빈:** 최종 audit 후 Draft PR 공유되면 별도 승인된 Node/Cost·label/taint/Spot/AZ 가능성, DB 데이터 보존 결정, Terraform Plan/출력(비밀정보 제외)·미적용 상태 확인. 로컬 결과만으로 승인된 Output을 창작하지 않음.
2. **LBT-59 진욱·희철:** 공통 Chart 선택형 Recreate의 Seoul 비영향+Osaka render 검증, Control-only의 Public API GET/POST·Realtime WSS·Terminal/File WSS·Web 거부 및 인증된 Control GET의 실제 Backend 거부/허용, Host/SNI/TLS/Origin·Istio injection 및 SA/Secret·내부 bypass 경로를 **승인된 환경에서** 검증. Route 503은 Backend Mutation deny의 간접 증거가 아님.
3. **Backend 팀장/광근 + Infra/Data 진희:** 기존 Worker lease fencing과 Reconciliation 재사용 평가, old Seoul Writer·Worker·Connector/Provider dispatch & accepted/UNKNOWN 실측 차단, Osaka 단일 Writer/Lease·Operation·DB 허용/거부·Failback 역방향 검증. 새로운 DR 시스템을 별도로 만들지 않고 **기존 코드로 충족되는 것과 필요한 변경**을 표로 인수.
4. **LBT-60 희철:** 첫 승인된 실제 Drill에서 **T_alarm/T_confirm/T_cause/T_manual/T_approval/T_restore(서비스 핵심기능)/T_worker_on**을 별도로 기록. 5분/10분 제안 검증과 RTO/RPO 계산 및 Fencing/Worker GO를 서로 독립 판정. Spot 회수·AZ 상실·Recreate·WSS 60초 유지(이전 LBT-197 idle FAIL 후속), cleanup, 반대 방향 Failback 중 실제 실행 범위/미실행을 명확히 구분.
5. **중단/보류:** 직접 AWS 장애주입, Node On-Demand 대체, Terraform Apply, Argo Sync, DNS/ALB, DB 승격, Worker ON은 G5·비용·운영자 승인과 해당 Owner 환경에서만. 승인 범위 밖의 AZ/Spot 장애 시험을 임의로 확대하지 않음.

**현 시점 상태:** LBT-57 로컬 구현 공유/PR 예고, 타이머·On-Demand·데이터 보존 전략은 검토 제안. 팀장은 Backend 기존 메커니즘 재사용 **검토 예정**. LBT-59 PR #89은 Draft/0 Replica/Root 미등록/미배포, LBT-60 실제 Drill 미실행. 제안값을 승인 정책·구현 완료 또는 실측 RTO/RPO로 표기하지 않는다.

## 11. LBT-57 PR #38 실제 Terraform 인수 계약 교차 감사 (2026-10-29, 비배포)

> **검토 원본:** [Infra Draft #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38), 정확한 Head `18af39d8c1ebf52e7c12b9c064891d149b809cc0` (`feat/LBT-57-osaka-pre-g5`). 파일 120개, GitOps #89 현재 Draft HEAD `254d6b3`과 대조. LBT-57 Terraform Mock 27/27, Infra unit 24, bootstrap chart 10개 lint/render, capacity standby/active + 4가지 negative 각각 PASS는 **PR에 첨부된 로컬 검증 기록**이고, 이 검토자가 같은 검사를 재실행하거나 AWS Plan/Apply/Output 실측한 것이 아니다. 실제 운영 Output·G5/비용/계정 승인 전으로 판정. Infra PR #38 merge/Apply를 요청하거나 승인하지 않음.

### 11-1. 명시적인 Delivery 통합 차이 (미승인 값 자동 치환 금지)

| 계약·위치 | Infra PR #38의 실제 선언 | 현재 GitOps #89 Draft | 활성화 PR에서 해야 할 일 / 확인 DRI |
| --- | --- | --- | --- |
| **Backend ServiceAccount 소유권** | `bootstrap/charts/backend-contract/templates/contract.yaml`의 `osaka-backend` SA·`labbit-db-secret-provider` SPC는 **Terraform helm_release** 소유. Foundation이 같은 namespace/name의 Pod Identity association 소유 | `values/backend-values.yaml`의 `serviceAccount.create: true`, `name: osaka-backend`: **이중 리소스 소유권 충돌**. Web `osaka-web`은 Infra 소유가 아니므로 별개 | **희철/진욱:** 별도 승인된 Osaka 활성화에서 **Backend만** `serviceAccount.create:false`, `name: osaka-backend`로 전환·Helm ServiceAccount 객체 생성 안 됨을 렌더 검증. **서빈/진희:** 실제 SA/Pod Identity/namespace 적용 및 삭제 소유권 확인. 아직은 #89 inert sentinel 및 기존 test 기대 유지 |
| **DB DSN Secret file mount** | Bootstrap SPC `labbit-db-secret-provider`는 Secrets Store CSI/AWS Pod Identity 사용, Secret `objectAlias: db-dsn`을 Pod mount 안에서 파일로 생성. `delivery_handoff.secret_file=/var/secrets/labbit/db-dsn` | 앱 env `LABBIT_DATABASE_DSN_FILE=/var/secrets/labbit/db-dsn`은 일치하지만 `secretFileMounts: []`라 **파일 실제로 없음** | **희철/진욱:** 승인된 CSI volume의 `driver: secrets-store.csi.k8s.io`, `volumeAttributes.secretProviderClass:labbit-db-secret-provider`, `mountPath:/var/secrets/labbit`와 파일명 `db-dsn` 정합·readOnly mount 검증. **진희:** 실제 Secret은 **원문 DSN 문자열**인지 JSON인지 확정; JSON이면 SPC jmesPath 등 별도 계약. 실제 파일 존재/비출력 read-only smoke 후에만 READY |
| **Pod node 배치·Sidecar** | `capacity/workloads.json`은 Backend·Web **각 1 replica, nodeSelector labbit.io/node-role=service, podAnnotations sidecar.istio.io/inject=true / proxyCPU100m / proxyMemory128Mi / limit256Mi**를 가정 | 두 values 모두 `replicaCount:0`, `nodeSelector:{}`, Pod annotation 미설정. **용량 계산과 현재 후보 Helm manifest가 다름** | 승인 후 `service` 1AZ Spot NodeGroup 실제 label/taint 및 Istio injection, sidecar resources·init·SecurityContext/mTLS/CSI DaemonSets 확인. Replica는 G5 이후 최소 Warm 경로와 승인된 Worker/Mutation 차단이 완료되기 전까지 0 유지 |
| **Backend 리소스·배포전략** | `capacity/workloads.json`: request 1000m / 384Mi, limit memory512Mi, `deploymentStrategy.type=Recreate`. Active overlay는 env `api,realtime,worker`지만 **실행 승인 아님** | request 100m / 128Mi, limit256Mi, `api,realtime`; 공통 `charts/common-app/templates/deployment.yaml`에 `spec.strategy` 렌더 없음 | **진욱 Chart Owner:** opt-in strategy helper를 **공통 Chart**에 별도 PR로 적용하고 서울 기본 RollingUpdate·기존 릴리스 회귀. **희철:** 승인된 chart+Osaka values+render/negative test·Recreate 동안 WSS/기수락 Operation 재시작 검증. Worker role은 DB/Provider Fencing/Single Writer/Reconciliation 별도 GO 이후에만 |
| **ALB·Gateway·DNS** | `bootstrap.routing.tf`의 `alb_entry=null` 기본으로 ALB Ingress **미생성**. 입력하면 승인된 Osaka ACM/WAF/2AZ Subnets 이용한 443 ALB → `istio-ingressgateway` ClusterIP80 / target health 15021 `/healthz/ready`; DNS 자동 변경 없음. `bootstrap.delivery_handoff.gateway_service` DNS만 제공 | Control-only·Business-open VirtualService는 **같은 기존 FQDN**으로 별개 Draft, `REPLACE_WITH_APPROVED_OSAKA_GATEWAY` sentinel; 실제 Istio Gateway 네트워킹 리소스·Host/SNI/Origin/DNS 소유권 미해결 | **서빈/진희:** 별도 승인된 실제 `alb_entry`·ACM/WAF/Ingress/ALB/TG·DNS owner output. **희철/진욱:** 실제 `networking.istio.io/Gateway` 대상/HTTPS→HTTP trusted Forwarded·Web Origin/WSS Authorization와 VS 단일 활성본 연결. Gateway *Service* DNS는 Istio Gateway *CRD name*과 다르며 둘을 자동으로 같은 값으로 넣으면 안 됨 |
| **Argo Cluster/Release/Repo/Images** | Argo는 Helm Chart로 설치하되 `root-app`·Repo Credential·syncPolicy 없음; `delivery_handoff.app_sync_configured=false`. GHCR pull Secret은 Delivery/보안 별도 주입 | `argocd/*-application.yaml`의 approved SHA·Osaka Cluster name 미해결, `imagePullSecrets=ghcr-secret`, Backend/Web image는 과거 Seoul snapshot tag | 진욱·희철은 **실제 승인된 이미지 SHA/리비전·EKS destination·repository access·known_hosts/GHCR credential 안전주입, Seoul 회귀**를 인수 후 별도 Activation PR. 비밀값을 TF state/GitOps evidence에 직접 저장하지 않음 |
| **노드 예산·비용** | `capacity/README.md`: platform 15/17, gitops **17/17**, service 12/17 peak Pod. service peak CPU **1825m/1930m** (105m 여유), 메모리 limit **2892/3200Mi**. 실제 Linux/T3 CPU credit·Pod allocatable/Spot 회수는 미실측 | GitOps는 아직 이 배치·sidecar·Request/Limit을 렌더하지 않음 | **서빈:** 실제 node allocatable/Spot/label/scheduler 및 비용·교체 여유. **희철/진욱:** Activation 후보를 Helm **실제 최종 Chart**로 렌더해 용량 예산을 재산정. **GitOps 노드 peak 17/17**은 임시 Job/롤아웃 예비 슬롯 부족 가능성 명시. 최신 선택된 3노드 비용은 `runbooks/evidence/2026-10-29-LBT-57-three-node-cost.json`을 보며 구 `cost-subtotal.json`은 과거 t3.small 스냅샷으로 구분 |

### 11-2. 실제 출력과 Static 계약의 범위

- **선언된 Infra 출력:** `warm-standby/outputs.tf:delivery_handoff`에 Region, Cluster name/endpoint/CA, VPC, private subnet, Osaka DB replica ARN·endpoint, Seoul source ARN, Backend Secret/Role ARN, namespace/SA, capacity_contract node groups·17maxPods·Workloads 및 active override가 들어 있음. `bootstrap/outputs.tf:delivery_handoff`에 `secret_provider_class=labbit-db-secret-provider`, `secret_file=/var/secrets/labbit/db-dsn`, `gateway_service=istio-ingressgateway.istio-system.svc.cluster.local`, ingress_enabled, dns_managed=false, app_sync_configured=false가 있음.
- **검증되지 않은 출력:** 위 값은 Terraform **코드가 선언한 Output 형태**다. 아직 AWS Apply가 없으므로 살아 있는 Cluster/Node/Replica/SA/ALB/Secret이 있다거나 실제 `terraform output -json`이 생성됐다고 주장하지 않는다. PR #38의 제공 증거는 로컬 Mock/합성 Render/Source 검토에 한정된다. 원격 PR CI Workflow 연동은 별도로 확인하고, 로컬 테스트 증빙과 혼동하지 않는다.
- **DB/종료 Gate:** source Seoul RDS는 PR #38 당시 backup 0이며 7일 보존값은 **기본 0 그대로인 opt-in**. 10/30 기존 서울 DB 삭제·보존은 진희님의 별도 승인/최종 snapshot·state·KMS 확인 후 결정. 실제 원본이 제거됐을 경우 다음 Sprint의 살아 있는 Cross-Region Read Replica를 자동 추정하거나 DR 준비/Writer 승격으로 간주하지 않음.
- **진입조건:** PR #38 Draft/미병합·실제 AWS 미실행이며 LBT-59 #89도 Draft/0 Pod/미등록. **필수 순서:** Infra PR owner review → G4/Seoul/DB 보존·G5 비용/운영 GO → 인증된 `prerequisites → foundation → bootstrap`와 운영 Output → Chart/CSI/SA/Origin/Gateway/Images 통합 전용 Activation PR → 내부 Phase/Old Writer·Worker·Provider accepted/UNKNOWN Fencing/Single Writer 실제 검증 → Warm 최소 경로 실측 → LBT-60 Drill. Root/worker/DNS/DB 승격을 이 문서로 승인하지 않음.

**결론:** PR #38의 Infra 계약과 DR 전략 자체에 상충 없음. **즉시 Delivery 통합 차단 요인**은 Backend SA 이중 생성, CSI mount·Istio injection·Service node 선택·1000m Recreate가 현재 #89의 비배포 값과 불일치, 실제 ALB·Gateway·Argo/DNS/이미지 미인수. *이들은 기존 #89이 intentional inert였기 때문에 생긴 활성화 시점의 통합 Gap이지 PR #38이 이미 운영 장애를 만들었다는 뜻이 아니다*. 서빈님은 합의된 인수 Output/Owner 경계를 명시했고, 해당 Gap을 LBT-59 별도 PR에서 담당자 협업으로 닫는 것이 맞음.

## 12. 10/30 현재 인수 상태 — §11의 과거 Gap과 최신 후보/Infra DB Fence 구분

> **시점·원본:** 위 §11의 `18af39d`/GitOps `254d6b3`는 **10/29의 과거 비교 스냅샷**이다. 이를 10/30의 미구현 목록으로 재사용하지 말 것. 실제 GitOps [PR #89 HEAD `7beda52`](https://github.com/ktcloud4-SL/labbit-gitops/commit/7beda5283ef829e4b3b3f6a0949f6d4188816830) 정적 QA와 Infra [PR #38 HEAD `630f5df`](https://github.com/ktcloud4-SL/labbit-infra/commit/630f5dfc7f851492f16a9278dd0bae04f71ffcf4) 소스 비교 기준이다. **HEAD를 고정한 비배포 소스 검토**이며 실제 `terraform output`·AWS 작업 증거가 아니다.

### 12-1. 이미 구현·정적 검증한 Delivery 후보 — 다시 미구현이라고 기록하지 않음

| 계약 | 10/30 변경된 실제 상태 | 여전히 미완료인 범위 |
| --- | --- | --- |
| Backend SA 소유 | `handoff-candidates/backend-handoff-values.yaml`: **Infra SA를 참조**하도록 `serviceAccount.create:false, name:osaka-backend`. Helm 렌더에서 Backend SA 중복 리소스 **미생성** 확인 | 실제 Infra-owned SA/Pod Identity 존재·권한/해제 책임 실측 |
| CSI Secret·DSN | 후보에 `labbit-db-secret-provider`, readOnly CSI Volume/Mount `/var/secrets/labbit`, `db-dsn` 파일 경로·Backend env 연결. Helm 결과 검사 통과 | 실제 EKS CSI/ASCP·tokenRequests/Pod Identity, 원문 DSN 형식·KMS·파일 존재/회전 |
| Pod Placement/Sidecar/Resources | Backend/Web 후보 `nodeSelector labbit.io/node-role=service`, Istio injection/proxy annotations·resources. Backend 요청 **1000m/384Mi**, 메모리 제한 **512Mi** 정적 렌더 확인 | 실제 Spot 1AZ 노드 label/taints·scheduler/CPU credit·메모리/Pod 여유·mTLS/WSS 검증 |
| 전략·회귀 | Backend 후보에 `deploymentStrategy.type=Recreate`를 선언. 공통 검사로 Backend만 허용하고 Web RollingUpdate 보존, Manifest 결함과 Chart 미구현 구분 | **진욱 Chart opt-in Recreate 미구현**: `PENDING_CHART`. 실제 Deployment `spec.strategy` 렌더·Seoul 기본 전략 회귀 후 수용 |
| 활성화 경계 | 후보 Backend/Web **replicaCount:0**, **활성 Argo `valueFiles`에는 미참조**, Root 미등록. [실제 CI #40985894134](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40985894134) **pytest 293건 + subtests 7건·Helm/route PASS**, [구조 #40985894129](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40985894129) 성공. | 승인된 실제 Infra Outputs·Gateway CRD/ALB/TLS/Origin·이미지/Registry/Argo Cluster/Secret·Backend mutation/Fencing·DR G5 GO 없으므로 **여전히 NOT DEPLOYABLE** |

**중요:** 원래 `values/backend-values.yaml`의 `serviceAccount.create:true`, `secretFileMounts:[]`, `replicaCount:0` 등은 **의도적으로 비활성 원본**으로 남는다. §11의 '차이'를 원본 값에 즉시 적용하거나, 후보의 0 Replica를 G5 서비스 1 Replica 실측으로 해석하지 말 것. 워크플로의 정적 Test PASS를 Live POD/DB/SA 존재 확인으로 승격 금지.

### 12-2. Infra PR #38 신규 Seoul DB Network Fence — Delivery/Drill 인수에 추가할 것

- **10/30 신규 Infra diff:** PR #38이 `82b4930 → 630f5df`로 1커밋 이동하며 `aws/terraform/modules/db-network-fence/`, `environments/seoul/03-data/db-network-fence.tf`, `runbooks/operations/aws-osaka-db-operations-inputs.md` 및 DB 세션 관측·Mock 검사 파일을 추가했다. Osaka `delivery_handoff` Output/Backend SA·SPC/CSI/Pod placement 계약을 **이 커밋에서 변경하지 않았다**. LBT-59 후보 재작성 불필요.
- **실제 선언되는 범위:** Seoul `03-data`의 `db_quarantine = null`은 기존 normal RDS SG를 유지. 명시적 승인 입력 시 전용 admin 허용 5432 격리 SG를 만들고 RDS 연결 SG 목록을 교체하도록 구성. 제공된 Terraform **Mock plan**에서는 normal/quarantine RDS consumer attachment를 대조했다. **AWS 실제 plan/apply, RDS connection deny, 기존 세션 종료, 복제 유지, Single Writer 실증은 여전히 없음**. `quarantined` 출력은 선언 모드일 뿐 PASS가 아니다.
- **실제 DR 연결에서 반드시 확인할 4개 독립 Gate:**
  1. **Backend/Delivery + Connector/Provider:** Old Seoul의 새 HTTP/WSS/내부 직접 요청·Worker claim/dispatch·Job·Accepted/UNKNOWN Provider 작업을 **실제로 통제**하고 재시작/자동 배포로 되살아나지 않도록 인수. 외부 Control-only 503·`api,realtime` Worker OFF·DNS 전환만으로는 완료되지 않음.
  2. **Infra/Data:** Quarantine 실행 *전* 정확한 RDS/SG/VPC, 별도 admin source와 업무 ENI 중복 부재, 전 SG/Proxy 우회, 기존 SG 복원목록, 승인 창·인증을 확인. **실제 변경 후** 기존 쓰기 세션 종료/재연결 차단을 독립 증거로 관측해야 함. SG 목록 교체만으로 기존 연결이 반드시 끊기지는 않음.
  3. **Infra/Data + Backend:** Replica replay/final WAL LSN·lineage·업무 commit marker·세션/거래 상태 확인. 복제 영향·KMS/복원·허용 손실 미확정 시 HOLD. 서울 source write fence와 Osaka writer verified는 *별개* 증거로 제출.
  4. **운영 승인자/Delivery/Backend:** Single Writer 독립 판정 전 Osaka Worker ON·신규 Mutation/업무 Gateway·DNS GO 금지. 승격 후 기존 Seoul DB를 기본 `db_quarantine=null`로 무심코 재apply하면 업무 접속이 다시 열릴 수 있으므로 **격리 입력 지속·CD 동결·Failback 재보호**를 Owner가 승인하기 전 자동 변경 금지.
- **실행/책임:** 서빈·진희는 Seoul RDS 네트워크·데이터 격리 및 실제 Mock→Plan→실측 판정, 광근은 업무 쓰기·기수락 Connector/Provider·Worker/UNKNOWN Reconciliation, 진욱·희철은 GitOps 차단·CD/재기동·Web/WSS·Recreate 계약, 희철 LBT-60은 독립 Evidence·RTO/RPO 증거 취합. *이 문서는 해당 소유권을 임의 변경하거나 DB를 조작하는 승인서가 아니다.*
- **Drill 반영:** LBT-60의 기존 `seoul_db_write_fenced`·`osaka_single_writer` Boolean/Evidence ID만으로 SG 차단의 물리적 진실을 인증할 수 없다. 실제 Drill에서 `before/after SG`, DB 세션 종료/새 연결 거부, Freeze/Provider 대조, final WAL/marker, 승인 및 독립 확인의 **민감정보 없는 Evidence 참조**를 별도 수집한다. 관련 입력은 Infra `runbooks/operations/aws-osaka-db-operations-inputs.md`를 Source로 삼고, PR #89 또는 개인 Tool이 SG 격리 성공을 자동 보증한다고 쓰지 않는다.

**12-3 최종 상태:** Infra PR #38 **Draft·미적용**, GitOps PR #89 **Draft·미병합**, 개인 LBT-60 실 G5/G6 **미실행**. 10/30 Sprint 02 LBT-197 Owner 마감과 Seoul RDS 종료·Snapshot 보존 결정은 별도 G4/운영 인수 절차. 이 섹션은 최신 코드 사실과 미실증 Gate의 책임을 기록할 뿐, PR Merge·AWS Apply·RDS Modify·Argo Sync·Worker/Provider/DNS 변경을 실행하지 않는다.

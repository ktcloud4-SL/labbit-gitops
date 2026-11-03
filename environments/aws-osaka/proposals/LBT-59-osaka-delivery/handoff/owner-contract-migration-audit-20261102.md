# LBT-59 — 2026-11-02 Owner 계약 전환 감사 / 변경 파일별 인수표

> **문서 유형:** REVIEW ONLY / NOT DEPLOYABLE. 희철 담당 비배포 Draft [GitOps PR #89](https://github.com/ktcloud4-SL/labbit-gitops/pull/89)의 정적 파일 대조 기록. 이 문서는 PR Ready/Merge, Argo Root 등록·Sync, AWS/DB/Route53/Provider 실행, G5/G6 GO 또는 RTO/RPO 실측 승인 근거가 아니다.

## 2026-11-03 handoff 후보 부분 정렬 및 CI 재검증 (기존 일정표보다 최신)

- 최신 Owner: GitOps Backend/Web SA 생성(`create:true,name:backend/web`), Infra Namespace·SPC·Pod Identity. `handoff-candidates/*-handoff-values.yaml` 두 후보의 SA 이름/생성을 변경하고 Backend CSI volume을 `db-dsn-volume`로 정렬했으며 `replicaCount:0` 유지.
- 구 `check_infra_delivery_handoff.py`는 Infra `233ee3e`, `backend/web`, SA 생성 `true` 및 향후 `strategy.type=Recreate`를 대조. 현재 실제 후보는 **로컬 Chart에 strategy 지원이 없어** `deploymentStrategy`만 유지하고 이 검사의 `backend.recreate` 및 `backend.legacy_deploymentStrategy` mismatch가 남는 것이 정상. 합성 Fixture에서만 새 공식 전략 계약을 투영하여 검증했고, 실제 승격/적용을 하지 않았다.
- `verify_helm_render.py` 등은 handoff Backend SA가 GitOps에서 생성돼야 함을 렌더로 확인한다. 기존 원본 `values/`와 Argo 예시 `argocd/`, 구 `networking/` 원본은 역사적 비배포 경계로 보존. 실제 실행용 참조를 candidate로 바꾸지 않는다. 별도 `owner-aligned/` NP/VS와 Release backend/web 비교는 기 구축된 검증을 그대로 활용.
- [Helm CI #41586967131](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41586967131) / [Structure #41586967156](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41586967156) 모두 SUCCESS. 해당 CI는 기본 Chart/Source 기반 정적 검사·Local Helm 렌더이고 live AWS/Argo 미실행, `HOLD_CANDIDATE_MIGRATION` 및 G5 HOLD는 유지.
- 초기 2개 단계의 CI FAIL 기록(구 SA 기대값, 미지원 `strategy`, 구 합성 Fixture)은 보완 후 PASS로 구분한다. CI PASS를 과거 실패가 없던 것으로 표현하지 않는다.

## 2026-11-03 검사기 정렬 결과 (아래 최초 계획보다 최신)

[PR #89 HEAD `359584a1`](https://github.com/ktcloud4-SL/labbit-gitops/commit/359584a135431e75fd296b75875e5ad7548ff01b)까지의 코드 변경에서 아래 **3 검사기와 대응 합성 테스트 총 6파일**을 GitOps-owned Backend SA (`create:true,name:backend`) / Infra-owned PodIdentity·Namespace·SPC로 정렬했다. 원문 기준은 Infra #38 `233ee3ed`와 GitOps #96 `e85f0755`. [Repository Structure Lint](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41585585804)·[LBT-59 inert Helm render QA](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41585585661) **성공**.

1. `check_pinned_infra38_owner_contract.py`/test: old Infra-SA 필수 기대 제거, Infra SA 중복/ GitOps `create:false` 부정 시나리오 도입
2. `check_official_osaka_owner_intake.py`/test: 공식 `create:true`를 유효 입력으로 받고 Infra SA의 양성 선언은 차단
3. `check_owner_agreed_candidate_drift.py`/test: 새 후보 목표 `create:true`, 기존 실제 후보 레거시 값은 그대로 `HOLD_CANDIDATE_MIGRATION`

**다음 별도 변경:** `handoff-candidates/`·`argocd/`·`networking/` 비배포 후보 원자적 정렬 및 `check_infra_delivery_handoff.py`의 레거시 파일 대응; 공식 #96 병합/Seoul 이미지/실 AWS 활성화는 다른 Owner Gate. **기존 인계 계획 본문에서 "아직 코드 수정 아님"은 작성 당시 기록**이다. 이번 QA는 사전 Contract/합성 Fixture 검사이며 실제 PR #38 Infra checkout의 새 실행·G5 GO·DR 실증은 아니다.

## 2026-11-03 추가 인수 — SA Owner 최종 합의 및 공식 QA (이전 11/02 판단보다 우선)

> [!important] **이번 절이 Backend SA 최신 기준이다.** 아래 기존 11/02 표와 구현 예정 목록은 **당시 이력**이며, 당시의 `Infra creates SA / GitOps create:false` 결정은 **서빈 최종 회신으로 대체**됐다. 아래 레거시 검사기는 코드가 수정되기 전까지 현행 Owner 계약을 판정하는 근거로 사용하지 않는다.

- **새 고정 HEAD:** Infra [PR #38 `233ee3ed`](https://github.com/ktcloud4-SL/labbit-infra/pull/38) / 공식 GitOps [PR #96 `e85f0755`](https://github.com/ktcloud4-SL/labbit-gitops/pull/96). 희철 PR #89는 이번 기록 작성 시작 시 `4ace63d8` Draft/비배포. Owner SHA가 바뀌면 다시 검사한다.
- **최종 Backend SA 소유권:** **GitOps** `serviceAccount.create:true,name:backend`가 `labbit/backend` SA 생성. **Infra**는 Namespace·SPC 소유와 해당 namespace/name의 Pod Identity Association 연결만 담당. 이전 11/02의 Infra-SA/`create:false` 결론은 더 이상 현행이 아니다. Web SA `web`은 공식 #96의 독립 설정으로 판단한다.
- **공식 테스트 인수:** 서빈의 [#38 results.json](https://github.com/ktcloud4-SL/labbit-infra/blob/233ee3ed3041782e370b0df67cd4780d642eb7e3/runbooks/evidence/2026-11-03-LBT-57-sa-render-publish-results.json) `commands`/`test_summary`/`safe_logs`에서 Terraform bootstrap·warm-standby `validate` PASS, Mock **12+22 PASS**, `render.py --gitops-root` Helm **11 release**·GitOps owner·negative **5 PASS**, Python **46 PASS**를 확인. 사용자 작업 환경의 Provider 소켓 제한으로 독립 전체 Terraform 재실행은 BLOCKED였으나 공식 담당자 QA와 분리 기록한다.
- **기존 Infra 리뷰:** SA/렌더 검사 P1의 기술적 지적은 RESOLVED. 다만 이전 GitHub `CHANGES_REQUESTED` 상태가 남아 있고 리뷰 dismissal 호출은 `Resource not accessible by integration`으로 실패했다. **해당 리뷰 종결과 전체 PR Approve/Merge는 별개**이며 권한 있는 Reviewer/Maintainer가 처리해야 한다.

### 이 Draft #89의 정확한 후속 변경 (아직 코드 수정 아님)

1. `tests/check_pinned_infra38_owner_contract.py`와 `tests/test_pinned_infra38_owner_contract.py`: Infra SA 생성 필수·GitOps `create:false`·`infra-bootstrap` Owner 기대를 **GitOps SA 1/Infra SA 0·PodIdentity/Namespace/SPC** 기준으로 바꾸고, 실제 GitOps #96 source/인수 결과 및 변형 반례를 독립 검증한다.
2. `tests/check_official_osaka_owner_intake.py`와 `tests/test_official_osaka_owner_intake.py`: 공식 Backend `create:true,name:backend`는 정상으로, Infra Chart SA 선언과 기존 `create:false` 강제는 오류로 변경. Web `create:true,name:web`·SPC 단일 Owner·no activation·PSA/Secret 방어는 유지한다.
3. `tests/check_owner_agreed_candidate_drift.py`·`tests/test_owner_agreed_candidate_drift.py`: 향후 **비배포 후보 정렬** 시 Backend 후보를 `create:true,name:backend`, `strategy.type=Recreate`로 바꿔야 하지만, 현재 레거시 `osaka-backend`·`deploymentStrategy`·Namespace/NP/VS 차단을 임의 PASS로 바꾸지 않는다. `handoff-candidates/backend-handoff-values.yaml`과 테스트의 기대값은 **같은 제한된 커밋에서** 이동시킨다.
4. `tests/check_infra_delivery_handoff.py` 및 그 회귀, `verify_owner96_source_and_render.py` 계열과 README/CI 고정 SHA: **최신 파일별 기대값을 먼저 조사**한다. 기존 #89의 일부 도구는 과거 계약을 검사하고, 일부는 공식 #96의 `create:true`를 이미 기대하므로 무차별 치환 금지.
5. 본 PR은 **Argo Root 미등록·Draft·replicaCount 0·G5 HOLD**를 유지한다. #96의 Seoul Web 이미지 회귀/병합 충돌은 **진욱 공식 Owner**의 별도 과제이며, #89 테스트가 통과해도 이를 해결한 것으로 보지 않는다.

**진행 순서:** #89의 이 문서에 새 Owner 근거를 먼저 고정 → 테스트와 후보를 원자적으로 정렬 → 오프라인 source/Helm/negative와 PR CI 검증 → 진욱/서빈 인수. 기존 E1~E5 안전 Gate, 데이터 Ledger/ACK/Fixture·보관 위치, 실제 AWS 적용·G5/G6 GO는 독립 조건이다.

## 1. 확인된 기준선과 팀 합의

- **희철 #89:** `6d9781f` (이 문서 작성 직전), Draft·미병합. 변경 파일은 proposal 및 PR 전용 QA에 한정. 기존 `osaka-*` 실후보와 `backend/web` owner-aligned 스냅샷은 의도적으로 분리.
- **진욱 GitOps #96:** `828ac1a` Open·미병합, Backend `serviceAccount.create:true/name:backend`, Web `create:true/name:web`, Osaka Web Service 8080, Root 경로 `apps/aws-osaka`. 신규 Osaka Gateway/VirtualService 매니페스트는 이 HEAD 변경 목록에 없음.
- **서빈 Infra #38:** `f4f431f` Draft·미병합, Bootstrap/Foundation SA 기본값 `osaka-backend`, Backend 계약 Helm Chart는 ServiceAccount+SPC 선언. 실제 적용 tfvars·Pod Identity·EKS 실증 없음.
- **Seoul GitOps main:** `environments/aws-seoul/apps/web-values.yaml`의 Service `port:80,targetPort:8080` (2026-11-02 조회). 서비스 포트 변경은 **진욱님** 담당.
- **2026-11-02 진욱님 DM 결정:** Web Service 8080 양 리전 통일; ALB Ingress→Terraform, Istio Gateway·VirtualService→GitOps; Release/Service `backend`·`web`; **Backend SA는 Infra #38에서 `backend`로 생성·Pod Identity 연결, GitOps #96은 `create:false`로 소비**. Web SA 생성 주체는 별도 변경 지시 없음.
- **광근님 DM:** LBT-152·153 설계 긍정 검토와 **실제 G5/G6 실행 GO는 분리**. 진희님은 기존 서울 RDS 보존 자료 없음·새 테스트 데이터 가능 의견 제시. 데이터 사용 방식·비용·승인·실 복원 성공은 별도 확정.

## 2. 파일별 변경 목표 — 누구의 무엇을 기다리는가

아래 표의 **목표는 승인 후 코드 이관 기준**, 현재 반영 완료 상태가 아니다.

| 실제 소스 파일 (모두 #89 아래 상대경로) | 현재 상태 | 검토/변경 목표 | 경계/Owner |
| --- | --- | --- | --- |
| `values/backend-values.yaml` | 레거시 독립 Proposal: `osaka-backend`, `create:true`, placeholder Origin `.invalid`, CSI 없음, `replicaCount:0` | **활성화 대상 아님**. 기존 source를 비교·부정 회귀의 기준으로 보존. 공식 #96의 Backend Values를 정식 검증 소스로 사용 | 희철 / 실용 GitOps는 진욱 |
| `values/web-values.yaml` | `osaka-web`, `create:true`, replicas0 | 독립 비배포 예시로 보존. 공식 Web `web`·8080은 #96에서 관리 | 희철 / 진욱 |
| `handoff-candidates/backend-handoff-values.yaml` | `osaka-backend`, `create:false`, **옛 `deploymentStrategy`**, 기존 placeholder Origin, CSI 후보 | 실제 Owner 합의가 반영된 후에만 **name=backend/create=false**, `strategy.type=Recreate`, 이미지/Origin/CSI·RDS 인수값을 같은 SHA 기준으로 정렬. replicas0/비활성 유지 | 희철(후보), 진욱(#96 Chart), 서빈(#38 Data/SA) |
| `handoff-candidates/web-handoff-values.yaml` | `osaka-web`, `create:true`, replicas0 | **name=web/create=true** (별도 합의 시 재확인). Web 8080 유지, 실제 image/Origin·Pod Security·리소스는 공식 #96와 대조 | 희철 / 진욱 |
| `argocd/backend-application.yaml` | 이름 `osaka-backend`, 값 경로는 레거시 `values/backend-values.yaml`; Cluster·SHA Sentinel, Sync 없음 | 새 후보 정렬 시 이름/Release=`backend` 및 검증한 `handoff-candidates` 경로 일치 검사. **Sentinel·비등록·Sync 없음은 그대로 유지** | 희철(오프라인), 진욱(공식 Argo) |
| `argocd/web-application.yaml` | 이름 `osaka-web`, 레거시 Web Values 경로·Sentinel | 후보 정렬 시 `web` 이름/Values 참조 및 실제 Helm Release 동등성 검증. 단, 공식 #96 Application을 이 파일로 대체/등록하지 않음 | 희철 / 진욱 |
| `networking/networkpolicy-osaka-proposal.yaml` | PodSelector `osaka-backend`/`osaka-web`; DNS·Istiod 필수 egress만 허용, **DB TCP5432 미허용** | 향후 Owner Release와 `backend/web` Pod 라벨 대조. **SG/서브넷·CNI 검증 및 보안 승인 전 DB5432·전체 egress 임의 개방 금지** | 희철 제안 / 서빈 Infra·보안 Owner |
| `networking/virtualservice-proposal.yaml` | Host 목적지 `osaka-backend`/`osaka-web`; 포트8080; Gateway 승인 Sentinel | 승인된 공식 Gateway/VS의 정확한 호스트·경로 순서·Service names=`backend/web`와 비교. Sentinel 제거 또는 실제 라우팅 적용 금지 | 희철 검토 / 진욱 공식 GitOps |
| `networking/virtualservice-control-only-proposal.yaml` | `/connector/v1/control` GET만 Backend, 나머지는 503; Gateway Sentinel | 복구 전용 제한 라우팅·503 부정 회귀 보존. 기존 Provider/Worker Fencing·WSS·Single Writer 실증을 이 파일이 대체하지 못함 | 희철 검토 / 광근 Fencing·진욱 Gateway |
| `handoff-candidates/owner-aligned/networkpolicy-owner-aligned.yaml` | 오프라인 스냅샷에서 PodSelector `backend/web`로 정렬 | 이 스냅샷 자체는 적용하지 않고 공식 #96 Helm 실제 Release/Pod Label과 대조 | 희철 |
| `handoff-candidates/owner-aligned/virtualservice-owner-aligned.yaml` 및 Control-only 쌍 | 서비스 목적지 `backend/web:8080`, Gateway Sentinel 유지 | 신규 공식 Gateway/VS 매니페스트 등장 뒤 소스 경로·Host·Route 순서·503 안전 조건 비교 | 희철 |

## 3. 검사기 인수 — 새 계약으로 수정된 항목과 아직 구 기준인 항목

### A. 11/02에 이미 새 Backend SA Owner 계약으로 수정 완료

1. `tests/check_pinned_infra38_owner_contract.py` 및 테스트: Infra ServiceAccount 선언 존재, GitOps Backend `create:false`, 이름 `backend`·Pod Identity 동일 입력 검증. 실제 Owner PR HEAD는 여전히 HOLD.
2. `tests/check_official_osaka_owner_intake.py` 및 테스트: Backend Infra 생성·GitOps 참조, Web `create:true`, Infra SPC·Namespace 단일 Owner. 합성 입력 PASS ≠ 실 서비스 증명.
3. `tests/check_owner_agreed_candidate_drift.py` 및 테스트: 비배포 후보의 `backend/create:false`, `web/create:true`, PodSelector/Route·Sentinel을 비교. 현재 레거시 실제 후보는 의도적으로 `HOLD_CANDIDATE_MIGRATION`.

### B. **추가 변경이 필요한 오래된 계약 감시기** (새 Owner SHA가 나오면 함께 수정)

- `tests/verify_owner96_source_and_render.py`와 `tests/test_owner96_source_and_render.py`: 현재 pinned **구 #96 HEAD를 읽어** Backend/Web 모두 `serviceAccount.create:true`로 기대(예: `values.serviceAccount == {create:true,name}`). 새 #96에서 Backend가 false로 바뀌면 검증 기대값과 synthetic fixture를 **동시에** 갱신하고 pinned SHA도 변경할 것. 현재 'Pinned old source render PASS'는 새 SA Owner PASS가 아니다.
- `tests/check_infra_delivery_handoff.py`와 `tests/test_infra_pr38_handoff.py`: 구 #38 `foundation.service_account=osaka-backend`, Backend `osaka-backend`·Web `osaka-web`, 옛 `deploymentStrategy`, 활성화 프로필 `replicaCount:1`을 기대. 새 #38 인수 서식이 확인되면 이름·전략·replica 단계별 규칙을 구분해 갱신할 것. 현재 의도된 구 버전 검증을 무리하게 PASS 기준으로 바꾸지 않는다.
- `tests/test_handoff_candidates.py`, `tests/test_seoul_baseline_contract.py`, `tests/verify_helm_render.py`: 레거시 **원본 예시**(osaka-*·0 replica 등) 감사 전용 범위와 **신규 후보 이관** 범위를 먼저 나누고 수정. 서울·Local 기본 기능 회귀 검증은 소스/Helm 별도 확인.
- `.github/workflows/lbt59-osaka-render-qa.yml`: 공식 #96 **고정 SHA `828ac1a`** 체크아웃/Helm 소스 검증. Owner 새 HEAD가 올라오기 전 SHA만 추측하여 변경하지 않는다. Infra #38 private 소스를 CI에서 자동 가져오거나 인프라 자격 증명을 노출하지 않는다.

## 4. 변경 전·후 일관성 검증 체크리스트

- [x] 현 공식 Owner HEAD 확인: #96 `828ac1a`, #38 `f4f431f` (11/02 기준, 추후 변경 재조회 필수)
- [x] #89 Proposal Tree 안에서 새로운 Backend SA 단일 Owner 관련 검사기 3종/합성 회귀 개선
- [x] 11/02 수정 이후 QA **543 pytest + 7 subtests**, Structure Lint 통과 (HEAD `6d9781f`의 이전 기준)
- [ ] #96 GitOps Backend **`create:false/name:backend`**·Gateway/VirtualService 및 서울 Web 8080 공식 Owner 커밋 확인
- [ ] #38 Infra Backend **SA `backend` 생성 및 Pod Identity Trust/Association**·SPC·Secret 참조와 TF/Helm 인수 확인
- [ ] 신규 SHA를 기준으로 **검증 코드 2차 정렬**, 공식 #96 Chart/Values·실제 렌더·서울/Local 회귀 확인
- [ ] #89 비배포 후보 이름·Strategy·CSI/Origin·NetworkPolicy/VS(허가된 범위만) 이관, 부정 회귀 유지
- [ ] RDS 신규 fixture/백업·복원 범위, Fencing/Single Writer, 운영 비용·Cleanup·실행 시간창, 광근님 실제 G5/G6 GO 확인
- [ ] 별도 승인 하의 실제 EKS/RDS/Route53/Argo/Provider Drill 및 제품·RTO/RPO Evidence

**명확한 결론:** 여기 기록한 어느 단계도 #89 Ready·Approve·Merge를 자동 승인하지 않는다. 기존 0 replica, 미등록 Root, Gateway/Cluster/SHA Sentinel 및 DB egress 차단은 유지한다.

## 5. 2026-11-02 후속 파일별 교차 감사 — 공식 Owner HEAD 갱신

> **대상:** #89 `cbfda904` / 공식 GitOps #96 `e85f0755` / Infra #38 `b75b0213`. 정확한 SHA는 각 PR 최신 HEAD 재조회 결과이다. 아래는 정적 비교이며 **실제 Helm 통합 렌더·EKS/Argo 실증 또는 G5 GO를 뜻하지 않는다**.

| 항목 | 이번 직접 확인된 사실 | 판정 및 후속 |
| --- | --- | --- |
| 공식 #96 Osaka Backend Values | `serviceAccount.create:true,name:backend`; `strategy.type:Recreate`; `replicaCount:0`; CSI DSN 마운트 선언 | **HOLD:** 11/02 SA Infra Owner 합의와 불일치. `create:false`만 독립 변경하면 SA가 사라질 수 있음 |
| 공식 Infra #38 Backend SA | Bootstrap/Warm Standby 변수 기본값은 모두 `backend`, Warm Standby Pod Identity association도 해당 변수를 참조. 반면 Bootstrap `backend-contract/templates/contract.yaml`은 SPC만 생성, `app-namespace` 템플릿은 Namespace만 생성 | **HOLD:** 실제 Infra SA 생성 객체가 아직 확인되지 않음. #38에는 이미 Request Changes 등록됨. 새 SHA에서 생성·연관·검증 정렬 확인 |
| 공식 #96 Web/네트워크 | Osaka Web SA `web/create:true`, Service 8080. 신규 Gateway와 공식 VirtualService는 `/api/v1`, `/connector/v1`, `/realtime/v1`, `/`을 Backend/Web 8080으로 라우팅 | **부분 정렬:** #89 owner-aligned VS의 서비스명/순서는 일치. 단 #89 Gateway는 의도적 Sentinel, 공식 VS는 Control-only/Fencing 검증이 아님 |
| #89 Backend handoff candidate | `name:osaka-backend/create:false`, `deploymentStrategy.type:Recreate`, Backend 이미지 `sha-019ff7e` | **HOLD_CANDIDATE_MIGRATION:** 합의 이름 `backend`와 불일치하며, 공식 Chart는 `.Values.strategy`를 읽음. 공식 #96 이미지 `sha-aaa99d8`와도 다름. 비배포 상태 유지 |
| #89 Web handoff candidate | `name:osaka-web/create:true`, Service 8080, 이미지 `sha-5a8dd06` | **HOLD:** 공식 #96는 `name:web`. 이미지/포트 일부 일치만으로 Release/Pod 계약 정렬 완료 아님 |
| #89 Argo Application 예시 | `osaka-backend/osaka-web`와 레거시 `values/*.yaml` 참조. Root/SHA/Cluster 실제 연결 없음 | **의도적 INERT:** handoff-candidates/owner-aligned 파일은 실제 Argo 입력이 아니며, 공식 #96 앱을 대체하지 않음 |
| #89 owner-aligned NetworkPolicy | Backend/Web PodSelector `common-app` + release `backend/web`; DNS·Istiod 제한 egress; Backend→RDS TCP5432 미허용 | **의도적 HOLD:** 실제 CNI/SG/Endpoint 승인·Connection 검증 전 임의 5432 허용 금지. 공식 #96에는 이 후보가 포함되지 않음 |
| #89 Control-only VS | `GET /connector/v1/control`만 Backend, 다른 경로 503 예시 | **비배포 안전 참조:** 실제 Gateway/Authorization/Provider·Writer Fencing을 대체하지 않음 |

**CI·검증 해석:** #89 `cbfda904`의 GitHub Actions [렌더/정적 QA](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41407470162), [Structure Lint](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41407470175)는 SUCCESS. 그러나 워크플로 `lbt59-osaka-render-qa.yml`의 공식 Owner snapshot 체크아웃은 여전히 **#96 `828ac1ad...`를 고정 참조**하며, 현재 공식 HEAD `e85f0755...`가 아니다. 따라서 결과는 **구 핀 스냅샷에 대한 통과**이지 최신 #96/#38 통합 인수 PASS가 아니다. 공식 Owner 코드 및 Infra SA 생성·Web Seoul 태그/충돌 해결 후 핀·검사 계약과 교차 렌더를 함께 갱신한다.

**조치 경계:** #89에서는 문서 근거만 갱신. 공식 #96/#38 코드·Jira 상태·Root/Argo/AWS/RDS/DNS/운영 리소스는 변경하지 않음. 기존 `replicaCount:0`, Sentinel, DB egress 제한 및 Draft 상태 유지.

## 6. 2026-11-03 Final Sprint · 공식 Owner 인수·G5 Entry HOLD 체크포인트 (16단계)

> **판정: G5_ENTRY_NOT_APPROVED / OWNER_CONTRACT_HOLD / 실제 DR 미실행.** 본 절은 11/03 KST GitHub PR HEAD, Jira LBT-55/56/57/59/60/152/153와 Confluence 공식 [AWS Gate](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398877), [Sprint 03 Final](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/46202881), [Ownership](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19497282)를 읽고 정리한 **인수 조건표**다. AWS/IaC/Argo/RDS/Route53 실환경 조회·적용이나 비밀 값 접근은 수행하지 않았다. 이전 §1~§5는 작성 당시의 코드·리뷰 스냅샷으로 보존한다.

### 6-A. 현재 기준선과 승인 경계

- **확정:** [D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749) Osaka **Warm Standby 전략**. 다시 Pilot Light/Warm Standby를 선택하는 일은 G5 HOLD 사유가 아니다. 다만 `replicaCount:0`은 *배포 전 비활성 프로필*이며 실가동 Warm Standby 증거가 아니다.
- **2026-11-02 Final Sprint 결정:** 11/02~**11/06 18:00 KST** 운영; **G3/G4만을 위한 새 환경 재구축·별도 재시험은 하지 않는다.** [LBT-55](https://samsunglions.atlassian.net/browse/LBT-55)는 기존 Evidence 인수·범위 인계로 **완료**되었지만 **G4 전체 PASS가 아니다**. G5 Seoul 기준선은 ‘G4 PASS **또는** DR 차단 Known Issue 해소 + 복구 Product/DB/Delivery revision 고정’의 공식 조건으로 판정한다. G5 운영 GO는 별도 승인.
- **Jira 11/03:** [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) **진행 중/서빈**, [LBT-59](https://samsunglions.atlassian.net/browse/LBT-59) **진행 중/희철**, [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) **해야 할 일/희철**, LBT-152·153 **검토 중/희철**, LBT-56 **완료/서빈(사전설계만)**. 과거 이슈 상태·과거 시험 PASS를 현재 DR 실행 PASS로 바꾸지 않는다.
- **GitHub:** [GitOps PR #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) **OPEN·미병합·mergeable=false**, HEAD `e85f0755a2c4fff2dbfc8a56bfb545e8efc40db0`; [Infra PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) **Draft·미병합**, HEAD `b75b0213fc666943313f649b55cbf6ed26b11b17`; [본 PR #89](https://github.com/ktcloud4-SL/labbit-gitops/pull/89) **Draft·미병합**, 이 점검 직전 HEAD `c06db779d4bbb6f1355353fe787687a9b9302949`. #96·#38의 기존 **Request Changes**는 계속 유효하며 같은 댓글을 반복 게시하지 않는다.
- **#89 정적 검증 완료분:** [Actions #41489967277](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41489967277) **641 pytest + 7 subtests/Helm 렌더 PASS**, Structure Lint [#41489967243](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41489967243) PASS. 워크플로의 **공식 #96 체크아웃은 구 `828ac1ad842701ff46186a3ae25d0e464a7f1fab` 고정**이므로 최신 #96 HEAD와 #38의 **통합 PASS 아님**. 코드·의존성 변경 없이 핀만 임의 갱신하지 않는다.

### 6-B. Owner별 기술 인수 및 PASS 증거 — 우선순위 순서

| 우선 | 책임 Owner / 소유 Task | 직접 확인된 문제 / 미확인 입력 | 다음 인수에 반드시 필요한 조건·증거 | 현재 |
| --- | --- | --- | --- | --- |
| P1 | **서빈 · Infra #38 / LBT-57** | Bootstrap/Warm Standby `backend_service_account` 기본값은 `backend`, Pod Identity도 해당 변수 참조. 그러나 `bootstrap/charts/backend-contract/templates/contract.yaml`은 **SPC만 선언**, 별도 `app-namespace`는 Namespace만 선언. 합의한 **Infra 단독 SA 생성** 경로가 없음. | Infra Bootstrap의 실제 `ServiceAccount backend` 생성 **선언/소유/순서** 복구, Pod Identity/Namespace/CSI/SPC와 정렬, `bootstrap/tests/render.py --gitops-root` 포함 새 HEAD 검증. 실제 ARN/Applied tfvars/SA Annotation·IAM 최소권한은 배포 전 별도 확인. **Infra 준비 전에 GitOps `create:false`만 먼저 적용 금지.** | **P1 HOLD** |
| P1 | **진욱 · GitOps #96 / 공통 Chart·Seoul Delivery 인계** | #96 Osaka Backend Values는 `serviceAccount.create:true,name:backend`라 합의한 Infra Owner와 불일치. Seoul Web의 main `image.tag=sha-fd1933c` vs #96 `sha-5a8dd06`; GitHub `mergeable=false`. | Infra SA 생성 준비와 **같은 단일 Owner 계약으로** GitOps Backend `create:false,name:backend` 전환. Seoul main 배포 이미지 태그를 보존하면서 Web Service/VS 포트 8080 최종 diff·merge conflict·선택형 Recreate/Seoul·Local 회귀 확인. #96 새 HEAD·렌더 증거 인계. | **P1 HOLD** |
| P1 | **희철 · LBT-59 / #89 Delivery consumer** | #89 후보는 `osaka-*` 레거시 명칭, 구 `deploymentStrategy`, Argo `values/` 예시 등 **이전 비활성 제안**을 포함. 최신 #96/#38과 복합 렌더된 한 후보가 아님. | 공식 #38/#96 새 HEAD와 **동일 Release/Pod selector/SA/SPC/CSI·DSN**, 실제 Argo 참조 Values/Chart/`strategy`/Image digest/8080/VS Gateway/NetworkPolicy/RDS egress/보호 경계 통합 렌더. Seoul/Local 회귀·정적 부정 케이스 재확인. 채택한 Standby/Active 프로필·롤백·수동 Sync·stop gate 확정 후 승인된 별도 활성화 PR만 실행. | **정적 준비 PASS / 통합 HOLD** |
| P1 | **서빈 · Data/Failback / LBT-57·56**, **광근 · Backend/PM**, **주희 · Security/Connector** | Seoul 환경은 종료 보고가 있어 과거 RDS/Pod/ARN을 현재 live로 가정할 수 없음. `api,realtime`(Worker off)는 **API/DB Write, 기존 Claim/UNKNOWN/Reconciliation/Provider mutation Fencing 아님**. | source DB 및 시험 데이터 **보존 복원 또는 승인된 신규 fixture** 선택, backup/replication/marker/WAL·읽기·쓰기·승격/역동기화 근거, API/Job/Worker **전체 쓰기 Freeze**, 신규 Claim/Dispatch 금지, 기수락/UNKNOWN/Reconciliation 처리, 이전 Writer 격리·재시작 방지, 보안/접근 경계. 실환경 적용 이전에 Abort/No-Go 조건과 Owner sign-off. | **G5 안전성 HOLD** |
| P2 | **희철 · LBT-60 Drill DRI**, **광근 · G5/G6 최종 판단**, 경훈 · Evidence 입력 | LBT-60은 Jira **해야 할 일**, 실제 Osaka Drill 및 RTO/RPO/Failback·Cleanup 기록 없음. | G5 승인된 **실행창·비용/자원 상한**, Detection→DB/Data→Compute/App→Health→Traffic 순서, API/WSS/Worker/Connector 채택 테스트와 실측 RTO/RPO 기준·원장/시간증거, 실패·중단/수동 판단, Osaka→Seoul Failback·재보호, 실제 Cleanup/보존 범위 확정. | **실행 NOT RUN** |
| P2 | **진희 · 기존 Seoul Infra/비용·보존 인계**, **광근 · 승인** | 과거 자원 종료와 신규 Osaka 테스트 인프라/월별 잔여비용은 별개. Sprint 종료나 이미 종료된 Resource만으로 비용 0·G5 GO를 추정할 수 없음. | 기존 state·backup·evidence·Route53/유지자원 목록, 실제 실행할 계정·Region·예상 시간/비용과 Cleanup·예산 가드레일 승인. 유료 EKS/RDS/LB/DB/DNS 적용은 운영 승인 뒤 실행. | **승인/증거 대기** |

### 6-C. 공식 G5 Entry 7개 조건 — 현재 증거 수준

| G5 필수 조건 (Confluence AWS Gate) | 11/03 판단 | 해소 후 제출해야 할 것 |
| --- | --- | --- |
| ① Seoul G4 기준선 | **조건부 HOLD**: LBT-55 Done ≠ G4 전체 PASS | DR 차단 Known Issue 해결 + Product/DB/Delivery 소스·버전·Evidence 고정, 또는 실제 G4 PASS |
| ② DR 전략/Standby·Active/비용 | **전략 확정, 실행 프로필 미확정** | D-24 Warm Standby 유지 + Standby/Active 수치·규모·운영 경계 |
| ③ Detection/운영 판단 | **설계 인계 필요** | Signal/Alert 지속조건·운영자 결정/Stop·Drill Evidence |
| ④ Osaka Infra/Data | **#38 Draft/Owner 충돌 HOLD** | 동일 Backend SA/Pod Identity/SPC 소유, 준비 IaC/실행순서/Source Data/백업 |
| ⑤ Delivery/Failback | **#96 충돌 + #89 미통합 HOLD** | 통합 렌더/Revision/Image/롤백/VS·DNS·DB·Failback·Data 정합성 |
| ⑥ Drill 계획 | **LBT-153 검토 중, LBT-60 미착수** | 단계·측정 지점·Data marker·No-Go·RTO/RPO·Known Risk |
| ⑦ Cost/Cleanup | **별도 GO 미확인** | 실제 유료 자원·예상 사용시간·예산·유지/삭제/담당자 승인 |

### 6-D. 가장 짧은 실행/승인 순서 (별도 작업으로 끊어서 진행)

1. **P1 Owner contract:** 서빈 #38의 SA 생성 및 선택적 `--gitops-root` 회귀 → 진욱 #96의 `create:false`+Seoul Web 최신 태그 보존/충돌 해결; 둘 모두 새 HEAD·CI 증거 제출. **상호 종속이라 한쪽만 먼저 배포 금지**.
2. **P1 Consumer 통합:** 희철이 받은 정확한 두 SHA로 Chart/Values/Argo/SA/CSI/8080/DB·Gateway/NetworkPolicy 단일 후보를 정적 재검증하고, 구 고정 SHA 테스트와 최신 통합 테스트를 분리해 기록. #89의 기존 비활성 후보를 임의로 Live/Ready로 바꾸지 않음.
3. **G5 Entry 판단:** PM 광근이 고정 Seoul Product·DB·Delivery 기준선(과거 G4 전체 PASS와 구분), source DB·테스트 데이터, Writer/Provider Fencing/기수락 작업, 비용·시험창·중단권한 및 **공식 7개 조건**의 근거로 **별도 Go/No-Go** 기록.
4. **승인 후 실행만:** 서빈 Infra/Data 적용·복제/Promotion/Failback, 희철 Delivery·Traffic 및 LBT-60 Evidence 조율, 주희 Security/Connector Control, 진욱 Chart/Seoul/Local 회귀, 경훈 선택 관측, 진희 잔여비용/보존 인수. RTO/RPO는 **실측 전 목표/보장 아님**. 종료 시 G6와 Cleanup·비용 Evidence 별도 확인.
5. **Sprint 03 11/06 18:00 KST Review:** 미승인/미실행 부분을 `NOT VERIFIED`로 남기고 Done/G5 GO/G6 PASS를 앞당겨 선언하지 않음. 추가 Sprint 자동 연장·강행 배포 없음.

**검증 상태 표기:** `#89 STATIC PASS` ≠ `#38/#96 INTEGRATED PASS` ≠ `G5 ENTRY GO` ≠ `G6 DR PASS`. 이 단계의 산출물은 11/03 기준 **오프라인 문서 인수 갱신**이다. 기존의 이미 승인받은 실험/운영 결과는 변경하지 않았고 Team main·AWS/DB/Argo/DNS·공식 PR #38/#96도 건드리지 않았다.

## 7. 2026-11-03 Owner P1 원본 파일별 수정·인수 지침 (17단계)

> **새 Owner Commit/리뷰 회신 없음.** GitHub API로 재확인한 HEAD는 Infra [#38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) `b75b0213fc666943313f649b55cbf6ed26b11b17` (OPEN/Draft), GitOps [#96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) `e85f0755a2c4fff2dbfc8a56bfb545e8efc40db0` (OPEN/`mergeable=false`). 기존 `CHANGES_REQUESTED` 리뷰 2건을 반복 게시하지 않는다. 본 절은 해당 파일의 **검증된 현재 선언과 Owner의 수정·인수 요건**만 설명하며, 두 공식 PR을 수정하거나 실제 적용한 기록이 아니다.

### 7-A. Infra #38 · 서빈님 수정·검증 입력

| 실제 파일/선언 | 직접 확인한 현재 상태 | Owner 수정 후 인수 증거 |
| --- | --- | --- |
| `aws/terraform/environments/osaka/bootstrap/charts/backend-contract/templates/contract.yaml` | **`SecretProviderClass` 1종만 렌더**. 합의된 `ServiceAccount` 생성 객체 없음 | Infra 소유 `v1 ServiceAccount`를 `labbit` Namespace/`backend` 이름으로 한 번만 생성하는 매니페스트·Helm 템플릿 추가. 생성 순서/소유권과 SPC를 함께 검토 |
| `.../bootstrap/charts/backend-contract/values.yaml` | `serviceAccount: osaka-backend` 기본값 **구식**. 단, Terraform `helm_release.backend_contract`가 실제로는 `serviceAccount = var.backend_service_account`를 덮어쓰므로 이 파일만으로 현재 배포 이름 불일치를 단정할 수 없음 | 기본값도 `backend`로 정렬하거나 불변 입력 요구 처리. `terraform test`/최종 Helm render에서 실제 이름이 `backend`인지 확인 |
| `.../bootstrap/variables.tf` 및 `.../warm-standby/variables.tf` | 양쪽 `backend_service_account` 기본값이 **`backend`**로 정렬됨 | 실제 승인된 tfvars/환경별 Override가 기본값과 다르지 않은지 민감정보 제외 출력으로 재검증 |
| `.../bootstrap/main.tf` | `helm_release.backend_contract`는 `helm_release.app_namespace` 후 실행, `values = yamlencode({serviceAccount=var.backend_service_account, secretArn=...})` | Namespace→SA/SPC와 Pod Identity/Backend Deployment 적용 순서가 안전하게 보장되는지 테스트·실행 Runbook으로 명시. *다른 root의 Terraform dependency는 자동 교차 보장되지 않음* |
| `.../warm-standby/main.tf` | `aws_eks_pod_identity_association.backend`가 `namespace=var.backend_namespace`, `service_account=var.backend_service_account`만 참조. **Pod Identity Association 자체가 SA를 생성하지 않음** | SA 실존 및 Association이 같은 Namespace/이름을 참조함을 *실제 인수 단계*에서 확인. API/Secrets Manager/CSI 실제 접근은 배포 승인 뒤 별도 |
| `.../bootstrap/tests/render.py` | `--gitops-root` 분기에서 `next(d for d in documents if d.kind == "ServiceAccount" ...)`로 SA를 **반드시 기대**하지만 현재 Backend Contract chart에는 해당 객체가 없음 | 단독 회귀 + `--gitops-root` **선택 통합 경로**를 최신 #89 참조 파일과 실행해 정상 SA 1개/Name/Owner/SPC 확인, 음성 테스트 유지. 실제 #38 현재 HEAD에서 선택 경로 PASS는 **미확인** |

### 7-B. GitOps #96 · 진욱님 수정·검증 입력

| 실제 파일/선언 | 현재 상태 | Owner 수정 후 인수 증거 |
| --- | --- | --- |
| `environments/aws-osaka/apps/backend-values.yaml` | `serviceAccount: {create: true, name: backend}`이며 Chart의 `templates/serviceaccount.yaml`은 `create:true`에서 실제 SA를 생성함. Replica=0, `strategy.type=Recreate`, worker off는 유지 | **Infra가 동일 SA를 먼저 생성하도록 수정·인수한 다음**, `create:false,name:backend`로 소비자 정렬. SA 객체 중복·누락 모두 0, Rendered Deployment `serviceAccountName=backend` 확인. Web SA(`web/create:true`)는 별도 근거 없이 변경하지 않음 |
| `apps/aws-osaka/backend.yaml` | Argo 소스 `charts/common-app`, `releaseName=backend`, `valueFiles=../../environments/aws-osaka/apps/backend-values.yaml`, `targetRevision=main` | 변경된 Backend Values를 **실제 Argo 참조 경로와 정확히 동일한 값**으로 Helm Render. `main`/Merge 기준 SHA와 G5 실행 시 Pin/Sync 경계를 분리 |
| `environments/aws-seoul/apps/web-values.yaml` | PR의 `image.tag=sha-5a8dd06` vs 조회한 현재 main `sha-fd1933c`; PR은 Service 8080, main은 기존 Service 80. `mergeable=false` | **현재 main 배포 이미지 태그를 보존**하고 필요한 8080 Service·서울 VS 포트 변경만 적용된 최종 충돌 해결 Diff, Seoul/Local Chart 회귀·PR CI 증거 필요. 다른 파일의 잠재 충돌도 재조회 |
| `charts/common-app/templates/deployment.yaml` | 선택형 `.Values.strategy` 처리. #89 레거시 후보의 `deploymentStrategy`와 별개 | 최신 공식 Chart의 Backend `Recreate` 렌더, Seoul 기본 RollingUpdate 유지, Web/Backend 모두 Pod/SA·Service/Selector·Port 계약 재확인 |

### 7-C. 희철 Delivery Consumer 인수 판정 절차

1. **수정된 #38·#96의 정확한 새 HEAD와 Owner CI 링크를 받기 전**: `OWNER_CONTRACT_HOLD` 유지. 이전 #89 [inert QA #41491011070](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41491011070) `641 pytest + 7 subtests`는 **구 공식 PR96 고정 SHA `828ac1ad...`** 대상으로 최신 상호 통합 PASS가 아님.
2. **Owner SA 생성 → GitOps SA 소비**를 함께 보는 합성·실 Chart/Values 렌더 및 Infra `--gitops-root` 테스트. `ServiceAccount backend`가 **정확히 하나**, `labbit` Namespace/Pod Identity association/SPC 참조가 같은 계약인지 확인. Web SA는 기존 GitOps 소유 그대로. **Terraform test 또는 Helm render로 실제 EKS 권한을 보장했다고 쓰지 않음.**
3. Seoul `main` 최신 이미지 digest, Osaka Backend/Web Image, Release/Selector/Service8080/VS Gateway, NetworkPolicy egress·RDS5432 및 차단 조건, DSN CSI/Secret, Rollback, standby/active와 RTO/RPO 증거 경계 확인 후 필요 시 **#89 비배포 후보를 별도 안전 PR로 수정**. 기존 비활성 레거시 후보를 통과한 것으로 조작하거나 임의 값으로 업데이트하지 않음.
4. **운영 전 승인**: 광근 PM의 G5 Entry 7조건·비용·시험창·Writer/Provider/기수락 작업 Fencing, 서빈 Infra/Data·Failback 및 진욱 Platform·주희 Security 인수. 승인 전 AWS/DB/DNS/Argo Sync·Scale·DNS Cutover를 실행하지 않음.

**17단계 결론:** 새 Owner 변경이 없으므로 통합 PASS/새 Review 요청/실환경 실행을 강행하지 않는다. 위 파일별 증거 조건이 충족되는 즉시 **정확한 신규 두 SHA**를 기준으로 1회 신규 통합 검증하고, 기존 P1이 해소됐는지만 확인한다.

## 8. 2026-11-03 Stage 18 · CI 종료 확인 및 Seoul 공유 EKS 용량 하위 호환성 감사

> **정적 인수 결과 · G5_ENTRY_HOLD · 운영 미적용.** #89 이전 HEAD `675c0d9a`의 [LBT-59 Osaka inert Helm QA #41493287190](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41493287190) 최종 상태가 **SUCCESS**로 확정되고 [Repository Structure Lint #41493287271](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41493287271)도 **SUCCESS**였다. 문서 변경 후 CI 종료 확인이며 공식 #38/#96 신규 통합 렌더·운영 배포 성과가 아니다. 기존 확정된 Pytest 641개/서브테스트 7개 증거는 #41491011070에 보존되어 있다.

### 8-A. 공식 Owner PR 재조회 (신규 수정·회신 없음)

| PR | 11/03 재조회 HEAD·상태 | 판정 |
| --- | --- | --- |
| [Infra #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) · 서빈 | `b75b0213fc666943313f649b55cbf6ed26b11b17`; OPEN/Draft, 기존 `CHANGES_REQUESTED` | Infra Backend SA 생성 누락/SA·PodIdentity·SPC 단일 Owner 미해결. 변경되지 않은 소스를 재합격 판정하지 않음 |
| [GitOps #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) · 진욱 | `e85f0755a2c4fff2dbfc8a56bfb545e8efc40db0`; OPEN, `mergeable=false`, 기존 `CHANGES_REQUESTED` | Backend `create:true`, Seoul Web 최신 태그 보존/병합 충돌 미해결 |
| [내 GitOps #89](https://github.com/ktcloud4-SL/labbit-gitops/pull/89) | `675c0d9a20b151b8151fd35350d4d6df3c3a9698` (본 절 작성 전); Draft/미병합 | 비배포 제안 및 정적 감사만 계속 가능 |

### 8-B. 추가 확인된 P1 호환성 위험 — Seoul Service Worker Spot 기본값 변경

**기존 Infra 리뷰어의 [댓글 #6570624285](https://github.com/ktcloud4-SL/labbit-infra/pull/38#issuecomment-6570624285)에 이미 보고된 내용이다.** 이번 감사는 원본의 양쪽 ref를 비교해 사실관계를 독립 재확인한 것으로, 동일 의견을 Owner PR에 반복 게시하지 않는다.

| 코드 기준 | 현재 확인된 선언 | 영향 및 해소조건 |
| --- | --- | --- |
| Infra `main` `aws/terraform/modules/eks/main.tf` | Service `eks_managed_node_groups`의 `capacity_type = "ON_DEMAND"` | 기존 Seoul Service Node 안정성 기준선 |
| Infra PR #38 `aws/terraform/modules/eks/variables.tf` | 새 공유 변수 `service_capacity_type`의 `default = "SPOT"` | 이 PR 병합 후 변수를 생략한 호출자는 기본 **SPOT**을 받게 됨 |
| Infra PR #38 `aws/terraform/modules/eks/main.tf` | Service Node `capacity_type = var.service_capacity_type` | 기본값이 실제 Service Worker 노드 용량 유형에 직접 연결 |
| `aws/terraform/environments/seoul/02-cluster/main.tf` (main과 PR #38 같은 blob) | `module "eks_cluster"`는 `../../../modules/eks`을 호출하지만 `service_capacity_type`을 전달하지 않음 | Seoul의 **향후 새 Plan/재적용** 시 기존 On-Demand→Spot 변화가 발생할 위험. 실환경 적용·기존 노드 전환은 이번 감사에서 **미관측** |
| Infra PR #38 `aws/terraform/environments/osaka/warm-standby/main.tf` | `service_capacity_type = "SPOT"`을 **명시** | 공유 모듈 기본값을 `ON_DEMAND`로 회복해도 Osaka 의도적 Spot 구성은 유지 가능 |

**Owner에게 필요한 최소 수정·검증:** 서빈님이 공유 EKS 모듈 `service_capacity_type` 기본값을 기존 Seoul의 **`ON_DEMAND`**로 맞추고, Osaka는 이미 명시한 `SPOT`을 유지. 변경 전후 Seoul 및 Osaka의 **Terraform Mock Plan 또는 module test**에서 예상 Service Node `capacity_type`이 각 ON_DEMAND/SPOT인지 증거 제출. 실제 AWS Plan/Apply·Live Seoul/Osaka 상태 확인은 별도 비용·권한·G5 승인 필요. 이 위험은 **공유 모듈 하위 호환성 P1**이며, 이미 종료된 G3/G4 전용 실환경 재구축을 새로 요구하는 것이 아니다.

### 8-C. DR 인수 종합 판정

- 두 Owner HEAD가 수정되기 전에는 동일 고정 소스를 매번 테스트 재실행하거나 #89의 기존 후보를 무단 정렬하지 않는다. 수정될 경우 새로운 두 HEAD·수정 내용·Chart/Values/SA/CSI/Seoul 회귀·shared module capacity를 **한 번에 통합 인수**한다.
- **G5 GO 미승인**, Writer/Provider Fencing·source DB/복제/시험 데이터·승인된 예산/실행창·Failback/RTO/RPO 측정 미실행은 모두 기존대로 유지. Jira [LBT-59](https://samsunglions.atlassian.net/browse/LBT-59) 진행 중·[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 해야 할 일 상태를 정적 문서 PASS로 바꾸지 않는다.
- **이번 단계의 변경 범위는 #89 Draft 내 감사 문서 1개.** 팀 main·Infra #38/GitOps #96 코드·Terraform/Warm Standby·공유 AWS/DB/Argo/DNS에 변경을 가하지 않는다.

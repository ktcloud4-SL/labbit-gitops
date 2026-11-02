# LBT-59 — 2026-11-02 Owner 계약 전환 감사 / 변경 파일별 인수표

> **문서 유형:** REVIEW ONLY / NOT DEPLOYABLE. 희철 담당 비배포 Draft [GitOps PR #89](https://github.com/ktcloud4-SL/labbit-gitops/pull/89)의 정적 파일 대조 기록. 이 문서는 PR Ready/Merge, Argo Root 등록·Sync, AWS/DB/Route53/Provider 실행, G5/G6 GO 또는 RTO/RPO 실측 승인 근거가 아니다.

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

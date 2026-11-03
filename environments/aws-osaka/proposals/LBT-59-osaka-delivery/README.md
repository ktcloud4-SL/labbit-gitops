# LBT-59 Osaka DR Delivery — isolated proposal (2026-10-27)

## 2026-11-03 · 공식 #96 e85f0755 고정 교차 검증 (현재 최신)

> [!IMPORTANT]
> **정적 교차 검증 통과 ≠ 공식 #96 Merge 승인/실 AWS G5 GO.** 내 PR #89의 CI는 이전 공식 #96 `828ac1a` 대신 **현재 #96 `e85f0755a2c4fff2dbfc8a56bfb545e8efc40db0`**를 SHA 고정 checkout하여 실제 Owner 소스·Chart/Values의 Helm Render와 비배포 네트워크 Snapshot을 검사한다. 동적 `main`을 임의 검증했다고 주장하지 않는다.

- **SPC Owner 최신화:** 구 공식 스냅샷은 GitOps `environments/aws-osaka/apps/secret-provider-class.yaml`을 포함했으나 최신 #96에서는 제거됨. `verify_owner96_source_and_render.py`는 이제 **SPC 중복 파일이 생기면 FAIL**, 없을 때만 Infra-owned SPC 설계와 정합으로 판단한다. 실제 AWS SPC/CSI 연결 존재 검증은 별도.
- **공식 Osaka Networking 소스 직접 검사:** #96 `apps/aws-osaka/networking.yaml`의 소스 경로·비자동 Sync·Namespace, `environments/aws-osaka/networking/`의 Gateway/VirtualService 유일 파일 구성, 호스트·게이트웨이 포트·Backend/Web 8080 목적지 및 URI 라우팅 순서를 fail-closed 대조. 유해한 경로 변경·추가 SPC 파일·잘못된 Gateway 호스트를 합성 부정 테스트로 거부한다. **Argo Root 등록·Istio 실제 교통·CNI 효력은 미검증.**
- **검증 결과:** [코드 커밋 `8ef53234`](https://github.com/ktcloud4-SL/labbit-gitops/commit/8ef53234ba8e027956a28c8125388b447df046ab) [Helm QA #41588331053](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41588331053)와 [Structure Lint #41588330945](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41588330945) **둘 다 SUCCESS**. [PR #89 설명](https://github.com/ktcloud4-SL/labbit-gitops/pull/89)도 최신 계약을 최상단으로 정정했다.
- **잔여 공식 Owner 이슈:** #96 `mergeable:false` 및 현재 서울 `main` Web `sha-fd1933c` / Service80 / VS80과 #96 `sha-5a8dd06` / Service8080 / VS8080의 차이는 **진욱님 코드 리뷰·통합 대상**. #89 local Chart의 Recreate는 아직 `PENDING_CHART`; **HOLD_CANDIDATE_MIGRATION/G5 HOLD**, `replicaCount:0`, 비배포 원본 Argo/NP/VS 격리는 유지한다.

## 2026-11-03 · 비배포 handoff 후보 SA 정렬·원본 격리 유지 (최신)

> [!IMPORTANT]
> **Backend/Web handoff 후보 SA 값은 GitOps Owner 계약으로 실제 변경됐지만, 이는 배포용 Argo Application 전환이 아니다.** `replicaCount: 0`, `REPLACE_WITH_APPROVED_SHA`, `REPLACE_WITH_APPROVED_OSAKA_ARGO_CLUSTER`, Argo Root 미등록, 무자동 Sync, G5 HOLD를 유지한다. 개인 #89의 실제 `values/`·`argocd/`·`networking/` 구 예시는 **이전 리뷰용 차단 기준**으로 남기며, `handoff-candidates/owner-aligned/` 별도 스냅샷으로 새 Release/Route/Policy를 비교한다. 특히 handoff 후보를 원본 Argo `helm.valueFiles`에 연결하지 않는다.

- **새 정렬:** `handoff-candidates/backend-handoff-values.yaml`의 `serviceAccount.create:true,name:backend`, Web `create:true,name:web`, CSI volume `db-dsn-volume`로 수정. `check_infra_delivery_handoff.py`, `test_infra_pr38_handoff.py`, `test_handoff_candidates.py`, `verify_helm_render.py`, `test_strict_recreate_cli.py`, `test_owner_agreed_candidate_drift.py`와 함께 변화 반영. 공식 기준은 Infra #38 `233ee3ed` 및 GitOps #96 `e85f0755`.
- **Chart 의존성:** 진욱 공식 #96 공통 Chart는 `.Values.strategy` 지원하지만 **현재 #89의 GitOps main Chart는 아직 미지원**. 때문에 handoff 후보의 `deploymentStrategy: Recreate`는 의도만 기록하는 **무효 레거시 키**로 남겨 `PENDING_CHART`를 유지한다. 이를 `strategy`로 먼저 바꾸면 로컬 Chart가 해석하지 못하고, 기존 `test_strategy_key_intake.py`가 안전하게 실패한다. 새 키/실제 Recreate Render는 Owner Chart 통합 후 별도 검증.
- **실제 검증:** [LBT-59 Helm CI #41586967131](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41586967131) **SUCCESS**, [Structure #41586967156](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41586967156) **SUCCESS**. 합성 테스트·제로 Replica 렌더·Owner 정렬 NP/VS 스냅샷·공식 #96 소스 비교·기존 Control-only/정적 Recreate PENDING 검사 모두 성공. *테스트 통과는 Argo Sync/AWS/IAM/CSI/DB/실제 Fencing·G5 인수가 아니다.*
- **중간 오류 투명성:** 처음 `strategy` 키를 소유 Chart 지원보다 앞서 넣고 일부 옛 합성 렌더 Fixtures를 유지해 CI 실패. 로그를 근거로 Chart 변경 없이 후보를 PENDING 상태로 되돌리고 SA 생성 Fixtures 및 누락/중복 SA 반례를 수정한 후 CI 성공. 과거 실패를 삭제하거나 성공으로 대체하지 않았다.
- **별도 후속:** Legacy Argo 예시가 `osaka-*` Release/원본 `values/`를 가리키고, `networking/` 원본 NP/VS도 `osaka-*`를 기준으로 하므로 `check_owner_agreed_candidate_drift.py`의 **`HOLD_CANDIDATE_MIGRATION`이 유지되는 게 정상**. 이미 분리된 `owner-aligned` NP/VS가 `backend/web:8080`로 검증되더라도 공식 #96 실제 정합/배포를 선언하지 않는다. `#96` 병합 충돌·Seoul Web 이미지/포트 정합·Owner 승인·Data/ACK Ledger·실제 E1–E5는 독립 남은 Gate.

## 2026-11-03 · Backend SA Owner 검사기 3쌍 정렬 및 CI 성공 (최신)

> [!IMPORTANT]
> **이번 코드·합성 테스트 정렬은 비배포 사전 계약 검증이다.** Owner 합의(Backend SA=`GitOps create:true,name:backend`, Infra=Pod Identity·Namespace·SPC)를 검사기 3종에 반영했다. 과거 문서에서 `Infra-SA/create:false`가 *현행 기준*으로 적힌 부분은 역사 기록이며 더 이상 적용하지 않는다. **기존 실제 후보 Values/Argo/NP/VS는 그대로 레거시 HOLD, #89 Draft·미병합·Root 미등록·G5 GO=false**.

- **코드 정렬:** `tests/check_pinned_infra38_owner_contract.py`는 GitOps가 Backend SA를 생성하고 Infra Chart는 SA를 생성하지 않도록 검증, Pod Identity·Namespace·SPC 소유권은 유지. `tests/check_official_osaka_owner_intake.py`는 공식 GitOps #96 `create:true`를 수용하고 Infra SA 중복을 거부. `tests/check_owner_agreed_candidate_drift.py`는 비배포 후보의 목표 소유권을 GitOps Backend/Web 생성으로 변경.
- **부정 회귀 유지:** 각 `test_*.py` 합성 fixture에서 잘못된 `create:false`/SA 이름/Infra 중복 생성/누락된 SPC/Worker 활성화·Argo 비인가 등록을 자동으로 통과시키지 않는다. 실제 파일의 레거시 `osaka-backend`·옛 `deploymentStrategy`·NetworkPolicy/VS는 **계속 HOLD**.
- **검증:** 코드 6파일 최종 HEAD [`359584a1`](https://github.com/ktcloud4-SL/labbit-gitops/commit/359584a135431e75fd296b75875e5ad7548ff01b) 기준 [Repository Structure Lint](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41585585804), [LBT-59 Osaka DR inert Helm render QA](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41585585661) **둘 다 SUCCESS**. 검증기는 owner-pinned 실제 Infra 프라이빗 체크아웃/실 AWS 런타임/신규 GitOps #96 병합을 실행하거나 증명하지 않는다.
- **아직 다음 단계:** `handoff-candidates/`·`argocd/`·`networking/`의 구 이름·`create:false`·Chart `strategy`·NP/VS를 **원자적으로 비배포 후보 정렬**하고 관련 구 `check_infra_delivery_handoff.py`/테스트를 맞춰야 한다. 진욱님의 공식 #96 Seoul Web SHA·merge conflict와 실제 Argo/CSI/DB·G5 승인은 별도.
- **소스 기준:** [Infra #38 `233ee3ed`](https://github.com/ktcloud4-SL/labbit-infra/pull/38), [공식 GitOps #96 `e85f0755`](https://github.com/ktcloud4-SL/labbit-gitops/pull/96), [Infra 실행 근거 JSON](https://github.com/ktcloud4-SL/labbit-infra/blob/233ee3ed3041782e370b0df67cd4780d642eb7e3/runbooks/evidence/2026-11-03-LBT-57-sa-render-publish-results.json).

## 2026-11-03 · 최종 Backend SA Owner 확정 / 최신 인수 기준

> [!IMPORTANT]
> **아래 2026-11-02 기록은 당시 스냅샷이다.** 과거 `Infra Backend SA 생성 / GitOps create:false` 협의는 **서빈 최종 회신으로 대체**되었다. 이 PR은 여전히 **Draft·Argo 미등록·비배포·G5 HOLD**이며, 기존 테스트와 레거시 후보는 아직 최신 계약으로 전환되지 않았다. CI가 과거 계약을 PASS한다고 해서 새 Owner 인수를 통과한 것은 아니다.

- **확정된 소유권:** 공식 [GitOps #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) `e85f0755`가 Backend SA `labbit/backend` 생성(`create:true,name:backend`); [Infra #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) `233ee3ed`는 Pod Identity·Namespace·SPC 소유. `osaka-backend` 구 Chart 기본값은 Terraform에 의해 override되며 비실행이지만 문서 정리 권장.
- **공식 검증 인수:** [#38 results.json](https://github.com/ktcloud4-SL/labbit-infra/blob/233ee3ed3041782e370b0df67cd4780d642eb7e3/runbooks/evidence/2026-11-03-LBT-57-sa-render-publish-results.json) 기준 Terraform 두 root validate PASS, Mock 12+22, 공식 Helm 11 release·negative5, Python46 PASS. 실 AWS/Argo/CSI/DB 적용·G5 GO는 별개.
- **현재 #89 후속:** 3종 `check_*owner*` 검사기와 대응 회귀·후보 Values는 **구 Infra-SA/create:false 전제**가 남아 있다. [정확한 파일별 이관 계획](handoff/owner-contract-migration-audit-20261102.md#2026-11-03-추가-인수--sa-owner-최종-합의-및-공식-qa-이전-1102-판단보다-우선)을 우선 검토해 코드·합성 Fixture·부정 테스트를 한 단위로 정렬해야 한다. 현재 오래된 검사가 정상이라고 판단되도록 예외를 만들거나 `HOLD`를 `PASS`로 미리 고치지 않는다.
- **별도 Owner 과제:** #96의 서울 Web 이미지/Service Port 회귀 및 `mergeable:false`는 진욱님이 정리. 예산·Source/ACK Ledger·Fencing E1~E5·실 DR 승인(광근)은 별도. [LBT-59 인수 기록 #11059](https://samsunglions.atlassian.net/browse/LBT-59?focusedCommentId=11059).

## 2026-11-02 · 보안 회신 및 공식 Owner PR 신규 커밋 — 최신 인수 기준

> **CURRENT / REVIEW ONLY:** 이 절은 동일 날짜의 아래 과거 시점 기록보다 최신입니다. #89는 계속 **Draft·미병합·replicaCount 0·Argo Root 미등록·비배포**입니다. 새 #96/#38이 통합 완료됐다는 뜻이 아니며, G5/G6 GO나 실제 Fencing 실증이 아닙니다. [개인 최신 이어하기 인계](https://github.com/wkfkeha784-pixel/KT-cloud-study/blob/main/프로젝트%203차/02_Labbit_Virtual_Lab/01_작업기록/1102_최신_채팅인계_이어하기.md)를 참조하세요.

- **진욱 [GitOps #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96)** HEAD `e85f075`: Osaka Istio Gateway/VirtualService 및 Argo networking Application 추가, GitOps SPC 중복 삭제, Seoul Web Service/VirtualService 8080 일부 정렬 확인. 그러나 **PR mergeable:false**, Seoul Web 이미지 `main:sha-fd1933c` vs `#96:sha-5a8dd06`, Backend SA `create:true/name:backend`는 11/02 Infra Owner 합의와 다름. [공식 Request Changes #5733073495](https://github.com/ktcloud4-SL/labbit-gitops/pull/96#pullrequestreview-5733073495) 등록. 병합·실적용·CI/운영 PASS로 표시 금지.
- **서빈 [Infra #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38)** HEAD `b75b021`: Bootstrap/Warm Standby `backend_service_account`를 `backend`로 정렬했지만 **Infra Backend SA 생성 Template을 제거**하고 SPC만 남김. GitOps #96 `create:true`는 GitOps가 SA를 생성하도록 선언하고 있어, **11/02 'Infra creates SA / GitOps consumes existing SA' 합의와 불일치**. Infra의 optional `bootstrap/tests/render.py --gitops-root`는 삭제된 Infra SA가 렌더에 존재한다고 기대해 실패 가능(실행하지 않음). [공식 Request Changes #5733153115](https://github.com/ktcloud4-SL/labbit-infra/pull/38#pullrequestreview-5733153115). Owner가 최종 결정하기 전에는 내 **pinned Infra-SA** 검사의 기대값이나 실제 후보 YAML을 임의 뒤집지 않습니다.
- **[LBT-60 주희 Security Fencing 회신](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11044):** 구 Seoul Backend DB5432 Egress·Gateway→Backend8080 Ingress 차단 및 3개 `nc/curl/kubectl` Evidence 제안. **표준 Kubernetes NetworkPolicy는 allow 합집합**이므로 `fencing-isolate-all` 한 장 추가가 기존 allow를 덮어쓰는 것이 아닙니다. **기존 TCP/WSS 세션 자동 종료 여부는 구현별 확인**이 필요하고, `nc` 실패·HTTP 000·NP 객체 존재는 CNI Drop/DB Single Writer 증명이 아닙니다. 기존 정책 전체·CNI/Pod Endpoint 집행, 차단 전 성공/후 실패와 WSS·API/Worker/Provider Freeze, old DB Writer 격리와 새 Single Writer 증거를 각 Owner가 독립 확인해야 합니다. **주희님께 기술 보완 답장 발송 완료, 후속 회신 대기**입니다. [상세 기술 검토](https://github.com/wkfkeha784-pixel/KT-cloud-study/blob/main/프로젝트%203차/02_Labbit_Virtual_Lab/01_작업기록/1102_주희_Fencing_보안회신_검증및_보완안.md).
- **안전한 다음 작업:** #96/#38 **새 Owner SHA 및 합의** → 공식 Source/Helm Render+기존 Seoul/Local 회귀 → 이 Draft의 pinned Owner 검증기/fixture 전환 및 `HOLD_CANDIDATE_MIGRATION` 점검 → 주희 CNI/DB·광근 Backend/PM 범위·비용·G5 승인이 있을 때만 실제 Fencing/DB/DR. 현재 `tests/check_owner_agreed_candidate_drift.py`가 구 실제 후보의 이름·Policy·VS 차이를 의도적으로 HOLD로 보고하는 상태는 유지합니다.



## 2026-11-02 · 후속 Owner 계약 변경 수신 — 검증기 기대값 정렬 완료 / Owner PR 정렬 대기

**11/02 파일별 최신 인수표:** [Owner 계약 전환 감사 — Values·Argo·NetworkPolicy·VirtualService·검사기](handoff/owner-contract-migration-audit-20261102.md)를 우선 참고합니다. 해당 기록은 #89 비배포 후보와 #96/#38 공식 소스를 구분하며, 세 검사기 외에 고정 #96 렌더 검사 및 구 #38 인계 검사에 남은 이전 SA·이름 기대값을 후속 수정 대상으로 명시합니다. **구 PR을 검사하는 테스트를 새 계약 PASS로 과장하지 않으며 실제 후보 파일은 보존**합니다.



> [!IMPORTANT]
> **현재 PR은 비배포 Draft이며 머지/Argo Sync/G5 실행 승인이 아닙니다.** 11/02 진욱님이 공유한 새 SA 소유권 기준에 맞춰 아래 검사기 세 개와 합성 테스트의 기대값을 수정했습니다. 그러나 실제 공식 [GitOps #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96)과 [Infra #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38)의 HEAD는 아직 정렬되지 않았습니다. 10/30의 'Backend SA GitOps 생성'은 **당시 이력**입니다.

- **새 Delivery Owner 합의:** Seoul/Osaka Web Service 포트는 **8080**, ALB Ingress는 **Terraform Infra**, Istio Gateway/VirtualService는 **Argo CD GitOps** 관리. Release/Service명은 `backend`·`web` 유지.
- **새 Backend IAM/SA 합의:** Kubernetes ServiceAccount명 `backend`, **Infra #38에서 생성 및 Pod Identity 연결**, GitOps #96 Backend는 `serviceAccount.create: false, name: backend`로 **기존 SA 참조**. Infra SPC·Namespace Owner와 DSN/CSI 경로도 단일 소유를 확인해야 합니다. Web SA 생성 주체는 이번 회신에서 별도 변경 지시가 없으므로 임의 변경하지 않습니다.
- **현재 직접 확인한 불일치:** #96 Backend `create: true, name: backend`; #38 Bootstrap/Foudation Backend SA 기본값 `osaka-backend` 및 Infra Chart SA 생성. Seoul Web Values의 Service 포트는 여전히 `80` / target `8080`. #96의 수정 파일 목록에는 Osaka Gateway/VS가 아직 추가되지 않았습니다.
- **내 #89 검사 코드 수정 완료:** `tests/check_official_osaka_owner_intake.py`, `tests/check_pinned_infra38_owner_contract.py`, `tests/check_owner_agreed_candidate_drift.py` 및 대응 합성 테스트의 Backend SA 검증을 **Infra 생성 / GitOps `create:false`**로 정렬했습니다. 기존 비배포 후보 YAML의 `osaka-*` 이름은 아직 HOLD이며, 공식 #96/#38에 대한 새 SHA 기반 실 소스 인수·통합 렌더는 **미완료**입니다. [최신 QA](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41396785549)·[Structure](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41396785505)는 성공했지만 **합성/정적 CI PASS ≠ 실제 Owner PR 정렬·G5 GO**입니다. 실제 Owner SHA가 변경되면 관련 계약/Helm 렌더를 다시 확인합니다.
- **승인 경계:** 진욱님은 LBT-152 *사전설계* 자체에 이견 없다고 회신했고, 광근님은 LBT-152·153에 조건부 Done 의견을 주었지만 실제 LBT-59 구현·G5/G6 GO는 별도입니다. 서빈님 기술 회신·Infra/Data/Writer/Provider Fencing/비용·실행 승인 전 #89는 Draft/replica 0/Root 미등록 유지. [Jira LBT-59 최신 인계](https://samsunglions.atlassian.net/browse/LBT-59?focusedCommentId=11032).

---

## 2026-10-30 후속 · CSI·GHCR 인수 및 SA/SPC 주석 오탐 교정 (정적)

- **검사기 후속 개선:** [Owner 교차검사](tests/check_official_osaka_owner_intake.py)가 Infra Chart의 `kind: ServiceAccount`·`kind: SecretProviderClass` **단순 문자열 포함 여부**를 판단하던 문제를 수정. 이제 YAML `kind` 선언 라인만 확인하여 주석 속 옛 SA 예시를 중복 생성으로 오인하거나, 주석 속 SPC 예시를 실제 리소스로 인정하지 않는다. [4개 회귀 테스트](tests/test_official_osaka_owner_intake.py) 추가, [QA #41038676364](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41038676364) **476 pytest +7 subtests PASS**, [Structure #41038676382](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41038676382) SUCCESS. Helm 템플릿을 실제 렌더한 검사가 아니므로 Owner의 Chart/Infra 통합 검증은 별개.


- 공식 [PR #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) `828ac1a`의 **Backend CSI `secretFileMounts`(readOnly, `secrets-store.csi.k8s.io`, `labbit-db-secret-provider`) + `LABBIT_DATABASE_DSN_FILE=/var/secrets/labbit/db-dsn`**를 [교차 소유권 검사](tests/check_official_osaka_owner_intake.py)의 필수 계약으로 추가. SPC는 Infra 소유 유지이며 Secret 내용이나 운영 파일은 이 도구가 읽지 않는다.
- Backend/Web 모두 **`imagePullSecrets: [{name: ghcr-secret}]`**를 요구하고, 컨테이너 seccomp `RuntimeDefault`·`capabilities.drop=[ALL]`를 fail-closed 대조. **이것은 GitOps 참조의 형식 검증일 뿐, `labbit` Namespace에 `ghcr-secret`이 존재하거나 Registry 접근 권한이 있는지 확인하지 않는다.** Infra #38 bootstrap [README](https://github.com/ktcloud4-SL/labbit-infra/blob/f4f431f6a45bbf42a3e8060ea49fca1f007110b8/aws/terraform/environments/osaka/bootstrap/README.md)는 GHCR pull Secret·Argo repo credential을 승인된 **out-of-band 경로로 전달**하도록 지정한다. 인증 정보를 Git/CI/로그에 적지 않고 실제 운영 인수 때만 존재·권한 확인.
- [회귀 테스트](tests/test_official_osaka_owner_intake.py)에서 잘못된 SPC·DSN 경로, writable CSI, 누락/잘못된 Pull Secret·seccomp/capabilities를 거부하며, **실제 EKS/Secret 존재·CSI Mount·이미지 Pull은 검증되지 않았다는 플래그**를 출력한다. [Helm/pytest CI #41030387570](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41030387570) **472 pytest + 7 subtests PASS**; [Structure #41030387669](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41030387669) 성공. 현재 #89의 `HOLD_CANDIDATE_MIGRATION` / `PENDING_CHART`, #38 SA Owner 불일치 및 G5 HOLD는 그대로.
- **이관 순서:** Infra SA 생성 제거·PodIdentity `labbit/backend` 소스 정렬 → 공식 #96 통합 Helm/Seoul/Local 검증 → #89 inert `osaka-*` 값/NP/VS 정렬 → 별도 승인된 AWS smoke에서 GHCR/CSI/DB·NetworkPolicy 실증. 팀 main/공통 Chart/#96/Infra #38/운영 Argo·AWS·DB **변경 없음**.

## 2026-10-30 · 전체 재감사 · 최신 공식 #96·#38 교차 확인 / Origin·UID 회귀 강화

- **팀 소스 현황:** 공식 [GitOps PR #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) HEAD `828ac1a` Open·미병합, [Infra PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) HEAD `f4f431f` Draft·미병합. PR #96의 Namespace YAML 및 Backend/Web `CreateNamespace=true`는 **이미 제거**되어 다시 요청하지 않는다. Namespace/SPC **Infra 소유**, Backend SA **GitOps 소유 `backend`**, IAM Trust·Pod Identity **Infra** 합의. Infra #38은 아직 `osaka-backend` SA를 생성하므로 인수 **HOLD**. Root `CreateNamespace=true`는 목적 Namespace `argocd` 설정으로 구별.
- **이전 검토사항 최신 소스로 정정:** 공식 Osaka Web `runAsUser/runAsGroup=101/101`는 현재 Seoul Web 값과 일치하며, Backend `100/101`도 Seoul과 일치. 공식 Osaka Backend/Web 이미지 태그 `sha-aaa99d8`/`sha-5a8dd06`도 최신 Seoul values와 일치. `LABBIT_PUBLIC_ORIGIN=https://labbit.jinnythecloud.cloud`는 #96에 명시되어 **기존 누락 Gap 소스상 해소**. 이는 실제 GHCR image digest·기동·권한·DR Origin/DNS 실증을 대신하지 않는다.
- **이번 직접 수정:** [공식 소유권 검사](tests/check_official_osaka_owner_intake.py)의 누락된 `LABBIT_PUBLIC_ORIGIN`(단일 HTTPS URL 형식), `LABBIT_RUNTIME_ROLES=api,realtime`(없음/중복/worker 혼입 거부), Backend/Web `runAsUser/runAsGroup`·NonRoot·권한상승 금지를 **정적 인수 계약 필수값**으로 보강. [부정 회귀](tests/test_official_osaka_owner_intake.py)는 빠진 값·임시 HTTP/예시 URL·잘못된 Web UID와 권한/역할을 거부한다. 서울 현재 값을 근거로 한 source-parity 검사일 뿐 이미지 실행 성공은 별도 검증이다.
- **최종 증거:** [Helm/pytest #41029127504](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41029127504) **457 pytest +7 subtests PASS**, [Structure #41029127668](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41029127668) 성공. 새 테스트는 샘플/정적 계약 검증이고, **#89의 실제 `osaka-*` 이전 후보는 `HOLD_CANDIDATE_MIGRATION`**, 공통 Chart `PENDING_CHART` 및 공식 PR #96 통합 Helm CI 미확인을 유지.
- **권한/다음 단계:** #96·#38 Owner PR에 임의 수정/리뷰 승인·Merge 없이, 서빈님 #38에서 SA 단일 소유/Pod Identity `labbit/backend` 반영 후 실제 Source/Helm 렌더·Seoul/Local 회귀 확인 → #89 inert 후보를 `backend/web` NP/VS/strategy/SA로 정렬. G4/G5/G6 승인 전 AWS/EKS/DB/Argo/Writer/Resource 변화 없음. 이전 시간별 절은 당시의 이력이다.

## 2026-10-30 · PR #96 최신 변경 및 실후보 이름 드리프트 감사

- **진욱 최신 공식 [PR #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) HEAD `828ac1a`:** `apps/aws-osaka/namespace.yaml` **삭제**(HEAD `2126260`)에 이어 Backend/Web Application `CreateNamespace=true` **삭제**(HEAD `828ac1a`) 확인. 따라서 이전 문서의 "**Namespace 중복 선언/옵션**" 문제는 *소스 기준으로 해결*됐고, 아래 이전 작성 절은 그 당시 이력이다. Root `bootstrap/root-app-aws-osaka.yaml`의 `CreateNamespace=true`는 **Argo의 `argocd` 목적 Namespace 설정**이지 `labbit` 앱 Namespace를 생성하라는 동일 설정이 아니므로 혼동하지 않는다. Official PR #96 연결 CI는 **Structure Lint 성공**, 실제 Chart 렌더+Seoul/Local 회귀는 아직 확인되지 않았다.
- **서빈 [Infra PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) HEAD `f4f431f`:** 여전히 Backend `osaka-backend` SA를 Helm `backend-contract`로 생성하며 `backend`로 재정렬한 Pod Identity/IAM/Bootstrap 코드는 없음. 합의된 GitOps SA 단일 소유 계약은 *아직 코드에서 미충족*. Infra-owned Namespace·SPC는 유지, 실제 AWS/EKS 배포 없음.
- **내 #89 기존 비배포 소스와 합의 간 차이를 직접 확인:** [`tests/check_owner_agreed_candidate_drift.py`](tests/check_owner_agreed_candidate_drift.py)가 **실제** `handoff-candidates` 2개, Argo 제안 2개, NetworkPolicy 4종, VirtualService 2개 파일을 읽어서 `osaka-*` Pod label/Service host/Argo 이름, Backend SA `create=false/name=osaka-backend`, `deploymentStrategy` 등 이관해야 할 차이를 `HOLD_CANDIDATE_MIGRATION` 경로로 출력한다. **합의된 이름을 가진 합성 복사본**과 0→1 replica·Web80·AutoSync·실제 Gateway 등 위험 입력 검사는 [회귀 테스트](tests/test_owner_agreed_candidate_drift.py)로 분리. 원본 후보는 배포로 연결하지 않았다.
- **최신 HEAD `36d905e` 검증:** [Helm QA #41027874957](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41027874957) **443 pytest +7 subtests PASS**, [Structure #41027875004](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41027875004) 성공. CI는 현재 차이를 정확히 **HOLD**로 기록하는 오프라인 계약 검사이지 #96 통합·실제 EKS NP/DB 연결·G5 승인 결과가 아니다. 외부 PR Owner 소스, root-app, Seoul/Local·Chart·AWS/DB는 변경하지 않았다.
- **추가 검토:** #96 Backend 이미지 태그 변경(`sha-aaa99d8`)과 `LABBIT_PUBLIC_ORIGIN=https://labbit.jinnythecloud.cloud`는 Seoul/DR 트래픽·출처 전환 계약으로 승인되었는지 별도 확인 필요. exporter는 `none`이고 ServiceMonitor는 false지만 OTel endpoint 변수는 남아 있으므로 런타임 비전송 여부는 환경변수 조합 및 실제 EKS에서 별도 검증해야 한다. 현재 웹/백엔드 replicas 0 유지.
- **다음 단계:** #38 SA/Pod Identity 계약 업데이트 → 정식 #96 Helm/Root·Seoul/Local 정적 통합 검증 → 내가 #89의 기존 고립된 후보를 새 값/정책 이름 기준으로 이관 → Gate 승인 후 실환경 통신·RDS/CSI·DR Drill 확인. 중복 Discord 질문·무단 Apply/Sync·병합은 하지 않는다.

## 2026-10-30 17:12 · 서빈 합의·진욱 #96 후속 커밋 교차 인수

- **담당자 합의(Discord 공유):** ServiceAccount는 **GitOps 생성**, Infra가 Pod Identity Association/IAM Trust를 연결한다. Namespace와 SecretProviderClass(SPC)는 **Infra 소유 유지**. 공식 Helm Release/Service `backend`·`web` 및 Backend SA `backend`로 통일한다. Release 이름과 SA 이름은 독립 개념이지만 이 경우 둘 다 `backend`로 합의됨. 실제 적용 순서/권한 검증은 G5 전 별도.
- **진욱 [PR #96](https://github.com/ktcloud4-SL/labbit-gitops/pull/96) 신규 HEAD `9b157e7`:** Osaka Web `Service 8080→Pod 8080`, Backend `OTEL_TRACES_EXPORTER=none`, `metrics.serviceMonitor.enabled=false` 실제 변경 확인. Backend `strategy: Recreate`, `serviceAccount.create=true/name=backend`, Release `backend/web`. **원격 Structure Lint만 통과**, 실제 통합 Helm/AWS 검증과 구별. `apps/aws-osaka/namespace.yaml` 및 `CreateNamespace=true`는 Infra Namespace 단일 Owner와 충돌하는 인수 잔여. 별도 GitOps SPC 파일은 Root 등록 밖에 있지만 Infra 소유로 중복 관리 방지 필요.
- **서빈 [Infra PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) HEAD `f4f431f`:** 아직 Backend SA `osaka-backend`를 `backend-contract` Helm으로 SPC와 함께 생성하며 foundation/bootstrap 기본 SA도 `osaka-backend`. 하지만 실제 IAM Trust `aws:RequestTag/kubernetes-service-account`와 `aws_eks_pod_identity_association.backend.service_account`는 모두 `var.backend_service_account` 참조. **소스 변경 후 같은 Namespace/SA로 맞출 수 있는 구조**이나 실제 PodIdentity 생성·권한 검증은 미실행.
- **내 실제 신규 검사:** [`tests/check_official_osaka_owner_intake.py`](tests/check_official_osaka_owner_intake.py) + [부정/정상 회귀](tests/test_official_osaka_owner_intake.py). *별도 비민감 스냅샷 입력*에서 #96 Backend/Web values·App의 SA/Release/Service8080·OTEL/ServiceMonitor·Recreate/replicas0, #38 출력의 SA/Namespace, Helm Chart 중복 SA/SPC, IAM Trust+Pod Identity 변수를 동시에 대조한다. Namespace Root 중복·`CreateNamespace=true`·AutoSync도 거부. **현재 Infra 소스 그대로라면 OWNER_CONTRACT_HOLD**; 합성 정합 입력도 `INPUT_CONTRACT_ONLY_NOT_G5_GO`이지 배포 승인이 아니다. CI에서 외부 PR branch를 가져와 실제 병합·Helm 통합 검증하는 단계는 아님.
- **검증:** [GitOps #89 CI #41024794335](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41024794335) **431 pytest + 7 subtests PASS**, [Structure #41024794300](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41024794300) SUCCESS. 실제 #89 후보는 아직 `osaka-*`·`deploymentStrategy`·Backend SA Infra 소유인 **과거 계약**이므로 #96/#38과 통합 완료 아님. [기존 strategy key guard](tests/test_strategy_key_intake.py)가 Chart 머지 후 이 차이를 CI에서 막도록 유지.
- **다음:** Infra Owner가 #38에서 Backend SA 생성 제거·SPC 단일 소유 유지·namespace/SA=`labbit/backend`로 foundation/bootstrap/Trust/Association 출력을 변경하고 검증하면, #96 Owner가 공식 Root Namespace 중복/옵션/이미지·롤백 및 Chart 회귀를 정리한다. 그다음 내가 #89 후보의 `backend/web` label selector·VS host·strategy/SA 소유권 및 전용 정적 검증을 새 계약으로 이관한다. **양측 PR 원본 미수정, 팀 main·Root·Argo·실 AWS/DB·G5/G6 미변경.**


## 2026-10-30 · 16:48 인계 이후 PR #96 전략 키 전환 가드 (비배포)

- **원격 기준:** PR #96 `3813649`는 공통 Chart `.Values.strategy` 선택형 구현, #89 후보는 아직 `deploymentStrategy`를 사용한다. 현재 #96 미병합이므로 아래 테스트는 기존 공통 Chart의 **`PENDING_CHART_OWNER`**를 정상 구분한다.
- **새 검사:** [`tests/test_strategy_key_intake.py`](tests/test_strategy_key_intake.py)는 이후 공통 Chart가 `.Values.strategy`를 지원하기 시작하면 옛 `deploymentStrategy`가 남았을 때 **즉시 CI FAIL**하도록 강제한다. Backend `strategy.type=Recreate`로 전환됐을 때만 *전략 키 정합성*을 통과시키며, Web Recreate·Replica 증가·양쪽 키 혼용도 실패한다. Helm 실제 `spec.strategy` 검증 및 Seoul/Local 기본 전략 회귀는 기존 Render/Owner 통합 검증을 계속 요구한다.
- **소유권과 배포 방향은 미결정:** SA를 GitOps 생성/Infra Pod Identity 연결로 바꾸는 안은 **서빈님 회신 전 미확정**. Namespace/SPC Infra 소유와 실제 생성 순서, Release `backend/web` vs `osaka-*`, Web Service 8080 vs #96 80, 관측 설정 및 Osaka 독립 Argo는 각각 Owner 검토 후 통합한다. **여기서 Chart·공식 #96·Infra #38·실제 Helm ValueFiles/Argo Root를 수정하지 않는다.**
- **검증 상태:** 이 테스트는 변경 후 첫 HEAD에서 원격 CI로 확인하며, 개별 정적 검사가 성공해도 #96을 통합했다거나 AWS/EKS/G5가 PASS됐다는 뜻이 아니다.


## 2026-10-30 · 주희 Security 추가 회신: Web 포트 정합 후보

- Security 의견에 따라 비배포 Web 두 values의 Service port와 targetPort를 8080으로 통일하고, 일반 VirtualService Web destination도 8080으로 맞춤. Gateway 외부 포트는 변경하지 않음.
- 포트 정합은 소스 단계 검사이며, EKS VPC CNI 집행·Gateway 통신·허용/차단·Browser 검증이나 진욱 Chart/PR #96 인수 완료가 아니다. PR #96 Web 포트는 별도 조율 필요.
- Backend Pod의 Secrets Manager용 TCP443은 기존처럼 추가하지 않음. 실제 ASCP/Pod Identity 경로·Secret mount/rotation 및 Backend의 별도 AWS 직접 호출 가능성은 실환경 확인 필요.
- RDS5432는 승인된 Infra Output/CIDR 및 Security 승인 전까지 기존 정책에서 미허용 유지. Draft·replicas 0·Argo 미등록·실제 AWS 미적용; G5/G6 미승인.
- 아래 과거 Web 80→8080 및 두 기술 확인 대기 기술은 해당 시점 이력으로, 이 항목이 현재 후보 상태를 우선한다.

## 2026-10-30 · 서빈님 Infra PR #38 보안 전달사항 / CSI DSN 실제 계약 대조

- **코드에서 직접 확인:** Infra `SecretProviderClass=labbit-db-secret-provider`, `objectAlias=db-dsn`, Pod Identity 사용; GitOps nondeployed Backend handoff `mountPath=/var/secrets/labbit`와 `LABBIT_DATABASE_DSN_FILE=/var/secrets/labbit/db-dsn` 정적 일치. App `internal/postgres/dsn.go`는 **파일 내 DSN 원문**을 읽어 pgx로 파싱하므로 Secret version의 형식·실제 CSI read 성공은 인수 전 필수.
- **실제 Argo 후보는 별도:** `argocd/backend-application.yaml`가 가리키는 원래 `values/backend-values.yaml`은 `secretFileMounts=[]` 및 `serviceAccount.create=true`. 이는 0 replicas/미등록 안전 차단이고, Infra-owned SA/CSI handoff를 **실제 연결 완료했다고 말할 수 없다**.
- **Infra 보안 변경 대조:** WAF 초기 Count, 별도 Secret/RDS 키, CSI `syncSecret.enabled=false`/file rotation, Pod Identity·관리자 CIDR 제한 Source 확인. 서빈님 로컬 Terraform/Helm 결과는 감사 기록 근거(재실행 아님). Manager CIDR은 `/0` 및 전체 IPv4 면적을 거부하지만 단일 큰 `/1`은 통과할 수 있으므로 승인 CIDR 소유/최대 범위를 **서빈 + 주희 확인** 필요. PSA/VAP/NetworkPolicy 실제 Allow-Deny는 **주희 Security**와 별도 협의.
- [PR #38 보안·DSN 실제 소스 교차검토 및 G5 No-Go/담당자 표](handoff/infra-pr38-security-crosscheck-20261030.md). **Infra PR #38/Chart/Argo/Seoul/AWS는 이번 작업에서 변경하지 않음.**


## 2026-10-30 · 회신 전 추가 보안 감사 — RFC1918 오탐 차단 · CI 396

- **재검토에서 발견한 검증 결함:** Python `ipaddress.is_private`는 RFC1918 VPC 사설 대역만 뜻하지 않으며, `127.0.0.0/24`·`169.254.0.0/24`·`192.0.2.0/24` 등에서도 True가 될 수 있다. 이 값을 RDS subnet 근거로 인정하지 않도록 [Output 기반 후보 생성기](tests/prepare_rds_egress_review.py)와 [Infra↔GitOps 계약 검사](tests/check_infra_delivery_handoff.py) **둘 다 RFC1918 대역 완전 포함 검사로 변경**.
- **추가 검증:** 중복·중첩 subnet, 잘못된 SG ID 문자열을 기존 인수 단계에서도 차단. RFC1918 10/8·172.16/12·192.168/16 정상 예제와 루프백·링크로컬·TEST-NET·예약/중복/비정상 SG 반례를 회귀 테스트로 추가.
- **결과:** [PR #89 최신 Helm CI #41019654527](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41019654527) **396 pytest + 7 subtests PASS**, [Structure #41019654511](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41019654511) SUCCESS. 테스트 증가분 **18개**는 합성 입력 테스트로 실 RDS/NetworkPolicy 집행 검증 아님. `PENDING_CNI_PORT_PARITY`/`PENDING_CHART` 유지.
- **미증명:** RFC1918 대역이라도 실제 **승인된 Osaka VPC/DB subnet**에 속한다는 검증, 실제 SG/Route/NACL/EKS CNI/Secret/DB Auth/TLS 및 단일 Writer/Fencing은 별도 Infra+Security 인수 후 실환경 검증 필요. 기존 4개 Osaka NP에 RDS5432 허용 추가 없음, AWS/Argo/Root/기존 values/공통 Chart 불변.

## 2026-10-30 · 서빈님 RDS5432 최소 Egress 요청 — Review JSON만 구현

- **기존 완료 재확인:** Infra 단일 소유 Namespace 생성·Restricted v1.36 PSA 라벨, GitOps Namespace 미등록/Apply·Prune 금지, Backend SA `osaka-backend`/SPC `labbit-db-secret-provider`/CSI `db-dsn` 정적 일치. AWS 실제 적용/Secret mount 검증과 분리.
- **추가 코드:** [`prepare_rds_egress_review.py`](tests/prepare_rds_egress_review.py)가 승인 검토용 **비민감 Infra foundation Output**의 DB subnet CIDR·SG 참조를 검사한 뒤 **Backend→CIDR들:TCP5432**만 허용하는 *내장 후보*를 JSON Envelope 형태로 출력. `REVIEW_ONLY_NOT_APPROVED` / `candidate_apply_authorized=false`; 기존 NetworkPolicy 4종/Argo/활성화 값에는 신규 Egress를 **연결하지 않음**.
- **검증·보류:** `test_rds_egress_review.py` 정상·잘못된 CIDR/SG/Port·CNI mode/Namespace 등 부정 입력·기존 4개 정책 5432 미허용 확인. `ipBlock` subnet 범위의 동일 subnet 다른 IP·SG와 VPC CNI PolicyEndpoint/실제 DB 연결/TLS/Writer 승인 문제는 서빈·주희의 실제 Output/보안 합의 대기. [검토 배경/사용법](networking/README-osaka-security-review.md#2026-10-30-서빈님-후속-인수--rds-tcp5432-최소-egress-검토-후보).

## 2026-10-30 · Infra #38 최신 f4f431f 인수 갱신 (Namespace/CSI/CNI/RDS)

- **진전(정적):** Infra `app_namespace` 선행 Helm Release가 `restricted:v1.36` 라벨 포함 Namespace를 생성하고 `backend_contract.create_namespace=false`로 소유권·생성 순서를 분리. 기존의 무라벨 Namespace 자동생성 위험은 **코드상 해소**. GitOps `namespace-osaka-proposal.yaml`은 비교용이며 **Apply/Prune/Argo 생성 금지**.
- **인수 필드 추가:** `secret_version_contract=AWSCURRENT/raw-postgresql-dsn` (값 관리/마운트 미증명), `network_policy=standard, startup_default_allow=true, runtime_enforcement_proven=false`, `database_access`는 실제 DB subnet/SG/TCP5432 참조 및 `gitops_egress_approved=false`. 테스트 `check_infra_delivery_handoff.py`가 새 출력 필드/누락·잘못된 넓은 CIDR 등 반례를 검증.
- **여전히 HOLD:** 주희 VAP/PSA 실제 Admission·standard 초기 기본 허용 보안 수용·실 CNI L3/L4 Allow-Deny, 진욱 Web Service80→container8080·Backend Recreate, 승인 출력 RDS5432 실제 좁은 egress/DSN 파일/Writer Fencing·G5. **아직 실환경 적용/검증 아님.** [상세 변경/Owner](networking/README-osaka-security-review.md).

## 2026-10-30 Osaka Security Owner 재확인·AWS VPC CNI Service 포트 호환성 재검토

- **담당자 SSOT(10/27 7인 체제):** Security 현재 **이주희**(LBT-40·미완료 Security 인수), Osaka Infra/Data **백서빈**(LBT-57), Osaka Delivery/NetworkPolicy 후보 구현 **박희철**(LBT-59), 기존 공통 Chart 리뷰·Seoul 회귀 **이진욱**(LBT-51). 과거 Security Jira의 오지은 Assignee는 완료 이력이며 현재 실행 호출 대상이 아니다. [상세 Owner/결정·검증 구분](networking/README-osaka-security-review.md#4-2026-10-30-jiraraci-확인-승인구현검증-owner를-구분).
- **신규 사전점검:** AWS 공식 [VPC CNI NetworkPolicy 제한사항](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html)의 Service port / Container port 일치 요구 vs 현재 Web `Service:80 → Pod:8080` 불일치를 탐지. 일반 Kubernetes Service에서는 합법적인 매핑이지만 **Osaka CNI NetworkPolicy 호환성은 NOT VERIFIED**. 진욱/주희와 영향 검토 전 임의 변경하지 않고 `PENDING_CNI_PORT_PARITY`로 명시. Backend 8080→8080 정적 일치.
- **신규 검증기:** [Port parity 검사기](tests/check_vpc_cni_service_port.py) + [8개 회귀](tests/test_vpc_cni_port_parity.py), CI에서 inert·Infra handoff 렌더 양쪽 검토. **최신 HEAD [Helm QA #41012015772](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41012015772) `331 passed + 7 subtests passed`**, [Structure #41012015796](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41012015796) 성공. 로그에서 `PENDING_CNI_PORT_PARITY: web Service:80 != container:8080`가 두 프로필에 대해 명시적으로 표시됨. 별도 Backend 선택형 Recreate는 여전히 `PENDING_CHART`.
- **운영 범위:** 이번 성공은 테스트/Helm/Source 검증 **정적 성공**, 실제 NetworkPolicy 실행/Pod Admission/PSA/VAP 및 G5/G6 성공이 아님. 해당 호환성 HOLD와 Namespace 최초 PSA 부착·VAP 합의·DB/SG/CNI 적용은 **주희(Sec)·서빈(Infra)·진욱(Chart 영향)** 인수 대기. PR Draft/미병합/Replica 0/Argo 미등록 유지.


## 2026-10-30 보안 2차 교차검증 · 최종 CI (기존 상세 감사 유지)

- **추가된 정상·부정 테스트:** 단독 Policy YAML 검사를 넘어 `verify_osaka_security_render.py`로 기존 inert + Infra handoff 후보의 **실제 Helm-rendered Deployment·Service 라벨/포트/0 replicas**를 비교. [Osaka Namespace 후보](networking/namespace-osaka-proposal.yaml)에 Restricted v1.36 enforce/warn/audit 세 모드를 명시하고 downgrade·등록 반례를 추가. 기존 Local·Seoul Namespace / 공통 Chart는 변경하지 않았다.
- **최신 HEAD CI:** [Helm QA #41010397510](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41010397510) `323 passed, 7 subtests passed`, 기본/후보 Helm lint·렌더·NetworkPolicy↔Pod/Service 매칭·VirtualService 검증 성공. [Structure #41010397473](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41010397473) SUCCESS. 대상 코드 커밋 `1a91051b`.
- **재검토 중 실패 보존:** [앞선 실행 #41010056739](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41010056739)은 새 부정 테스트의 `deepcopy` import 누락으로 `314 passed, 1 failed`. 코드 import 보완 후 [#41010146169](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/41010146169) SUCCESS, 이후 Namespace 검사까지 추가하여 최신 323건 SUCCESS. 이 실패는 실제 Osaka Security Deny 테스트 실패/실환경 사고가 아니다.
- **현재 No-Go:** Infra Draft #38 `create_namespace=true`가 최초 Namespace에 PSA Restricted 라벨을 부여한다는 증거는 없고, foundation `backend_namespace`는 별도 입력이라 `labbit` 일치가 필요하다. 기존 팀의 VAP는 조건부/P1 기준으로, Osaka에 채택된 정확한 VAP/Binding·Admisson Deny 근거가 없으므로 **NOT VERIFIED**. VPC CNI `enableNetworkPolicy:true`는 소스 선언이며 신규 Pod 초기 enforcing mode/PolicyEndpoint/Allow-Deny 미검증. Backend→RDS 5432 및 추가 필요한 인프라 egress 미설계. 보안 배포 승인 아님.
- [Osaka 보안 인수 문서 §3](networking/README-osaka-security-review.md)에 Infra 보안 handoff 대조, VAP/Namespace/초기 집행/DB 정책/담당자 협의사항을 명시. 이 제안은 **비배포 Draft, 미병합, 0 replicas, Argo 미등록** 상태 그대로다.

## 2026-10-30 · 서빈 보안 검토 피드백 — Osaka 전용 NetworkPolicy 후보 (비배포)

- [Osaka NetworkPolicy 초안](networking/networkpolicy-osaka-proposal.yaml) 4종을 분리: osaka-backend/web Ingress는 Istio IngressGateway→8080만 허용; Egress는 CoreDNS 53·Istiod 15012만 허용. **Alloy 4318·Prometheus 9090 예외 없음**, Web→Backend 직접 Pod 연결은 허용하지 않는다.
- [보안 인수·No-Go](networking/README-osaka-security-review.md): PSA Restricted v1.36 기준은 유지하고 Osaka Namespace 실제 적용을 Infra/Security에게 확인 요청. VAP는 합의된 별도 정책의 적용 여부·Binding·예외를 Owner가 검증하며 신규/완화하지 않는다(현재 Osaka 적용 **NOT VERIFIED**). Backend→RDS 5432는 승인된 대상·CNI 검증 전 미허용이므로 **현재 정책은 배포 불가**.
- [정적 회귀 테스트](tests/test_osaka_security_contract.py)에서 허용 포트·selector·PSA 참조·Pod Context 및 잘못된 관측 포트/직접 접근 추가를 거부. CI는 오프라인 검증이며 VPC CNI 실측·Admission/DR Gate가 아니다.
- 기존 서울/Local 정책·공통 Chart·Root App·Argo 연결/Replica0·DSN/DNS/AWS는 **변경하지 않음**. 진욱 공통 Chart 관련 Recreate Pending은 별도 유지.


## 2026-10-30 종합 감사 — 현재 검증 범위

- **수정한 결함:** handoff 후보 검사가 Service selector 오류·readiness 누락·중복 Worker env·추가 Job을 `PENDING_CHART`로 수용했다. 기존 inert 렌더 검사를 두 프로파일이 공유하게 하고, 후보에만 Infra-owned Backend SA 미생성·정확한 CSI 1개·Service selector/sidecar·Backend 자원 차이를 허용한다. Env·Probe·권한·추가 리소스/마운트 검사는 동일하게 적용하며 Web 오류까지 확인한 뒤만 exit 3을 반환한다.
- **회귀:** 16개 실제 CLI 반례에서 Backend Recreate 유무 모두 exit 1. 후보 검사 중복 실행을 제거하고 기존 공통 Chart scheduling 회귀도 CI에 포함했다. 로컬 `pytest` **293 PASS + 7 subtests**, 기본/후보 Backend·Web Helm lint/template 및 두 라우팅 검사 PASS. 현재 실제 Chart의 Recreate 렌더는 계속 **PENDING_CHART**, 실제 Kubernetes admission/PodIdentity/CSI/DR Acceptance는 미검증이다. 최신 원격 결과는 [PR #89 checks](https://github.com/ktcloud4-SL/labbit-gitops/pull/89/checks)에서 해당 HEAD로 확인한다.
- **기준선:** GitOps main `a8a21097b5c8c4742570feca5ab26724ccd8b0f8`의 9개 변경을 Draft에 동기화. 공통 Chart는 main과 동일하며 선택형 Recreate 미구현이다. Osaka의 고정 이미지·0 replicas·invalid Origin·Argo 미등록은 그대로다. main 자체를 변경하거나 Delivery를 실행하지 않는다.
- **Infra 인수 재대조:** PR #38 `82b4930`의 Output 선언·SA/SPC·CSI tokenRequests·NodeGroup/Sidecar 자원 계약을 읽었다. 앞선 `8b2e38c` 이후 변경은 DB Owner 회신을 담은 문서 2개로 Output 계약은 동일하다. Backend SA/SPC는 Infra 소유, Web SA는 Delivery 소유. 선언된 service NodeGroup은 Spot/label 기반이고 taint는 없으며, 실제 scheduling·token 주입·KMS/DSN 파일·ALB/TLS 및 승인 Output 인수는 대기다.
- **마감 한계:** LBT-197 Owner 수용·수정 후 180초 idle/PTY/Cleanup, LBT-189 단계 부하, LBT-111 L3/L4 Allow/Deny, Seoul 종료/DB·Snapshot·State/비용은 별도 담당 실증이 필요하다. 이 정적 검증으로 G4/G5/G6·RTO/RPO를 완료 처리하지 않는다.

아래 날짜별 검증 수치와 SHA는 각 당시의 이력이며, 위 감사 및 현재 PR HEAD보다 우선하지 않는다.

## 2026-10-30 · PR38 인수 누락값 거부 보강 (오전 코드 검증)

- **발견한 실제 검사 공백:** 기존 `check_infra_delivery_handoff.py`는 foundation/bootstrap 양쪽에서 `cluster_name`이 모두 빠졌을 때 `None == None`이어서 누락을 놓칠 수 있었다. `resources`·`podAnnotations`가 두 입력에서 모두 누락된 경우도 일치로 처리될 가능성이 있었고, 일부 중첩 필드가 list/string이면 검사 결과 대신 Python 예외가 날 수 있었다.
- **실제 수정:** 두 Root 각각 필수 `cluster_name/namespace/service_account` 비어 있음 거부, workload 리소스 및 sidecar annotation 존재 확인, 비정상 serviceAccount/env/CSI volumeAttributes 자료형은 민감값 출력 없이 mismatch path로 반환. [코드 commit `7e235b5`](https://github.com/ktcloud4-SL/labbit-gitops/commit/7e235b5386fccdf71d51529edca220384c469bc4) / [새 정상·반례 테스트 commit `446a53c`](https://github.com/ktcloud4-SL/labbit-gitops/commit/446a53c5db0f76050cfaafca3d4ebe5a4b900333).
- **동일 HEAD 실증:** [GitHub Actions #40978137655](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40978137655) **pytest 242/242 PASS + Helm lint/render/Control-only guard SUCCESS**, [Structure Lint #40978137555](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40978137555) SUCCESS.
- **경계:** 확인한 것은 고정된 PR #38 선언 형태에 대한 **로컬 계약 데이터의 일관성 검사**. 실제 `terraform output -json` 또는 AWS/K8s/DSN 파일/ALB·Ingress·Writer·Worker 실측이 아니다. 현재 inert values는 계속 의도대로 불일치하고, 이 CI를 Activation/G5 승인으로 해석 금지. 외부 Infra HEAD가 바뀌면 다시 실제 코드를 대조해야 함.

## 2026-10-29 · Infra PR #38 인수 원문 대조 및 CLI 계약 검사 (10/29 원본 대조)

- **원본:** [Infra Draft PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38), HEAD 18af39d. 현재 Infra Output **선언**과 GitOps Draft #89을 비교한 내용은 인수계약 §11 참조. Terraform Mock 27/27, unit24 등은 Infra Owner가 PR에 첨부한 로컬 결과이며 **내가 AWS에서 재현한 결과가 아님**.
- **후속 활성화 차이:** Infra는 Backend osaka-backend ServiceAccount와 labbit-db-secret-provider SPC를 Terraform Helm으로 소유. 별도 활성화 PR은 Backend create:false, SPC·CSI의 db-dsn 파일 마운트, node-role=service/sidecar injection, Backend 1000m/384Mi/512Mi·Recreate, Web node selector, 승인된 ALB→Gateway/Argo/Origin·Image 정합을 검증해야 한다. 현재 이 저장소의 replica0/create:true/CSI empty/selector empty/invalid Origin/Argo sentinel은 **의도된 미배포 상태이므로 직접 변경하지 않음**.
- **새 오프라인 CLI:** tests/check_infra_delivery_handoff.py는 승인된 담당자가 제공한 **비민감 foundation/bootstrap delivery_handoff JSON**과 미래 Backend/Web YAML의 SA 소유권·CSI 경로·Sidecar/Capacity/Recreate/역할/아직 비활성인 ALB·DNS·Argo 계약을 비교한다. 예시: python tests/check_infra_delivery_handoff.py --foundation sanitized-foundation.json --bootstrap sanitized-bootstrap.json --backend proposed-backend.yaml --web proposed-web.yaml
- **판정 의미:** 현재 GitOps inert Draft values를 전달하면 **의도대로 MISMATCH**. 미래 합성 프로파일이 일치해도 CONTRACT_MATCH_NOT_DEPLOY_APPROVED, activation_authorized:false, aws_verified:false, g5_pass:false만 반환한다. 실제 Terraform state·원문 Secrets·credential·민감 전체 Outputs는 인수자료나 커밋에 포함 금지.
- **회귀 검증:** tests/test_infra_pr38_handoff.py는 Infra PR #38 소스 형태를 고정한 **합성 fixture**, 현재 Draft의 의도된 불일치, SA/CSI/Node/Strategy/Worker/Argo·DNS 오류 거부 및 CLI 종료코드를 검사. Infra #38 HEAD가 바뀌면 이 스냅샷을 수동 재감사해야 하고, 다른 레포 PR을 CI에서 실시간 검증한 것은 아니다. 진욱님 공통 Chart Recreate 구현·Seoul 회귀와 실 AWS SA/Secret/ALB/Pod/Writer Fencing은 별도 Owner 승인·검증 대상.
### 10/30 선택형 Backend Recreate · Web 기본 Strategy 보존

- 진욱님 공통 Chart의 향후 `deploymentStrategy` 구현은 **Backend만 선택형 `Recreate`**, Web은 현재 Kubernetes 기본 `RollingUpdate` 또는 명시한 `RollingUpdate`이어야 한다. [검증기 `8c1738b`](https://github.com/ktcloud4-SL/labbit-gitops/commit/8c1738b91c58bfa4eaeb4780a93d3d1513989e07)에 **Web `spec.strategy=Recreate` 거부 검사**를 추가했고, [실제 CLI 3개 테스트 `6311921`](https://github.com/ktcloud4-SL/labbit-gitops/commit/6311921671b9ab509beb39ccb77dc8b2785b5664)로 Backend 미지원/구현된 경우 모두 Web의 예상 밖 Recreate는 **실패**로 처리, Web RollingUpdate + Backend Recreate는 별개 정적 성공 처리한다.
- [동일 HEAD QA #40984277334](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40984277334) **pytest 271/271 PASS + 기본/후보 Helm render 성공**; [Structure #40984277255](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40984277255) 성공. **Recreate는 아직 공통 Chart에 없음 → 현재 상태는 PENDING_CHART**, 진욱님 Chart/Seoul 실배포 회귀 및 승인 후에만 완결. 후보 Replica0·Argo 미등록/G5 미승인 유지.

### 10/30 추가: Recreate PENDING과 실제 오류의 종료코드 구분 (재검토·보강)

- **결함 가능성 및 보완:** 기존 CI는 strict 렌더 검사가 실패하면 로그의 `PENDING_CHART` 문자열을 grep해 대기로 분류했다. 로그에 같은 문자열이 섞인 *다른* 오류를 잘못 대기로 처리할 가능성을 줄이도록 종료코드 계약을 도입했다. 검증기는 Backend와 Web 모두 통과한 경우에만 missing strategy를 **종료코드 3**(`PENDING_CHART`)으로 보고하고, 다른 manifest 오류는 **1**로 실패, 정확한 `spec.strategy={type: Recreate}`는 **0**으로 반환한다. 이는 G5 GO가 아니다.
- **실제 코드:** [Verifier `79a6683`](https://github.com/ktcloud4-SL/labbit-gitops/commit/79a6683701378b45317629271d6e27282e6de38e) → [CI 종료코드 분류 `1bb72e7`](https://github.com/ktcloud4-SL/labbit-gitops/commit/1bb72e78b4aed54548aee6798530060e291a2868) → [합성 렌더/실제 CLI 회귀 `7df36df`](https://github.com/ktcloud4-SL/labbit-gitops/commit/7df36df6186354b235fbc8a0d2477dec7af1ceb4). Backend Recreate 미지원 + Web NodeSelector/CSI SPC 오류 동시 주입도 **대기 아닌 실패**를 검증한다.
- **CI 결과:** [오프라인 QA #40983862575](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40983862575) **pytest 268/268 PASS**, 후보 Helm lint/template·실제 manifesto assert 성공, strict Gate의 **PENDING_CHART 실제 로그** 확인. [Structure #40983862719](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40983862719) 성공. AWS/Pod/DB/DNS/Argo·실 Writer/Worker Fencing 검증 없음.
- **변경 경계:** 공통 Chart/Seoul 또는 기존 Argo valueFiles·Replica0·Infra Draft #38·운영환경은 미수정. 최종 Chart 인수 때는 pending을 단순 억제하지 말고 진욱님의 opt-in Helm 변경과 Seoul 기본 전략 회귀/승인 여부를 별도 확인한다.

### 10/30 Recreate strict-mode 연동 계약 — 진욱 Chart 변경 전부터 명시적으로 차단

- [`verify_handoff_candidate_render.py`](./tests/verify_handoff_candidate_render.py)의 기본 모드는 별도 후보 Helm Deployment를 검증하되 `spec.strategy` 누락을 **PENDING_CHART**로 구분한다. 새 `--require-recreate` 선택 모드는 **실제 렌더의 `spec.strategy: {type: Recreate}`가 없으면 종료코드 실패**. 이는 승인된 Chart 변경을 인수한 뒤 실행하는 필수 후보 검증이며 현재 Chart에서는 실패가 **예상 결과**.
- 실제 검증 명령(Helm이 로컬에 설치된 경우):
  `helm template osaka-backend charts/common-app --namespace labbit --values environments/aws-osaka/proposals/LBT-59-osaka-delivery/handoff-candidates/backend-handoff-values.yaml > /tmp/lbt59-candidate-backend.yaml`
  `helm template osaka-web charts/common-app --namespace labbit --values environments/aws-osaka/proposals/LBT-59-osaka-delivery/handoff-candidates/web-handoff-values.yaml > /tmp/lbt59-candidate-web.yaml`
  `python environments/aws-osaka/proposals/LBT-59-osaka-delivery/tests/verify_handoff_candidate_render.py /tmp/lbt59-candidate-backend.yaml /tmp/lbt59-candidate-web.yaml --require-recreate`
- [QA #40982921017](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40982921017) **262/262 pytest PASS**, 신규 strict-mode 상태 검사 **PENDING_CHART** 로그 확인; [Structure #40982920918](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40982920918) SUCCESS. Pending을 무작정 PASS로 처리하지 않고, 그 외 CLI 오류는 CI FAIL로 만든다. 이후 진욱님 Chart PR 반영 시 strict-mode에서 `RECREATE_RENDERED_STATIC_ONLY` 출력 확인 및 **Seoul 기본 전략/기존 배포 회귀**를 별도 통과해야 한다.
- **EKS Pod Identity/CSI 실제 인수 체크(실증 대기):** Infra Bootstrap `osaka-backend` SA·Pod Identity association, CSI Driver/ASCP가 해당 노드에서 Running이고 tokenRequests/pods.eks.amazonaws.com 지원, SPC `usePodIdentity: "true"`, DB Secret ARN alias `db-dsn`가 올바른 파일 형식으로 마운트되는지, Secret/Key 권한·Pod 읽기 권한·회전/복구를 *비밀값 노출 없이* 확인한다. EKS Pod Identity 토큰은 별도 injection 경로를 사용하므로 `automountServiceAccountToken:false` 상태에서 실제 인증이 되는지는 실환경 Acceptance에서 확인한다. [AWS ASCP 원문](https://github.com/aws/secrets-store-csi-driver-provider-aws/blob/main/README.md) · [AWS EKS identity best practice](https://docs.aws.amazon.com/eks/latest/best-practices/identity-and-access-management.html). Terraform Output 실제 인수/Writer·Worker·Provider Fencing/Origin·TLS·Route/G5 승인 전에는 Replica0 유지한다.

## 2026-10-30 · Infra PR38 비배포 후보 실제 Helm 렌더 (서빈 요청 / Sprint03 준비)

**Source of contract:** [Infra Draft PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38), 확인된 head `8b2e38c38b14d56b2f3352efb7802b0c296ca516` (`capacity/workloads.json`, foundation/bootstrap `delivery_handoff`, Backend SA/SPC 선언). Output은 **Terraform 소스에 선언**된 것이며 `terraform apply/output`에서 취득한 실제 인프라 값이 아닙니다.

| 결과 | 별도 후보 파일과 의도 | 아직 필요한 승인/실측 |
| --- | --- | --- |
| **READY: Backend SA owner** | [handoff-candidates/backend-handoff-values.yaml](./handoff-candidates/backend-handoff-values.yaml) `serviceAccount.create:false,name:osaka-backend`. Helm 실제 render는 Infra 소유 Backend SA **중복 리소스 생성하지 않음** | Infra Bootstrap의 실제 SA/Pod Identity 연결 존재, Owner/deletion 경계와 CSI 인증 확인 |
| **READY: CSI filename contract** | Backend `secretFileMounts` CSI `secrets-store.csi.k8s.io`, `labbit-db-secret-provider`, mount `/var/secrets/labbit`, file alias `db-dsn`, `LABBIT_DATABASE_DSN_FILE` 일치 | 실제 Secret 원문 DSN 형식/권한·Rotation·CSI/ASCP/Pod Identity, Readiness/DNS/KMS 보호 실증 |
| **READY: Scheduler/Sidecar/resources** | Backend·[Web 후보](./handoff-candidates/web-handoff-values.yaml) `nodeSelector labbit.io/node-role:service`, Sidecar inject+proxy resources, Backend request CPU1000m/memory384Mi/limit512Mi; Web resource는 Infra 계약 그대로 | 실제 Spot node label/taint/Pod allocatable·Proxy 리소스, AWS cluster 안정성·Node peak 예비 용량 |
| **PENDING CHART: Recreate** | Backend 후보 `deploymentStrategy.type: Recreate` **의도값만 반영**; 현재 공통 `charts/common-app/templates/deployment.yaml`은 strategy를 렌더하지 않음. CI가 `PENDING: ...`라고 표시 | **진욱님 공통 Chart 선택형 지원 PR + 서울 기본 RollingUpdate 회귀** 후 최신 Helm 렌더에서 `spec.strategy.type == Recreate` 확인 |
| **PENDING ACTUAL OUTPUT** | `replicaCount:0` 유지, `LABBIT_RUNTIME_ROLES=api,realtime` (Worker OFF), 기존 미승인 이미지와 `.invalid` Origin 유지. Argo `valueFiles`는 **기존 `values/*-values.yaml`**만 참조 | 실제 EKS/Region·Pod Identity/SA·DB/Replica·KMS/Secret·ALB ACM/WAF·Istio Gateway CRD·TLS/Origin·approved image tag/revision/Argo Cluster·Fencing/Single Writer·G5 운영 승인 |

**렌더 방식:** [GitHub Actions QA](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40981600418)는 별도 후보를 `helm lint` 및 `helm template` 하며 [`verify_handoff_candidate_render.py`](./tests/verify_handoff_candidate_render.py)로 Backend ServiceAccount 미생성, CSI Volume/Mount, Pod Annotation·NodeSelector, resources, Worker OFF 및 `replicaCount:0`를 실제 출력 기준으로 확인한다. 후보는 Root/App 등록과 분리되어 실제 Pod·ArgoSync를 발생시키지 않음. 동일 HEAD [QA #40981600418](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40981600418) **254/254 pytest PASS + Helm 후보 렌더 성공 / Recreate PENDING**, [Structure #40981600395](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40981600395) PASS. **각 CI는 해당 커밋의 성공 기록**이며 후속 commit은 새로운 HEAD CI로 다시 확인해야 함.

**다음 인수 절차:** 진욱님 Recreate 공통 Chart 변경을 실제 GitHub PR로 받으면 서울 기본 Strategy 회귀 → Candidate Backend `spec.strategy` 렌더 확인 → 별도 승인된 Activation 변경 PR에서만 실제 Output 바인딩/replica·Origin·Image·Argo Root/Sync/Worker/Route53 작업 논의. 조건이 미충족이면 Draft 비배포 유지. **Infra PR #38·GitOps PR #89 Merge/Apply/Sync 승인으로 해석 금지**.

> **NOT DEPLOYABLE — DRAFT / REVIEW ONLY**. This proposal lives under `environments/aws-osaka/proposals/` to comply with the repository's five top-level directories. It is **not** under the active `apps/aws-seoul` Root-App, and there is no registered `apps/aws-osaka` Root-App. Never register, sync, or promote it to active manifests before separate G5 authorization.

## 2026-10-29 오후 · S2 Control-only 14개 요청 매트릭스 (현재 QA 기준)

- **팀장 10/29 요청 반영:** Standby Public API/WSS는 **GitOps/Ingress 경로 제한**부터 확인하고, Backend/DB·old Worker/Provider·Connector 기수락 Operation Fencing은 별도 Owner 검증. S2 비배포 `virtualservice-control-only-proposal.yaml`은 정확한 GET `/connector/v1/control`만 Backend로 라우팅하고, 그 외 메서드·API·Terminal Data WSS·Realtime·Web 요청을 503으로 차단하도록 선언.
- **새 코드 검증:** `tests/test_control_only_virtualservice.py`에 요청 Method/Path별 14개 회귀 사례 추가 ([commit `1619809`](https://github.com/ktcloud4-SL/labbit-gitops/commit/161980952f5cefe45588f84f585b272972d0b5eb)). [동일 HEAD Helm/정적 CI #40842657433](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40842657433) **pytest 208/208 PASS**, Helm/render/route validator PASS; [Structure #40842657370](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40842657370) SUCCESS.
- **중요한 한계:** 이 요청 매트릭스는 로컬에서 YAML HTTP match를 해석하는 작은 모형이며 실제 Envoy/ALB, WSS Upgrade 인증, Control Message 권한, 내부 Pod-to-Pod 통신, Backend API Mutation, DB/Provider Single Writer를 검증하지 **않음**. 실제 G5 전에 approved route/Origin/TLS/직접 우회 경로와 Backend Phase/Fencing 음성 시험 필요. 서빈님 LBT-57 원격 Draft와 진욱님 Recreate Chart 변경 미수령, PR #89은 **Draft/0 Replica/Root 미등록**으로 미배포 유지.
- **G4 최신 별도 실측:** [LBT-197 #10924](https://samsunglions.atlassian.net/browse/LBT-197?focusedCommentId=10924) 강사 READY·Terminal 첫 attach·Cleanup PASS와 60초 idle WSS hold FAIL의 PARTIAL 결과는 **아래 오전 LBT-191 BootTimeout 이력과 다른 시각**이다. G4 전체 PASS 및 G5/G6 Drill은 미실행.

## 2026-10-29 · D-24 전략 확정 및 G4 신규 실측 (오전 기록 · 이후 결과는 위 최신 절 참고)

- **공식 전략 업데이트:** [D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)의 본문이 **Osaka Warm Standby 확정**으로 정합화됐음을 확인했습니다. 아래 10/28의 D-24 '미확정' 표기는 **과거 기록**입니다. 이제 차단되는 것은 전략 선택 자체가 아니라 **평시 최소 자원 규격·비용, LBT-57 Infra/Data 실행 출력, Backend 실제 Fencing/Reconciliation-only, G5 유료 실행/GO 승인**입니다.
- **Warm Standby 의미:** D-24의 Warm Standby는 승인된 **최소 서비스 경로를 상시 유지하는 용량**이므로, 이 PR의 `replicaCount: 0` / Argo Root 미등록 / invalid Origin / CSI 없음은 **현재 Warm Standby가 가동 중이라는 증거가 아닙니다.** 안전한 비배포 초안일 뿐이며 승인을 받았다고 해서 이 파일의 Replica만 올려서는 안 됩니다.
- **실제 Seoul 신규 시험:** [LBT-191 #10897](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10897)의 10/29 09:15~09:31 공식 2-VM 시험에서 **학생 READY·다른 VM Provision 중 Terminal 201(690.83ms), 재연결·종료, 10개 추적 자원 exact-ID Cleanup 잔여 0 PASS**. 강사 VM은 **`ERR_VM_BOOT_TIMEOUT`**, 강사 Terminal 미검증, 전체 G4·G5·WSS 부하 GO 미확정. [이전 LBT-191 #10893](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10893)의 유효 세션/READY VM 0은 시험 이전 시점 상태입니다. 이 시험 뒤 SaaS/Provider 신규 활동 없음과 별개로 **이 시험을 DR Failover/RTO/RPO 증거로 재분류하지 않습니다.**
- **구현 인수 계약 초안:** [Warm Standby Phase/Backend Fencing 책임 분리](handoff/warm-standby-phase-contract-20261029.md)에 앱의 `/connector/v1/control` Upgrade·인증, `SendOperationCommand` vs `SendReconcileRequest`, Worker/DB 단계와 실제 승인/관측 조건을 Owner별로 연결했습니다. 이는 정식 승인 정책이 아니라 리뷰 입력입니다.
- **WSS Header 경계:** Backend [Control Handler](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/connectorwss/handler.go)는 WebSocket Upgrade 여부와 Connector 인증을 별도로 확인합니다. 현재 별도 Control-only VirtualService는 **GET + exact URI만 매칭**하는 정적 경로 제한이며, 일반 GET도 Backend까지 도달 가능하나 Backend가 비-Upgrade 요청을 거부하도록 구현되어 있습니다. Header-only routing이나 WSS 101만으로 승인·Fencing·Mutation 차단을 입증하지 않으며, ALB/Gateway/Authenticator 실제 WSS 테스트는 실행 승인 후 필수입니다.

## Verified baseline
- **Historical snapshot (after PR #88):** Seoul GitOps commit `9bf005e51d7e957b70ca82ea34496a193ddc5202` had Backend **1 replica**, `api,realtime,worker`; web **2 replicas**. App SHA `aaa99d80c434910357007882bdbc614de8f1109d` and web tag `sha-5a8dd06`. Image tags below remain **snapshot references**, not DR golden-release approval.
- **New Seoul source drift (2026-10-28):** [GitOps PR #92](https://github.com/ktcloud4-SL/labbit-gitops/pull/92), merged on `main` at `ffea38977070e968735082d31246148fec1cc6be`, introduced Seoul Backend `api,realtime,worker,preview`, three `LABBIT_PREVIEW_*` env vars, an additional `*.preview.jinnythecloud.cloud` ALB Ingress host and Preview VirtualService. These are **source manifests only**, not proof of successful live Preview. Osaka remains *without* `worker` and `preview`, stays Replica 0, and does not inherit Seoul wildcard DNS/route.
- With updated Connector / 2 Backend pods, 10/27 G4 test had **READY 2/2** but Terminal `connector_unavailable/not_connected` due to process-local WSS ownership. After 1-pod change, a separate 17:02 Provision attempt ended `ERR_INFRA_OPENSTACK`; Terminal was **not retested**. Connector CIDR reservation pool was 4/4 used; do not infer it is the sole error cause.
- **10/28 Infra-owner confirmation:** latest feedback-reflected architecture selects **Warm Standby**. D-24/AWS Gate still show earlier undecided text; their owners should reconcile the official Decision record. This does NOT authorize G5 or deployable changes. LBT-55 G4 remains IN PROGRESS.

## Draft structure
- `argocd/*-application.yaml`: unique application names `osaka-backend` / `osaka-web`, no `syncPolicy` or prune/finalizer; revision and destination are **unresolved sentinels** that must never be replaced without approval. They refer to the **existing** `environments/aws-osaka/proposals/LBT-59-osaka-delivery/values/*-values.yaml` files in this Draft branch. Future activation must use a separately reviewed `environments/aws-osaka/apps/` layout, not silently inherit these sentinels.
- `values/*-values.yaml`: `replicaCount: 0`, no Osaka secrets/CSI, no live DNS binding. Backend Origin uses intentionally invalid `.invalid` host. Thus **do not scale up**. Image tags are source snapshot references; see the later 10/28 Seoul Backend update below. They are NOT approved DR release tags.
- The existing Helm chart binds Service/Selectors to `.Release.Name`. No `helm.releaseName` override: Argo instance/service names may differ from Seoul `backend/web`. Validate rendered Service Names, Selector labels and Osaka VirtualService after the actual Argo topology is chosen.

## Standby roles vs DR recovery activation (LBT-59)

**Backend source verification:** [app.go](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/app/app.go) parses `LABBIT_RUNTIME_ROLES`. When `worker` is present, it constructs a Provision Executor through the co-located Connector Router. This is not a cloud-region Fencing mechanism.

| Phase | Draft roles / replicas | What is actually permitted |
| --- | --- | --- |
| Current unregistered proposal | `api,realtime` / **0 replicas** | No pods, no background Worker; Argo cluster and revision unresolved. **NOT deployable.** |
| Future Warm Standby (design only) | Worker remains **absent** until explicit approval | Only approved internal DB/Schema/Replica/Pod health. **Normal user business API/WSS and Provider mutations remain blocked**; `api,realtime` roles and read-only RDS do not themselves enforce this. Backend blocking is still unimplemented. |
| Operator-approved Failover (not implemented here) | Worker remains OFF during promotion and Reconciliation-only; normal Worker only after explicit approval | Verify single Writer, accepted/in-flight Provider work and recovery-only Connector Control separately; **normal user API/WSS and new mutations stay HOLD even after DNS cutover**. Backend traffic-block and Reconciliation-only path are not implemented in this PR. |
| Failback (not implemented here) | Freeze Osaka API/Worker and already accepted Connector operations before reverse consistency gate | Require frozen WAL/ledger/schema and Seoul Promote evidence; DNS recovery is not permission to reopen normal API/WSS or new mutations until approved reconciliation and safety verification. |

**CI controls:** current proposal values must use `api,realtime` exactly, and actual rendered backend container must not include `worker`. Negative fixture with `api,realtime,worker` is rejected. These tests safeguard the **proposal** only; they do not implement distributed fencing or guarantee client API writes are disabled.

## Draft QA 2026-10-27 — valueFiles 경로 보정

- 초기 Application YAML은 아직 존재하지 않는 `environments/aws-osaka/apps/*-values.yaml`을 가리켰음. 실제 적용이 불가능한 것은 의도된 제한이지만, 리뷰 대상 파일 자체를 Helm이 읽지 못하는 결함이므로 정정함.
- 현재 Argo source `charts/common-app`의 `helm.valueFiles` 상대 경로를 실제 브랜치의 `../../environments/aws-osaka/proposals/LBT-59-osaka-delivery/values/{backend,web}-values.yaml`로 변경. Argo CD 공식 [Helm Values Files](https://argo-cd.readthedocs.io/en/latest/user-guide/helm/)에서는 같은 Git repository 내 chart 외부 상대경로 지정이 지원됨. **실제 Helm lint/template + manifest guard는 GitHub Actions에서 PASS**. 다만 Argo CD API에 해당 Application을 등록하거나 Argo의 manifest generation / cluster target을 검증하지는 않았음.
- **최신 HEAD 총 71개 pytest PASS** (이전 60 + CI 트리거·의존성 검증 11), `helm lint` Backend/Web 0 errors, `helm template` 실제 Deployment/Service/ServiceAccount 렌더 검사 PASS. CI 최신 성공 결과는 PR #89 Checks를 참조. **실제 클러스터/Argo·G5/G6 운영 실증은 미실행**. 이는 클러스터 미사용 오프라인 QA이며 G5/G6 운영 PASS가 아니다.
- 절대로 이 proposal Argo Application을 운영에서 직접 생성하지 말 것. replicas=0, invalid Origin, no DB CSI, unset cluster/revision, no automated/prune/finalizer는 유지. PR은 계속 Draft.


### ServiceAccount 충돌 완화

- 기존 proposal의 `serviceAccount.name: backend/web`은 동일 Kubernetes namespace를 쓰는 선택지에서 서울 ServiceAccount와 이름이 겹칠 수 있음.
- **별도 Osaka 검토용 이름 `osaka-backend` / `osaka-web`을 제안**하여 리소스 충돌을 방지하되, 정식 운영 설정에서 이 이름을 유지할지는 **서빈님 Pod Identity/CSI association 설계와 맞춰 결정**. 아직 IAM/SA 생성·권한 승인 없음.
- 로컬 회귀 테스트에는 두 이름 충돌 검사가 포함됨. 이 수정에도 replicas=0, Argo cluster/revision 미확정, 직접 Root 경로 밖 배치 등 비배포 정책은 유지.

## Seoul → Osaka configuration drift contract (offline QA)

- `tests/test_seoul_baseline_contract.py` compares current `environments/aws-seoul/apps/{backend,web}-values.yaml` with this PR's proposal values, **blocking unreviewed drift** in image tags, HTTP/metrics probe ports, service ports, runtime role/environment variables, resource requests/limits, Pod security context and pull secrets.
- Known and **deliberately excluded** proposal differences: `replicaCount=0`, undecided `nodeSelector/affinity`, `osaka-*` ServiceAccount, Backend `metrics.enabled=false` and missing Seoul-specific `OTEL_*` env, absent Osaka DB CSI mount, invalid `.invalid` public origin. **These are incomplete features, not approved DR deployment defaults.**
- **Before G5**, owner must configure Osaka observability/trace receiver, read-only-or-fenced standby Worker/Provider behavior, Pod Identity/CSI and DB URI, region-specific scheduling/Ingress/TLS/DNS, approve release SHA and test real Connector Terminal readiness. Copying Seoul Alloy/S3/Secrets endpoints without review is prohibited.
- The inactive-Root check now scans the **real repository's** `bootstrap/` and `apps/` manifests rather than only checking nested proposal folders. It will fail if this proposal is unexpectedly wired into an active root. When reviewing against a newer Seoul `main` baseline, update/rebase and rerun the checks; an old successful run is not a guarantee against later production changes.

## Additional fail-closed network/IAM render checks

- Earlier CI only checked `Service.type=ClusterIP` and ignored **`Service.spec.externalIPs`**, which can still direct externally routed traffic to the Service. The actual offline Render Guard now rejects any nonempty `externalIPs`.
- Also rejects **container `hostPort`**, unapproved Service/Deployment/ServiceAccount annotations (notably `eks.amazonaws.com/role-arn` and ExternalDNS hostname annotation), Pod annotations, out-of-scope namespace, `hostPID`/`hostIPC`, and unexpected Service/container port mappings.
- New negative fixtures cover each of these bypass paths. They only assert the **draft** stays inert. An authorized Osaka implementation will need separately reviewed IAM/Pod Identity annotations and service exposure/ingress rules.
- [GitHub Actions run #40495407493](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40495407493) **SUCCESS**: 60/60 pytest, Backend/Web `helm lint` 0 errors, `helm template` + rendered manifests validation PASS. This is NOT a Kubernetes API-server dry-run, Argo CD Sync, IAM policy evaluation, or DR test.
## CI dependency coverage and revalidation rule

- **Reason:** previously the PR-only workflow path filter watched only the proposal and workflow YAML. A change to the shared Helm chart or Seoul baseline values in the same PR could bypass tests that depend on those inputs.
- The PR workflow now watches `charts/common-app/**`, both `environments/aws-seoul/apps/{backend,web}-values.yaml`, `bootstrap/**`, `apps/**`, `environments/aws-osaka/**`, the proposal tree and its own YAML. This increases CI coverage **when those files change in the PR**.
- The active-manifest link detector now scans both `*.yaml` and `*.yml` in the real `bootstrap/` and `apps/` roots.
- `tests/test_ci_triggers.py` ensures required paths, read-only permissions, PR-only trigger, offline Helm steps and absence of cloud credentials/deployment commands stay enforced.
- **Important limitation:** A separate merge into the default branch does not guarantee automatic reruns on an already-open PR. Before review/merge or conversion to deployable artifacts, **synchronize with latest `main`, compare the reviewed source SHA, and verify PR HEAD checks again**. This workflow is still a **draft-proposal CI, not required production DR gate**.
- [Latest validated run #40496452699](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40496452699): **71/71 pytest PASS**; Helm Lint Backend/Web 0 errors, Helm Template + rendered Deployment/Service/SA guard PASS. No AWS/EKS/Argo Sync/G5/G6 executed.
## 2026-10-27 · Render Guard 추가 보강 (89건)

- **새로 확인한 범위 공백:** 공통 Helm Chart는 `extraEnv`를 지원하고, 이전 Render Guard는 `env`를 dictionary로 변환하여 마지막 `LABBIT_RUNTIME_ROLES` 값만 검사했다. 중복 환경변수나 `envFrom`, 실행 `command/args` override는 불분명하거나 위험한 런타임 구성인데도 통과할 수 있었다. 이는 **검사기의 누락**이지 실제 운영 취약점이 발생했다는 증거가 아니다.
- **보완:** Backend의 승인되지 않은 환경변수·중복 이름·`valueFrom`·`envFrom`을 차단하고, Web에는 임의 환경변수를 허용하지 않는다. 컨테이너 실행 명령/인자 재정의, Linux 추가 capability, `runAsUser/runAsGroup`, Pod `runAsNonRoot/seccompProfile` 임의 변경도 거부한다. 이 값은 **배포 가능한 운영 정책이 아니라 현재 비배포 Draft의 고정 기준**이다.
- **검증:** 새 음성/양성 Fixture 18건 포함, 기존 71 → **89/89 pytest PASS**. [Actions #40513206210](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40513206210)에서 Backend/Web Helm Lint·Template·렌더 manifest guard 모두 SUCCESS.
- **활성화 판단:** 아직 Replica 0, Worker 없음, invalid Origin, 승인된 Osaka Argo target/DB CSI/IAM 미확정. 실제 Region DR/G5/G6 실행·Fencing·RTO/RPO는 **미실행**. 팀 승인 후 새로운 배포 구현과 별도 검증이 필요하다.

## 2026-10-27 · Argo Application 경로와 실제 Helm CI 정합성 검증

- **확인한 빈틈:** 이전 CI는 Proposal의 values 경로를 직접 Helm에 전달하여 렌더했으므로, 같은 PR의 `argocd/*-application.yaml`에서 `spec.source.path/helm.valueFiles`가 잘못 바뀌더라도 Helm 명령 자체는 다른 값을 사용할 수 있었다. `test_proposal.py`의 경로 확인은 있었지만 CI의 *실제 렌더 입력*은 Argo 선언에서 파생되지 않았다.
- **수정 범위:** PR-only [Workflow](https://github.com/ktcloud4-SL/labbit-gitops/blob/feat/LBT-59-osaka-delivery-proposal/.github/workflows/lbt59-osaka-render-qa.yml)의 Bash/Python Read-only 단계가 Argo Application 2개 YAML을 읽어 `source.path`, `helm.valueFiles`를 실제 Git 경로로 해석한다. 확인할 사항은 chart=`charts/common-app`, values=`environments/aws-osaka/proposals/LBT-59-osaka-delivery/values/{backend,web}-values.yaml`, 현재 승인 전 targetRevision/cluster sentinel 유지다. 이후 **해석된 chart/values를 그대로** `helm lint`와 `helm template`에 사용한다. `test_ci_triggers.py`는 이 계약과 무배포 명령을 회귀 검사한다.
- **검증:** [PR HEAD Actions #40515554053](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40515554053) `pytest 89/89 PASS`; Backend/Web Lint 0 failed + Template/Render Guard PASS. Test 수 증가는 없지만 **CI 검증 입력이 실제 Argo 선언과 일치하도록 개선**했다.
- **범위의 경계:** 이것은 Argo Application 구조를 읽는 오프라인 Helm 검증일 뿐, Argo CD server-side manifest generation, Repository auth, EKS IAM/CSI/Ingress, DR 실측은 수행하지 않았다. Replica 0, invalid Origin, 승인 전 Cluster/Git SHA sentinel과 Draft 상태는 유지한다.

## 추가 교차 감사 · Release Security Scan / Argo Bootstrap (2026-10-27)

> **비배포 Draft에 적용할 '승인 전 확인사항'일 뿐, G5 Entry 자체를 이 PR에서 확정하지 않는다.**

- **Upstream 보안 스캔과 Helm QA를 구별:** 당시 Draft가 참조했던 Backend 이미지 스냅샷 `sha-aaa99d8`은 `labbit-app` 커밋 `aaa99d80c434910357007882bdbc614de8f1109d`을 가리킨다. 같은 커밋의 [Security Scan #40459389763](https://github.com/ktcloud4-SL/labbit-app/actions/runs/40459389763)은 Trivy/Hadolint PASS, **Gitleaks FAIL**. 스캔 로그의 809개 탐지는 대부분 증거 폴더(804건)로, **실제 비밀 유출 809건으로 확정된 것이 아니다**. 그러나 원인 분류/비밀정보 교체 필요 여부가 확인되기 전까지 이미지를 **G5 승인 완료 릴리스로 격상하지 않는다**. CI 89/89 PASS는 LBT-59의 오프라인 *렌더 설정*만 검증한다. [Jira LBT-33 후속 댓글 #10817](https://samsunglions.atlassian.net/browse/LBT-33?focusedCommentId=10817)에 민감값 없는 분석과 담당 검토 요청 기록.
- **Argo 관리 주체 미확정:** [Infra PR #27](https://github.com/ktcloud4-SL/labbit-infra/pull/27)은 서울 EKS Terraform `helm_release.argocd` 설치·gitops 노드 배치를 제안한 **미병합** 변경이다. 이미 수동 설치된 Argo CD 리소스와 Terraform 리소스 소유권 충돌 가능성을 PR 자체가 명시한다. 이 작업은 `Seoul 02-cluster`에 관한 것이며 **Osaka Argo bootstrap이 구현/승인됐다는 뜻이 아니다**. G5 전 진욱·서빈 Infra Owner가 기존/신규 Argo 설치, State/Helm Release 소유권, Root App 및 각 target Cluster를 구체적으로 결정해야 한다.
- **후속 판단:** G4 기준선 → 실제 배포할 digest/상위 CI 보안결과 검토 → Osaka Argo 설치/관리/대상 합의 → 별도 승인된 활성화 PR + 환경 실증. 이번 문서 변경은 코드 배포나 AWS 접속을 수행하지 않는다.

## 2026-10-27 · 렌더된 Health Probe 보호 (97개 테스트)

- **실제 검사 공백:** 기존 `test_seoul_baseline_contract.py`는 values의 Probe 설정이 Seoul과 같은지 비교했지만, `verify_helm_render.py`는 **Helm이 최종 Deployment에 liveness/readiness HTTP Probe를 출력했는지** 검증하지 않았다. 공통 Chart의 템플릿이 실수로 Probe 블록을 누락하면 이전 Render Guard에서는 PASS할 수 있었다.
- **보완:** 실제 Helm Manifest에서 Backend liveness `/livez:9090` (지연 10초·주기 10초), readiness `/readyz:9090` (지연 5초·주기 5초), Web liveness `/healthz:8080` (지연 5초·주기 10초), readiness `/healthz:8080` (지연 3초·주기 5초)를 **정확히 일치 비교**한다. 값 임의 변경은 이 비배포 초안에서 Fail-Closed.
- **시험:** Backend/Web 각각 Probe 누락 2종과 Path/Port 변조 2종, 총 **8개 부정 회귀 테스트 추가**. [GitOps PR #89 HEAD Actions #40525227727](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40525227727) **97/97 pytest PASS**, Backend/Web Helm Lint·Template·Rendered Guard SUCCESS. 이전 89개 통과는 변경 전 HEAD의 이력이다.
- **범위 제한:** Pod replica 0이고 실제 애플리케이션 기동·Probe endpoint 응답·Osaka Argo/EKS/DB/TLS/DNS/WSS/DR G5/G6 **미검증**. 장애 복구 RTO/RPO 성공 근거로 쓰지 않는다.

## 2026-10-28 · Registry Pull·Placement·Resource 렌더 보호 (113개 테스트)

- **실제 차이:** 기존 values 비교는 `imagePullSecrets: ghcr-secret`, `image.pullPolicy: IfNotPresent`, 요청량·메모리 제한, 승인 전 node/affinity/toleration 설정을 검토했지만, Helm Chart 수정 후 **실제 Deployment/Pod 최종 렌더링에서 그 값이 누락·변경되는 경우**는 Render Guard가 직접 거부하지 않았다.
- **보완:** 승인 전 Snapshot Pod에서 `imagePullSecrets=[{"name":"ghcr-secret"}]`만 허용, `imagePullPolicy=IfNotPresent` 확인, Backend Requests(cpu 100m / memory 128Mi)·Limits(memory 256Mi), Web Requests(cpu 50m / memory 64Mi)·Limits(memory 128Mi)를 렌더 결과에서 비교. 미승인 `nodeSelector/affinity/tolerations`를 거부한다.
- **부정 회귀:** Secret Ref 제거/추가, Pull Policy 변경, Resource 요청·제한 임의 변경, Placement 주입 등 Backend/Web 각각 8개 = 16개 추가. [Actions #40540389494](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40540389494)에서 **113/113 PASS + 두 컴포넌트 Helm Lint/Template/Render Guard PASS**.
- **해석 제한:** Registry Secret의 **실제 Osaka 존재·권한·GHCR 인증 성공·ImagePullBackOff 해소**, Scheduler 배치 가능, RDS/CSI/WSS/DR 정상 동작은 **미검증**. PR은 Root 경로 밖 Draft / Replica 0 / 실제 배포 0건이며, 실배포시 Infra 담당의 Pull Secret 준비 및 전략별 Placement 결정이 필수다.

## 2026-10-28 · LBT-56/57 technical handoff — DB Secret and shared SaaS FQDN

> **DESIGN REVIEW ONLY.** Warm Standby is the latest architecture direction, but actual G5 approval, cost and infrastructure outputs remain required. Do not alter replicaCount=0, invalid Public Origin, empty CSI mount, Root registration or sync settings in this Draft.

### A. DB Promote / Secret / Backend deployment contract (item 2)

1. In standby, Osaka RDS is read-only. Backend /readyz checks DB schema compatibility, **not writer status**; Auth Login and Logout actually write AuthSession data. Do not equate Pod Ready with user Auth recovery.
2. LBT-56/57: after approved Seoul DB/Worker/Provider fencing, promote/verify Osaka single DB writer, **check whether the existing Osaka-region Secrets Manager DSN already targets the promoted replica endpoint and update it only if required**; validate CSI SecretProviderClass, Pod Identity/ServiceAccount and mount file identity. Send GitOps only non-sensitive reference names, never DSN/Secret contents.
3. LBT-59: Helm common-app supports secretFileMounts[].csi, and backend has LABBIT_DATABASE_DSN_FILE=/var/secrets/labbit/db-dsn. Current Osaka secretFileMounts: [] is deliberately inert. After approval, wire the Osaka SPC in a separate activation PR. **If the DSN/Secret target or credentials change, a controlled Backend restart/redeploy is required to load that changed DSN**; if the replica endpoint/DSN is unchanged, first validate post-promotion pool recovery and DB RW/Auth instead of treating a blind restart as inherently required. Backend reads the DSN **once at process startup** (app.LoadConfig → postgres.LoadDSN → pgxpool), so updated mounted file alone does **not** switch an existing DB connection pool.
4. Validate the active Backend's DB identity, actual RW capability, schema, Auth login/me/logout and /readyz separately (including after a planned restart where needed); do not enable migrations automatically. DB migration is a separate labbit-migrate command and requires explicit Data/Backend approval.
5. **DNS cutover is not normal business access.** After the promoted Osaka DB is verified as the single Writer, conduct **operator-only** DB RW, Auth/HTTP/health checks through a restricted route; keep normal user API/WSS and new Provision/Reset/Cleanup blocked. An approved Route 53 cutover can expose **only the restricted recovery entry**. Allow Connector Control HELLO only for recovery, then run the **not-yet-implemented Reconciliation-only path** on the *promoted writable DB* without ordinary Worker Mutation Claim/Dispatch; independently compare ProviderResource UUID/generation and unknown side effects. Only after operator sign-off may normal user API/WSS and then Worker/Provider mutations reopen separately. Backend traffic blocking and Reconciliation-only execution are **unimplemented owner dependencies**; `/readyz`, DNS INSYNC or WSS 101 alone are not release criteria.


**AWS confirmation (separate from repository code review):** [AWS ARC RDS Promote Read Replica](https://docs.aws.amazon.com/r53recovery/latest/dg/rds-promote-read-replica-block.html) states the promoted replica's DB DNS endpoint remains the same. A promotion by itself therefore does not guarantee a DSN *change* is needed when Osaka already points at that replica. Endpoint correctness, actual write permission, credentials, application reconnection and explicit failover evidence still require live verification. This note does **not** authorize skipping a needed Secret/Backend update or skipping validation.

### B. Shared FQDN / Route 53 + ALB contract (item 3)

1. Proposed stable public Host: https://labbit.jinnythecloud.cloud. Seoul Backend uses the same LABBIT_PUBLIC_ORIGIN; Web API calls are relative /api/v1; Connector derives its WSS endpoints from LABBIT_SAAS_BASE_URL. Keeping the public name supports client config reuse but **does not transfer existing WSS sockets**.
2. Osaka needs its own regional ALB and **Osaka-region ACM certificate** valid for the shared Host, HTTPS/WSS routing, corresponding Gateway/VirtualService Host configuration and matching browser Origin. AWS ACM certificates are regional: https://docs.aws.amazon.com/en_en/acm/latest/userguide/acm-overview.html.
3. **Actual service-name mismatch to resolve:** Seoul VirtualService routes to backend.labbit.svc.cluster.local and web.labbit.svc.cluster.local. Draft Argo Apps use osaka-backend / osaka-web and common-app names services by Helm Release.Name. Osaka VirtualService must route to actual approved Helm Service names; copying Seoul YAML unchanged is not validated.
4. Keep Draft LABBIT_PUBLIC_ORIGIN=unconfigured-dr-host.invalid until G5 and ALB/ACM/route review. Validate Host/TLS/SNI, API/Web/Connector WSS routes, and **operator-only validation with normal business access blocked** before approved Route 53 cutover. A DNS switch is routing exposure, **not permission to serve general API/WSS or new Provider mutations**; approve those only after promoted-DB Reconciliation-only and ProviderResource consistency checks. Old-region DNS cache/WSS drain and controlled re-opening require separate evidence.
5. Infra LBT-57 supplies ALB/ACM/EKS/Secret references and DB promote evidence; Delivery LBT-59 wires approved Helm/Ingress/DSN reload; PM/Backend owns safe standby API/Worker fencing and G5 Go/No-Go. Secrets Store CSI updates do not restart application Pods: https://secrets-store-csi-driver.sigs.k8s.io/getting-started/usage.

**All above remain plans; no live Osaka resources, Route 53 changes, or actual RTO/RPO validation have been performed.**

## Must settle before any deployment
1. Approver for G5/G6, fixed DR mode and budget; exact G4 source release/actual Ready+Terminal+Cleanup.
2. 서빈 LBT-56/57 Osaka EKS/ALB/cluster name, RDS/Replica/PITR + KMS, Terraform State, Secrets Manager CSI, service/node capacity.
3. **Proven fencing** of former Seoul DB Writer and API Worker claims/Provider Mutations/in-flight WSS; DNS switch or Pod scale down alone does not fence.
4. Restored DB Schema & single Writer; migration PreSync must NOT run automatically until a specific run/skip decision.
5. Route53 FQDN retained versus separate DR Host; ACM TLS, ALB/Istio, Connector persisted `LABBIT_SAAS_BASE_URL`, WSS reconnect/HELLO/Terminal + File reattach.
6. ProviderResource exact UUID Reconciliation and controlled mutation reopen; failback reverse sync, re-protection, cost cleanup.
7. **Offline QA implemented**: `python -m pytest -q environments/aws-osaka/proposals/LBT-59-osaka-delivery/tests` (pytest/PyYAML), plus PR-only GitHub Actions Helm Lint/Template + actual rendered manifest guard. Before activation, the approved revision/cluster and role/data contract still require an additional deployable implementation, Argo diff/manual Sync review, live K8s validation and separate G5/G6 Drill.

## Jira/source linkage
- LBT-152 predesign: https://samsunglions.atlassian.net/browse/LBT-152
- LBT-59 implementation: https://samsunglions.atlassian.net/browse/LBT-59
- LBT-153 & LBT-60 drill: https://samsunglions.atlassian.net/browse/LBT-153 and https://samsunglions.atlassian.net/browse/LBT-60
- Team spec / latest evidence: https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435 and https://samsunglions.atlassian.net/wiki/spaces/SL/pages/46333961
- **Automated CI performed:** GitHub Actions workflow `LBT-59 Osaka DR inert Helm render QA` on PR #89. 이전 71개는 과거 HEAD 검증 수치이며, 현재 HEAD는 **113/113 Python 테스트 + Helm Lint/Template/Render Guard PASS** ([Actions #40540389494](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40540389494)). PR HEAD마다 GitHub Actions를 재조회하여 최신 성공 여부를 판정. **No real Osaka Argo CD cluster, DB, DNS, VM or Connector interaction was performed.**

**Review only**; this proposal creates **zero actual Osaka resources and zero Argo registrations**. Do not merge into an active deployment tree without documented authorization.


## 2026-10-28 · Reconciliation 이중 Read-only 경계 (Backend 소스 추가 감사)

**검토 결과 — 새로 확인된 선행조건; 운영 배포/실측 아님.** 서빈 LBT-56/57의 평시 Standby `Read Replica + 내부 Health` 원칙에서 **Provider read-only Reconciliation**과 **PostgreSQL read-only 실행 가능성**은 별도로 판단해야 한다.

1. [Backend `app.go`](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/app/app.go)에서 `stackOptions.Worker = slices.Contains(cfg.Roles, "worker")`; `control_stack.go`는 `opts.Worker`일 때만 `provision.NewExecutor`를 만들고, `app.go`는 `stack.Provisions != nil`인 경우에만 Executor.Run을 시작한다. **현 proposal `api,realtime` 구성에는 기존 자동 Reconciliation Worker 경로가 기동되지 않는다.**
2. [`provision/reconciliation.go`](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/provision/reconciliation.go)는 `ClaimReconciliation`, `RenewReconciliation`, `WriteReconciliation`과 작업 Lease를 사용한다. [`executor.go`](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/server/provision/executor.go)의 `RECONCILING` 분기에서만 일반 Worker가 이를 호출한다. **Provider에 조회만 요청하더라도 SaaS DB 쪽은 Claim/결과/Lease 쓰기를 수행하므로 RDS Read Replica에 그대로 연결해 성공한다고 주장할 수 없다.**
3. Connector의 OpenStack `Reconcile` API 자체는 알려진 리소스 상태 조회를 지원한다. 그러나 **Connector 조회 기능 존재 = Worker-off 자동 검증 가능 = Read Replica에서 전체 정상 실행**은 각각 다른 주장이다. 빌드 태그를 요구하는 테스트 Harness도 실제 Standby 운영경로의 대체 증거가 아니다.
4. **Backend Owner 결정 요청:** (A) 평시에는 DB/Schema/Replica/Pod 내부 Health만 보고 Provider Reconciliation은 Promote 이후 수행할지, (B) 별도 **Provider read-only + DB write-free** preflight 경로를 명시적으로 제공할지; (C) Promote 이후 기존 Worker가 Reconciliation을 돌릴 때 **Mutation Claim을 동시에 수행하지 않도록** 제어·감사하는 방법. 서울 Writer·Provider Fencing 및 Single Writer 전까지 자동 작업/Mutation 활성화 금지.
5. **LBT-59 Delivery 역할:** 인프라/Backend로부터 운영 허용 상태·Pod 역할 및 Fencing Evidence를 받은 뒤 GitOps에 반영하고 승인된 대상/환경에서 각 경계를 분리 검증. 이 PR의 `replicaCount=0`, `secretFileMounts=[]`, `.invalid` Origin, Argo Revision/Cluster sentinel, Root 미등록 및 Draft 상태는 **변경하지 않는다.**

이 추가 감사는 새 Go 기능 구현, DB 조회, EKS/Argo 접근, Failover 승인 또는 G5 배포 완료를 뜻하지 않는다.


## 2026-10-28 · Osaka VirtualService 비배포 라우팅 초안 및 Render 연결

**추가 구현 (배포 아님):** `networking/virtualservice-proposal.yaml`에 Seoul Public Host `labbit.jinnythecloud.cloud`를 유지하는 **검토 전용** Osaka VirtualService 후보를 작성했다. `Gateway=REPLACE_WITH_APPROVED_OSAKA_GATEWAY` 미결정 sentinel, `metadata.annotations.labbit.io/dr-status=proposal-not-deployable`, Root 미등록, 실제 ALB/ACM/Ingress 리소스 없음. 이 후보는 기존 서울 VirtualService를 그대로 복사하지 않고, Osaka Draft의 Helm Release 기반 Service 이름을 정확히 사용한다.

| 후보 HTTP/WSS Prefix | 연결 대상 (Osaka 후보) | 렌더 Service Port |
| --- | --- | --- |
| `/api/v1` | `osaka-backend.labbit.svc.cluster.local` | 8080 |
| `/connector/v1` | `osaka-backend.labbit.svc.cluster.local` | 8080 |
| `/realtime/v1` | `osaka-backend.labbit.svc.cluster.local` | 8080 |
| `/` (마지막 catch-all) | `osaka-web.labbit.svc.cluster.local` | 80 |

**확인 방법:** CI의 `verify_virtualservice.py`는 **Argo Application의 실제 source/valueFiles를 사용해 Helm template한 Backend/Web Service** 이름·포트를 이 후보의 경로·목적지와 비교한다. 서로 다른 소스를 따로 하드코딩해 성공하는 것을 피하고, 잘못된 서울 `backend` Service 복사, 누락/오염된 Connector·Realtime Prefix, 포트 변경, Gate sentinel 조기 해제는 `test_virtualservice_contract.py`의 독립 반례로 차단한다. `test_ci_triggers.py`는 이 검사 실행이 CI에서 빠지지 않도록 보호한다.

**미구현/승인 대기:** Osaka Gateway의 실제 이름·Ingress/ALB/ACM/TLS 및 Route53 목표, Backend `LABBIT_PUBLIC_ORIGIN`·CSI/Secrets/DB Fencing, Argo Root/Revision/Cluster 및 G5 승인. 승인된 별도 활성화 PR에서 실제 서비스·권한·TLS/WSS 및 DNS 잔류/재연결을 실증해야 한다. **이 파일을 `apps/`·`platform/` 활성 경로로 복사하거나 Gateway sentinel을 해제하지 말 것.**


## 2026-10-28 · Seoul ALB→Istio 전 구간과 Osaka 후보 간 정적 연결 감사

기존 `tests/verify_virtualservice.py`는 Osaka `VirtualService → Helm Service` 목적지와 포트를 검증한다. 그러나 실제 선언형 **Ingress→Gateway→VirtualService** 연결의 변경을 따라잡지 못할 수 있어 `tests/test_network_chain.py`를 추가했다.

**현재 팀 Git 기준(실제 적용/Sync 여부 아님):**
- Seoul `environments/aws-seoul/networking/ingress.yaml`: `labbit.jinnythecloud.cloud` ALB Ingress가 `istio-system/istio-ingressgateway:80`을 대상 서비스로 가리킴.
- `platform/01-networking/gateway.yaml`: `istio-system/labbit-gateway`, Port 80, 동일 Host. `platform/01-networking/virtualservice.yaml`: `/api/v1`, `/connector/v1`, `/realtime/v1`, `/`을 서울 `backend/web`으로 연결.
- Osaka 비배포 후보는 동일 Host/route 순서를 유지하되 `osaka-backend/osaka-web` Service로 전환. 실제 Osaka Gateway ID는 여전히 sentinel이고 ALB/ACM/Ingress는 만들지 않음.
- **Argo 관리 경계 주의:** `platform/applications/networking.yaml`은 `platform/01-networking`을 바라보지만 `bootstrap/root-app-aws-seoul.yaml`이 감시하는 디렉터리는 `apps/aws-seoul`뿐이다. 파일 존재만으로 `platform-networking`이 실제 클러스터에 등록·Sync됐다고 증명할 수 없다. Osaka 활성화 시 누가 Gateway/Ingress/VS 등록을 담당할지 별도 승인·실환경 Evidence 필수.
- `labbit-infra/README.md`에는 이전 G1/G2의 ALB→Backend/Web 직접 경로 설명도 남아 있다. 현재 위 GitOps 소스는 ALB→Istio Gateway를 선언하므로, 둘 중 어느 토폴로지가 **실제로 적용됐는지**는 진욱님/인프라 담당의 현장 확인이 필요하다. 문서 서술만으로 정상 배포를 판정하지 않는다.

**CI 범위:** `test_network_chain.py`가 두 리전의 대상 Host, ALB Ingress Service 포트, Gateway/VS 연결, 순서와 최종 Service 매핑을 비교하고, 잘못된 Ingress 대상·Gateway Host·VS Gateway 참조·Realtime/Connector 경로 등 6개 부정 반례를 포함한다. PR QA `paths`는 `environments/aws-seoul/networking/**`, `platform/01-networking/**`, `platform/applications/networking.yaml`을 포함하도록 확장했고 자기검사로 변경을 감시한다. 최초 실행 [Actions #40625920809](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40625920809) **129/129 pytest PASS**, [Structure #40625920799](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40625920799) PASS. 새 README 커밋 후 최종 HEAD CI는 별도 확인한다.

**비배포 경계:** `replicaCount=0`, inactive Root, unresolved Osaka Gateway/Argo destination/revision, invalid Backend Origin, Secret/CSI 미마운트는 그대로다. AWS·DB·DNS 변경 또는 실제 G5/G6 검증 없음.


## 2026-10-28 · Osaka Argo activation path negative checks + Seoul Preview #92 baseline (140 tests)

**Why:** PR-only CI already watched `bootstrap/**` and `apps/**` but had no direct fail-closed proof that a change to **the active Seoul Root App's entire `spec.sources` list** or an active Argo Application could not add Osaka. Checking only the first Seoul source would not catch a second Osaka source. This is a **review-only guard**, not AWS/IAM/Argo permission isolation.

- Added `tests/test_active_registration_guard.py`: scan parsed YAML in `bootstrap/`, `apps/`, and `platform/applications/` for Osaka references, reject `apps/aws-osaka` activation directory, enforce the **single exact** approved Seoul Root App source and Kubernetes destination. Eight cases cover current tree and unsafe Root App source additions/retargeting, revision change, Osaka directory and unapproved values refs in active paths.
- During first PR run [#40644540480](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40644540480), 135 tests passed but the prior **Seoul-only baseline assumptions** failed at two points: Seoul Ingress now has **two host rules**, and `LABBIT_RUNTIME_ROLES` now includes **preview**. This was caused by new [Seoul PR #92](https://github.com/ktcloud4-SL/labbit-gitops/pull/92) on `main`, **not a live Osaka deployment or a defect in the new active-path guard**.
- Updated `test_seoul_baseline_contract.py` to explicitly review the pre-Preview and new Seoul Preview roles/settings. It requires the new Seoul Preview env names/approved values when Preview role is present but **strips Seoul-only `LABBIT_PREVIEW_*` and `OTEL_*`** when comparing to the inert Osaka proposal. Osaka Backend must stay `api,realtime` with **no Worker/Preview**.
- Updated `test_network_chain.py`: validate Seoul's second ALB wildcard rule (when enabled), its Istio gateway/Preview VirtualService destination to Backend, while the Osaka proposal remains a **four-route, no-Preview** candidate. Three cases cover current split and wildcard misroute/host substitution.
- **Verified [latest PR HEAD run #40644857911](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40644857911): 140/140 pytest PASS**, Backend/Web Helm lint (0 failures), rendered Deployment/Service/SA validation and proposed VirtualService validation PASS. [Repository Structure Lint #40644857888](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40644857888) PASS. Prior 129/129 is historical. This workflow tests the PR's **merge context with current `main`**, and a later `main` change requires fresh revalidation.
- **No activation:** Draft PR #89 remains unmerged, replicas 0, invalid Public Origin, no Osaka CSI/Pod Identity/approved Argo cluster or SHA, no registered Osaka Root App and no Osaka DNS/DB/Provider mutation changes. Seoul Preview code merge does not equal an actual G4 Preview Browser Acceptance or G5 approval.

## 2026-10-28 · Gated DR traffic: DNS cutover is not business API / WSS re-open

**LBT-56 #10824 source:** [Failback design](https://samsunglions.atlassian.net/browse/LBT-56?focusedCommentId=10824) distinguishes a **limited Route 53/ALB traffic cutover** from reopening ordinary user API/WSS and Provider mutations. This is an LBT-59 **design handoff**, not a deployed policy or proof of standby isolation.

| Proposed phase | Only if approved and independently verified | Still HOLD |
| --- | --- | --- |
| Warm Standby | Private replica, schema, Pod health on an authorized operator route | Ordinary user API/WSS, DB writes, Worker dispatch, Provider mutations |
| Failover fencing and DB promotion | Old Writer/API/Worker fence; accepted/in-flight/UNKNOWN Connector work classified; single Writer verified; internal DB/Auth smoke | Normal business access, blind replay, automatic DB migrations |
| Limited DNS cutover | Region-specific ALB/ACM/TLS, FQDN, restricted routing and recovery-only Connector Control | Normal business API/WSS, Provision/Reset/Cleanup, Worker Claim |
| Reconciliation on promoted DB | **Backend-owner implementation required:** Reconciliation-only path writing its audit/lease records *without normal Mutation Claim*; independent ProviderResource UUID/generation review | User business and new Provider mutations until sign-off |
| Controlled re-open | Separate owner approval of user API/WSS, followed by Worker/Provider dispatch after single-Writer and Provider evidence | Automatic unlock from DNS INSYNC, `/readyz`, Connector HELLO or WSS 101 |
| Failback / re-protection | Osaka write/Worker/Connector inflight fence → final WAL/ledger/schema vs Seoul replica → Seoul Promote → restricted routing/reconciliation → rebuild Osaka Replica | DNS-only rollback after Promote, unknown operation blind replay, early cleanup |

**Not implemented:** Current Backend needs a business-access block and Reconciliation-only implementation; Infra must provide DB/ALB/ACM/Secret/Argo outputs and independent Fencing, Connector owner must verify already accepted Provider work. This Draft keeps **replicas 0, invalid Origin, no DB CSI, unresolved Argo target and no Root registration**. No actual G5/G6 operation or user-access check is performed by its static CI.

## 2026-10-28 · Connector Control-only recovery path is NOT enforced by the proposal VirtualService

**Source/owner handoff:** LBT-56 Backend/Infra review confirmed the planned minimum-change implementation: deny ordinary external business API/WSS in Standby; after DB Promote allow only recovery-purpose Connector Control while normal traffic and new Provider mutations remain HOLD; reuse the existing Executor with a new **Reconciliation-only** path (no regular Mutation Claim); and independently verify Backend/Infra/Connector Fencing before traffic or mutations reopen. **This is an implementation plan, not merged Backend code, an operational switch, or G5/G6 PASS.** LBT-57 infra references are still pending.

**Important routing gap in this inert proposal:** `networking/virtualservice-proposal.yaml` has a broad `/connector/v1` prefix directed to `osaka-backend:8080`. It is a *reachability route*, **not** an authorization/phase gate. The current [app runtime contract](https://github.com/ktcloud4-SL/labbit-app/blob/main/runtime/contract.yaml) names distinct paths:
- Recovery Control: `/connector/v1/control` (candidate limited exception **only after** owner-approved Fencing/DB checks).
- Non-Control data: `/connector/v1/terminal-data`, `/connector/v1/file-data`, `/connector/v1/preview-data` — **do not infer these are permitted** during Control-only recovery.
- Browser business routes: `/api/v1/**` and `/realtime/v1/**` — must remain HOLD during restricted recovery, including after DNS/ALB cutover.
- Internal Health is a separate operator-only access policy; published `/api/v1` or `/connector/v1` wildcard routing cannot stand in for it.

**Required before activating any Osaka routing:** Backend/Delivery owners must agree how the effective phase gate (at the Backend and/or separately approved ingress policy) distinguishes exact Control WSS from other Connector Data WSS and user API/realtime paths. In a sanctioned test, send authorized/unauthorized requests for **each** path in Standby, post-Promote Control-only, Reconciliation-only, and separately approved business-open phases; record real HTTP/WSS outcomes, access checks, ownership/accepted-inflight state, and ProviderMutation no-dispatch evidence. Connector WSS upgrade success (101), HTTP route existence, DNS INSYNC, `/readyz`, or a static Helm/VirtualService PASS is insufficient. No unapproved public health exposure, auto migration, single-writer bypass, or blind mutation retry. The old Primary must remain fenced and the Connector's already accepted/UNKNOWN work must be independently assessed.

**Implementation boundary:** This PR still deliberately retains its four broad **candidate** prefixes for a future approved active-stage route contract. Do not narrow them prematurely and break later Terminal/File operations, nor activate them as proof of restricted access. Backend phase filtering, Reconciliation-only execution and tests, real infra identities and approved G5/G6 cutover stay **NOT IMPLEMENTED / NOT VERIFIED**. The proposal remains Draft, replicas 0, invalid Origin, unregistered Root, unresolved Argo/CSI/Secrets.

## 2026-10-28 · Seoul 자동 배포 태그와 Osaka 비활성 이미지 스냅샷 분리 (추가 QA)

- **새 증분:** Connector [App PR #167](https://github.com/ktcloud4-SL/labbit-app/pull/167) 병합 `35a41c9` 뒤 GitOps Seoul Backend desired tag가 `sha-35a41c9`로 자동 갱신됐다. 이는 **Seoul GitOps 소스 최신값**이며 G4에서 새 Backend Pod가 실제 Ready로 동작하는지 또는 Osaka의 승인된 DR release인지를 뜻하지 않는다. 기존 [LBT-55 #10860](https://samsunglions.atlassian.net/browse/LBT-55?focusedCommentId=10860)의 old Ready/new Pending은 해당 관측 시각 기준이며 이 새 갱신 후 운영 상태를 자동 대체하지 않는다.
- **불필요한 동작 방지:** 이전 `test_seoul_baseline_contract.py`는 현재 Seoul image tag와 본 비배포 후보의 image tag 일치를 강제했다. 따라서 Seoul의 정상 CI 이미지 발행만으로, 여전히 `replicaCount: 0`인 Osaka 비활성 후보 이미지를 반복적으로 임의 변경하도록 만들었다. 이제 **Osaka의 실제 코드 변경과 G5 릴리스 승인 전까지 리뷰한 이미지 태그 스냅샷은 그대로 고정**한다. `test_proposal.py::test_exact_image_snapshots_are_not_arbitrary`와 Helm render guard의 기존 정확한 스냅샷 값 검증은 유지한다. Backend `sha-019ff7e`, Web `sha-5a8dd06`은 10/28 이전 검토 스냅샷이지 현재 Seoul 최신 배포나 Osaka 승인 릴리스가 아니다.
- **중요한 엄격함 유지:** 비교 테스트는 image의 tag 값만 별도 스냅샷으로 관리하며, image repository/pullPolicy와 나머지 Seoul→Osaka 계약을 엄격하게 비교하고, Port/Probe/Privilege/Resource/Env/Role/Secret 등의 예기치 못한 차이는 그대로 실패한다. 회귀 8건은 Seoul 이미지 **태그 단독 갱신이면 불필요한 후보 변경 없이 통과**, 태그와 서비스 `targetPort`·이미지 `repository`·`pullPolicy` 중 하나가 **함께 달라지면 실패**하는 것을 Backend/Web 각각 확인한다.
- **검증 경계:** GitOps Draft PR #89만 변경, 활성 Argo Root·Seoul production·AWS/DB/Connector/Service/Route53 설정 변경 없음. CI PASS는 제안서 코드에만 해당한다. G5 전 LBT-57·Backend fencing/Control-only·G4 실배포 검증과 **승인된 immutable image digest**를 별도로 확정해야 한다.

## 2026-10-28 · Seoul Backend image source drift reviewed after connector merges

- New GitOps `main` Seoul Backend desired image is **`sha-019ff7e`**, corresponding to the post-merge App `019ff7ece1dccec551a9247d954020d9dc958855` (Connector PR #163/#166 integrated). Older `sha-aaa99d8` entries above are **10/27 historical observations**, not the current source image.
- PR-only [`test_seoul_baseline_contract.py`](tests/test_seoul_baseline_contract.py) detected the source drift as designed at [QA #40651317605](https://github.com/ktcloud4-SL/labbit-gitops/actions/runs/40651317605): **139 passed / 1 failed (Backend image mismatch)**. This was triggered when a documentation-only change reran tests in the updated `main` merge context. It was **not** caused by Connector Control-only runbook text and does **not** imply an Osaka runtime regression.
- To keep the **non-deployable** proposal's source-comparison invariant, updated only the Osaka Backend **snapshot image tag** to `sha-019ff7e`. Its `replicaCount: 0`, `api,realtime` (no Worker/Preview), invalid Origin, no CSI/DB/Pod Identity, unresolved Argo cluster/revision/Gateway and unregistered Root remain unchanged. Web source tag stays as reviewed. This is **NOT** an image security approval or G5 deploy/release selection; the required upstream Security/Gitleaks assessment, immutable approved digest and real Connector/Terminal acceptance remain separate stop gates.
- The broad Connector prefix issue and Control-only / Reconciliation-only / business-reopen rules documented above remain **unimplemented Backend/Ingress enforcement**, irrespective of a successful Helm or static source comparison.

## 2026-10-28 · Connector v0.1.2 durable CIDR state and Osaka failover/rollback contract

**Latest owner evidence, not a DR deployment:**
- **Historical pre-upgrade evidence:** [LBT-191 #10876](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10876) confirmed Seoul Connector **v0.1.1** at its observation time. **Latest verified 2026-10-28 22:42 KST runtime:** [LBT-191 #10885](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10885) reports operator-deployed **connector-v0.1.2** (source `35a41c9`, release binary SHA-256 `008077d8b8585359245b4078db06a541e754254a6bd32253b53db92dfc99bc76`), independent AWS RDS read-only `last_connector_version=connector-v0.1.2` and recent heartbeat, plus AWS Backend Control WSS reconnection. The exact running `/proc/PID/exe` SHA was reported by the authorized operator but **not independently re-read after temporary SSH access was removed**. These are version/Control availability checks, not fresh Provider/Terminal E2E evidence.
- [Connector release v0.1.2](https://github.com/ktcloud4-SL/labbit-app/releases/tag/connector-v0.1.2), exact source `35a41c9` (merged [PR #167](https://github.com/ktcloud4-SL/labbit-app/pull/167)), was published and **then deployed to the Seoul runtime at 22:42 KST** ([LBT-191 #10885](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10885)); earlier [LBT-191 #10877](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10877) is retained as the historical pre-deploy snapshot. The release adds shared SSH dial/cancel and Control read fixes, conditional D1 CIDR return, and persisted `completion`/`retired` ownership records. It is not interchangeable with v0.1.1 or the earlier diagnostic binary for Terminal/Cleanup E2E evidence; binary-only downgrade remains unsafe without ledger/DB/Provider reconciliation.
- [LBT-55 #10878](https://samsunglions.atlassian.net/browse/LBT-55?focusedCommentId=10878) separately observes Seoul Backend **and Web** new pods unschedulable (service nodes 11/11 each). Both have older **Ready** images than GitOps desired images. Thus a Connector heartbeat or a Helm PASS alone does not establish the Seoul G4 pre-fault DR baseline.

**Additional G5/G6 stop gate for the Delivery/Drill owner handoff:**
1. Before authorizing any Osaka Connector Control reattachment, record the **actual running** Connector version, active SaaS identity/host, source commit/build SHA, on-disk CIDR state and helper checksum; separately retain pre-fault healthy Seoul Backend/Web Pod image IDs and G4 function evidence. Do not treat new release publication or GitOps desired tags as running-version evidence.
2. During Fencing, pause **all** new/previously accepted Provider Mutation, including Cleanup, and classify in-flight/UNKNOWN requests. The v0.1.2 persisted `completion`/`retired` CIDR ownership state must be reconciled with DB ProviderResource, exact-ID KT Cloud resource existence and the *full* Tier inventory before allocating/recycling CIDRs or re-opening Mutation; do not delete ledgers, auto-clear stale locks or blindly retry.
3. For Failback or rollback, an older Connector binary is **not** a safe state rollback by itself. Require independent ledger/schema compatibility review, single-writer/Provider state evidence, explicit approved operator rollback/replay/cleanup order and current runtime heartbeat/version proof. Preserve prior immutable binary and state, do not claim compatibility without testing.
4. Post-Promote, permit only owner-approved **Control-only** recovery. Normal browser API/WSS and Connector Terminal/File/Preview Data WSS or Provider dispatch remain HOLD until actual Reconciliation-only/phase gates are implemented and independently verified. Existing Osaka VirtualService `/connector/v1` prefix **does not enforce this**.

**Boundary:** This section updates the non-deployable runbook **only** and records the already completed, separately authorized Seoul Connector v0.1.2 change. It does **not** authorize any new Connector operation, mutate the VM, change Root/Service/VirtualService/Replica/DB/DNS/IAM, establish the Seoul G4 baseline, make G5 Entry valid, or prove RTO/RPO. D-24 DR strategy decision and LBT-57 Osaka Infra outputs remain separate prerequisites.

## 2026-10-29 · Seoul G4 deployment recovery verified; product/G5 acceptance still separate

**Chronology / source-of-truth update:** The 10/28 Pending/Unschedulable observations above are historical and must not be presented as today's live Pod condition. At **2026-10-29 05:34–05:35 KST**, [LBT-55 #10891](https://samsunglions.atlassian.net/browse/LBT-55?focusedCommentId=10891) reports an independently observed **Seoul runtime rollout recovery** after the authorized EKS service Node Group desired 2→3 operation (not Terraform Apply). GitOps [PR #93](https://github.com/ktcloud4-SL/labbit-gitops/pull/93) was Squash Merged into Seoul revision `dcc179b9c312f91e1f5dab687bcb8b926e87f5e9`; [Infra PR #36](https://github.com/ktcloud4-SL/labbit-infra/pull/36) remains Draft. Its pinned EKS module ignores `scaling_config.desired_size` in Terraform updates, and a separately observed Terraform Plan containing unrelated Argo/Istio/EBS CSI changes was **not applied**.

| Evidence boundary | Verified Seoul operating snapshot (05:35 KST) | Still unverified / not transferable to Osaka |
| --- | --- | --- |
| Backend | Deployment 1/1 updated/Ready/Available, running image `sha-35a41c9`, digest `sha256:2aed71127d9b38818bee1a43f7519a60d9e98a16d6c6cfd35a930b9e7b5416f9`, Argo Synced/Healthy | Not an approved Osaka immutable image digest or evidence that its DB is writable |
| Web | Deployment 2/2 updated/Ready/Available, running image `sha-aba0155`, digest `sha256:433d575afad673d8545e98b466cc9f824c490f477ba1428ff76c5629594e6f06`, Argo Synced/Healthy | **Both new Web Pods and the Backend Pod share one newly provisioned service node**. Replica count alone does not show multi-node/AZ failure resilience |
| HTTP/Connector | Public homepage HTTP 200/TLS verified, unauthenticated connector API 401; Connector v0.1.2 RDS heartbeat/version and new Backend Control WSS reconnection observed ([LBT-191 #10892](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10892)) | Unauthenticated 401 is not successful login, authorized Terminal attach, new Provider mutation or exact-ID Cleanup acceptance |
| End-to-end G4 | Pod scheduling and GitOps rollout gate recovered; no Pending Pod in runtime snapshot | [LBT-191 #10893](https://samsunglions.atlassian.net/browse/LBT-191?focusedCommentId=10893) has READY LabInstance 0, PRESENT ProviderResource 0, valid user auth session 0. Authorized instructor session and newly approved ≤2-VM fixture are needed for **actual** Provision→READY→Terminal→Cleanup. **LBT-55 remains In Progress, LBT-191 remains In Progress** |

**G5 / recovery preflight:** Before using Seoul as a DR exercise's healthy pre-fault Primary baseline, capture actual *contemporaneous* Backend/Web Pod images and digests, applied Argo revision, readiness and placement, authentication/Terminal/Provider functional evidence, and approval in the same traceable observation window. [Personal offline validator v1.6.4 PR #13](https://github.com/wkfkeha784-pixel/KT-cloud-study/pull/13) adds separate Web metadata checks (72/72 unittest PASS); it checks entered claims only, does not query the cluster, and never issues a G4/G5/G6 approval. A future DR or multi-AZ topology requirement must be decided by the Gate/Infra owners; the observed co-location is a **risk requiring owner assessment**, not proof of a failed official multi-AZ acceptance criterion.

**Independent blocking gates remain:** D-24 strategy approval, G5 GO and cost authority, LBT-57 actual Osaka Infra/Data/IAM/CSI outputs, Standby API/WSS deny-by-default and Connector Control-only enforcement, DB/Worker/Provider/accepted-inflight Fencing, single Writer, read-only Reconciliation-only implementation and ProviderResource/exact-ID reconciliation. The proposed Osaka Helm remains `replicaCount: 0`, invalid Origin, Argo Root unregistered; this PR stays **Draft, unmerged, not deployed**. No Osaka build, recovery exercise, RTO/RPO measurement or approval was performed by this documentation update.

## 2026-10-29 · Active Seoul/Local Helm values guard (source-only, G5 remains HOLD)

The inert Osaka proposal QA originally inspected Argo Root, active Applications and route manifests, but did **not** scan `environments/aws-seoul/apps/` or `environments/local/apps/` Helm values. A new or modified active values YAML could therefore introduce an unapproved Osaka image/Origin reference without violating that specific `test_active_registration_guard.py` scan.

- **Fail-closed source-tree check:** `ACTIVE_DIRS` now includes both active app-values trees. It parses YAML values, not comments; a reference to Osaka in effective values is rejected while this DR proposal must remain inactive.
- **No stale PR-only CI:** `.github/workflows/lbt59-osaka-render-qa.yml` now watches `environments/aws-seoul/apps/**` and `environments/local/apps/**`, including **new** files, rather than only the previously enumerated two Seoul values files. `test_ci_triggers.py` independently checks new nested paths.
- **Negative regression coverage:** Test fixtures insert invalid Osaka image/Origin into existing-looking and new `.yaml/.yml` values at both Seoul/Local locations; the guard must reject each. No active application, Gateway, ConfigMap or Secret was changed.
- **Interpretation:** This checks unapproved references in a Git working tree *when this PR's CI runs*. It does not guarantee a future protected `main` enforcement after the Draft PR closes, nor prove Argo has synced any manifest. The existing proposal remains Replica 0, unregistered Root, unresolved Osaka revision/cluster and invalid Origin. Owner-approved G5 scope/CI promotion will be a separate decision.

## 2026-10-29 · Local Backend secondary Helm values overlay source guard

**New concrete dependency:** The active `apps/local/backend.yaml` Application has **two** Helm `valueFiles`: `environments/local/apps/backend-values.yaml` and `environments/local/ops/lbt167/profiles/storage-values.yaml`. The second renders `StorageClass` and `PersistentVolumeClaim` through `extraObjects`; the previous active app-values tree scan did **not** inspect this active overlay. An Osaka reference there could therefore bypass that particular source-tree guard.

- `test_active_registration_guard.py` now scans `environments/local/ops/lbt167/profiles/` YAML content as well, preserving comments as non-semantic; active storage overlay and a new `.yml` overlay get negative regression cases.
- PR-only `lbt59-osaka-render-qa.yml` `paths` adds `environments/local/ops/lbt167/profiles/**`, independently checked by `test_ci_triggers.py` for both the actual file and future overlay names.
- **Strict limit:** This is an offline guard for `osaka` references and a CI trigger on changed source. It does **not** assert StorageClass/PVC live state, turn on the DR proposal or justify changing an authorized Local backend. A later addition of another active Helm overlay outside these reviewed paths must undergo separate source/trigger review.

## 2026-10-29 · Argo source-driven values discovery (static CI, not production DR)

**Finding:** The active Local `platform/applications/` uses multi-source Argo CD `helm.valueFiles: ['$values/environments/local/platform/...']` with a separate `ref: values` repo source (e.g. Alloy, Falco, SeaweedFS). Those actual Helm input files were not covered by the previous guard, even after enumerating Local app values and the LBT-167 storage overlay. Manually adding individual paths does not protect future overlays.

- **Source-driven inspection:** `test_active_registration_guard.py` walks active `apps/**` and `platform/applications/**` Argo Application YAML, finds their `source` / `sources`, then resolves each local Helm `valueFiles` either relative to the chart path or through a matching multi-source `$values/` alias. It confirms the referenced repo is this GitOps repo, that the file exists inside the source tree, and that its effective parsed YAML does not contain unapproved Osaka references. Existing direct-manifest checks run first so their negative-test expectations and error categorization remain unchanged.
- **PR-only trigger coverage:** The QA workflow additionally watches `environments/**` so newly referenced config files under an environment directory re-run these checks; active `apps/**` and `platform/applications/**` are already monitored. Missing values, bad aliases, paths escaping the checkout, and formerly unlisted relative/`$values` paths have new negative tests. It is **not a repository-global production admission check**; references outside the watched source folders/CI filters require independent review.
- **Design boundary:** This source-tree validator rejects an `osaka` reference appearing in the effective YAML of active Helm inputs. It does **not** inspect a deployed Argo Application's current live revision, guarantee the absence of every possible misconfiguration, replace CODEOWNER review, or turn standby credentials/policy into runnable assets.
- **Approval boundary:** Osaka Root not registered; both candidate Deployments remain at `replicaCount: 0` with unapproved sentinel cluster/revision, invalid Origin and no DB CSI mount. No AWS/Kubernetes/RDS/Route53/Provider/Connector access or mutation. G5 strategy/Infra/Data, DR-safe Backend admission/fencing/reconciliation and functional G4 baselines remain separate GO/No-Go inputs.

## 2026-10-29 · Reviewed Argo values revision and alias identity (static fail-closed)

**Safety gap:** Source-driven `helm.valueFiles` discovery formerly read files in the current PR checkout even if an active Argo Application pointed its local Git values source to a different `targetRevision`. A source branch switch could make a clean local file pass while Argo would read different values. A duplicate multi-source `ref: values` was silently overwritten in a dictionary.

- Local Git `source.targetRevision` and `$values` provider `targetRevision` must match the currently reviewed base `main` for this deliberately scoped guard; a missing or other revision fails instead of claiming coverage of an uninspected ref. External chart versions remain their existing pinned chart-specific revisions, not `main`.
- Duplicate Argo values-source aliases fail closed; ambiguous simultaneous `source` and `sources` declarations are rejected before resolving paths. Six additional negative regression cases demonstrate all three classes.
- This checks the current PR's Git files against their **declared** Argo source revision. It does not fetch the live remote `main` during CI or prove an Argo Application has actually synchronized at this SHA; PR merge-base freshness, CODEOWNER review and deployed Argo revision remain separate acceptance evidence. Do not generalize this policy to unrelated external chart revisions or use this source-only QA to claim G4/G5 GO.
- Recovery proposal still has `replicaCount: 0`, unapproved Osaka Argo cluster/revision sentinels, invalid Public Origin, no Osaka DB CSI mount, no registered Root. CI must remain offline and credential-free.

## 2026-10-29 · 분리된 Control-only Recovery 라우트 비배포 후보

**실제 앱 계약 확인:** [Connector Endpoint 계약](https://github.com/ktcloud4-SL/labbit-app/blob/main/runtime/contract.yaml)과 Connector WSS 구현의 정확한 Control 경로는 `/connector/v1/control`. `/connector/v1/terminal-data`, `/connector/v1/file-data`, `/connector/v1/preview-data`는 별도 Data WSS입니다. 기존 `virtualservice-proposal.yaml`은 정상 영업 단계에 필요한 네 개의 넓은 `/api/v1`, `/connector/v1`, `/realtime/v1`, `/` 라우트를 그대로 보존합니다. **복구 제한 단계에 이 넓은 라우트를 적용하지 마세요.**

**추가한 검토용 별도 파일:** `networking/virtualservice-control-only-proposal.yaml`은 서로 다른 `metadata.name`/`labbit.io/dr-phase: control-only-draft`를 사용하는 **독립적인 비배포 후보**입니다. 기존 일반 경로를 덮거나 활성화하지 않습니다.

| 임시 Restricted Recovery 요청 | 비배포 후보에서 의도한 동작 | 실제 운영 조건 |
| --- | --- | --- |
| `GET /connector/v1/control` | `osaka-backend:8080`로 정확한 URI/메서드만 전달 | Backend가 Connector Credential/HELLO·Control 명령별 권한/Phase·Fencing을 별도로 강제해야 함. WSS 101/연결 성공만으로 승인 불가 |
| `/connector/v1/terminal-data`, `/connector/v1/file-data`, `/connector/v1/preview-data` | 첫 규칙에서 제외, 뒤 Catch-all의 `directResponse: {status: 503}` | Connector Data WSS는 정상 서비스 단계 승인 전 HOLD |
| `/api/v1/**`, `/realtime/v1/**`, `/`, 기타 미승인 URL | 동일 Catch-all `503` | Operator-only health/RW 검증 경로는 별도 Infra/Backend Owner 설계 필요. 이 예제는 해당 경로를 만들지 않음 |

- [Istio VirtualService](https://istio.io/latest/docs/reference/config/networking/virtual-service/)는 첫 번째 매칭 HTTPRoute 사용, `uri.exact`/`method.exact`, 라우팅 없는 `directResponse.status` 지원. **이 Git YAML이 라이브 Envoy에서 해당 정책을 실제 적용했다는 뜻은 아닙니다.**
- `tests/verify_control_only_virtualservice.py`는 검증된 Backend Helm Service 명칭·포트를 사용해 두 규칙/순서/정확한 상태코드/미해결 Gateway Sentinel을 검증. `tests/test_control_only_virtualservice.py`는 Connector Data WSS 허용, Browser 경로 추가, 규칙 역순, 예기치 않은 메서드/경로/상태코드·Gateway 사전승인 등 회귀를 거부. 오프라인 PR QA에도 별도 검증 단계를 추가.
- **중요 설계 한계:** 네트워크 Control-only는 `api,realtime` Backend의 인증/쓰기/Provider Dispatch를 안전하게 전환하는 **Backend 내부 DR Phase Gate가 아닙니다.** 또한 Control WSS로 전달된 기존/미해결 Connector 작업의 부작용을 정리하지 못합니다. 실제 G5 실행에 필요한 **단일 Writer·Fencing·Control 명령별 allow/deny·Reconciliation-only·운영자 승인**이 구현/검증되기 전에는 활성화할 수 없습니다.
- **배포하지 않은 상태**: 기존 Osaka Root 미등록, 복구용 VirtualService도 미등록, Backend/Web Replica 0, Gateway/Argo Revision/DB/CSI/Origin 미해결. 기존 범용 라우트와 이 Restricted Recovery 후보는 **동시에 활성화하지 않는 별도 정책 단계**이며, 실제 단계 전환은 별도 Infra/Backend 승인 PR과 안전 실증이 필요합니다.



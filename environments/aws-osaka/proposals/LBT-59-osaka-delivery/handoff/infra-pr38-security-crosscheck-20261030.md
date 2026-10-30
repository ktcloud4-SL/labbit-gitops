# LBT-59 · Infra PR #38 보안 및 CSI/DSN 교차검토 (2026-10-30)

> **읽기 전용 소스 교차검토 / 비배포.** Infra [Draft PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38) HEAD `bfa748fc517e716b2c3f02f2edd5d93c708e1a5c`와 GitOps [Draft PR #89](https://github.com/ktcloud4-SL/labbit-gitops/pull/89)의 `handoff-candidates` 및 실제 Argo valueFiles를 별도 검토했다. AWS/Terraform plan·apply, CSI Pod Mount 실측, 최신 보안 Admit/Allow-Deny 시험은 실행하지 않았다. Infra의 Local Terraform Mock 34/34, Python 34, 10 Chart 렌더는 **Infra 작성 Audit 기록 인용**으로, 이 교차검토에서 독립 재실행한 것이 아니다.

## 후속 10/30 최신 Infra #38 commit `f4f431f` — 이전 감사 참조 갱신

**아래 표의 최초 검토 기준 `bfa748f`는 당시의 이력이며 최신이 아니다.** Infra Owner 서빈님의 후속 코드 변경([Infra Readiness 인수](https://github.com/ktcloud4-SL/labbit-infra/blob/f4f431f6a45bbf42a3e8060ea49fca1f007110b8/runbooks/operations/aws-osaka-delivery-infra-readiness.md))에 따라 다음 내용이 갱신됐다.

- **PSA Namespace 결함 소스 단계 해결:** `bootstrap/namespace.tf`의 Infra-owned `app_namespace` Helm Release가 Restricted v1.36/istio injection 라벨을 Namespace 최초 생성에 포함. Backend `create_namespace=false` 및 Namespace 선행 dependency. GitOps Namespace는 **절대 Apply/Prune하지 않는 라벨 비교 후보**. EKS 실제 Admission/외부 Actor 동시성은 계속 미검증.
- **Secret Contract:** SPC `objectVersionLabel=AWSCURRENT`와 Bootstrap `secret_version_contract`(raw-postgresql-dsn, value_managed_here=false, mount_proven=false) 명시. Infra는 여전히 Secret value를 생성하지 않음.
- **VPC CNI:** `NETWORK_POLICY_ENFORCING_MODE=standard` 정적 선언; **기동 직후 기본 허용 기간** 수용은 주희 Security, 실제 런타임 집행은 미실측. GitOps Web 80→8080 위험 유지.
- **RDS:** Infra foundation `delivery_handoff.security_contract.database_access`에 DB subnet CIDRs/SG/TCP5432 포함, `gitops_egress_approved=false`. 승인 전 GitOps NetworkPolicy 5432 Egress 미허용 유지. 추측한 DB IP/일괄 허용 규칙 생성하지 않음.
- **검증:** GitOps `check_infra_delivery_handoff.py`와 테스트들이 **최신 `f4f431f` 계약 필드 누락/드리프트 거부**를 수행하도록 변경. 이 대조는 synthetic metadata source consistency이며 EKS/DB/CSI/PSA 실시간 수용이 아님.

## 1. 정확한 경로 · 책임 경계

| 계약 | Infra PR #38 실제 선언 | GitOps PR #89 대응 | 판정 |
| --- | --- | --- | --- |
| Secret 사용 | `bootstrap/charts/backend-contract/templates/contract.yaml`: Namespace별 `SecretProviderClass: labbit-db-secret-provider`, `provider: aws`, `usePodIdentity: "true"`, `objectType: secretsmanager`, `objectAlias: db-dsn` | `handoff-candidates/backend-handoff-values.yaml`: CSI driver `secrets-store.csi.k8s.io`, `secretProviderClass=labbit-db-secret-provider`, `readOnly=true` | **정적 이름/설계 일치** |
| 파일 경로 | `bootstrap/outputs.tf`: `/var/secrets/labbit/db-dsn`, env `LABBIT_DATABASE_DSN_FILE` | `mountPath=/var/secrets/labbit`, env file path `/var/secrets/labbit/db-dsn` | **정적 경로 일치** (ASCP objectAlias `db-dsn`이 파일 이름) |
| 앱 실제 소비 | Infra는 Secret **값을 전달하지 않음** | App `internal/postgres/dsn.go`: `os.ReadFile` → `TrimSpace` → `pgxpool.ParseConfig`. Secret 버전은 **JSON 객체가 아닌 앱이 파싱 가능한 PostgreSQL DSN 원문**이어야 함 | 형식·실제 파일 읽기 미확인. 출력·로그에 값 노출 금지 |
| SA/Pod Identity | Infra `backend_contract`가 SA `osaka-backend` 생성, foundation Pod Identity association은 `backend_namespace` + `backend_service_account` 일치 기준 | Handoff Backend `serviceAccount.create=false,name=osaka-backend`; Web `create=true,name=osaka-web`; `labbit` Namespace 가정 | 정적 소유권 정합. 실제 Namespace 입력, association·Mount 미검증 |
| Secret sync 최소화 | Infra CSI `syncSecret.enabled=false`, `enableSecretRotation=true`, `tokenRequests`에 Pod Identity audience; SPC에 `secretObjects` 없음. Infra Render Audit에 CSI Secret write RBAC 부재 기록 | Handoff CSI volume mount이고 별도 Kubernetes Secret 참조·복사 설정 없음 | 원본 설정 일치. 실제 driver/rotation·재읽기 미검증 |
| 이전 Argo 경로 | Infra는 `Application`/Argo Sync 자동 등록하지 않음 | 실제 `argocd/backend-application.yaml`은 `values/backend-values.yaml`를 참조하며 그 값은 **`secretFileMounts: []`, `serviceAccount.create: true`, `replicaCount:0`**. 위 CSI/SA 후보는 **Argo valueFiles 미참조** | **의도적 미배포/차단**. 현 시점 `실제 연결 완료` 판정 금지 |

**실배포 전 별도 No-Go:** Infra `prerequisites/main.tf`의 Secrets Manager Secret 리소스는 **메타데이터만 생성**, `secret_value_created=false`를 출력한다. 승인된 Secret version·선택 리전·RDS writer endpoint·접근 권한·DB TLS/신뢰·로테이션/재접속이 없으면 Pod의 경로만 일치해도 정상 DB 사용 불가. 실제 Replica는 promote 전 read-only이며 `api,realtime` 역할만으로 API 쓰기 차단이 되지 않는다. 반드시 광근(Backend/Gate)·서빈(Infra/Data)의 승인/검증이 필요하다.

## 2. 전달된 보안 변경 4종 독립 소스 대조

- **관리자 경계:** Infra foundation은 EKS private endpoint + public endpoint 명시 CIDR을 사용하고, allowlist는 `/0` 및 주소 수 총합 `>= 2^32`를 거부하도록 선언한다. `0.0.0.0/1` **단독은 이 검증을 통과할 수 있으므로** 이 검사만으로 '좁은 관리자 CIDR만 허용'을 입증하지 않는다. **서빈+주희가 허가된 공인 source CIDR·최대 범위/소유·접근 방식**을 별도 확인해야 한다. 임의로 infra code를 바꾸지 않는다.
- **KMS/Secret/RDS 분리:** `prerequisites/main.tf`에서 `replica`와 `backend-secret`을 별도 KMS key로 생성하도록 설계했고 foundation은 Secret ARN·Secret KMS Decrypt Context를 제한한다. 실제 KMS grant/Secret Version/Replica 생성·Writer 승격/Account ID는 확인하지 않았다. 별도 키 강제가 기존의 임의 복호화 결함 수정이라는 뜻은 아니다.
- **CSI Sync 권한 제거:** `bootstrap/main.tf` `syncSecret.enabled=false`과 실제 Chart source의 `SecretProviderClass`에 `secretObjects` 없음. Infra 저장 감사는 실제 pinned Chart 10개 lint/render, CSI Secret write RBAC 부재를 보고했다. 현재 확인은 PR 소스/감사 대조이며 외부 Chart를 별도 독립 렌더하지 않았다.
- **WAF 초기 Count:** `prerequisites/main.tf` `waf_mode` default `count`. `block`은 별도 `waf_enforcement_approval_reference` 입력 필요. 그러나 **approval 문자열만으로 승인 사실을 검증하지 않음**, Count는 공격 차단/Osaka Public Entry 제한을 제공하지 않음. 최종 검증·승인은 Security/Infra/PM Owner.

## 3. GitOps PSA·VAP·NetworkPolicy 추가 교차검토

- **PSA:** `networking/namespace-osaka-proposal.yaml`에 `enforce/warn/audit=restricted`와 각각 `v1.36`. Backend/Web `runAsNonRoot`, `RuntimeDefault`, `allowPrivilegeEscalation=false`, `capabilities.drop=[ALL]`. **Infra의 `backend_contract.create_namespace=true`는 Namespace 생성 시 PSA 라벨 적용을 보장한다고 보이지 않는다.** 최초 Pod 전에 라벨 적용 소유권과 순서 합의 필요 (서빈 Infra + 주희 Security, 희철 Delivery).
- **VAP:** 현재 팀 Confluence 이전 기준은 실제 Labbit-specific 필요가 확인될 때만 VAP를 적용하는 P1/조건부 정책. 최신 Osaka에 채택된 정확한 Policy/Binding/negative admission 적용 증거는 확인하지 못함 (**NOT VERIFIED**). 정확한 기준/채택 여부는 현재 Security Owner 주희 결정, 희철은 결정된 기준을 Delivery에 반영한다. 추측한 Policy 생성 금지.
- **NetworkPolicy:** Osaka 전용 Ingress/Egress 4종은 Gateway Pod→Backend/Web:8080, DNS53/Istiod15012만 초기 허용하고 Prometheus9090/Alloy4318/직접 Web→Backend ingress 허용 없음. EKS/CNI 실 차단, 다른 Policy 합집합, Gateway label·Istio sidecar·RDS5432 및 필요한 최소 egress는 **실제 Owner 확인 전 No-Go**.
- **별도 신규 호환성 경고:** AWS EKS [VPC CNI NetworkPolicy 제한사항](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html)에 따르면 Service 포트=컨테이너 포트가 요구된다. Osaka Web은 `Service:80 → Pod:8080`이므로 `PENDING_CNI_PORT_PARITY`, Backend는 8080→8080. 진욱 Chart/Delivery 및 주희 Security 리뷰 전 Osaka-only 변경도 임의 진행하지 않는다.

## 4. 실제 다음 인수·검증 책임

| 순서 | 소유/검토 | 확인해야 하는 결과 |
| --- | --- | --- |
| 1. Security 기준 확정 | **이주희** (현재 Security Owner; 과거 지은님의 완료 Assignee와 구분) | Osaka에 필요한 VAP 존재/규칙·Binding 및 PSA/NP 허용·차단 Acceptance, Web 포트 영향 검토 |
| 2. Infra 준비 | **백서빈** (LBT-57) | Namespace/SA/PodIdentity/Secret version, RDS 목적지·승격/TLS/SG, VPC CNI enforcing mode, 관리자 승인 CIDR, 실제 인수 Output |
| 3. Delivery 안전한 후보 | **박희철** (LBT-59) | 승인 Output과 후보의 DSN/CSI·SA/Pod labels·Web Port·VirtualService 대조, 승인 전 Draft/Replica0/Argo 미등록 유지 |
| 4. 공통 Chart 영향 | **이진욱** (Seoul Platform/GitOps 원소유, 인수 자문) | Backend 선택형 Recreate·Web Port가 공통 Chart/Seoul에 미치는 영향/회귀 |
| 5. 데이터·업무 안전성 / 실행 승인 | **광근** Backend·PM 조율, 서빈 Infra/Data, 공식 G5/G6 승인자 별도 결정 | Writer/Provider Fencing, accepted/UNKNOWN Reconciliation, S2 Control-only, 운영비/실행 승인 |

**판정:** Infra PR #38 보안 변경의 **소스 선언을 확인**했고 GitOps의 **비배포 CSI 후보와 DSN 계약은 정적으로 일치**한다. 실제 Argo 활성 값에는 아직 반영되지 않았으므로 **Delivery 연결·G5/실환경 Acceptance 미완료**. 공통 Chart·Infra PR·Seoul·Local·DB·AWS·Argo 모두 이 교차검토에서 변경하지 않는다.

### 재현/근거

- [Infra `bootstrap/backend-contract` 소스](https://github.com/ktcloud4-SL/labbit-infra/blob/bfa748fc517e716b2c3f02f2edd5d93c708e1a5c/aws/terraform/environments/osaka/bootstrap/charts/backend-contract/templates/contract.yaml)
- [Infra `bootstrap/main.tf`](https://github.com/ktcloud4-SL/labbit-infra/blob/bfa748fc517e716b2c3f02f2edd5d93c708e1a5c/aws/terraform/environments/osaka/bootstrap/main.tf)
- [Infra `bootstrap/outputs.tf`](https://github.com/ktcloud4-SL/labbit-infra/blob/bfa748fc517e716b2c3f02f2edd5d93c708e1a5c/aws/terraform/environments/osaka/bootstrap/outputs.tf)
- [Infra 10/30 Security Audit](https://github.com/ktcloud4-SL/labbit-infra/blob/bfa748fc517e716b2c3f02f2edd5d93c708e1a5c/runbooks/evidence/2026-10-30-LBT-57-security-audit.md)
- [GitOps Backend Handoff 값](../handoff-candidates/backend-handoff-values.yaml) 및 [기존 inert 값](../values/backend-values.yaml)
- [App 실제 `LoadDSN`](https://github.com/ktcloud4-SL/labbit-app/blob/main/internal/postgres/dsn.go)
- [AWS Secret objectAlias 공식 설명](https://docs.aws.amazon.com/secretsmanager/latest/userguide/ascp-examples.html)
- [GitOps 이전 Source/Output synthetic test](../tests/test_infra_pr38_handoff.py), [현재 Helm Handoff Render 검사](../tests/verify_handoff_candidate_render.py), [Security Owner 인수](../networking/README-osaka-security-review.md)

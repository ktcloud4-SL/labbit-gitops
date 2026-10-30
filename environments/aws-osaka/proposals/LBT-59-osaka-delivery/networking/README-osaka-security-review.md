# LBT-59 Osaka 보안 인수 — 비배포 후보 (2026-10-30)

## 2026-10-30 · 주희 Security 추가 회신: Web 포트 정합 후보

- Security 의견에 따라 비배포 Web 두 values의 Service port와 targetPort를 8080으로 통일하고, 일반 VirtualService Web destination도 8080으로 맞춤. Gateway 외부 포트는 변경하지 않음.
- 포트 정합은 소스 단계 검사이며, EKS VPC CNI 집행·Gateway 통신·허용/차단·Browser 검증이나 진욱 Chart/PR #96 인수 완료가 아니다. PR #96 Web 포트는 별도 조율 필요.
- Backend Pod의 Secrets Manager용 TCP443은 기존처럼 추가하지 않음. 실제 ASCP/Pod Identity 경로·Secret mount/rotation 및 Backend의 별도 AWS 직접 호출 가능성은 실환경 확인 필요.
- RDS5432는 승인된 Infra Output/CIDR 및 Security 승인 전까지 기존 정책에서 미허용 유지. Draft·replicas 0·Argo 미등록·실제 AWS 미적용; G5/G6 미승인.
- 아래 과거 Web 80→8080 및 두 기술 확인 대기 기술은 해당 시점 이력으로, 이 항목이 현재 후보 상태를 우선한다.

## 2026-10-30 · 주희 Security 회신 인수 — 방향 수용 / 두 기술 확인 대기

**출처:** 사용자가 이 채팅에 전달한 주희님의 Discord 답장. GitHub Approve·실 AWS 검증·G5 실행 승인이 아니라 배포 전 Security 검토 의견이다. 검토 기준 GitOps HEAD 0cdfe84, Infra #38 f4f431f. 아래 과거의 "VAP 필요 여부 회신 대기"보다 이 절이 우선한다.

| 회신 항목 | 현재 인수 판단 | 다음 조치 |
| --- | --- | --- |
| 별도 VAP 추가 없이 PSA Restricted v1.36 유지 추천 | 현재 Osaka 앱 보안 방향으로 수용. 추가 VAP 미작성. Namespace Owner는 계속 Infra | Sidecar/init 포함 실제 EKS Admission 및 Restricted 거부 시험은 주희·서빈 확인 전 미검증 |
| Gateway 최소 Ingress, Web→Backend 직접 접근 미허용, 4318/9090 관측 허용 제외에 동의 | 기존 4종 후보와 일치; 규칙 변경 불필요 | 실제 Gateway/Pod 라벨·다른 정책의 허용 합집합·L3/L4 Allow/Deny 확인 |
| CoreDNS UDP/TCP53·Istiod TCP15012 확인 요청 | 현재 Backend/Web Egress에 모두 있음 | 현재 실행 코드를 고치지 않음; 실제 DNS/Istio 통신은 별도 인수 |
| Backend→RDS TCP5432 | 필요한 경로라는 방향 확인. 실제 CIDR·Output/SG·정책 폭 승인은 미확정 | 기존 review-only 생성기 유지. 비민감 실제 Output과 목적지 승인 후 별도 적용 변경 |
| Secrets Manager/KMS TCP443 | 실제 호출 주체/목적지 재확인 필요 | CSI/ASCP·Pod Identity 구성요소와 Backend Pod 경로를 분리하고, 미확인 Backend 전체443/0.0.0.0/0 추가 금지 |
| Web Service80→Pod8080 완전 호환·수정 불필요 의견 | AWS 공식 문서의 포트 일치 제약과 상충; **PENDING_CNI_PORT_PARITY 유지** | 공식 문서·정확한 CNI 버전을 주희/진욱/서빈과 대조. 포트 조정 시 Osaka values·VirtualService·검사·Seoul 영향까지 함께 검토 |

### Web 포트 — 호환 PASS로 올리지 않는 근거

[AWS EKS NetworkPolicy 공식 Considerations](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html)의 Network Policies 항목은 **Service port와 container port가 같아야 한다**고 명시한다. 일반 Kubernetes의 80→8080 매핑 가능성과 이 VPC CNI 지원 제약은 구분한다. 현재 web-ingress:8080 선언만으로 공식 제약 해소나 실제 성공을 보장하지 않는다. 기존 포트 검사와 **PENDING_CNI_PORT_PARITY**를 제거하지 않았고 Service/VirtualService/공통 Chart도 변경하지 않았다. 실제 실패를 관측했다는 뜻도 아니다.

### TCP443 — 권한 주체와 네트워크 호출 주체 분리

Infra bootstrap은 CSI Driver·ASCP를 **kube-system**에 설치하고 Backend는 labbit의 CSI 파일 /var/secrets/labbit/db-dsn을 소비한다. App [LoadDSN](https://github.com/ktcloud4-SL/labbit-app/blob/dde96236feae1ce05cbf5b26c0abf9a1bbc49bdd/internal/postgres/dsn.go)은 DSN 파일을 읽는다. [CSI 공식 구조](https://secrets-store-csi-driver.sigs.k8s.io/concepts.html#how-it-works)에서는 node Driver가 Provider와 gRPC로 통신해 외부 Secret을 가져와 파일로 마운트한다.

따라서 Pod Identity의 앱 ServiceAccount 권한을 사용한다는 사실만으로 AWS API 소켓이 Backend Pod에서 생성된다고 판단하지 않는다. 현재 구조에서는 AWS 호출이 ASCP 측에서 발생하는 것으로 검토하되, **정확한 배포 버전의 Provider/Agent 네트워크·Endpoint·SG·DNS 및 직접 KMS API 필요 여부**는 Infra/Security가 확인한다. Backend 자체의 추가 AWS SDK 호출이 있다면 그 경로는 별도다. 실제 Secret mount/rotation/DB 연결은 아직 미검증이며 broad TCP443을 새로 허용하지 않는다.

**현재 상태:** 의견 수령·정적 경로 대조만 완료. RDS 후보는 계속 REVIEW_ONLY_NOT_APPROVED, gitops_egress_approved=false; Draft·replicas0·Root 미등록·미배포·G5/G6 미승인. 다른 채팅에서 처리 중인 Infra/RDS 작업과 겹치지 않도록 이번 변경은 이 보안 인수 문서에만 한정한다.

**서빈님 보안 피드백 대상, Draft PR #89 한정.** [Osaka NetworkPolicy 후보](networkpolicy-osaka-proposal.yaml)는 별도 제안 파일로, 현재 Argo Root/Application/Helm valueFiles/활성 Bootstrap에서 참조하지 않는다. 적용·병합·G5 실행·운영 리소스 변경을 승인하지 않는다.

## 2026-10-30 후속 Infra PR #38 업데이트 · HEAD f4f431f (이전 미해결 입력 정정)

- **Namespace 최초 PSA 생성 순서 — 소스 단계 해결:** Infra bootstrap에 별도 `helm_release.app_namespace` + `app-namespace` Helm Chart가 추가되어 `labbit` Namespace를 **enforce/warn/audit Restricted v1.36 + istio-injection** 라벨과 함께 생성한다. `backend_contract.create_namespace=false`이며 선행 `depends_on=[app_namespace,...]`로 순서가 선언됐다. **Infra가 생성·삭제/소유권의 단일 Owner**. 이 GitOps `namespace-osaka-proposal.yaml`은 대조용이며 Argo Apply/Prune·CreateNamespace·managedNamespaceMetadata 금지. 실 AWS 적용/Sidecar 포함 Admission negative test는 주희/서빈 확인 후에만 PASS.
- **Secret/DSN 인수 추가:** Infra SPC가 `objectVersionLabel: AWSCURRENT`를 명시. Bootstrap `delivery_handoff.secret_version_contract`에 stage=`AWSCURRENT`, format=`raw-postgresql-dsn`, value_managed_here=false, mount_proven=false를 추가. 파일 경로 `/var/secrets/labbit/db-dsn`·SA `osaka-backend`는 기존 정적 후보와 일치. 실제 Secret VersionId/파일 주입·DB 읽기는 계속 미검증.
- **CNI 초기 허용 위험이 명시됨:** Infra addon `NETWORK_POLICY_ENFORCING_MODE=standard` 선언 및 foundation `security_contract.network_policy`에 `startup_default_allow=true`, `runtime_enforcement_proven=false`. 별도 새 정책의 실제 집행 근거는 아니고, 부트스트랩 시 노출 구간 수용/대안은 주희 Security 리뷰 필요. 강제로 strict 변경하지 않는다.
- **RDS 후보 목적지 인수:** Foundation `security_contract.database_access`에 승인 입력 기준 DB subnet CIDR·Destination SG·Node SG·TCP 5432를 제공하고 `gitops_egress_approved=false`. **기존 Osaka NetworkPolicy는 의도대로 RDS5432 미허용**을 유지. 해당 목적지·SG 범위, 추가 PodIdentity/sidecar 통신 및 L3/L4 실제 경로를 서빈·주희 확인 전에는 규칙 추가 금지.
- **교차 계약 검사 보강:** `tests/check_infra_delivery_handoff.py`와 `test_infra_pr38_handoff.py`는 새 Namespace 단일 Owner·PSA·Secret version·standard CNI·RDS 5432 인수 필드와 미검증 상태를 fail-closed 정적 검사. **원본 실제 AWS Output이 아니라 최신 Infra Draft 코드 기준의 synthetic input 검사**임을 유지. [Infra 최신 인수서](https://github.com/ktcloud4-SL/labbit-infra/blob/f4f431f6a45bbf42a3e8060ea49fca1f007110b8/runbooks/operations/aws-osaka-delivery-infra-readiness.md).
- **미해결:** VAP 추가 없이 PSA 유지 권고는 수령했으나 실제 Admission/Allow-Deny, Web `Service80→Pod8080` CNI 포트 호환성, 진욱 common-app `Recreate`, RDS 실제 Egress/Secret/WSS/Fencing 및 G5 실행 GO. 여전히 Draft·Argo 미등록·Replica0·AWS 미적용.

---

## 2026-10-30 서빈님 후속 인수 — RDS TCP5432 최소 Egress 검토 후보

서빈님이 [Infra Draft #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38)에서 **Namespace 선행 Restricted v1.36, AWSCURRENT, CNI standard, RDS subnet/SG/5432 Output을 반영**했고 GitOps의 Namespace 중복 방지·SA/CSI·RDS 최소 Egress를 확인 요청했다. 첫 두 항목은 이 Draft의 기존 정적 검사로 확인 완료(실 AWS 확인 아님). RDS는 아래 **검토 전용 후보 생성기**를 추가했다.

- [`tests/prepare_rds_egress_review.py`](../tests/prepare_rds_egress_review.py)와 [부정/정상 회귀 테스트](../tests/test_rds_egress_review.py)는 **Owner가 확인한 비민감 foundation `delivery_handoff` JSON의 `security_contract.database_access.destination_subnet_cidrs`**에서만 목적지를 읽는다. GitOps에 DB IP/CIDR을 임의로 하드코딩하지 않는다.
- `NetworkPolicy` 내 **Backend Pod (`common-app/osaka-backend`)만 선택**, 목적지 `ipBlock`은 승인 검토용 DB subnet CIDR들만, 포트는 **TCP 5432만** 명시. Web용 RDS 규칙이나 0.0.0.0/0·9090·4318 Egress를 만들지 않는다. CIDR은 **RFC1918 대역(`10/8`, `172.16/12`, `192.168/16`)에 완전히 포함된** 정확한 network address·보수적 `/24`~`/30`·8개 이하·비중복으로 제한한다. Python `is_private`에는 루프백(127/8)·링크로컬(169.254/16)·테스트넷도 포함될 수 있어 사용하지 않는다. SG ID 정규 형식/region/namespace/PSA/CNI & `gitops_egress_approved=false` 계약 불일치 시 후보조차 출력하지 않는다. 더 큰 subnet 등 실제 입력이 필요하면 **확인 후 정책을 리뷰해서 변경**하지, 제한을 우회하지 않는다.
- 출력은 **Kubernetes Manifest 자체가 아닌 JSON Envelope**(`status=REVIEW_ONLY_NOT_APPROVED`, `candidate_apply_authorized=false`, `g5_go=false`, `aws_verified=false`)의 중첩 `kubernetes_network_policy_candidate`이다. `kubectl apply`·Argo·Terraform·AWS·DB 실행이나 자동 file write 없음. 기존 [4개 Osaka NetworkPolicy](networkpolicy-osaka-proposal.yaml)에는 **RDS 5432가 여전히 미허용**. Synthetic fixture CIDR은 테스트에서만 사용하고 실제 승인 IP/SG가 아니다.
- **중요:** RFC1918 대역 검사는 실제 Osaka VPC에 속하는 DB Subnet이라는 증명이 아니다. 승인된 Infra 실제 `network.cidr`/database subnets, SG·Route를 대조해야 하며, subnet `ipBlock`은 단일 RDS IP보다 넓고 DB와 같은 Subnet 내 다른 TCP5432 목적지까지 후보상 허용한다. **Kubernetes NetworkPolicy로 SG ID를 강제하지 못한다.** SG·NACL·Route·EKS CNI/PolicyEndpoint/추가 NP 합집합·Istio sidecar 실제 경로·RDS TLS/자격·Writer/Fencing은 **서빈 Infra + 주희 Security** 실제 검증/승인이 필요하며, Output의 `gitops_egress_approved=false`는 그대로 유지한다. 현재 AWS 적용·Owner RDS Egress 정책 승인 없음.
- 검토 방법: `python environments/aws-osaka/proposals/LBT-59-osaka-delivery/tests/prepare_rds_egress_review.py --sanitized-foundation <approved-nonsecret-json>`. **Terraform state/Secret/전체 원본 Output을 넣지 말 것.** 일치하면 Review JSON만 표시, 계약 불일치 시 `INVALID_HANDOFF`/exit1. 테스트는 `pytest -q .../tests/test_rds_egress_review.py`. 실제 클러스터에 적용할 때는 별도 Owner 승인·Activation PR/실측 검증이 먼저다.

## 1. 보안 계약

- **PSA:** Namespace `labbit`의 `enforce/warn/audit=restricted`, 세 가지 `*-version=v1.36`을 유지해야 한다. Local 현재 선언 `apps/local/namespace.yaml`을 참고 기준으로만 읽는다. Osaka 실제 Namespace가 같은 Admission 기준을 적용하는지 **Infra/Security Owner가 배포 전/후 직접 확인**한다. 이 제안은 Namespace를 만들거나 PSA를 변경하지 않는다.
- **VAP:** 10/30 주희 회신의 **별도 VAP 추가 없이 PSA Restricted v1.36 유지 권고**를 현재 방향으로 인수한다. 기존 VAP/Binding을 삭제·완화하거나 실제 부재·집행 성공을 주장하지 않는다. Namespace/Sidecar를 포함한 실제 PSA Admission은 여전히 미검증이다.
- **Workload Restricted 적합성:** Backend/Web 후보의 `runAsNonRoot: true`, `seccompProfile: RuntimeDefault`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`과 비루트 UID를 유지한다. Istio sidecar/추가 init/ephemeral 컨테이너도 실제 서버 측 dry-run Admission에서 검사한다. 이는 정적 값 검사일 뿐 EKS Admission 통과 증거가 아니다.
- **NetworkPolicy:** Backend/Web 전용 4개 Ingress/Egress 정책. 정확한 `app.kubernetes.io/name=common-app`와 `app.kubernetes.io/instance=osaka-{backend,web}` Pod만 선택한다. Namespace 전체에 `podSelector: {}`를 걸지 않는다.
  - 두 앱의 Ingress: `istio-system`의 `istio=ingressgateway` Pod → TCP 8080 **만** 허용.
  - 두 앱의 Egress: `kube-system` CoreDNS UDP/TCP 53, `istio-system` Istiod TCP 15012 **만** 초기 후보에서 허용.
  - Osaka에는 별도 관측 스택이 없으므로 **Prometheus → Backend TCP 9090 및 Backend → Alloy TCP 4318 허용 없음**. 서울/Local의 관측 정책과 분리한다.
  - **Web Pod → Backend Pod 직접 접근 허용 없음.** 사용자 Browser가 공개 HTTPS로 Gateway를 거쳐 Backend REST/WSS로 접근하는 경로와 Web 서버의 Pod 간 직접 연결은 구별한다.
  - Backend → **RDS TCP 5432는 현재 미허용**. 실제 Osaka Replica/전환 DB 목적지·CNI NetworkPolicy 동작·Istio egress 경계가 승인되면 **별도 최소 허용 규칙**을 검토해야 한다. 현재 후보 정책 적용 시 DB 연결이 차단될 수 있으므로 배포 준비가 완료된 것이 아니다. Local 고정 IP를 복사하거나 `0.0.0.0/0`로 열어 우회하지 않는다.

## 2. 검증과 인수 조건

1. **오프라인 (현재 가능):** `python -m pytest -q environments/aws-osaka/proposals/LBT-59-osaka-delivery/tests/test_osaka_security_contract.py`. NetworkPolicy YAML 구조·정확한 label selector·Gateway-only Ingress·DNS/Istiod-only Egress, observability 허용 금지, Restricted 후보 값을 검증하고 부정 Mutation을 거부한다. 전체 Draft CI에서도 해당 파일을 자동 수집한다.
2. **Owner 합의 (대기):** 서빈/보안 담당자가 Osaka Istio Gateway/Namespace/Pod 라벨, PSA v1.36, 채택 VAP·Binding, VPC CNI Policy controller/정책 집행, RDS 대상·DB/Connector/관리 트래픽과 최소 Egress 설계를 확정한다. 진욱님과 조율할 공통 Chart 변경이 필요한 경우 별도 리뷰/Seoul 회귀 후 처리한다. 현 NetworkPolicy 정책 자체는 **공통 Chart 변경 없이 별도 인수 가능**한 형태다.
3. **승인된 환경에서만 실행 (미실행):** Replica 0→활성화, Argo 등록, Secret/CSI/PodIdentity, EKS server dry-run·Admission, `kubectl get networkpolicy`·Pod Label/Endpoint 확인 및 CNI 정책 집행을 구분한다. Browser→Gateway→Web/API 정상 응답과 Web Pod→Backend:8080/9090, Web→Alloy:4318 불필요 직접 요청 차단을 실제 시간·출처·Evidence와 함께 측정한다. 다른 NetworkPolicy의 허용 규칙은 **합집합**이므로 기존 정책이 추가 허용을 제공하지 않는지 전수 확인한다. Sidecar가 TCP를 가로채므로 `nc -z` 단독 성공을 PASS로 인정하지 않는다.
4. **No-Go:** 정책만으로 앱 권한·DB Single Writer·Worker/Provider Fencing, WAF·TLS, 실제 Traffic/DR, RTO/RPO를 입증하지 않는다. Osaka DR G5/G6 및 DNS/DB 전환은 별도 승인 전 금지.


## 3. 재검토로 드러난 추가 선행조건 (10/30)

- **Namespace PSA 최초 순서/Owner — Infra PR #38 후속 코드에서 해결(정적):** 이전 HEAD에서는 `backend_contract.create_namespace=true`로 인한 무라벨 생성 위험이 있었으나, **최신 `f4f431f`에는 Infra-owned `app_namespace` 선행 Helm Release와 Restricted v1.36 라벨이 추가**되고 `backend_contract.create_namespace=false`로 수정됐다. 실제 적용/Admit·동시 다른 actor의 선행 Pod 생성, Namespace 변경·keep/prevent_destroy 수명주기는 **여전히 서빈 Infra + 주희 Security의 운영 검증 필요**. GitOps Namespace 후보는 대조용으로만 유지·Apply/Prune 금지.
- **Namespace/Pod Identity 일치:** Infra foundation의 `backend_namespace`는 운영 입력이며 bootstrap 기본은 `labbit`. GitOps 후보는 `labbit`으로 고정되어 있다. 승인 입력 `backend_namespace=labbit`, `backend_service_account=osaka-backend` 및 해당 Pod Identity association·SPC가 실제 리전에서 일치해야 한다.
- **VAP 정확한 해석:** 팀의 기존 [보안 Task 정리](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398776)는 VAP 추가 정책을 P1/조건부로 기록했고, G4 최소선 필수로 규정하지 않았다. 서빈님이 말한 '합의된 VAP 기준'의 실제 CEL 표현식, ValidatingAdmissionPolicy·Binding, matchConditions, validationActions·failurePolicy, 예외/운영 책임이 **Osaka에 구체적으로 확정됐는지 확인되지 않았다**. 기존 정책이 실제 존재하면 그 렌더와 **허용/거부 negative admission 테스트**까지 별도 인수해야 한다. 근거 없이 VAP를 임의 구현하거나 '기존 활성화됨'으로 표기하지 않는다.
- **AWS VPC CNI 선언과 집행은 별개:** Infra #38 `capacity/addons.json`은 VPC CNI `enableNetworkPolicy: "true"`를 선언하지만 실제 node-agent/PolicyEndpoint/로그와 정책 집행은 확인되지 않았다. AWS 공식 안내에 따르면 `standard` 모드에서는 새 Pod 시작 직후 정책 설치 전 기본 허용 구간이 있으며, `strict` 모드는 시작 시 기본 차단이어서 DNS/CoreDNS 등 선행 통신의 준비가 필수다. **선택한 enforcement mode, 첫 Pod 시작시 노출, CoreDNS/IngressGateway 정책, Istio CNI·Sidecar 경계와 AWS L3/L4 Allow/Deny evidence**를 G5 Owner가 확인한다. `NetworkPolicy` 단독 소스 검사는 런타임 차단 증거가 아니다.
- **필수 Egress 비어 있음은 계획된 No-Go:** RDS 5432 외에도 Pod Identity Agent/SecretProviderClass/Connector·관리 목적지, Istio proxy가 실제 필요로 하는 경로를 **런타임 호출 주체/목적지/포트/인증 주체 기준**으로 확정한다. 승인 없이 모든 목적지를 열거나 임의 CIDR을 추측하지 않는다. Backend의 9090은 프로브용 admin listener로 그대로 유지되지만 **Prometheus 원격 scraping 허용을 만든다는 뜻은 아니다**.
- **검사 강화:** `verify_osaka_security_render.py`는 기본/Infra handoff 후보 **실제 Helm Deployment·Service**의 Pod selector와 Osaka 4종 NetworkPolicy의 selector/port/Replica 0 계약을 함께 검사한다. `test_osaka_namespace_security.py`는 Osaka PSA 세 모드의 Restricted v1.36 및 downgrading 반례를 검증한다. 역시 비배포 정적 QA 한정.

공식 문서: [EKS VPC CNI 정책/초기 enforcing mode](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy-configure.html) · [EKS NetworkPolicy 제한](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html) · [Kubernetes NetworkPolicy additive 규칙](https://kubernetes.io/docs/concepts/services-networking/network-policies/). Infra Owner 소스: [PR #38 보안 handoff](https://github.com/ktcloud4-SL/labbit-infra/blob/feat/LBT-57-osaka-pre-g5/runbooks/security/aws-osaka-security-handoff.md).

**참고:** Local 원본 `platform/03-security/networkpolicy/local/{ingress,egress}.yaml`, 2026-10-16 보안 문서, Infra Draft #38, LBT-111(Seoul Allow/Deny 별도 실측 경계), LBT-59·60.


## 4. 2026-10-30 Jira/RACI 확인: 승인·구현·검증 Owner를 구분

**실행 SSOT:** [Jira](https://samsunglions.atlassian.net/jira/software/projects/LBT/boards/100). **역할 SSOT:** [Confluence Ownership & Decision Rights(10/27 7인 체제)](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19497282). 과거 LBT-39/109/111의 오지은 Assignee는 **완료 당시 이력**이며 현재 Osaka Security 실무 호출 대상이 아니다. Security 미완료는 **이주희** 인수.

| 결정·검증 항목 | 실제 담당(Owner) | 희철 범위와 다음 인수 |
| --- | --- | --- |
| Osaka Infra `app_namespace` Namespace 선행 Restricted v1.36 라벨·`backend_contract.create_namespace=false`·실제 EKS Admission·`backend_namespace=labbit` 확인 | **백서빈** (LBT-57 Infra/Data) 구현/실행, **이주희** Security 실제 검증. 이진욱은 공통 Chart 자문 | Infra 단일 Namespace Owner는 코드에 반영. 희철은 비배포 GitOps 후보와 Output을 대조하고 실제 Admission·정식 승인 전 Activation 금지 |
| PSA Restricted v1.36, VAP 적용 필요 여부/정확한 정책 및 Binding/거부 증거, Security 최소 허용·차단 정책 검토 | **이주희** (Security Owner, LBT-40 인수). LBT-39/109 과거 Assignee 오지은은 현재 실행 조직 제외 | 희철은 Delivery에서 Namespace/Workload값 유지·검사 작성, 주희 결정 없이 신규 VAP/예외 생성 금지 |
| Osaka VPC CNI `enableNetworkPolicy`, enforcement mode·CNI/Node/Pod Identity·RDS/SG 최소 목적지·Output | **백서빈** (LBT-57 Infra). 정책 집행/Allow-Deny Acceptance 기준은 **이주희** | 희철은 현재 정책 source/Pod Label 검증, 실제 적용 전 Infra/Security 함께 합의. 5432 및 다른 필요한 egress는 검토 전 미허용 |
| Osaka App NetworkPolicy 비배포 후보·서비스 호스트/포트·라우팅/Argo 인수 및 DR Delivery | **희철** (LBT-59). Security 검토는 주희, Infra 출력은 서빈 | 본 Draft에서만 구현·테스트. 0 replicas/미등록 유지 |
| 공통 `common-app` Chart 변경, Web 포트 변경 시 Seoul/Local 회귀, Backend 선택형 Recreate | **이진욱** (Seoul Delivery/GitOps Chart Owner, 1회 인계/리뷰). Osaka 후보 변경 자체는 희철 책임 | 공통 Chart 직접 수정 금지; Osaka-only values/VS 수정 가능성도 진욱 영향 검토 후 승인 |
| G5/G6 GO/No-Go·유료 실행·비용 승인 | **광근** PM/Ops 조율, **최종 G5/G6 Approver/DRI 미지정** (Confluence) | 희철/서빈 Jira Assignee가 자동으로 실행 승인자가 되는 것은 아님 |

**신규 발견: AWS VPC CNI Service 포트 계약 검토(HOLD).** 현재 Osaka Web의 `Service.port=80`, `Service.targetPort=8080`, `Pod.containerPort=8080`은 일반 Kubernetes 매핑으로서는 유효하지만, AWS VPC CNI NetworkPolicy [EKS 공식 제한사항](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html)과 [CNI 공식 FAQ](https://aws.github.io/amazon-vpc-cni-k8s/docs/network-policy-faq.html)는 네트워크 정책 환경에서 **Service port와 container port 일치**를 요구한다. 따라서 실제 Osaka에서 이미 장애가 난 것이라고 주장하지 않되, **주희(Security NP)와 진욱(Chart/Web)·희철(Osaka Delivery)**이 승인 전 검증/조정할 **PENDING_CNI_PORT_PARITY**로 명시한다. `tests/check_vpc_cni_service_port.py`를 기본/후보 Helm 렌더 CI 양쪽에 추가하여 이 경고를 자동 출력한다. Web을 8080으로 변경하려면 Osaka-specific values, VirtualService destination, 렌더 검증, Seoul/Local 영향·Ingress Gateway routing을 함께 검토해야 한다. 이 PR에서 임의로 공통 Chart 또는 운영값을 바꾸지 않는다.

**증거 해석:** VPC CNI `enableNetworkPolicy=true` 선언만으로 정책 집행은 증명되지 않는다. AWS 공식 [시작 시 집행 설정](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy-configure.html)은 `standard`에서 정책 준비 전 일시적 기본 허용, `strict`에서 기본 차단 및 CoreDNS 등 선행 Policy 필요를 구분한다. Kubernetes NetworkPolicy는 기본 **허용 규칙 합집합**이므로 Web→Backend가 실제 막히는지 운영 환경에서 다른 정책과 겹쳐 점검해야 한다. 실제 CNI/PolicyEndpoint·Gateway label/Service/Pod·앱 동작·Allow/Deny 실측은 **주희 + 서빈**의 운영 인수 이후, 희철의 Delivery 확인으로 이어진다.


# LBT-59 Osaka 보안 인수 — 비배포 후보 (2026-10-30)

**서빈님 보안 피드백 대상, Draft PR #89 한정.** [Osaka NetworkPolicy 후보](networkpolicy-osaka-proposal.yaml)는 별도 제안 파일로, 현재 Argo Root/Application/Helm valueFiles/활성 Bootstrap에서 참조하지 않는다. 적용·병합·G5 실행·운영 리소스 변경을 승인하지 않는다.

## 1. 보안 계약

- **PSA:** Namespace `labbit`의 `enforce/warn/audit=restricted`, 세 가지 `*-version=v1.36`을 유지해야 한다. Local 현재 선언 `apps/local/namespace.yaml`을 참고 기준으로만 읽는다. Osaka 실제 Namespace가 같은 Admission 기준을 적용하는지 **Infra/Security Owner가 배포 전/후 직접 확인**한다. 이 제안은 Namespace를 만들거나 PSA를 변경하지 않는다.
- **VAP:** 보안팀이 합의한 ValidatingAdmissionPolicy/Binding의 실제 적용범위·예외·failurePolicy를 별도로 인수한다. **현재 코드/자료만으로 Osaka에 활성화된 VAP 규칙을 입증할 수 없어 NOT VERIFIED**. 확인 없이 VAP를 신규 작성하거나 비활성화/완화하지 않는다. PSA와 VAP는 별개 Admission 계층이다.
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

- **Namespace PSA 생성 순서/Owner Gap:** [Osaka Restricted Namespace 후보](namespace-osaka-proposal.yaml)는 비배포 선언일 뿐이다. 최신 Infra Draft #38의 `bootstrap/main.tf`는 `helm_release.backend_contract.create_namespace=true`로 앱 Namespace를 먼저 만들 수 있지만, 해당 경로 자체가 `pod-security.kubernetes.io/*` 라벨을 부여한다는 근거는 없다. **어떤 Owner가 Namespace 생성 직후, 최초 앱 Pod Admission 전에** Restricted v1.36 enforce/warn/audit를 설정할지 서빈·진욱·보안 담당자 협의가 필요하다. Replica 0이라고 해도 CSI/SA와 향후 추가 Job/Pod 등 별도 객체의 Admission 검토는 면제되지 않는다. 제안 Namespace를 기존 Infra/Argo 소유 리소스와 무작정 중복 적용하지 않는다.
- **Namespace/Pod Identity 일치:** Infra foundation의 `backend_namespace`는 운영 입력이며 bootstrap 기본은 `labbit`. GitOps 후보는 `labbit`으로 고정되어 있다. 승인 입력 `backend_namespace=labbit`, `backend_service_account=osaka-backend` 및 해당 Pod Identity association·SPC가 실제 리전에서 일치해야 한다.
- **VAP 정확한 해석:** 팀의 기존 [보안 Task 정리](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398776)는 VAP 추가 정책을 P1/조건부로 기록했고, G4 최소선 필수로 규정하지 않았다. 서빈님이 말한 '합의된 VAP 기준'의 실제 CEL 표현식, ValidatingAdmissionPolicy·Binding, matchConditions, validationActions·failurePolicy, 예외/운영 책임이 **Osaka에 구체적으로 확정됐는지 확인되지 않았다**. 기존 정책이 실제 존재하면 그 렌더와 **허용/거부 negative admission 테스트**까지 별도 인수해야 한다. 근거 없이 VAP를 임의 구현하거나 '기존 활성화됨'으로 표기하지 않는다.
- **AWS VPC CNI 선언과 집행은 별개:** Infra #38 `capacity/addons.json`은 VPC CNI `enableNetworkPolicy: "true"`를 선언하지만 실제 node-agent/PolicyEndpoint/로그와 정책 집행은 확인되지 않았다. AWS 공식 안내에 따르면 `standard` 모드에서는 새 Pod 시작 직후 정책 설치 전 기본 허용 구간이 있으며, `strict` 모드는 시작 시 기본 차단이어서 DNS/CoreDNS 등 선행 통신의 준비가 필수다. **선택한 enforcement mode, 첫 Pod 시작시 노출, CoreDNS/IngressGateway 정책, Istio CNI·Sidecar 경계와 AWS L3/L4 Allow/Deny evidence**를 G5 Owner가 확인한다. `NetworkPolicy` 단독 소스 검사는 런타임 차단 증거가 아니다.
- **필수 Egress 비어 있음은 계획된 No-Go:** RDS 5432 외에도 Pod Identity Agent/SecretProviderClass/Connector·관리 목적지, Istio proxy가 실제 필요로 하는 경로를 **런타임 호출 주체/목적지/포트/인증 주체 기준**으로 확정한다. 승인 없이 모든 목적지를 열거나 임의 CIDR을 추측하지 않는다. Backend의 9090은 프로브용 admin listener로 그대로 유지되지만 **Prometheus 원격 scraping 허용을 만든다는 뜻은 아니다**.
- **검사 강화:** `verify_osaka_security_render.py`는 기본/Infra handoff 후보 **실제 Helm Deployment·Service**의 Pod selector와 Osaka 4종 NetworkPolicy의 selector/port/Replica 0 계약을 함께 검사한다. `test_osaka_namespace_security.py`는 Osaka PSA 세 모드의 Restricted v1.36 및 downgrading 반례를 검증한다. 역시 비배포 정적 QA 한정.

공식 문서: [EKS VPC CNI 정책/초기 enforcing mode](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy-configure.html) · [EKS NetworkPolicy 제한](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html) · [Kubernetes NetworkPolicy additive 규칙](https://kubernetes.io/docs/concepts/services-networking/network-policies/). Infra Owner 소스: [PR #38 보안 handoff](https://github.com/ktcloud4-SL/labbit-infra/blob/feat/LBT-57-osaka-pre-g5/runbooks/security/aws-osaka-security-handoff.md).

**참고:** Local 원본 `platform/03-security/networkpolicy/local/{ingress,egress}.yaml`, 2026-10-16 보안 문서, Infra Draft #38, LBT-111(Seoul Allow/Deny 별도 실측 경계), LBT-59·60.

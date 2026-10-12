# LBT-108: Local PSA Baseline 적용 절차 (검토안)

**이 문서와 함께 준비한 `enforce=baseline` 매니페스트는 아직 클러스터에 적용하지 않는다.** `labbit` 네임스페이스는 현재 `restricted:v1.36`의 `warn`·`audit`만 사용한다. 이 절차는 사용자 검토와 클러스터 공통 네트워크·보안 담당자 리뷰를 거친 뒤 실행한다. 저장소의 [`CONTRIBUTING.md`](../../CONTRIBUTING.md)는 cluster-wide networking/security 변경에 관련 담당자 리뷰를 요구한다.

이 문서는 실행 순서를 검토하기 위한 초안이다. LBT-108은 실제 배포 manifest 기준 Evidence를 요구하지만, 별도의 긴 실행 문서까지 필수로 요구하지는 않는다. 변경 이유·실행 명령·결과는 PR 본문 또는 연결된 기존 검증 기록에 간결하게 남길 수 있다.

## 담당 경계부터 합의한다

기존 Istio base/istiod/ingressgateway와 라우팅 담당은 [LBT-134](https://samsunglions.atlassian.net/browse/LBT-134)의 이진욱이다. `common-app` 차트도 진욱의 기존 배포 작업에 포함된다. 이 초안은 Istio CNI 작업을 지은에게 추가 배정하는 근거가 아니다. CNI 전환의 필요성·일정·실행 담당은 기존 Istio 담당과 먼저 합의한다.

- 지은: SA/API 권한과 PSA 위반 원인 확인, 애플리케이션 보안 설정안, 허용·거부 및 정상 동작 검증.
- 기존 Istio 담당과 합의할 항목: Istio CNI 설치, 기존 `istiod` Helm release의 주입 설정 변경, 기존 진입·메시 경로 재검증.
- 공동 검토: 공통 `common-app` 차트 변경과 Backend/Web 재배포 순서.

담당 합의와 사전 검증 전에는 아래 설치·업그레이드 명령을 실행하지 않는다.

## AWS 이식성과 리뷰 범위

공통 [Local/AWS 설계](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/14385279)에 따라 기본 네트워크 CNI는 Local Cilium, AWS Amazon VPC CNI다. Istio CNI는 기본 CNI 뒤에 붙어 메시 트래픽 경로를 설정한다. 이 변경안은 Cilium 전용 정책이나 Cilium API를 사용하지 않으며 PSA는 Kubernetes 표준 Namespace 라벨로 적용한다. 후속 NetworkPolicy도 `networking.k8s.io/v1`만 사용한다. Local의 `cni.exclusive=false`는 현재 Cilium 연동값이며 AWS에 복사할 앱 계약이 아니다. EKS에서는 설치 환경값과 VPC CNI의 NetworkPolicy 활성화·정상/차단 결과를 따로 확인한다.

사용자 사전 검사 대상은 Baseline 적용 범위가 `labbit`에만 한정되는지, Restricted는 경고·감사로 유지되는지, CNI 준비 이전에는 정책을 병합하지 않는지, 실제 완료 시험과 미검증 항목이 구분되는지다.

기존 설정을 확인해 달라는 질문은 사전 조사로 해소했다. Istiod 사용자 지정 Helm values는 없고, 두 주요 ConfigMap은 Helm 설치 기록과 일치한다. 여섯 노드의 실제 CNI 설정 경로는 `/etc/cni/net.d/05-cilium.conflist`, binary 경로는 `/opt/cni/bin`이며 새 CNI chart의 hostPath와 맞는다. 현재 Istio 버전은 `1.30.5`, Cilium의 `cni.exclusive=false`도 이미 적용되어 있다. `root-app`은 Gateway/VirtualService를 관리하고 Istiod values 파일은 자동 적용하지 않는다.

진욱에게 요청할 리뷰는 공유 플랫폼 변경의 다음 세 가지 승인으로 좁힌다.

- 공식 Istio CNI agent와 7개 시스템 리소스를 추가하는 변경: 노드 시스템 권한, Pod/Node/Namespace 조회 및 Event 기록 RBAC, 기존 Istio 운영 계획과의 충돌 여부.
- `common-app`의 선택적 Pod 주석 지원과 두 앱의 현재 이미지 고정: 기존 차트·이미지 전달 흐름에서 이 변경을 수용할지. 현재 실행 소스 SHA와 registry SHA 태그·digest는 확인되어 있다.
- CNI 준비 → Istiod 변경 → 격리 허용/거부 시험 → GitOps PSA 병합의 적용 시점과 복구 순서: 다른 팀원의 테스트·배포 작업과 함께 조정할지.

공통 차트는 `podAnnotations`를 지정하지 않은 기본 렌더링을 기존 `origin/main`과 비교해 동일함을 확인했다. Backend/Web만 배포 표식을 지정하므로 두 앱은 의도적으로 새 Pod를 만든다.

Web의 registry `latest`가 현재 실행 이미지와 달라지는 것이 확인되어, 두 앱의 기존 SHA 태그와 실행 중인 digest를 함께 지정했다. 차트의 기존 이미지 템플릿으로 `repository:sha-tag@sha256:digest`가 생성되며 Kubernetes는 digest를 기준으로 이미지를 가져온다. 이 방식은 별도의 공통 차트 이미지 필드를 추가하지 않는다. 이번 보안 전환에서 앱 버전도 함께 갱신되는 것을 방지한다.

## 왜 Istio CNI가 먼저 필요한가

```text
현재:  앱 Pod 안의 istio-init(NET_ADMIN, NET_RAW) → PSA Baseline 위반
전환:  노드의 istio-cni-node가 트래픽 경로 설정 → 새 앱 Pod에 istio-init 없음
그다음: labbit Namespace에 PSA Baseline enforce 적용
```

Istio CNI는 기존 Cilium을 교체하지 않는다. Cilium이 Pod 네트워크를 만들고, Istio CNI는 그 뒤에 메시 트래픽 경로를 설정한다. [Istio 공식 문서](https://istio.io/latest/docs/setup/additional-setup/cni/)와 [PSA 통합 문서](https://istio.io/latest/docs/setup/additional-setup/pod-security-admission/)가 이 순서를 설명한다.

2026-10-12 확인한 Local 상태: Kubernetes `v1.36.4`, Cilium `1.20.2`의 `cni.exclusive=false` 및 DaemonSet `6/6`, Helm 설치된 Istio `1.30.5` (`istio-base`, `istiod`, `istio-ingressgateway`), Istio CNI DaemonSet 없음. Backend는 `appuser`(UID 100), Web은 root(UID 0)로 실행 중이다. 두 앱의 ServiceAccount 자동 API 토큰은 꺼져 있다.

## 1. 적용 전 기록

Control Plane에서 다음 명령의 결과를 기록한다. Helm revision은 롤백에 사용하므로 실제 값을 확인한다.

```bash
helm -n istio-system history istiod
helm -n istio-system get values istiod -o yaml
helm -n kube-system get values cilium -o yaml
kubectl -n kube-system rollout status ds/cilium --timeout=120s
kubectl -n labbit get deploy,pod
kubectl -n argocd get applications.argoproj.io backend web platform-networking
```

2026-10-12 조회에서 `istiod`의 설치 revision은 `1`이고 사용자 지정 Helm values는 비어 있었다. 실제 실행 직전에 다시 확인한다.

## 2. Istio CNI 설치와 Istiod 설정

현재 Istio와 같은 `1.30.5` chart를 사용한다. 실행 직전 설치 버전이 달라졌다면 이 버전으로 자동 되돌리지 않고 변경안을 다시 대조한다. 먼저 CNI가 여섯 노드에 준비됐는지 확인하고, 그다음 Istiod의 init container 주입을 끈다.

```bash
helm repo update istio
helm upgrade --install istio-cni istio/cni \
  -n istio-system --version 1.30.5 --wait --timeout 10m
kubectl -n istio-system rollout status ds/istio-cni-node --timeout=10m
kubectl -n istio-system get ds istio-cni-node

helm upgrade istiod istio/istiod \
  -n istio-system --version 1.30.5 --reuse-values \
  -f environments/local/platform/istiod-cni-values.yaml --wait --timeout 10m
kubectl -n istio-system rollout status deploy/istiod --timeout=5m
```

위 Helm upgrade는 검토된 `labbit-gitops` 저장소 루트에서 실행한다. Istio CNI chart `1.30.5`를 렌더링해 DaemonSet 이름이 `istio-cni-node`임을 확인했다. `istiod-cni-values.yaml`은 기존 `--set pilot.cni.enabled=true`와 같은 설정이며, 현재 root-app에는 이 파일을 자동 적용하는 연결이 없다. 위 설치·업그레이드 명령은 아직 실행하지 않았다. 새 Pod만 변경된 주입 설정을 받으므로, 기존 Backend/Web Pod의 `istio-init`은 이 시점에 남아 있다.

## 3. 격리된 네임스페이스에서 Baseline 입장 시험

실제 `labbit`를 차단하기 전에 임시 네임스페이스에서 Istio 주입 Pod가 Baseline 정책 아래 생성되는지 확인한다. 시험에 쓴 임시 네임스페이스만 삭제한다.

```bash
kubectl create namespace lbt108-psa-check
kubectl label namespace lbt108-psa-check \
  istio-injection=enabled \
  pod-security.kubernetes.io/enforce=baseline \
  pod-security.kubernetes.io/enforce-version=v1.36
kubectl -n lbt108-psa-check run psa-check \
  --image=busybox:1.36 --restart=Never --command -- sleep 300
kubectl -n lbt108-psa-check wait --for=condition=Ready pod/psa-check --timeout=120s
kubectl -n lbt108-psa-check get pod psa-check \
  -o jsonpath='{range .spec.initContainers[*]}{.name}{" "}{end}{"\n"}'
kubectl -n lbt108-psa-check run psa-deny-check \
  --image=busybox:1.36 --restart=Never \
  --overrides='{"spec":{"hostNetwork":true}}' --dry-run=server -o name
kubectl delete namespace lbt108-psa-check
```

합격 기준은 정상 Pod가 Ready이고 `istio-init`이 없으며, `hostNetwork=true`인 두 번째 시험이 `Forbidden`과 Baseline 위반 사유로 거부되는 것이다. 두 번째 명령의 실패가 예상 결과이며 위험한 Pod는 생성하지 않는다. 권한 없는 `istio-validation` init container가 생길 수 있고, `istio-proxy`는 네이티브 사이드카로 init container 목록에 보일 수 있다. 시험 실패 시 **Baseline 매니페스트를 병합하지 않고** 원인을 해결한다.

## 4. GitOps 변경 병합과 실제 앱 검증

위 단계가 통과한 뒤에만 이 변경안의 PR을 병합한다. GitOps는 `labbit` 네임스페이스에 `enforce=baseline:v1.36`을 설정하고, Backend/Web Pod 템플릿의 `security.labbit.io/psa-baseline-rollout: v1` 주석으로 두 Deployment를 재배포한다. `warn`·`audit`은 계속 `restricted:v1.36`으로 유지한다.

```bash
kubectl -n argocd get applications.argoproj.io root-app backend web
kubectl -n labbit rollout status deploy/backend --timeout=180s
kubectl -n labbit rollout status deploy/web --timeout=180s
kubectl -n labbit get pods -o wide
kubectl -n labbit get pods -o jsonpath='{range .items[*]}{.metadata.name}{" init="}{range .spec.initContainers[*]}{.name}{","}{end}{"\n"}{end}'
kubectl get namespace labbit --show-labels
for sa in backend web; do
  kubectl auth can-i list pods -n labbit --as="system:serviceaccount:labbit:$sa"
  kubectl auth can-i get secrets -n labbit --as="system:serviceaccount:labbit:$sa"
done
```

Backend `/readyz`와 Web `/healthz`가 각각 HTTP `200`인지 확인하고, 실제 Labbit 접속 경로도 시험한다. 두 앱 Pod에 `istio-init`이 없고, Ready 상태와 Istio 경유 통신이 유지되어야 한다. 실행 결과를 한국어 Evidence로 남긴 뒤 LBT-108 완료 조건을 판정한다.

## 실패 시 되돌리는 순서

GitOps 변경 병합 전 실패했다면 Baseline을 켜지 않는다. Istiod를 1단계에서 기록한 이전 revision으로 되돌리고 정상화한 뒤, 필요하면 Istio CNI를 제거한다.

```bash
helm -n istio-system rollback istiod <기록한-이전-revision> --wait
kubectl -n istio-system rollout status deploy/istiod --timeout=5m
helm -n istio-system uninstall istio-cni
```

GitOps 변경 병합 뒤 실패했다면 `enforce=baseline` 변경부터 PR로 되돌려 새 Pod 생성 차단을 해제한다. 실제 Pod와 서비스 정상화를 확인한 뒤 Istiod/CNI를 위 순서로 되돌린다. 기존 Pod의 보안 설정은 생성 시점에 결정되므로 재생성 여부를 함께 확인한다.

## Restricted의 남은 조건

이 단계의 목표는 **Baseline 차단 적용과 Restricted 적합성 평가**다. Restricted 차단까지 완료된다는 뜻은 아니다. 현재 Web 이미지는 root로 실행되고, 공통 차트에는 앱 컨테이너의 `runAsNonRoot`, `allowPrivilegeEscalation: false`, capabilities `drop: [ALL]`, Pod seccomp 설정이 없다. [Kubernetes Restricted 기준](https://kubernetes.io/docs/concepts/security/pod-security-standards/)을 충족하려면 Web 이미지의 비루트 실행과 두 앱의 securityContext를 별도로 수정·검증해야 한다. Istio CNI 전환 뒤 Restricted 경고를 다시 수집해 실제 부족 항목을 확정한다.

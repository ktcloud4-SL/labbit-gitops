# 애플리케이션의 Kubernetes 접근 보안 (LBT-108)

## 지금 적용된 것

`labbit` 네임스페이스의 Backend와 Web은 각각 `backend`, `web` ServiceAccount를 사용한다. 두 애플리케이션은 현재 Kubernetes API를 직접 호출할 필요가 없다. 따라서 공통 Helm 차트에서 ServiceAccount와 Pod 양쪽의 `automountServiceAccountToken`을 `false`로 설정했다. 이 설정은 Kubernetes API 인증 토큰이 애플리케이션 Pod에 자동으로 들어가는 것을 막는다.

```text
Backend Pod ── ServiceAccount: backend ── 자동 API 토큰 없음
Web Pod     ── ServiceAccount: web     ── 자동 API 토큰 없음
```

이미지 다운로드에 쓰는 GHCR Secret, Backend의 DB Secret, Istio가 명시적으로 주입하는 `istio-token`은 이 자동 API 토큰과 용도가 다르다. 현재 Pod에는 `kube-api-access-*` 볼륨이 없고 `istio-token`은 있다. 토큰 자동 마운트를 껐다는 사실만으로 모든 Secret이나 인증 정보가 사라졌다는 뜻은 아니다.

Backend와 Web ServiceAccount에 필요한 Kubernetes API 작업이 확인되기 전에는 Role이나 RoleBinding을 추가하지 않는다. 현재 확인한 `list pods`와 `get secrets` 요청은 두 계정 모두 `no`다. 이는 **이 두 요청의 권한 검사 결과**이며, 모든 API 권한을 전수 검사했다는 뜻은 아니다.

## Pod 보안 정책과 적용 순서

2026-10-12 사전 확인 시점에는 `labbit` 네임스페이스에 `restricted:v1.36`의 `warn`과 `audit`만 적용되어 있었다. 이 변경안은 **Istio CNI 준비와 격리된 Baseline 입장 시험을 통과한 뒤** `baseline:v1.36`의 `enforce`를 추가한다. `restricted` 위반은 계속 경고·감사 기록으로 확인한다. 실제 적용 순서와 되돌리는 방법은 [`LBT-108 Baseline 적용 절차`](LBT-108-baseline-rollout.md)에 있다.

사전 확인 시점에 Istio가 주입한 `istio-init` 컨테이너에는 `NET_ADMIN`, `NET_RAW` 권한이 있었다. 서버 측 `enforce=baseline` 사전 점검에서 기존 Backend/Web Pod에 `non-default capabilities` 경고가 나왔고 Istio CNI DaemonSet은 없었다. CNI 구성과 새 Pod 입장 시험 전에는 이 변경안을 병합하면 안 된다.

## 설정 위치와 재확인 방법

- 기본값: [`charts/common-app/values.yaml`](../../charts/common-app/values.yaml)
- ServiceAccount 설정: [`charts/common-app/templates/serviceaccount.yaml`](../../charts/common-app/templates/serviceaccount.yaml)
- Pod 설정: [`charts/common-app/templates/deployment.yaml`](../../charts/common-app/templates/deployment.yaml)
- 네임스페이스 보안 라벨: [`apps/namespace.yaml`](../../apps/namespace.yaml)
- 실제 클러스터 확인 결과: [`evidence/2026-10-12-LBT-108.md`](evidence/2026-10-12-LBT-108.md)
- Baseline 적용 절차: [`LBT-108-baseline-rollout.md`](LBT-108-baseline-rollout.md)

```bash
kubectl -n labbit get deploy backend web -o jsonpath='{range .items[*]}{.metadata.name}{" sa="}{.spec.template.spec.serviceAccountName}{" automount="}{.spec.template.spec.automountServiceAccountToken}{"\n"}{end}'
kubectl -n labbit get sa backend web -o jsonpath='{range .items[*]}{.metadata.name}{" automount="}{.automountServiceAccountToken}{"\n"}{end}'
for sa in backend web; do
  kubectl auth can-i list pods -n labbit --as="system:serviceaccount:labbit:$sa"
  kubectl auth can-i get secrets -n labbit --as="system:serviceaccount:labbit:$sa"
done
kubectl label namespace labbit pod-security.kubernetes.io/enforce=baseline --overwrite --dry-run=server -o name
```

마지막 명령은 서버 측 사전 점검이며 실제 네임스페이스 라벨을 변경하지 않는다.

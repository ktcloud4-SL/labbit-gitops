# Local 애플리케이션 접근 보안

- [`common-app`](../../charts/common-app/values.yaml)은 ServiceAccount와 Pod의 자동 API 토큰 마운트를 끈다. 명시적으로 마운트하는 DB Secret과 Istio 토큰은 별도다.
- [`labbit` Namespace](../../apps/namespace.yaml)는 PSA Baseline 차단과 Restricted 경고·감사를 선언한다. **Baseline은 Istio CNI 준비 후에만 적용한다.**
- [`Istiod CNI values`](../../environments/local/platform/istiod-cni-values.yaml)는 기존 Helm release에 수동으로 추가할 값이며 Argo CD가 자동 적용하지 않는다.

## 적용 순서

1. [협업 규칙](../../CONTRIBUTING.md)에 따라 기존 Istio 담당자 리뷰를 받고, 현재 설치 버전과 같은 CNI chart를 준비한다. 이 변경안의 기준 버전은 `1.30.5`다.
2. 모든 대상 노드의 CNI DaemonSet이 Ready인 뒤 기존 Istiod에 `pilot.cni.enabled=true`를 적용한다. 기존 values를 보존한다.
3. 임시 Baseline Namespace에서 정상 Istio Pod 허용과 `hostNetwork=true` Pod 거부를 시험한다.
4. 통과한 뒤 PSA 매니페스트를 병합한다. Backend/Web 재배포, 이미지 digest, readiness, 외부 접속과 로그·Trace 수집을 확인한다.

CNI 선행 시험 전에는 이 변경안을 병합하면 안 된다. Argo CD가 Namespace 차단 정책을 자동 적용하므로 새 앱 Pod가 거부될 수 있다.

Local은 Cilium, AWS는 VPC CNI를 사용한다. Local Backend/Web의 실제 Service 정책과 검증 경로는 [LBT-110 NetworkPolicy](networkpolicy/local/README.md)에 정리했다. PSA와 NetworkPolicy는 Kubernetes 표준 API를 유지하며 설치 환경값과 실제 허용·차단 결과는 AWS에서 별도로 재검증한다.

## 복구

문제 발생 시 PSA 차단 변경부터 Git으로 되돌린 뒤 Istiod를 이전 Helm revision으로 복구한다. 필요하면 그 이후 Istio CNI를 제거하고 앱 정상 동작을 확인한다.

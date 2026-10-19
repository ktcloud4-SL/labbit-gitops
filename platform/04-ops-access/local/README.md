# Local 운영 화면의 Tailscale 자동 배포

## 목적과 현재 단계

Operator 설치와 운영 화면 등록을 **Argo CD가 관리**하도록 준비한다. 매번 SSH로 Helm을 설치하거나 OAuth를 입력하는 운영 방식은 사용하지 않는다. 최초 1회 준비한 Local OAuth Secret과 기기 상태 Secret은 클러스터에 보존한다.

2026-10-16 실제 Local에서 최초 설치와 Grafana 연결을 검증했다. 2026-10-19 운영 화면 설정을 병합하고 기존 Operator·Ingress를 Argo CD에서 수동 동기화했다. **사용자가 `argocd-local`과 `grafana-local`에서 기존 계정으로 로그인했다.** 기존 `argocd-tailnet` Service를 삭제하자 중복 Tailscale 기기도 자동 제거됐다. 두 Service를 `ClusterIP`로 바꿔 직접 접속용 포트 `30443`·`30300`을 닫았다. 두 HTTPS 주소는 정상 응답한다. Operator와 운영 화면을 관리하는 두 Argo CD 앱의 자동 동기화는 꺼져 있다.

| 확인 항목 | 결과 |
|---|---|
| Operator | 공식 차트 `1.104.1`, Pod `1/1 Running` |
| Grafana·Argo CD 프록시 | 각각 `1/1 Running`, 상태 Secret 존재 |
| Grafana | `grafana-local.<기존 Tailnet 도메인>`에서 TLS 검증 성공, `/api/health`·`/login` 200, 미인증 `/api/user` 401. 기존 계정 로그인 후 Grafana 홈 확인 |
| Argo CD | `argocd-local` L7 Ingress의 TLS 검증 성공, 기존 계정 로그인 후 Applications 화면 확인 |
| 관리 상태 | `tailscale-operator`, `labbit-local-ops-access`, `platform-kube-prometheus-stack` 모두 `Synced / Healthy` |
| 직접 노출 | Argo CD `30443`, Grafana `30300` 제거. 두 Service는 `ClusterIP` |

## 자동 배포 흐름

```mermaid
flowchart LR
    G[검토 후 Git 병합] --> R[root-app]
    R --> O[Operator Application: 자동 Sync 중지]
    O -->|기존 리소스 diff 확인 후 수동 Sync| H[공식 Helm 차트]
    S[최초 1회 준비한 operator-oauth] --> H
    R --> U[운영 화면 Application: 자동 Sync 중지]
    U -->|기존 Ingress diff 확인 후 수동 Sync| I[Grafana / Argo CD Ingress]
    H --> P[프록시 Pod와 기기 자동 등록]
    I --> P
    P --> T[Tailnet 내부 운영 화면]
```

- `platform/applications/tailscale-operator.yaml`: 차트·버전·Local values를 선언한다. 기존 `tailscale/operator-oauth`를 참조하고 OAuth 값은 Helm이나 Git에 넣지 않는다.
- `apps/local-ops-access.yaml`: 이 디렉터리의 Kustomization을 선언한다. 병합 직후 자동 Sync는 중지해 기존 Ingress와의 diff를 먼저 확인한다.
- `kustomization.yaml`: 운영 화면 Manifest만 선택한다. values와 입력 스크립트를 Kubernetes 자원으로 배포하지 않는다.
- `argocd-ingress.yaml`: 최종 Tailnet 호스트는 `argocd-local`이다. 기존 L3 기기의 이름을 `argocd-local-legacy`로 옮긴 뒤 Live Ingress 호스트를 변경했다. Backend는 기존 `argocd-server:443`이며 제품 로그인 계정은 변경하지 않는다.
- 기존 L3 프록시의 Kubernetes Service `argocd-tailnet`을 삭제했고, 연결된 Tailnet 기기도 자동 제거됐다. 최종 Ingress는 기존 `argocd-server:443`을 사용한다.

최초 설치의 Helm release 기록은 남아 있다. Argo CD가 인수한 뒤에는 직접 `helm upgrade`로 병행 관리하지 않는다. **`helm uninstall`은 실행하지 않는다.** 같은 Operator·CRD가 삭제될 수 있다.

## 최초 준비와 반복 기동

사용자 승인으로 Tailnet의 Local 태그 소유 관계와 HTTPS 기능을 설정했다. 기존 Tailnet 도메인은 유지하고 운영 화면 대상은 현재 Tailnet 팀원 전체다. 기존 전체 통신 허용 정책이 있으므로 태그 추가 자체를 최소 네트워크 권한 적용으로 판단하지 않는다. 두 제품의 자체 로그인도 유지한다. Funnel과 Kubernetes API 서버 프록시는 사용하지 않는다.

```json
"tagOwners": {
  "tag:labbit-local-operator": ["autogroup:admin"],
  "tag:labbit-local-ops-ui": ["tag:labbit-local-operator"]
}
```

Local OAuth는 공식 설치 안내의 `Services`, `Devices/Core`, `Auth Keys` 쓰기 권한을 Local Operator 태그에 한정한다. `operator-oauth` 최초 입력은 마쳤다. `prepare-oauth.sh`는 최초 초기화나 별도 복구 시에만 필요하다. **일상 배포와 VM 재기동에서는 다시 입력하지 않는다.**

VM 종료·재기동 시 Kubernetes 데이터와 `tailscale`의 `operator`, `ts-*` 상태 Secret을 보존하면 기존 기기 상태를 재사용한다. 상태 Secret 삭제나 Operator 이름 변경은 새 기기를 만들 수 있다. 클러스터 자체 삭제나 데이터 손실 복구는 VM 재기동과 달라 별도 백업이 필요하다.

HTTPS 인증서 발급 시 호스트 이름과 Tailnet 도메인은 공개 인증서 기록에 남는다. Local Cilium은 `kubeProxyReplacement: false`를 확인했고, `labbit` Namespace의 PSA Restricted를 완화하지 않는다.

## 전환 순서와 확인

1. root-app이 생성한 두 Application의 자동 Sync는 `enabled: false`다. 기존 Operator와 두 Live Ingress의 diff를 확인하고 수동 Sync했다. 두 Application은 Synced/Healthy다. `helm uninstall`은 하지 않는다.
2. 최종 `argocd-local`·`grafana-local`의 HTTPS와 기존 계정 로그인을 확인했다.
3. 기존 `argocd-tailnet` Service를 삭제했다. Operator가 `argocd-local-legacy` 기기를 자동 제거했고 최종 `argocd-local` 기기만 남았다.
4. Argo CD Service를 `ClusterIP`로 변경했다. Grafana 설정은 PR #66으로 병합한 뒤 Argo CD가 자동 동기화했다. 실제 Service에서도 `30443`·`30300`이 없고, 두 HTTPS 주소가 정상 응답하는 것을 확인했다.

```bash
kubectl -n argocd get applications.argoproj.io tailscale-operator labbit-local-ops-access platform-kube-prometheus-stack
kubectl -n tailscale get pods,statefulset
kubectl -n observability get ingress grafana-tailnet
kubectl -n argocd get ingress argocd-ui-tailnet
kubectl -n argocd get svc argocd-server
kubectl -n observability get svc kube-prometheus-stack-grafana
```

## AWS 재생성

Local OAuth를 AWS에 복사하지 않는다. AWS는 EKS OIDC 토큰으로 인증하고 Terraform이 새 issuer의 신뢰 관계와 Argo CD Application을 만든다. AWS values는 `environments/aws-seoul/platform/tailscale-operator-values.yaml`, 운영 화면 Manifest는 `../aws`에 있다. 현재 Local root-app은 이들을 배포하지 않는다.

최종 호스트는 Local의 `grafana-local`, `argocd-local`과 AWS의 `grafana-aws`, `argocd-aws`로 구분한다. AWS Argo CD도 L7 Ingress로 준비했지만 실제 `argocd-server:443`과 Operator 동작은 AWS 배포 후 확인해야 한다. CI 최초 준비와 destroy 순서는 `labbit-infra/aws/terraform/modules/tailscale-operator-gitops/README.md`에 있다. AWS용 Argo CD 초기 배포와 CI 연결은 아직 기존 배포 흐름에 없으므로 전체 AWS 자동화 완료로 판단하지 않는다.

참고: [Operator 설치](https://tailscale.com/docs/kubernetes-operator/install-operator), [L7 Ingress와 TLS](https://tailscale.com/docs/kubernetes-operator/ingress), [Operator 1.104.1의 HTTPS Backend 처리](https://github.com/tailscale/tailscale/blob/v1.104.1/cmd/k8s-operator/ingress.go), [OIDC 인증](https://tailscale.com/docs/kubernetes-operator/manage-and-configure/workload-identity-federation).

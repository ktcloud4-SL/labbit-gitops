# Local 운영 화면의 Tailscale 자동 배포

## 목적과 현재 단계

Operator 설치와 운영 화면 등록을 **Argo CD가 관리**한다. 매번 SSH로 Helm을 설치하거나 OAuth를 입력하는 운영 방식은 사용하지 않는다. 최초 1회 준비한 Local OAuth Secret과 기기 상태 Secret은 클러스터에 보존한다.

2026-10-16 실제 Local에서 최초 설치와 연결을 검증했다. 아래 Application 파일들은 아직 로컬 수정 상태여서, GitHub 반영 전에는 Argo CD 자동 관리로 전환된 것이 아니다. 기존 NodePort도 아직 열려 있다.

| 확인 항목 | 결과 |
|---|---|
| Operator | 공식 차트 `1.104.1`, Pod `1/1 Running` |
| Grafana·Argo CD 프록시 | 각각 `1/1 Running`, 상태 Secret 존재 |
| Grafana | `grafana-local.<기존 Tailnet 도메인>`에서 TLS 검증 성공, `/api/health`·`/login` 200, 미인증 `/api/user` 401 |
| Argo CD | `argocd-local.<기존 Tailnet 도메인>` 등록. 기존 자체 서명 TLS의 인증서 신뢰 문제는 남아 있음 |
| 기존 앱 | backend·web·모니터링 Application `Synced / Healthy` |
| 기존 서비스 | Argo CD `NodePort 30443`, Grafana `NodePort 30300`; 전환 검증 후 GitOps 변경으로 종료 |

## 자동 배포 흐름

```mermaid
flowchart LR
    G[검토 후 Git 병합] --> R[root-app]
    R --> O[Operator Application]
    O --> H[공식 Helm 차트]
    S[최초 1회 준비한 operator-oauth] --> H
    R --> U[운영 화면 Application]
    U --> I[Grafana Ingress / Argo CD Service]
    H --> P[프록시 Pod와 기기 자동 등록]
    I --> P
    P --> T[Tailnet 내부 운영 화면]
```

- `platform/applications/tailscale-operator.yaml`: 차트·버전·Local values를 선언한다. 기존 `tailscale/operator-oauth`를 참조하고 OAuth 값은 Helm이나 Git에 넣지 않는다.
- `apps/local-ops-access.yaml`: 이 디렉터리의 Kustomization을 자동 배포한다.
- `kustomization.yaml`: 운영 화면 Manifest만 선택한다. values와 입력 스크립트를 Kubernetes 자원으로 배포하지 않는다.
- `argocd-server-clusterip.yaml`: Argo CD NodePort 종료 설정이다. Application 정리 시 내부 Service를 보존하도록 `Prune=false,Delete=false`를 지정한다.
- `environments/local/platform/kube-prometheus-stack-values.yaml`: Grafana를 ClusterIP로 선언해 GitOps가 NodePort를 다시 열지 않게 한다.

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

1. 새 주소에서 실제 UI 접근을 확인한다. 앱 내 브라우저는 주소 도달 오류가 있었고, Grafana HTTPS·HTTP 검증은 같은 PC의 CLI에서 성공했다. 인증 후 UI 확인은 남아 있다.
2. 변경을 리뷰·병합하면 root-app이 두 Application을 생성한다. Operator의 기존 리소스와 기기 상태를 유지해 인수하는지 확인한다.
3. 같은 변경에서 두 Service를 ClusterIP로 전환한다. 접속 문제 시 기존 관리자 SSH에서 Service를 복구할 수 있다.
4. NodePort 종료, Tailnet 경로 접근, Argo CD Synced / Healthy를 확인한 뒤 전환 완료로 기록한다.

```bash
kubectl -n argocd get applications.argoproj.io tailscale-operator labbit-local-ops-access platform-kube-prometheus-stack
kubectl -n tailscale get pods,statefulset
kubectl -n observability get ingress grafana-tailnet
kubectl -n argocd get svc argocd-server argocd-tailnet
kubectl -n observability get svc kube-prometheus-stack-grafana
```

## AWS 재생성

Local OAuth를 AWS에 복사하지 않는다. AWS는 EKS OIDC 토큰으로 인증하고 Terraform이 새 issuer의 신뢰 관계와 Argo CD Application을 만든다. AWS values는 `environments/aws-seoul/platform/tailscale-operator-values.yaml`, 운영 화면 Manifest는 `../aws`에 있다. 현재 Local root-app은 이들을 배포하지 않는다.

호스트는 Local의 `grafana-local`, `argocd-local`과 AWS의 `grafana-aws`, `argocd-aws`로 구분한다. CI 최초 준비와 destroy 순서는 `labbit-infra/aws/terraform/modules/tailscale-operator-gitops/README.md`에 있다. AWS용 Argo CD 초기 배포와 CI 연결은 아직 기존 배포 흐름에 없으므로 전체 AWS 자동화 완료로 판단하지 않는다.

참고: [Operator 설치](https://tailscale.com/docs/kubernetes-operator/install-operator), [OIDC 인증](https://tailscale.com/docs/kubernetes-operator/manage-and-configure/workload-identity-federation), [HTTPS](https://tailscale.com/docs/how-to/set-up-https-certificates).

# LBT-180 Local Preview 활성화 후 보안 경계 재점검

2026-10-19, GitOps `808f7d9`와 Local Argo CD 화면을 대조했다. 아래는 현재 관찰과 남은 검증이며, 10/16의 LBT-110 완료 증거를 Preview 전체 검증으로 간주하지 않는다.

| 항목 | 확인 결과 |
| --- | --- |
| 배포 형태 | Backend values가 `api,realtime,preview`로 변경됐다. Preview 전용 Pod는 없고 Backend Deployment가 같은 이미지 `sha-4a16208`로 새 Pod `2/2 Running`이다. |
| PSA | `labbit` Namespace는 Restricted v1.36 `enforce/warn/audit` 선언과 Argo CD 동기화 상태를 유지한다. 새 Backend Pod가 정상 실행된다. 별도 Preview Pod의 PSA 검증은 현재 대상이 아니다. |
| NetworkPolicy | `backend-ingress/egress`, `web-ingress/egress` 네 리소스가 Argo CD에서 Synced다. 같은 Backend Pod 라벨을 선택하며 Gateway → Backend 8080을 허용한다. Preview Origin과 Connector Data WSS는 같은 Backend 8080으로 들어온다. 새 egress 목적지는 코드·values에서 확인되지 않았다. |
| 기존 서비스 | 공개 주소 `/`는 HTTP 200, 비인증 `/api/v1/me`는 401이었다. |
| Preview 라우팅 | `platform-networking`은 OutOfSync/SyncFailed다. Istio admission이 기존 `labbit-virtualservice`의 `labbit.jinwook.store`와 `*`를 중복 호스트로 거부했다. Preview 전용 VirtualService와 Gateway는 Synced다. |
| Preview HTTPS | 임의의 존재하지 않는 Preview 세션 주소에 대한 TLS 연결이 실패했다. DNS의 A 레코드는 조회됐다. 인증서·Cloudflare·Gateway 경계를 담당자와 확인해야 하며, 이 관찰만으로 NetworkPolicy 차단이라고 판정하지 않는다. |
| Root App 표시 | 정책 Application 자체와 정책 네 개는 Synced이지만, Root App에서는 정책 Application의 `directory.recurse: false` 기본값 표시 차이로 OutOfSync가 보였다. 이 중복 선언을 제거해 재동기화 결과를 확인한다. |

Preview 주소 `*.preview.jinwook.store`는 2단계 하위 도메인이다. [Cloudflare 공식 문서](https://developers.cloudflare.com/ssl/edge-certificates/universal-ssl/limitations/)에 따르면 일반적인 전체 DNS 설정의 Universal SSL은 루트와 1단계 하위 도메인만 자동으로 포함한다. 현재 TLS 실패가 이 제한 때문인지는 실제 Edge 인증서 설정을 확인해야 확정할 수 있다.

## 남은 확인

1. 기존 VirtualService의 중복 호스트를 수정하고 `platform-networking`의 Synced 상태를 확인한다.
2. Preview 도메인의 TLS 설정을 확인한 뒤 실제 허용된 PreviewSession으로 Browser → Gateway → Backend → Connector → Workspace VM 왕복을 검증한다. 별도 Connector/VM 준비 조건은 LBT-24/25를 따른다.
3. Preview 요청과 Connector Data WSS가 정상 경로로 도달하는지, 대표적인 불필요한 직접 Pod 통신은 여전히 차단되는지 Local에서 확인한다. Argo CD 리소스 동기화만으로 실제 통신 허용·차단을 증명하지 않는다.
4. AWS EKS PSA·VPC CNI NetworkPolicy 적용과 통신 검증은 LBT-109/LBT-111에서 별도로 수행한다.

Local Argo CD: [Backend](https://argocd-local.tail59a62d.ts.net/applications/argocd/backend) · [NetworkPolicy](https://argocd-local.tail59a62d.ts.net/applications/argocd/labbit-local-networkpolicy) · [Networking](https://argocd-local.tail59a62d.ts.net/applications/argocd/platform-networking) · [Root App](https://argocd-local.tail59a62d.ts.net/applications/argocd/root-app)

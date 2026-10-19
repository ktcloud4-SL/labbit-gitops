# LBT-110 Local Service NetworkPolicy

`labbit`의 현재 Backend/Web Pod만 선택하는 Kubernetes 표준 NetworkPolicy다.
Local Cilium에서 검증했으며 AWS EKS에는 적용하지 않는다. `apps/local-networkpolicy.yaml`이
이 디렉터리를 Argo CD에 연결한다.

| Pod | Ingress 허용 | Egress 허용 |
| --- | --- | --- |
| backend | `istio-system`의 ingressgateway → 8080, `observability`의 Prometheus → 9090 | CoreDNS TCP/UDP 53, Istiod TCP 15012, Local PostgreSQL `172.16.8.51:5432`, Alloy TCP 4318 |
| web | `istio-system`의 ingressgateway → 8080 | CoreDNS TCP/UDP 53, Istiod TCP 15012 |

Backend/Web는 Ingress와 Egress 양쪽에서 선택되므로, 명시한 경로 외 통신은
기본적으로 차단된다. Namespace 전체를 선택하는 default-deny는 배포하지 않았다.
현재 `labbit`의 앱 Pod는 Backend/Web이며, 새 Pod의 통신 경로를 확인하기 전에
Namespace 전체를 차단하면 새 서비스가 동작하지 않을 수 있기 때문이다.
Local Backend의 현재 설정은
`LABBIT_RUNTIME_ROLES=api,realtime,preview`다. Preview는 기존 Backend Pod에서
함께 실행되고 별도 Preview Pod는 없다. 따라서 이 정책은 Preview가 켜진 Backend도
계속 선택한다. Preview Origin의 요청은 기존 Istio Ingress Gateway에서 Backend
8080으로 들어오고, Connector Preview Data WSS도 기존 `/connector/v1` 경로로
Backend 8080에 들어온다. 현재 코드·배포 입력에서 Preview 때문에 추가되는
Backend egress 목적지는 확인되지 않았다. 다만 역할 활성화 뒤 실제 Preview
허용·차단 검증은 [LBT-180](https://samsunglions.atlassian.net/browse/LBT-180)의
후속 작업이다. [2026-10-19 재점검](../../evidence/2026-10-19-LBT-180-local-preview-review.md)에
현재 배포 상태와 남은 확인을 기록했다. 향후 Preview를 별도 Pod로 분리하면
그 Pod의 라벨과 ingress/egress 정책을 새로 검토해야 한다.

이 정책은 다른 `labbit` Pod를 선택하지 않는다. DNS·Istiod·PostgreSQL·Alloy 및
Gateway/Prometheus의 Namespace/Pod 라벨은 2026-10-16 Local 클러스터에서 확인했다.
`web`의 정적 파일 서버는 DB 또는 Alloy로 직접 연결하지 않는다. 새 Service나
외부 의존성을 추가할 때는 통신 경로를 확인하고 정책을 함께 갱신해야 한다.

## 확인

```bash
kubectl -n labbit get networkpolicy
kubectl -n labbit get pod -o wide
kubectl -n observability get pod -l app.kubernetes.io/name=prometheus

# Gateway Service IP/URL은 현재 환경에서 조회해서 사용한다.
kubectl -n istio-system get svc istio-ingressgateway
curl -sS -o /dev/null -w '%{http_code}\n' \
  -H 'Host: labbit.jinwook.store' http://<gateway-cluster-ip>/
curl -sS -o /dev/null -w '%{http_code}\n' \
  -H 'Host: labbit.jinwook.store' http://<gateway-cluster-ip>/api/v1/me

# 허용하지 않은 web → backend 연결은 timeout이어야 한다.
kubectl -n labbit exec deploy/web -c common-app -- \
  curl -sS --max-time 3 -o /dev/null -w '%{http_code}\n' \
  http://backend-metrics:9090/livez
```

예상 결과: Gateway web `200`, 인증 없는 Backend `/api/v1/me` `401`,
Prometheus `backend-metrics` target `up`, Backend/Web Ready. `nc -z`의 성공은
Istio sidecar가 TCP 연결을 먼저 받아도 나타나므로 출구 허용/차단 증거로 쓰지 않는다.
PostgreSQL은 TLS 협상 응답, Alloy는 HTTP 응답까지 확인한다.

## 되돌리기

Argo CD 반영 후에는 `apps/local-networkpolicy.yaml`을 Git에서 되돌리고 root-app
동기화를 확인한다. 긴급 장애에서 수동 삭제가 필요하면 먼저 Application 자동 동기화가
재적용하지 않는지 확인하고 해당 정책만 삭제한다. Local DB/Alloy/Istiod 연결과
Gateway/Prometheus를 재검증한다.

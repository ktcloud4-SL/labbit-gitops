# LBT-110 Local Service NetworkPolicy 검증

검증일: 2026-10-16 KST. 대상: Local kubeadm v1.36.4, Cilium DaemonSet 6/6 Ready.
AWS EKS에는 변경하지 않았다. Secret·DSN 원문을 조회하거나 기록하지 않았다.

## 적용 전 확인

- `kubectl -n labbit get deploy,pod,svc,networkpolicy`: Backend/Web 각각 1/1
  Deployment, Pod 2/2 Running, 기존 `labbit` NetworkPolicy 없음.
- Backend Pod `app.kubernetes.io/instance=backend`, Web Pod `=web`.
- Istio ingressgateway Pod `istio=ingressgateway`, Prometheus Pod
  `app.kubernetes.io/name=prometheus`, Alloy Pod `app.kubernetes.io/name=alloy`,
  CoreDNS Pod `k8s-app=kube-dns`, Istiod Pod `app=istiod`.
- Namespace에는 `kubernetes.io/metadata.name` 기본 라벨 존재.
- Gateway `/`는 200, `/api/v1/`은 404; Web Pod에서 Backend 8080·9090 직접
  연결 가능; Prometheus `backend-metrics` target `up`.
- Backend의 Local PostgreSQL `172.16.8.51:5432`, Alloy `4318`, Istiod
  `15012`, DNS 연결 확인. Web의 `nc -z` 결과는 sidecar 때문에 실제 DB 연결
  여부의 증거로 취급하지 않았다.

## 적용 및 확인

```bash
kubectl apply --dry-run=server -f /tmp/lbt110-ingress.yaml
kubectl apply --dry-run=server -f /tmp/lbt110-egress.yaml
kubectl apply -f /tmp/lbt110-ingress.yaml
kubectl apply -f /tmp/lbt110-egress.yaml
```

위 `/tmp` 파일은 이 디렉터리의 `ingress.yaml`, `egress.yaml`과 같은 내용이다.
네 정책 모두 server dry-run을 통과했다.

- Gateway `/` 200 유지; 인증 없는 `/api/v1/me` 401.
- Prometheus `backend-metrics` target `up` 유지.
- Backend/Web Pod Ready, 컨테이너 재시작 0 유지.
- Web → Backend 8080·9090 요청은 `curl --max-time 3`에서 HTTP 000/timeout.
- Backend → Alloy `4318`은 HTTP 404 응답을 받음. 이는 해당 포트의 OTLP
  수신 서버까지 연결됐다는 증거이며, `/`가 수집 endpoint라는 뜻은 아니다.
- Backend → PostgreSQL `5432`의 SSLRequest 응답은 `0x53`(`S`); Web의
  같은 요청에는 응답이 오지 않음. DB 인증정보는 사용하지 않았다.
- Web → Alloy `4318`, Istiod metrics `15014`의 HTTP 요청은 timeout.
- `nc -z`는 차단 목적지에서도 성공할 수 있었다. Istio sidecar가 TCP 연결을
  선행 수락하므로, 정책 판정은 실제 프로토콜 응답/timeout으로 했다.

## 범위

`labbit`의 Backend/Web Pod 네트워크만 제한한다. 다른 Namespace, Cilium 설정,
AWS 네트워크, DB VM, Secret 및 로깅 서비스는 변경하지 않았다. 신규 App 경로나
의존성이 배포되면 해당 통신을 관찰한 뒤 정책을 갱신한다. 현재 Backend/Web는
Ingress와 Egress 양쪽에서 선택되어 기본 차단된다. Namespace 전체를 선택하는
default-deny는 적용하지 않았다. 검증 당시 Local Backend의 역할은 `api,realtime`이고
Preview 역할은 활성화되지 않아 Preview 경계 검증을 수행하지 않았다. Preview는
논리 역할로, 전용 Pod가 필수는 아니다. 기존 Backend Pod에서 역할을 켜면 현재
Backend 정책이 그 Pod를 계속 선택하므로 새 Gateway·Connector 경로를 실측해
허용·차단을 판단해야 한다. 별도 Pod로 분리하는 경우에만 새 Pod 선택자와
ingress/egress 정책을 설계한다.

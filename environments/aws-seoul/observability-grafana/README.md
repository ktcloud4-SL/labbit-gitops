# AWS Grafana 후속 배포

> 기존 수동 배포 단계의 기록이다. 현재 자동 복구 경로는 `../observability-gitops/README.md`를 따른다. 현재 인증은 AWS Secrets Manager + CSI 파일 주입, VirtualService는 observability-gitops, 공유 ALB 제한은 Infra `02-cluster`와 보존 SSM이 관리한다. 아래 수동 Secret/VirtualService 절차를 현재 자동 경로 위에 재적용하지 않는다.

초기 Grafana 제외 bootstrap 이후 사용자가 Grafana 배포를 승인한 단계다.
`kubectl kustomize environments/aws-seoul/observability-grafana`는 기존 pinned 후보 source를 유지하고
오직 kube-prometheus-stack의 Grafana 활성화 및 HTTPS URL/secure cookie/익명·자율가입 비활성 설정을 바꾼다.
다른 관측 구성요소 설정은 유지한다. 등록/Sync는 수동이다.
이후 Grafana 제외 bootstrap을 다시 적용하면 Grafana false로 돌아가므로 현재 단계를 구분한다.

## 인증

- `observability/grafana-admin-credentials`를 먼저 생성하고 기존 Secret은 덮어쓰지 않는다.
- 사용자 요청으로 임시 공용 관리자 계정 `admin`을 사용한다. 비밀번호는 Secret에만 저장한다.
  문서/manifest/명령 인자에 비밀번호를 넣지 않는다.
- 이번 공용 credential 통일은 기존 AWS 전용 credential 권고와 다른 사용자 선택이다.
  동일 관리자 권한·행위자 식별 불가·유출 시 rotation 부담이 있으므로 장기 운영 기준으로 일반화하지 않는다.
- 익명 접속은 켜지 않는다. 팀원 계정/SSO는 이번 단계에서 구성하지 않는다.
- PVC 최초 기동 이후에는 Secret 값 변경만으로 Grafana DB 비밀번호가 변경되지 않는다.
- Grafana gp3 PVC 2Gi가 추가되므로 전체 관측 PVC는 5개/23Gi다. Delete 회수 정책에 주의한다.

## 제한된 외부 접근

사용자 선택: 기존 ALB → Istio → Grafana, HTTPS, 우선 요청자 현재 공인 IPv4 한 개(/32)만 허용.
이 선택은 모든 팀원을 인터넷 전체에 공개하라는 뜻이 아니다. 다른 팀원 IP는 별도 승인 뒤 추가한다.

- 주소: `grafana.jinnythecloud.cloud`. 기존 HTTPS listener의 인증서가 이 host를 포함하는지 확인한다.
- 기존 `istio-system/labbit-ingress`의 **Grafana 전용 action**에만 ALB `source-ip` 조건을 추가한다.
  ALB 전체 inbound CIDR/SG를 바꾸지 않고 기존 앱 host rule을 유지한다.
- action은 `grafana-allowlisted`, service port는 `use-annotation`이다. forward target은 기존
  `istio-ingressgateway:80`. `conditions.grafana-allowlisted`에는 승인 IPv4 /32만 넣는다.
- 허용 CIDR은 실제 접속 Mac에서 TLS 검증을 유지한 공인 IP 조회로 확인한다. EKS API CIDR 목록을 복사하지 않는다.
  runtime patch의 실제 IP는 Git/이 공유 문서에 넣지 않는다. IP가 바뀌면 기존 rule을 그대로 쓰면 접속이 막힌다.
- 변경 시 resourceVersion test 후 신규 annotation 2개/action host rule만 JSON patch한다.
  기존 앱 규칙·certificate·listener·SG·Gateway trust 설정을 덮어쓰지 않는다.
  `plan_alb_access.py --allowed-cidr <승인된_IP/32>`는 stdin의 기존 Ingress JSON에서 이 patch를 생성한다.
  자동 실행 도구가 아니다. 동일 구성이면 빈 patch, 다른 기존 구성/광범위 CIDR이면 오류로 중단한다.
  기존 경로를 다시 apply하는 담당자는 이 생성 규칙의 action/condition/host를 함께 반영해야 한다.
- 비허용 Grafana host 요청이 매칭될 다른 rule이 없는지, default action이 fixed-response인지 확인한다.
  ALB 도달 source IP를 조건으로 사용하며 클라이언트가 보낸 X-Forwarded-For를 allowlist 근거로 쓰지 않는다.
- ALB 조건을 먼저 구성한 후 `grafana-virtualservice.yaml`을 서버 dry-run하고 수동 적용한다.
  이 파일은 workload Kustomization에 자동 포함하지 않아 무조건적인 route 공개를 방지한다.
- Route53의 기존 public zone에서 해당 record가 없는 경우에만 ALB alias A를 CREATE한다.
  기존 다른 record를 UPSERT/삭제하지 않는다. DNS proxy를 추가하면 ALB가 보는 source IP가 달라질 수 있다.
- 허용 IP의 HTTPS/login과 ALB의 source-IP 조건을 확인한다. 별도 비허용 네트워크에서의 실제 차단 시험은
  별도 실행 증거가 필요하며 forged XFF 시험만으로 이를 대체하지 않는다.

이 접근 경로는 현재 수동 관리다. 기존 공유 Ingress는 다른 담당자의 영역이므로 정식 GitOps 반영 시
action/condition/host rule을 함께 보존해야 한다. 비밀번호는 정식 반영 대상이 아니다.

참고: [AWS Load Balancer Controller annotations](https://kubernetes-sigs.github.io/aws-load-balancer-controller/latest/guide/ingress/annotations/).

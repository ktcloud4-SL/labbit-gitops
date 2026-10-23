# AWS Grafana 배포 및 제한된 HTTPS 접근

검증: **2026-10-23 15:40–15:52 KST**.
이 기록은 [Grafana 제외 초기 배포](2026-10-23-AWS-no-grafana-rollout.md)의 후속 단계다.

**Grafana 배포/관리자 인증/HTTPS 경로/데이터소스 연결 PASS.**
초기 Mac 기본 DNS 조회는 미반영 상태였으며 이후 일반 DNS 접속도 확인했다.
공인 DNS 결과를 명시한 실제 HTTPS 연결을 검증했으며 기본 resolver 접속 성공과 구분한다.

## 사용자 선택과 실제 변경

- 사용자가 개별 팀원 계정 대신 임시 공용 관리자 계정 `admin`을 지정했다.
  승인된 비밀번호는 숨김 입력으로 Kubernetes Secret 표준입력에만 전달했다.
  값은 Git/문서/명령 인자/로컬 파일/출력에 기록하지 않았다. Local Secret 값을 조회·복사하지 않았다.
- `observability/grafana-admin-credentials`가 없음을 확인하고 `create`로 생성했다.
  기존 credential을 덮어쓰거나 기존 Grafana DB 비밀번호를 reset하지 않았다.
- pinned 원격 후보 `be0747846b6dc135017711f2bf779c134b4a2a7b`, kube-prometheus-stack 91.8.0은 유지했다.
- 해당 Application의 Grafana를 활성화하고 inline values로 HTTPS root URL, secure cookie,
  anonymous false / allow_sign_up false를 명시했다. 다른 관측 구성요소의 values는 유지했다.
- Grafana PVC 2Gi 생성. 관측 PVC 전체 **5개/23Gi**, gp3/Bound. Delete 정책이므로 삭제 전 백업 필요.
- 팀 전용 접근은 사용자 선택에 따라 기존 ALB → Istio → Grafana를 사용했다.
  기존 Tailscale 후보를 설치하거나 공식 접근 설계 문서를 덮어쓴 것은 아니다.
- 허용 범위는 **현재 Mac에서 확인한 공인 IPv4 한 개 /32만**이다. 전체 팀 IP나 EKS API allowlist를 복사하지 않았다.
- `istio-system/labbit-ingress`에 Grafana 전용 forward action + source-IP condition + exact host rule만 추가했다.
  resourceVersion test와 server dry-run을 거쳤다. 기존 앱 rule/ALB SG/전체 inbound CIDR/신뢰 프록시 설정은 유지했다.
- 실제 ALB HTTPS listener에서 Grafana host와 `SourceIpConfig.Values`의 /32 일치를 확인한 뒤
  별도 Grafana VirtualService를 적용했다. default listener action은 fixed-response다.
- 기존 public Route53 zone의 해당 hostname record 부재 및 실제 NS 위임 일치를 확인하고 ALB alias A를 **CREATE**했다.
  기존 record를 UPSERT/삭제하지 않았다. 기존 listener 인증서는 해당 hostname을 포함하는 ISSUED 인증서였다.

## 실제 검증

| 항목 | 결과 |
| --- | --- |
| Grafana | **13.2.2**, Pod 3/3 Ready, 재시작 0, DB health `ok` |
| Argo | 해당 Application Synced / Healthy / operation Succeeded |
| 기존 앱 및 나머지 관측 App | root / Backend / Web / Loki / Tempo / Alloy 모두 Synced / Healthy / Succeeded |
| 관측 Pod | 총 14개 모두 Ready, 재시작 합계 0 |
| 관리자 인증 | localhost-only 확인 및 실제 public HTTPS POST /login 모두 200, `admin` server-admin 확인 |
| 인증 보호 | 인증 없는 GET /api/user는 401. 인증서 검증 유지, secure session cookie 존재 |
| Grafana public URL | `https://grafana.jinnythecloud.cloud/`, runtime frontend `appUrl`과 일치 |
| 데이터소스 | Prometheus / Loki / Tempo health API 모두 HTTP 200, status OK. Alertmanager도 등록됨 |
| 대시보드 | 26개 등록, Labbit 대시보드 1개 포함. 브라우저의 모든 패널/Explore 화면을 육안 검증한 것은 아님 |
| 공인 DNS | authoritative / Cloudflare / Google 모두 A 주소 2개 응답 |
| Mac 기본 DNS | 15:51 KST에도 hostname 조회 실패. 원인은 미확정이며 캐시/사용 중인 resolver 차이 가능 |
| 허용 네트워크 HTTPS | 공인 DNS A 주소를 지정한 curl HTTPS /login 200, TLS verify 0. Python HTTPS에서도 로그인/secure cookie/데이터소스 확인 |
| 외부 비허용 네트워크 | 별도 웹 조회 도구는 접근 불가였으나 HTTP 상태/발신 IP가 확인되지 않아 실제 차단 시험 PASS로 사용하지 않음 |
| 오프라인 계약 | 18 tests PASS, pinned binary config 검사 포함. diff whitespace 검사 PASS |

DNS 주소 지정은 실제 공인 DNS 조회 결과만 사용했고 TLS hostname/CA 검증을 비활성화하지 않았다.
Python 기본 CA bundle 문제는 설치된 신뢰 CA bundle을 명시해 해결했고 `verify=False` 등은 사용하지 않았다.
실제 HTTPS 로그인으로 생성한 검증용 session은 logout했다. 비밀번호/쿠키/Authorization/내부 식별자는 출력하지 않았다.

ALB rule 확인의 첫 보조 루프는 source-IP 값이 generic `Values`에 있다고 가정해 확인 실패했다.
실제 API에서는 `SourceIpConfig.Values`에 존재함을 확인해 검증 경로를 정정했다.
확인 실패 상태에서 VirtualService/DNS를 먼저 공개하지 않았다. rule 변경 자체의 실패나 CIDR 완화는 없었다.

## 관리 경로와 남은 사항

- 후속 overlay: `environments/aws-seoul/observability-grafana`. 초기 no-Grafana overlay 재적용 시 비활성으로 돌아갈 수 있으므로 단계 구분 필요.
- 공유 Ingress 변경은 현재 수동 적용 상태다. Git의 기존 `environments/aws-seoul/networking/ingress.yaml`은
  다른 담당자의 경로이므로 이번에 전체 덮어쓰지 않았다. 재적용 담당자와 Grafana action/condition/host 보존을 조율해야 한다.
- 비밀값 없는 `plan_alb_access.py`에 좁은 JSON patch 생성 로직을 남겼다.
  실제 live Ingress/현재 승인 IP로 실행한 결과 empty patch였으므로 idempotence 및 runtime 일치 확인.
  실제 공인 IP는 공유 보고서나 Git 파일에 저장하지 않았다. 재프로비저닝 시 승인된 네트워크 inventory에서 제공해야 한다.
- 공용 관리자 계정은 임시 사용자 선택이다. 모든 사용자가 동일 관리자 권한을 가지며 행위자 구분이 어렵다.
  다른 팀원의 접속에는 그 팀원의 공인 IP 추가 승인이 필요하다. 암호만 전달한다고 모든 네트워크에서 접속되는 것은 아니다.
- Observability 노드는 Grafana 추가로 **17/17 Pod 슬롯**이 된다. 상시 배포 성공은 교체/HA 여유 확보와 다르다.
  현재 Grafana 전략은 Recreate이며 다른 workload 변경 또는 신규 Pod 추가 전 용량 검토가 필요하다.
- Mac 기본 DNS 조회 재확인, 별도 비허용 네트워크의 실제 차단 시험, 팀 IP 추가, 화면 육안 검증이 남아 있다.
- AWS 업무 이벤트 로그↔Trace 상관관계, Terminal/Connector 종단 검증, DR/부하 시험 완료로 표시하지 않는다.
- Kubernetes Secret/서비스/PVC/DNS/ALB rule은 요청대로 유지한다. 검증용 port-forward만 종료한다.
- 로컬 후속 파일은 아직 commit/push하지 않았다. 기존 Draft PR을 임의로 merge하지 않았고 Jira/Confluence 상태도 변경하지 않았다.

## PR 준비 시 후속 재확인

- Mac 기본 DNS 조회가 정상화됐고, 주소 pinning 없이 일반 URL의 GET `/login`이 **200 / TLS verify 0**이었다.
- 배포 전 읽기 점검과 실제 실행의 시점 차이를 상태 문서에 명시했다. 위 15:40–15:52 기록은 소급 변경하지 않는다.
- 후속 파일은 기존 PR #79의 추가 검토 대상으로 준비한다. PR 업데이트와 클러스터 재배포/merge는 별개다.

참고: [AWS Load Balancer Controller conditions/actions](https://kubernetes-sigs.github.io/aws-load-balancer-controller/latest/guide/ingress/annotations/).

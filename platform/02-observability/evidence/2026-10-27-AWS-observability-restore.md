# AWS 관측 스택 복구 및 실제 수집 검증

실행: **2026-10-27 08:57–09:21 KST**, AWS Seoul 실제 EKS.
Local/Mock 결과를 AWS 결과로 재사용하지 않았다. 개인 이름·계정 번호·노드 주소·
공인 IP·trace ID·Secret·서명 URL·raw state/plan/log는 공유 기록에서 제외한다.

## 실제 적용과 소스

- GitOps values/dashboard: `c8be219c2a8a343cc7399e0fca028c5089b250c2`.
  기존 Argo SSH repository credential로 읽었다. chart 버전 변경 없음:
  kube-prometheus-stack 91.8.0 / Loki 18.13.7 / Tempo 3.1.0 / Alloy 1.13.0.
- 관측 namespace, gp3 StorageClass, 수동 Application 4개를 복구했다.
  root는 앱 전용 상태를 유지하며 auto-sync/prune/cascade finalizer를 추가하지 않았다.
- Grafana 관리자 Secret은 사용자가 숨김 입력으로 준비했다. 인증 검증 시 메모리에서만
  사용했고 비밀번호를 명령 인자·Git·로그·파일에 저장하지 않았다.
- gp3는 encrypted/ext4/WFFC/Delete/확장 허용이며 기본 StorageClass로 바꾸지 않았다.
- Loki/Tempo의 기존 Pod Identity 연결과 기존 앱 NetworkPolicy를 재사용했다.
- EBS Controller 배치 적용은 [Infra #29](https://github.com/ktcloud4-SL/labbit-infra/pull/29)의
  최초 apply에서 실패했다. 차트의 기본 Linux selector와 사용자 설정의 중복을
  [#30](https://github.com/ktcloud4-SL/labbit-infra/pull/30)에서 수정해 적용했다.
  Controller 2개가 서로 다른 Platform 노드에 Ready, add-on ACTIVE/health issue 없음.
  CSI Node DaemonSet template hash 유지 및 Ready 6/6 확인.
- AWS config 문자열의 trailing newline 정규화 차이는
  [#31](https://github.com/ktcloud4-SL/labbit-infra/pull/31)의 trimspace로 제거했다.
  최종 Infra main SHA: `3cc7217f095bced0a946c366372663e3272526f6`.
  실제 apply는 **0 add / 1 change / 0 destroy**, 후속 full plan은 **exit 0 / changes 없음 / drift 없음**.
  IAM/KMS/노드 사양 변경·Pod 강제삭제·노드 drain은 하지 않았다.
- kube-prometheus-stack 최초 Sync에서 CRD establishment 전의 실패가 기록됐다.
  CRD Established 이후 새 실행 식별자의 수동 hook operation으로 성공했다.
  CRD 삭제·force·webhook 해제·Argo 전역 설정 변경으로 우회하지 않았다.

## Runtime 결과

| 항목 | 실제 확인 결과 |
| --- | --- |
| Argo | 관측 4개 및 기존 root/Backend/Web 모두 Synced / Healthy / operation Succeeded |
| Pod/PVC | 관측 Pod 14개 Ready, 재시작 0. gp3 PVC 5개 Bound, 총 23Gi |
| 준비 상태 | Prometheus/Loki/Tempo/Grafana readiness 또는 health HTTP 200, Grafana DB ok |
| Prometheus | active target 37개 중 37 UP. Backend target 2개, node-exporter target 6개 UP |
| 실제 HTTP 계측 | public `/api/v1/me`의 예상 401 요청 1회 후 해당 HTTP counter 1 → 2 증가 |
| 실제 Trace | 위 요청에 새 traceparent를 부여했고 동일 trace의 Tempo 조회 200 및 앱 service 존재 확인 |
| 실제 로그 | Backend 로그 42개/JSON 42개, Kubernetes Event 로그 100개 조회 |
| 업무 로그↔Trace | 위 요청의 trace ID와 일치하는 업무 로그 없음. **상관관계 검증 NOT VERIFIED** |
| Loki → S3 | flush 성공 counter 4, 실패 0. 이번 배포 이후 신규 S3 객체 7개 확인 |
| Tempo → S3 | 수신 Span 1, block flush 1, 실패 0. 신규 객체 6개, data.parquet/meta.json 각 1개 포함 |
| Grafana | Secret 기반 관리자 API 인증 200, Prometheus/Loki/Tempo datasource health 200/OK |
| 대시보드 | 26개 등록, Labbit 1개. Grafana datasource proxy에서 실제 앱 metric series 54개 조회 |

S3 판정에는 workload의 실제 flush counter와 신규 객체 metadata를 함께 사용했다.
조회자 자신의 S3 권한만으로 workload 쓰기 성공을 추정하지 않았다. object body는 다운로드하지 않았다.
가짜 업무 로그/Span 주입이나 수동 flush API 호출은 하지 않았다.
위 401 요청은 인증 거절 경로의 계측 증거이며 정상 업무/Terminal/Connector E2E 성공 증거가 아니다.

## Grafana 외부 접속

- 주소: `https://grafana.jinnythecloud.cloud/`.
- 기존 ALB HTTPS → Istio → ClusterIP 사용. 요청자의 현재 IPv4 /32만 허용하는
  Grafana 전용 rule을 복구했고 실제 `SourceIpConfig.Values` 일치를 확인했다.
  EKS API IP 목록·광범위 CIDR을 재사용하지 않았다. 기존 앱 rule/SG/default fixed-response 유지.
- 별도 Grafana VirtualService만 적용했다. 기존 Grafana DNS alias가 이전 ALB를 가리킨 것을
  확인하고 해당 레코드만 현재 ALB로 갱신했다. 다른 레코드는 변경하지 않았다.
- 공용 DNS에서 반환한 현재 ALB 주소 2개 각각에 hostname을 유지한 HTTPS 확인:
  login 200 / 인증 API 200 / TLS verify 0.
- Cloudflare DNS-over-HTTPS를 이용한 일반 hostname HTTPS도 login 200 / TLS verify 0.
- **09:20 KST Mac 기본 resolver는 아직 hostname 조회 실패.** 공용 DNS/HTTPS 성공과
  구분하며 원인을 확정하지 않았다. OS DNS/cache 설정을 임의로 변경하지 않았다.
- 별도 비허용 네트워크의 실제 차단 시험과 모든 Grafana 패널 육안 검증은 미수행.
- 공유 Ingress의 수동 Grafana rule은 정식 관리 경로에 보존하도록 담당자와 조율 필요.

## 용량·미검증 범위·유지

09:20 KST 실제 non-terminal Pod 슬롯: Observability **16/17**, Platform **11/11 × 2**,
GitOps **17/17**, Service **10/11 × 2**. 모든 노드 Ready이나 교체·surge·장애 대체 여유는 제한적이다.
추가 Pod/rolling update/부하 시험 전에 슬롯·request·메모리 여유를 다시 산정해야 한다.

업무 로그↔Trace correlation, 인증 후 업무 요청, Terminal/Connector E2E, DR/HA/부하·확장·축소,
S3-only 복구/재시작 후 조회, 장기 retention/비용은 이번 완료 범위가 아니다.
Loki/Tempo가 S3에 쓴다는 사실만으로 DR/RPO/RTO 달성을 주장하지 않는다.

클러스터 workload/Secret/PVC/S3/DNS/ALB rule은 유지한다. 23Gi EBS와 객체 저장 비용이 계속 발생하며
Delete 회수 정책 때문에 PVC 정리 전 백업이 필요하다. 검증용 localhost port-forward만 종료한다.
Jira/Confluence 완료 상태는 이번 실행에서 임의 변경하지 않았다.

## 복구 설정 교차검증

- 새 `observability-restore`를 렌더링한 4개 Application의 `spec`이 live와 정확히 일치했다.
  root, chart 버전, workload values는 변경하지 않았다.
- 오프라인 unit/Helm lint·render 검사: **20개 중 19 PASS, 1 SKIP**.
  SKIP은 선택 실행인 컨테이너 내부 binary config 검사이며 이번에 실행한 것으로 표시하지 않는다.
- 마지막 재확인에서도 Prometheus **37/37 UP**, 기존 앱 HTTPS **200 / TLS verify 0**,
  Grafana DNS-over-HTTPS 경로 **200 / TLS verify 0**이었다.

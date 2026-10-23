# AWS Seoul Observability — Grafana 제외 초기 배포

후속 단계: 같은 날 사용자 승인으로 Grafana를 추가했다.
최신 후속 결과는 [AWS Grafana 배포 기록](2026-10-23-AWS-grafana-rollout.md)을 참고한다.
아래는 초기 no-Grafana 시점의 증거이며 소급해서 변경하지 않는다.

검증일: **2026-10-23 15:20–15:33 KST**. 관련 범위: LBT-146 / LBT-106 및 AWS 앱 메트릭 수집.

**판정: 관측 스택 배포·메트릭/로그/단일 실제 요청 Trace 수신·S3 저장 확인.**
Grafana, AWS log-to-trace 상관관계, Terminal/Connector 전체 서비스 검증, 장애 복구 및 권한 거부 시험은 별도 미검증이다.
팀 공식 G3/G4 Gate 판정이나 Jira Done 처리를 대신하지 않는다.

## 승인 범위와 배포 기준

- 사용자가 AWS Grafana 관리자 Secret을 보류하고 나머지 관측 스택 우선 배포를 요청했다.
- 별도 Labbit AWS profile/kubeconfig/context로 대상 계정·서울 EKS를 확인했다. 기본 profile/current-context는 변경하지 않았다.
- EKS Kubernetes 1.36 / 별도 검증된 kubectl 1.36.0 / AWS CLI 2.38.3 / Argo CD v3.5.6.
- GitOps 후보 원격 commit: `be0747846b6dc135017711f2bf779c134b4a2a7b`.
  [Draft PR #79](https://github.com/ktcloud4-SL/labbit-gitops/pull/79)는 merge하지 않았다.
- 확인한 main은 `ff224cd`; main에 후보 AWS values가 없어 Git source를 위 전체 SHA에 고정했다.
  `environments/aws-seoul/observability-bootstrap`은 로컬 추가 overlay이며 아직 commit/push하지 않았다.
- Chart: kube-prometheus-stack **91.8.0**, Loki **18.13.7**, Tempo **3.1.0**, Alloy **1.13.0**.
- Loki **3.7.8**, Tempo **3.1.0**, Alloy **1.20.0** 설정을 pinned image로 오프라인 검사했다.
- Backend 실행 이미지: `ghcr.io/ktcloud4-sl/backend:sha-f1de594`. Backend를 수정하거나 재시작하지 않았다.

## 실제 변경

1. 부재·소유권을 확인한 뒤 `observability` Namespace 생성.
2. `gp3` StorageClass 생성: 표준 EBS CSI, 암호화, ext4, WaitForFirstConsumer, Delete, 확장 허용, 기본 class 아님.
3. 수동 Argo CD Application 4개 등록: kube-prometheus-stack / Loki / Tempo / Alloy.
4. kube-prometheus-stack에 `grafana.enabled=false` override. Grafana Pod와 `grafana-admin-credentials`는 없음.
5. 수동 Sync로 설치. 자동 Sync/prune/cascade finalizer는 추가하지 않음.

기존 root, Backend/Web, Istio, Argo CD 배치, IAM/Pod Identity association, S3 정책은 변경하지 않았다.
Grafana 관리자 Secret의 생성·값 조회·Local 비밀번호 복사는 하지 않았다.
차트 자체의 admission 인증서 Secret 등은 구성요소 정상 설치 과정에서 생성됐으며 Grafana 관리자 Secret과 별개다.

## 배포 및 수집 결과

| 검증 | 실제 결과 | 입증 범위 |
| --- | --- | --- |
| Argo Application | 4개 모두 Synced / Healthy / 마지막 operation Succeeded | 이번 수동 설치 완료 |
| 관측 Pod | 13개 전부 Ready, 재시작 0 | 중앙 구성 7개 + node-exporter 6개 |
| PVC | 4개 모두 Bound, gp3, 총 21Gi | Prometheus 10 / Alertmanager 1 / Loki 5 / Tempo 5Gi 실제 볼륨 연결 |
| 기존 앱 | root / Backend / Web Synced / Healthy 유지 | 조회 시점 상태. 전체 회귀 시험 아님 |
| Prometheus | active target 35개 전부 UP, down error 없음 | Backend 1, node-exporter 6, kubelet 18, 그 외 platform 대상 10 |
| 앱 메트릭 | `labbit_.*` 135 series / HTTP request 관련 앱 series 124개 조회 | 실제 Backend ServiceMonitor → Prometheus 경로 |
| Loki | `/ready` 200, 앱 JSON 로그 5개 및 Event JSON 로그 표본 100개 조회 | Backend Pod log / Kubernetes Event → Alloy → Loki |
| Tempo | `/ready` 200, 단일 실제 API 요청의 SERVER Span 조회 | Backend native OTLP → Alloy → Tempo |
| Pod Identity | Loki/Tempo에 AWS container credential env 이름 및 projected token volume 존재 | credential 주입 확인. 토큰 값은 조회하지 않음 |
| Loki S3 | log chunk 1개 저장 counter, flush failure 0, 해당 버킷 log chunk object 존재 | 이번 workload의 log chunk 저장 확인 |
| Tempo S3 | spans received 1 / local block flush 1 / failed flush 0, PUT 200 counter, `data.parquet` 및 `meta.json` object 존재 | 실제 요청 Trace block 저장 확인 |
| 로컬 오프라인 검사 | 16 tests PASS, pinned binary config 검사 포함, diff whitespace 검사 PASS | 정적/오프라인 검사이며 AWS 결과와 구분 |

S3 객체 조회는 현재 AWS 조회 주체로 metadata만 확인했다. 해당 조회만으로 workload 권한을 입증한 것이 아니라
Loki/Tempo 자체의 저장 성공 counter 및 실제 데이터 객체 존재를 함께 확인했다.
S3 scheduler 상태 파일만 생긴 시점은 Trace block 저장 성공으로 처리하지 않았다.
이번 실행은 재시작 후 S3-only 복원·재조회나 권한 최소화/다른 버킷 거부 시험을 포함하지 않는다.

### 실제 요청의 한계

- localhost-only EKS Backend Service port-forward를 통해 인증 정보 없이 `GET /api/v1/me` **1회** 실행.
- 유효한 새 W3C trace context만 전달했고 응답은 예상된 **401**이었다. 비밀번호·쿠키·토큰은 사용하지 않았다.
- Tempo에서 `labbit-server`의 `HTTP GET /api/v1/me` SERVER Span 1개 확인.
- 가짜 OTLP Span, 가짜 Loki 로그, 테스트 VM/PTY/Connector는 생성하지 않았다.
- 이는 수집 파이프라인 검증이다. 로그인 성공, public ingress/TLS, Terminal WSS, Connector 제어 경로 성공이 아니다.
- 해당 시점 AWS Backend 로그 표본에서 trace_id 있는 로그는 0개였다. **AWS log-to-trace correlation PASS 아님**.
  Native HTTP Span 존재를 제품 이벤트 로그와의 상관관계 성공으로 대체하지 않는다.

## 초기 설치 오류와 복구

첫 수동 operation은 잘못된 `apply` syncStrategy 및 operation-level SyncOptions 누락으로 실패했다.

- 큰 Prometheus CRD에 client-side apply가 사용되어 last-applied annotation 262144-byte 한도 초과.
- `apply` 전략이 Helm admission Hook을 건너뛰어 admission 인증서 Secret이 없었음.
- 해당 관측 Application만 `syncStrategy: hook`, `ServerSideApply=true`, `ClientSideApplyMigration=false`,
  `CreateNamespace=true`, `prune=false`인 operation으로 재요청했다.
- 중간 요청에서 이전 표기 `DisableClientSideApplyMigration=true`를 사용한 이력이 있으나,
  이를 지원되거나 효과가 입증된 옵션으로 간주하지 않는다. 최종 operation/재현 patch는 위 명시 옵션을 사용했다.
- CRD/인증서/Operator가 준비된 뒤 Prometheus 최초 기동 중 일시 Degraded로 한 차례 더 operation Failed가 남았다.
  실제 Pod/PVC/CR가 정상화된 것을 확인한 후 재시도하여 최종 Synced / Healthy / Succeeded 확인.
- 기존 앱을 재시작하거나 CRD를 삭제하거나 admission webhook을 비활성화하지 않았다.
- 재현용 operation patch와 계약 검사를 bootstrap 디렉터리/테스트에 추가했다.

참고: [Argo CD Kubernetes API Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-kubectl/),
[Server-Side Apply](https://argo-cd.readthedocs.io/en/latest/user-guide/sync-options/).

## 용량 및 남은 위험

| 노드 역할 | AZ | 상시 Pod / 한도 |
| --- | --- | ---: |
| Platform A | Seoul a | 11 / 11 |
| GitOps | Seoul a | 17 / 17 |
| Service A | Seoul a | 9 / 11 |
| Observability | Seoul c | **16 / 17** |
| Platform C | Seoul c | 10 / 11 |
| Service C | Seoul c | 9 / 11 |

- 관측 namespace의 순간 working set 약 **738Mi**, 최근 2분 CPU 약 **0.051 core**.
  초기 저부하 관찰이며 최대 동시 세션·부하 또는 장애 내성을 입증하지 않는다.
- Grafana 추가 시 Observability 노드는 예상 17/17이다. Secret뿐 아니라 설치 Hook/롤링 교체용 여유도 사전 검토 필요.
- Platform/GitOps도 슬롯 여유가 없거나 작다. 노드 역할 라벨만으로 타 workload 배치를 차단한다고 가정하지 않는다.
- metrics-server는 없음. Prometheus 수집은 정상이지만 `kubectl top`/resource HPA 준비 완료로 표시하지 않는다.
- 기존 별도 `default/web-ui` Pending 및 Argo ApplicationSet controller NotReady 이력은 이번 설치와 별개이며 수정하지 않았다.
- Prometheus 15d/8GB, Tempo 24h는 후보값. Loki 자동 retention 미활성. 보존/비용 정책은 별도 합의 필요.
- Grafana UI/로그인/대시보드 실제 조회는 미검증. AWS log-to-trace, Terminal/Live/Connector, 장애·축소·복구 시험도 남음.
- upstream/팀 공식 GitOps 반영 전까지 이 4개 Application은 원격 후보 SHA에 고정된 수동 관리 상태다.
  정식 merge 후 revision/소유권 조정 시 Grafana false override를 의도치 않게 제거하지 않도록 주의.

## 유지 및 정리

- 사용자 요청에 따라 생성한 관측 Workload/PVC/EBS를 **유지**한다. EBS 4개 총 21Gi 및 S3 데이터 비용 발생.
- `gp3`는 Delete 정책이므로 PVC 삭제 시 EBS 데이터도 삭제된다. 필요한 데이터는 먼저 백업한다.
- 검증용 localhost-only port-forward만 종료한다. 관측 서비스는 ClusterIP 유지, 외부 공개 없음.
- 이번 변경은 아직 commit/push하지 않았다. PR #79의 기존 원격 파일과 로컬 후속 변경을 구분한다.
- Jira/Confluence 상태 및 공식 Gate 판정은 이 배포 작업에서 변경하지 않았다.

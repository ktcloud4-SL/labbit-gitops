# AWS Seoul Observability — 설정 및 배포 인계

## 2026-11-09 자동 복구 연결

새 재구축 경로는 [observability-gitops](../observability-gitops/README.md)다. 서울 Root에 등록되고 child 자동 Sync를 사용한다. 기존 아래 수동 배포 설명은 당시 이력이다. 최초 Secret/IAM 준비와 기존 live Root 1회 갱신이 필요하며 코드 병합을 실배포 완료로 간주하지 않는다.

관련 작업: LBT-146 (Loki/Alloy), LBT-106 (Tempo), LBT-172 (IaC 인계), LBT-51 (Seoul 배포).

**현재 단계: 2026-10-23 사용자 승인 수동 배포 및 기본 수집 검증 완료.**
기존 Local values와 root Application은 변경하지 않았다. 관측 Application은 기존 root가 감시하지 않는
경로에서 별도로 등록했으며, 아직 후보 원격 commit에 고정된 수동 Sync 방식이다.

## 최신 실행 상태와 후속 관리

- [Grafana 제외 초기 배포](../../../platform/02-observability/evidence/2026-10-23-AWS-no-grafana-rollout.md) 이후
  [Grafana 포함 HTTPS 접근 검증](../../../platform/02-observability/evidence/2026-10-23-AWS-grafana-rollout.md)까지 수행했다.
- gp3/Namespace/관리자 Secret/PVC 및 4개 관측 Application을 준비했다. Pod 14개 Ready, PVC 5개/23Gi Bound,
  Prometheus target 35개 UP, 앱 로그/Event/단일 API Trace 수신과 Loki/Tempo S3 저장을 확인했다.
- 관리자 Secret 값은 Git에 없으며 사용자가 지정한 공용 관리자 인증은 임시 선택이다.
  Grafana 외부 접근은 현재 요청자의 공인 IPv4 /32 하나만 허용한다. 팀 전체 IP는 미등록이다.
- 현재 단계 overlay는 [observability-grafana](../observability-grafana/README.md)다.
  초기 [bootstrap](../observability-bootstrap/README.md)은 Grafana를 끄므로 무심코 재적용하지 않는다.
- 공유 ALB Ingress의 전용 action/condition/host rule 및 Route53 alias는 수동 반영했다.
  재현용 좁은 patch 생성기와 전용 VirtualService를 남겼지만 기존 root에 자동 연결하지 않았다.
  Delivery/네트워크 담당자와 공유 Ingress 재적용 시 보존 경로를 조율해야 한다.
- Observability 노드 17/17 Pod 슬롯, Loki retention 및 복구/권한 거부 시험은 잔여 검토 항목이다.
  AWS 업무 로그↔Trace 상관관계, Terminal/Connector, DR/부하 시험, 공식 Gate 완료로 확대 해석하지 않는다.
- 이 PR merge만으로 클러스터가 재배포되거나 pinned revision이 바뀌지 않는다.
  정식 반영 후 revision/소유권 전환은 승인된 별도 작업으로 수행한다.

## 2026-10-23 초기 읽기 전용 사전 점검 기록

아래는 배포 전 조회 시점의 기록이다. 당시 EKS 연결과 노드 조회는 성공했지만 관측 스택은 미배포였고
다음 조건이 남아 있었다. 현재 실행 결과는 위 최신 상태 및 evidence를 따른다.

- `gp3` StorageClass 및 AWS Grafana 관리자 Secret 미존재.
- Observability 노드 Pod 슬롯은 17개 중 13개 사용. 현재 후보는 해당 노드에 상시 Pod를 최소 9개 더 요구하므로 기존 배치 그대로는 수용 불가.
- Backend와 Argo CD 일부가 Observability 노드에 배치돼 있어 역할별 scheduling 및 전체 노드 용량 검토 필요.
- Loki/Tempo S3 HeadBucket과 Pod Identity association 조회는 성공했지만 실제 Pod의 S3 읽기·쓰기는 미검증.

후속 선택: `gp3`의 회수 정책은 **Delete**, AWS 전용 Grafana Secret은 사용자가 로컬 터미널에서 준비.
[미연결 선행 설정·Secret 생성 절차](../observability-prerequisites/README.md)에 반영했다. 정책 선택은 실제 적용 승인을 뜻하지 않는다.
Infra 최신 main에는 GitOps 전용 노드그룹이 추가돼 있으나 조회 시점에는 아직 노드가 없었다.
기존 노드 계획 적용 및 Argo CD/Backend scheduling 연결을 담당자와 맞춘 뒤 용량을 다시 계산해야 한다.

상세 근거와 한계: [2026-10-23 AWS preflight](../../../platform/02-observability/evidence/2026-10-23-AWS-preflight.md).
후속 gp3 계약·Secret 절차 검사까지 포함한 오프라인 검증은 **14개 모두 통과**했다. 이 결과는 배포 승인이나 런타임 수집 완료를 의미하지 않는다.

## 구성과 경계

```text
Backend :9090/metrics ── ServiceMonitor ── Prometheus ── Grafana
Backend stdout / K8s Events ── Alloy ── Loki ── S3 (Loki 전용)
Backend OTLP HTTP :4318 ────── Alloy ── Tempo ── S3 (Tempo 전용)
                                            ↑
                                  Grafana 로그 ↔ Trace 조회
```

- 메트릭 수집 계약 `monitoring.labbit.io/enabled: "true"` 유지.
- 앱 admin `9090`, Alloy `4318`, Loki `3100`, Tempo `3200/4318`, Grafana는 내부 Service로 유지. 새 Ingress/ALB/NodePort 없음.
- Alloy는 `labbit` Backend의 `common-app` 컨테이너 로그와 `labbit`/`observability` Event만 수집. Istio 컨테이너 전체 수집으로 확장하지 않음.
- Loki stream label은 `cluster=aws-seoul`, `environment=production`, `namespace`, `service=backend` 등을 사용. `trace_id`·`operation_id` 등은 JSON 본문에 남김.
- Prometheus `externalLabels`는 외부 전송/연동용임. 로컬 PromQL의 모든 series에 해당 label이 생긴다는 의미가 아님.
- 기존 Application Metrics 대시보드는 공통 ConfigMap을 재사용. Worker/Live 미구현 계측을 새로 만들지 않음.

## IaC와 맞춘 계약

확인 기준: `labbit-infra` main `7cd1b0c4e34817f9c927335af425c2fa4fced2e2`의
`aws/terraform/environments/seoul/03-data/{main,outputs}.tf`, EKS 모듈 및 Seoul runbook.
이는 **코드상 계약 확인**이며 해당 리소스의 AWS 실존·정상 동작 증거가 아님.

| 항목 | Loki | Tempo |
| --- | --- | --- |
| Region | ap-northeast-2 | ap-northeast-2 |
| S3 bucket | labbit-seoul-loki-ktcloud4-sl | labbit-seoul-tempo-ktcloud4-sl |
| Namespace / ServiceAccount | observability / loki | observability / tempo |
| Pod Identity role 이름 | labbit-seoul-loki-s3-role | labbit-seoul-tempo-s3-role |
| 인증 | AWS SDK credential chain | AWS SDK credential chain |
| 임시 로컬 데이터 | EBS WAL/index 등 5Gi | EBS WAL 등 5Gi |

- Pod Identity association·IAM·bucket은 IaC 담당 범위. 이 변경에서는 생성하지 않음.
- Local의 SeaweedFS endpoint·정적 S3 Secret·credential mount를 상속하지 않음. AWS values는 독립 파일로 사용.
- Loki는 `use_thanos_objstore`와 `native_aws_auth_enabled`를 활성화. Tempo 3.1은 native AWS SDK 경로 사용.
- 두 제품 모두 EC2 IMDS credential fallback 비활성화. Pod Identity 실패를 Node IAM 권한으로 가리지 않음.
- Pod의 Kubernetes API token 자동 마운트와 Pod Identity admission 주입 token은 별개. 실제 Pod의 credential endpoint/token projection·association 확인 필요. token 본문은 출력하지 않음.
- 팀에서 공유한 VPC/ALBC Role/ACM/domain 정보는 앱 진입점 계약이며, 관측 Pod의 S3 접근 권한이나 EKS 접속 권한을 대신하지 않음.

## 고정한 차트 및 파일

| Chart | Version | AWS values |
| --- | --- | --- |
| Loki | 18.13.7 | loki-values.yaml |
| Tempo | 3.1.0 | tempo-values.yaml |
| Alloy | 1.13.0 | alloy-values.yaml |
| kube-prometheus-stack | 91.8.0 | kube-prometheus-stack-values.yaml |

기존 Local 차트 버전을 재사용. AWS 후보 Application의 releaseName도 기존 내부 DNS 계약에 맞춤.
후보는 `main`을 참조하므로 **현재 로컬 변경을 Git에 반영하기 전에는 등록하지 않음**.

## 배포 전 확인해야 할 사항

1. **접속 대상/배포 소유권**: 승인된 Labbit AWS profile·EKS context 또는 관리 호스트 확보. 계정/Region/cluster를 확인하고 다른 프로젝트 profile을 사용하지 않음. 후보의 `kubernetes.default.svc`는 그 Argo CD가 설치된 클러스터를 뜻하므로 Seoul EKS 내부 Argo CD인지 확인. 중앙 Argo CD라면 등록된 Seoul 목적지로 변경 필요.
2. **기존 설치 여부**: 같은 namespace/release의 Helm/Argo 관리 주체 확인. 중복 Application 등록·기존 설치 강제 인수 금지. Local Application은 그대로 유지.
3. **스토리지**: 표준 EBS CSI driver(`ebs.csi.aws.com`), 권한, `gp3` StorageClass와 `WaitForFirstConsumer` 확인. 회수 정책은 사용자 선택으로 `Delete`이며 필요한 EBS 데이터는 PVC 삭제 전에 백업. [검토용 manifest](../observability-prerequisites/gp3-storageclass.yaml)는 어느 Application에도 연결하지 않았음. Storage 담당자와 최종 관리 경로·적용 담당을 합의하고 기존 객체 미존재/중복 소유권을 확인한 뒤 진행. Auto Mode provisioner로 임의 변경하지 않음.
4. **배치/용량**: `labbit.io/node-role=observability` 노드 확인. IaC에 없는 `labbit.io/environment=local` selector는 사용하지 않음. IaC 기본은 observability `t3.medium` 1대이며 단일 replica 스택의 실부하 적합성은 아직 미검증. allocatable·기존 requests·DaemonSet·system 여유·디스크 사용량을 보고 부족하면 배포 전에 크기/배치 조정. node-exporter는 eligible 노드 전체 수집 유지.
5. **Secret**: 사용자가 로컬 터미널에서 `observability/grafana-admin-credentials`의 `admin-user`, `admin-password` key를 AWS 전용 값으로 별도 준비. [숨김 입력·표준입력 전달 절차](../observability-prerequisites/README.md)를 사용하되 실제 생성은 후속 승인 뒤 수행. 평문 값을 Git/명령 인자/공유 로그에 남기지 않고 Local 비밀번호를 복사하지 않음. 기존 PVC가 있다면 Secret 변경만으로 Grafana DB 비밀번호가 바뀐다고 가정하지 않음.
6. **보안/통신**: `labbit` namespace, 내부 DNS, 앱→Alloy 4318, Alloy→Tempo 4318/Loki 3100, Prometheus→admin metrics 접근 허용 여부 확인. Loki/Tempo→S3 HTTPS와 Pod Identity agent credential endpoint 경로도 정책 담당자와 확인. namespace 전체 정책 해제·TLS 검증 비활성화 금지. node-exporter의 host 접근 및 admission 정책도 사전 확인.
7. **보존 정책**: Prometheus는 `15d`와 `8GB` 중 먼저 도달하는 제한 적용. Loki 로그 TTL/compactor retention은 이번 초안에서 활성화하지 않음(7일 자동 삭제 설정 아님). Tempo는 차트 기본 `24h` 보존. 비용·개인정보 보존 정책과 맞춰 담당자 승인 후 확정. 무제한 로그 보관 상태를 최종 운영 설정으로 간주하지 않음.

PVC 요청 총합은 **23Gi**(Prometheus 10 + Grafana 2 + Alertmanager 1 + Loki 5 + Tempo 5).
이는 데이터 증가량이나 실제 EBS/S3 비용 측정치가 아님. 모두 RWO이며 EBS AZ 제약이 있음.
S3 전환만으로 단일 replica의 가용성이나 미전송 버퍼/WAL 보존이 보장되지는 않음.
IaC의 해당 bucket은 `force_destroy=true`, versioning 비활성 상태이므로 Terraform 삭제 시 증거 데이터까지 사라질 수 있음. 정리 전 보존/백업 승인 필요.

### 승인된 context에서의 읽기 전용 preflight

아래는 **실행 예시**이며 이 문서를 작성하면서 AWS에서 실행한 결과가 아님.
`LABBIT_EKS_CONTEXT`는 팀에서 승인한 기존 context 이름으로 설정. 전역 current-context는 변경하지 않음.

```bash
kubectl --context "$LABBIT_EKS_CONTEXT" cluster-info
kubectl --context "$LABBIT_EKS_CONTEXT" get nodes -L labbit.io/node-role
kubectl --context "$LABBIT_EKS_CONTEXT" get sc gp3 -o yaml
kubectl --context "$LABBIT_EKS_CONTEXT" -n kube-system get ds eks-pod-identity-agent
kubectl --context "$LABBIT_EKS_CONTEXT" -n observability get deploy,sts,svc,pvc,sa
kubectl --context "$LABBIT_EKS_CONTEXT" -n argocd get applications
```

preflight에서 namespace 미존재는 아직 미배포라는 증거로 기록. 권한 에러와 구분.
Pod Identity association은 IaC 담당자가 같은 계정/클러스터의 실제 연결을 확인해 인계.

## 수동 배포 순서와 런타임 판정

등록/Sync는 배포 담당자 리뷰 및 G3/G4 실행 승인 후 별도 수행. 이 변경 자체는 실행하지 않음.

1. 선행 조건(SA association, gp3, AWS Grafana Secret, namespace, 네트워크/용량) 확인.
2. Prometheus Operator/CRD 준비. CRD가 Established 된 뒤 앱 ServiceMonitor 생성/동기화. 앱 배포 담당자와 순서 조율.
3. Loki·Tempo 수동 Sync 후 Ready/PVC Bound 및 인증·S3 오류 확인.
4. Alloy 수동 Sync. 앱 로그/Event/OTLP 전달 상태와 네트워크/RBAC 오류 확인.
5. 앱 배포와 ServiceMonitor 반영 후 Target UP, 실제 HTTP/Terminal metric 값 변화, Grafana 조회 검증.
6. 승인된 실제 제품 요청 한 건으로 구조화 로그 `trace_id` → Tempo Trace → Grafana 연결 확인. 테스트용 가짜 telemetry를 성공 증거로 대체하지 않음. UI 링크 클릭 검증과 API 조회 검증은 분리.
7. 같은 시간 범위의 실제 S3 object 생성·읽기를 Loki/Tempo 양쪽에서 확인. flush 전 ingester 조회 성공만으로 S3 저장 성공 판정 금지. block flush/compaction 지연을 고려하고 확인한 object 수·시간·오류 코드를 증거에 기록.
8. IAM 경계는 해당 SA의 실제 읽기/쓰기 성공, 타 bucket 접근 거부를 따로 검증. 거부 검증은 보안 담당자가 지정한 **읽기 전용 조회/fixture**로 한정하며 다른 bucket에 쓰기 시도하지 않음. 404/timeout을 AccessDenied로 간주하지 않음. 필요 도구/fixture가 없으면 미검증으로 남김.

관측 UI 외부 노출은 이 변경 범위가 아님. 승인된 관리 경로/로컬 port-forward 사용.
대시보드 API 200만으로 WebSocket 부하·drain·확장·장애복구 검증 완료로 표시하지 않음.
KEDA/Karpenter 정책·Osaka DR·HA 전환도 별도 작업.

## 오프라인 검증 재현

저장소 루트에서 실행. Python venv와 내려받은 차트는 저장소 밖 임시 디렉터리에 둠.
실제 AWS/kubeconfig/Secret은 필요하지 않음. 전역 Helm repo·Python 설치 설정을 변경하지 않음.

```bash
TASK_OBS_TMP=$(mktemp -d /tmp/labbit-aws-observability.XXXXXX)
python3 -m venv "$TASK_OBS_TMP/.venv"
"$TASK_OBS_TMP/.venv/bin/python" -m pip install PyYAML==6.0.3
helm pull loki --repo https://grafana-community.github.io/helm-charts --version 18.13.7 --untar --untardir "$TASK_OBS_TMP"
helm pull tempo --repo https://grafana.github.io/helm-charts --version 3.1.0 --untar --untardir "$TASK_OBS_TMP"
helm pull alloy --repo https://grafana.github.io/helm-charts --version 1.13.0 --untar --untardir "$TASK_OBS_TMP"
helm pull kube-prometheus-stack --repo https://prometheus-community.github.io/helm-charts --version 91.8.0 --untar --untardir "$TASK_OBS_TMP"
LABBIT_CHART_DIR="$TASK_OBS_TMP" PYTHONDONTWRITEBYTECODE=1 \
  "$TASK_OBS_TMP/.venv/bin/python" -m unittest discover -s platform/02-observability/tests -v
```

컨테이너 설정 검증도 수행하려면 다음 pinned image를 먼저 받은 뒤 `LABBIT_VERIFY_BINARIES=1`을 추가.

```bash
docker pull docker.io/grafana/loki:3.7.8
docker pull docker.io/grafana/tempo:3.1.0
docker pull docker.io/grafana/alloy:v1.20.0
LABBIT_CHART_DIR="$TASK_OBS_TMP" LABBIT_VERIFY_BINARIES=1 PYTHONDONTWRITEBYTECODE=1 \
  "$TASK_OBS_TMP/.venv/bin/python" -m unittest discover -s platform/02-observability/tests -v
```

테스트 컨테이너는 네트워크 없음·read-only·host mount 없음으로 실행하고 설정 검증 후 자동 종료.
Kubernetes API는 사용하지 않고 `kubectl kustomize`의 로컬 생성만 실행.
렌더링 대상 1.36.0은 IaC `02-cluster/main.tf`의 다음 재생성 버전에 맞춤.
실제 클러스터 버전/API admission 호환성 검증은 별도.

## 참고

- [LBT-172 IaC 인계](https://samsunglions.atlassian.net/browse/LBT-172)
- [G3/G4 Go/No-Go Handoff](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/41648132)
- [EKS Pod Identity SDK 요구사항](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-minimum-sdk.html)
- [AWS container credential provider](https://docs.aws.amazon.com/sdkref/latest/guide/feature-container-credentials.html)
- [Loki 설정](https://grafana.com/docs/loki/latest/configure/)
- [Tempo 설정](https://grafana.com/docs/tempo/latest/configuration/)

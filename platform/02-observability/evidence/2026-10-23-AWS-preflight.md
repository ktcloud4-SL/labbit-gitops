# AWS Seoul Observability — 읽기 전용 배포 사전 점검

검증일: 2026-10-23 KST. 관련 작업: LBT-146 / LBT-106.

**판정: EKS 연결 성공 / 설정 검증 PASS / 관측 스택 배포 사전 조건 미충족.**
이 문서는 관측 스택의 배포 준비도 점검 결과이며, 팀 전체 G3/G4 Go/No-Go 판정을 대신하지 않는다.
클러스터·AWS 리소스 변경, Argo CD Sync, Terraform 실행, 제품 요청 및 telemetry 주입은 수행하지 않았다.

## 실행 환경과 기준

- macOS arm64 / AWS CLI 2.38.3 / 별도 다운로드한 kubectl 1.36.0.
- kubectl은 Kubernetes 공식 배포본 SHA-256과 대조했다. 기존 전역 kubectl은 교체하지 않았다.
- Labbit 전용 AWS profile과 별도 kubeconfig 사용. 기본 profile/current-context는 변경하지 않았다.
- 계정 일치 여부를 확인한 뒤 서울 클러스터만 조회했다. 계정 번호, ARN, 노드 IP, Secret 값은 이 공유 기록에서 제외했다.
- AWS values PR HEAD: `be07478`. 조회한 GitOps main: `d1e3e14`.
- 최신 main 변경은 앱 이미지 및 서울 namespace 보안 설정이며, AWS 관측 후보 파일과 겹치는 변경은 없었다. 최신 main을 이 브랜치에 병합한 결과로 표시하지 않는다.

## 실제 조회 결과

| 항목 | 관찰 결과 | 판정 범위 |
| --- | --- | --- |
| AWS CLI 인증 | MFA 진행 후 재로그인 성공, 대상 계정 일치 | 이번 실행의 인증·계정 확인 |
| EKS API / Kubernetes API | 클러스터 ACTIVE, Kubernetes 1.36, 노드 GET 성공 | Mac에서 API 연결·노드 조회 가능 |
| 노드 | Platform 2 / Service 2 / Observability 1, 총 5대 Ready | 이번 시점의 Ready 상태. 장애 내성 검증 아님 |
| Observability namespace | 없음 | 관측 스택 미배포 |
| 관측 Workload / Service / PVC / SA | 조회 결과 없음 | namespace 미존재 사실과 함께 해석 |
| EBS CSI | `ebs.csi.aws.com` 등록, controller/node Pod Ready | 실제 PVC 생성·마운트 미검증 |
| StorageClass | `gp2`만 존재. `WaitForFirstConsumer`, reclaim `Delete` | 후보가 요구하는 `gp3` 없음 |
| Pod Identity agent | 5개 Pod Ready | admission credential 주입·SDK 인증 미검증 |
| Loki / Tempo Pod Identity | `observability/loki`, `observability/tempo` association 존재 | 연결 이름 조회. 실제 Pod 권한·S3 접근 미검증 |
| Loki / Tempo S3 | 두 bucket의 HeadBucket 성공, 서울 리전 확인 | 현재 조회 주체의 bucket 접근 확인. 해당 SA의 object 읽기·쓰기 증거 아님 |
| AWS Grafana 관리자 Secret | `observability/grafana-admin-credentials` 없음 | 값 조회·생성하지 않음 |
| Backend ServiceMonitor | `labbit/backend` 존재, discovery label `monitoring.labbit.io/enabled=true` | Prometheus Target UP·series 수집 검증 아님 |
| Argo CD Application | root / backend / web Synced·Healthy | 관측 후보 Application은 미등록 |

## 배치와 Pod 슬롯: 배포 전 조정 필요

현재 노드당 `allocatable.pods`와 종료되지 않은 배치 Pod 수:

| 역할 | 노드 구분 | Pod 한도 | 현재 배치 | 남은 슬롯 |
| --- | --- | ---: | ---: | ---: |
| Platform | A | 11 | 11 | 0 |
| Platform | B | 11 | 8 | 3 |
| Service | A | 11 | 8 | 3 |
| Service | B | 11 | 7 | 4 |
| Observability | A | 17 | 13 | 4 |

노드 구분 A/B는 이 문서의 익명 구분이며 AZ를 뜻하지 않는다. Pod 수는 순간 조회값이다.

후보 차트 렌더링에서 Observability 노드에 필요한 상시 Pod 하한은 **9개**다.

- Loki 1 / Tempo 1 / Alloy 1.
- Grafana 1 / kube-state-metrics 1 / Prometheus Operator 1 / Prometheus 1 / Alertmanager 1.
- 해당 노드의 node-exporter DaemonSet 1.

기존 배치를 유지하면 `13 + 9 = 22`로 현재 한도 17을 초과한다.
이 계산에는 admission Job·롤링 교체 여유·추가 주입 컴포넌트를 포함하지 않았다.
CPU/Memory 여유만 확인하거나 replica를 1로 유지하는 것으로 이 Pod 슬롯 문제는 해결되지 않는다.
node-exporter는 다른 eligible 노드에도 배치되므로 이미 슬롯이 가득 찬 Platform 노드도 검토해야 한다.

추가 관찰:

- Backend와 Argo CD의 application-controller / applicationset-controller / dex / notifications / repo-server가 Observability 노드에 배치돼 있었다.
- Argo CD는 Linux selector만 있고 역할별 nodeSelector는 없었다. Backend/Web에도 역할별 selector는 없었다.
- 조회한 5개 노드에는 taint가 없었다. **노드 역할 라벨 자체가 다른 역할의 Pod 배치를 차단하지는 않는다.**
- Argo CD ApplicationSet controller가 CrashLoopBackOff / NotReady였다. 원인은 이번 점검에서 조사하거나 수정하지 않았다. Application의 Healthy와 Argo CD 모든 구성요소의 정상 상태를 동일시하지 않는다.

배치 담당자와 기존 workload 이동 및 역할별 scheduling 정책, 기반 노드 수/사양/Pod IP 용량을 합의한 뒤 재점검한다.
노드 타입 변경이나 maxPods 상향이 자동으로 정답이라고 가정하지 않는다. CNI IP 할당·실제 메모리·장애 범위까지 확인해야 한다.
이 점검에서는 Pod 이동, drain, taint, label, replica 변경을 수행하지 않았다.

## 남은 배포 조건

1. **용량/배치:** 관측 스택의 상시 9개 Pod와 설치·교체 여유를 확보. 다른 eligible 노드의 node-exporter 슬롯도 확인.
2. **스토리지:** Storage 담당자가 `gp3` StorageClass의 소유권·EBS CSI provisioner·회수 정책을 확정하고 준비. 임의로 gp2를 대신 사용하지 않음.
3. **Grafana 자격정보:** AWS 전용 관리자 Secret을 승인된 방식으로 별도 준비. Local 비밀번호 복사·Git 평문 기록 금지.
4. **Argo CD 상태:** ApplicationSet controller의 NotReady 원인을 배포 담당자에게 인계. 현재 수동 후보 배포에 주는 영향은 별도 판단.
5. **보존 정책:** Loki retention 미설정 / Tempo 24h 후보값을 최종 데이터 보존 정책과 맞춰 확정.
6. 위 조건 해결 후 담당자 리뷰·실행 승인 범위에서 후보 Application 등록과 수동 Sync 진행.

배포 후에는 PVC Bound, Target UP, 실제 앱 로그/Trace 수신, log-to-trace 연결, S3 object 저장·조회, SA의 권한 경계를 별도로 검증한다.
이번 사전 점검만으로 LBT-146/LBT-106 Done 또는 AWS 관측 수집 완료로 표시하지 않는다.

## 이번 오프라인 재검증

- pinned chart 렌더링·strict lint·계약 검사: **12 tests PASS**.
- 포함된 opt-in binary 검증: Loki / Tempo / Alloy 설정 검증 PASS.
- 테스트 컨테이너는 네트워크 없음·read-only·host mount 없음으로 실행, 종료 후 자동 제거.
- `git diff --check` PASS.
- 기존 Local README 및 Local evidence의 미커밋 변경은 보존했다.

관련 구성: [AWS Observability 배포 준비안](../../../environments/aws-seoul/platform/OBSERVABILITY.md).

## 후속 교차 점검과 선택 사항

- Infra 최신 main `00cbff3`의 [PR #23](https://github.com/ktcloud4-SL/labbit-infra/pull/23)에는 `labbit.io/node-role=gitops` 전용 노드그룹이 이미 추가돼 있다. Seoul desired 수는 Platform 2 + Service 2 + Observability 1 + GitOps 1 = **6대**이며, 같은 파일의 기존 `총 5대` 주석은 선언과 다르다.
- 실조회는 여전히 5대 / GitOps 노드 없음이었다. 코드 merge와 실제 적용을 구분한다. 새 노드그룹 생성만으로 기존 Argo CD Pod가 자동 이동하지 않으며 Delivery의 scheduling 연결이 필요하다.
- [노드 라벨링 규칙 문서](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/18317414)에는 허용 역할에 `gitops`가 없고 Argo CD 기본 배치는 Platform이다. 최신 IaC와의 문서 계약 조정은 팀 확인 사항이며 이번 작업에서 공식 문서를 덮어쓰지 않았다.
- 사용자는 gp3 회수 정책을 **Delete**로 선택했다. 필요한 EBS 데이터는 PVC 삭제 전 백업하며, 이 선택은 실제 클러스터 적용 승인을 대신하지 않는다.
- AWS Grafana Secret은 **사용자가 로컬 터미널에서 AWS 전용 값으로 준비**하기로 했다. 기존 Local URL은 AWS 배포와 별개임을 확인했다. Secret 값은 요청·조회·생성하지 않았다.
- [미연결 선행 설정](../../../environments/aws-seoul/observability-prerequisites/README.md)에 gp3 manifest와 숨김 입력 Secret 생성 절차를 작성했다. root/후보 Application에는 연결하지 않았다.

다음 인계 순서:

1. Infra/Delivery와 기존 GitOps 노드 계획의 적용 범위·일정·비용 및 Argo CD/Backend 배치를 확인.
2. 변경 후 관측 Pod 최소 9개, 모든 eligible 노드의 DaemonSet 및 설치/교체 여유를 재계산.
3. StorageClass 최종 소유권·적용 담당 및 namespace/Secret 준비 순서를 확인.
4. Loki/Tempo 보존 기간과 실행 승인을 확인한 뒤 수동 배포/실데이터 검증.

[G3/G4 브리핑](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/41648132)은 10/21 시점 기록이며 현재 실행·비용 승인 증거로 대체하지 않는다.
이번 후속 작업에서도 Terraform 실행, Pod 이동, AWS 리소스 생성, Secret 생성, Argo CD Sync는 수행하지 않았다.

### 선행 설정 추가 후 오프라인 재검증

- 총 **14 tests PASS**, Loki/Tempo/Alloy의 pinned image 설정 검사 포함.
- 추가 검사: gp3의 표준 CSI·Delete·WFFC·암호화·기본 class 아님·현재 Application 미연결 계약.
- 추가 검사: 문서의 Secret 생성 shell 구문, 합성 입력으로 JSON 구조 확인, 빈 입력/불일치/취소 시 Secret 문서 출력 없음.
- Secret 절차 검사는 숨김 입력 함수를 mock했다. 실제 입력·kubectl create·Secret 값 저장은 하지 않았다.
- `git diff --check` PASS. 기존 Local 미커밋 변경은 그대로 보존.
- 이 후속 변경은 아직 commit/push하지 않았다. 기존 Draft PR 원격 내용과 구분한다.

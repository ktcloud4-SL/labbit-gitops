# 관측 스택 등록을 Root spec에서 `apps/aws-seoul` 자식 Application으로 이동

작성일: 2026-11-18 KST. 관련 작업: LBT-51 후속(#100에서 넣은 자동 등록 경로 변경).

**판정: 오프라인 검증 통과. 운영 반영 결과는 merge 후 따로 확인한다.**
클러스터는 조회만 했다.

## 문제

2026-11-17에 Seoul 클러스터를 다시 만든 뒤 관측 스택이 통째로 없었다(2026-11-18 12:41 KST 조회).

| 확인 | 결과 |
| --- | --- |
| EKS 클러스터 생성 시각 | 2026-11-17 09:02 KST |
| live `root-app-seoul` 생성 시각 / source | 2026-11-17 15:16 KST / `apps/aws-seoul` 하나뿐 |
| Git main의 `bootstrap/root-app-aws-seoul.yaml` | source 두 개(`apps/aws-seoul`, `environments/aws-seoul/observability-gitops`). #100(11/09)부터 |
| `observability` namespace, 관측 Application 4개, gp3 StorageClass | 없음 |
| `apps/aws-seoul`의 backend·web·platform-networking·platform-ops-access | 등록됨 |

## 원인

- Root Application은 자기 자신을 Git에서 읽어 갱신하지 않는다. 사람이 파일을 `kubectl apply`해야 한다.
- labbit-infra `scripts/deploy-seoul.ps1`은 실행한 사람 PC의 labbit-gitops 폴더에 있는 Root 파일을 적용한다.
- 관측 스택 등록 경로는 Root spec의 두 번째 source에만 있었다. 그래서 #100 이전 상태의 Root 파일이 적용되면 관측 스택만 빠진다.
- `apps/aws-seoul` 안의 파일은 옛 Root 파일로도 읽힌다. 11/16 이후 추가된 `networking.yaml`, `ops-access.yaml`이 새 클러스터에 올라온 것이 그 증거다.

## 변경

- `apps/aws-seoul/observability.yaml`: Application `platform-observability`가 `environments/aws-seoul/observability-gitops`를 읽는다. 자동 Sync(prune, selfHeal), 재시도 5회. cascade finalizer는 넣지 않았다.
- `bootstrap/root-app-aws-seoul.yaml`: 두 번째 source 제거. 같은 리소스를 두 Application이 관리하지 않게 한다. 결과 spec은 지금 live Root와 같다.
- `observability-gitops` Kustomization 자체는 바꾸지 않았다. 렌더 결과 9개(Namespace, StorageClass, Application 4, VirtualService, SecretProviderClass 2)는 그대로다.

## 검증

| 검증 | 결과 |
| --- | --- |
| `kubectl kustomize environments/aws-seoul/observability-gitops` | 9개 리소스 렌더. 변경 전과 동일 경로 |
| unittest (`platform/02-observability/tests`) | 60개 모두 PASS(1 skip 포함). main에서 실패하던 `test_manual_candidate_applications`도 PASS. 이 테스트는 Root source가 `apps/aws-seoul` 하나라고 기대하고 있었다 |
| 선행 조건 조회 | Secrets Manager `labbit/seoul/grafana-admin`·`alertmanager-slack` 있음. Loki·Tempo S3 버킷 있음. Pod Identity association 4개(loki, tempo, alertmanager, grafana) 있음. EBS CSI·Pod Identity agent·Secrets Store CSI 있음. Prometheus CRD 0.94.1 있음 |

## 알려진 위험

- **Platform 노드 Pod 슬롯 부족.** 조회 시점에 Platform 두 노드가 10/11, 11/11이다. 관측 스택은 Platform에 3자리(node-exporter 2, Prometheus Operator 1)가 필요하다. 이대로면 Operator가 Pending으로 남아 Prometheus와 Alertmanager가 생성되지 않을 수 있다. 11/09 점검 때는 10/11, 9/11이었다. 지금은 CoreDNS 2개와 ALB controller가 Platform에 올라가 있다(이 셋은 배치 고정 대상이 아니다).
- merge하면 지금 클러스터에 관측 스택이 자동으로 올라온다. PVC 4개(21Gi)가 새로 만들어지고, Prometheus 지표는 처음부터 다시 쌓인다.
- 두 번째 source가 남은 옛 Root 파일을 누가 다시 적용하면 Root와 `platform-observability`가 같은 리소스를 함께 관리하게 된다. 동작은 하지만 Argo CD가 공유 리소스 경고를 낸다.

## 미검증

- 운영 클러스터 반영, Pod Ready, PVC Bound, Target UP, Slack 수신, Grafana 로그인.
- labbit-infra 배포 스크립트는 고치지 않았다.

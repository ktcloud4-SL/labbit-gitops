# AWS Observability Values — 오프라인 검증

검증일: 2026-10-21 KST. 관련 작업: LBT-146 / LBT-106.

**판정: 설정/렌더링 검증 PASS. AWS 배포·S3 저장·Pod Identity 실동작은 미검증.**
Local LBT-90/105/107의 실제 업무 요청 증거와 별도 기록이며, 그 결과를 AWS 성공으로 전용하지 않음.

## 기준

- `labbit-gitops` base: `48abc2a9cfab74ee2f1ca2f0bd20623f3574a9ed`
- PR 준비 시 최신 main `d39e8e9`를 fast-forward 반영하고 같은 12개 검사를 재실행해 모두 통과. 신규 앱 이미지·namespace 보안 변경은 이 PR 변경 범위에 포함하지 않음.
- `labbit-infra` 계약: `7cd1b0c4e34817f9c927335af425c2fa4fced2e2`
- 실행 환경: macOS / arm64, Python 3.14.6, PyYAML 6.0.3, Helm 4.2.3, Docker Engine 28.3.3.
- 차트: Loki 18.13.7 / Tempo 3.1.0 / Alloy 1.13.0 / kube-prometheus-stack 91.8.0.
- 렌더링 Kubernetes: 1.36.0 (`02-cluster/main.tf` 선언과 일치, 실클러스터 버전 확인 아님).

## 수행 결과

| 검증 | 결과 | 범위/한계 |
| --- | --- | --- |
| 고정 차트 다운로드/메타데이터 대조 | PASS | Chart.yaml 버전 확인 |
| Helm strict lint | 4/4 PASS | API admission·CRD 런타임 검증 아님 |
| Helm template | 4/4 PASS | 134개 YAML 문서 생성(10/5/10/109) |
| 자동 계약 검사 | 12 tests PASS | 아래 스크립트로 재현 |
| Loki 3.7.8 config verify | exit 0 | 실제 AWS credential/S3 접근 없음 |
| Tempo 3.1.0 config verify | exit 0 | 실제 Trace 입력·S3 flush 없음 |
| Alloy v1.20.0 validate | exit 0 | Kubernetes API/로그/OTLP 전송 없음 |
| 공통 대시보드 Kustomize build | PASS | Grafana UI 클릭 검증 아님 |
| git diff 공백 검사 | PASS | Local 파일과 기존 root/등록 Application 미수정 |

테스트 위치: [`../tests/test_aws_seoul_values.py`](../tests/test_aws_seoul_values.py).
다운로드/실행 방법: [`AWS Observability 배포 준비안`](../../../environments/aws-seoul/platform/OBSERVABILITY.md).
검증 중 테스트의 root Application 단일 source 가정 및 첫 ServiceAccount 선택 가정을 수정했으며,
최종 검사는 실제 multi-source 구조와 해당 워크로드 이름의 ServiceAccount를 대상으로 재실행.

### 검사한 계약

- 후보 Applications는 manual sync, 자동 prune/finalizer 없음. 현재 root에는 미등록.
- Loki/Tempo S3 bucket, namespace 및 SA 이름이 LBT-172 IaC 선언과 일치.
- 정적 AWS key/Local Secret·SeaweedFS·local-path 설정이 렌더링에 없음.
- Node selector는 IaC가 제공하는 `labbit.io/node-role=observability` 사용.
- node-exporter는 다른 노드도 수집하는 DaemonSet 유지.
- 내부 ClusterIP Service만 생성, 새 공개 listener/Ingress 없음.
- gp3 PVC 5개 요청, 총 23Gi. class·CSI 실존 여부는 미검증.
- Backend → Alloy OTLP 주소 및 Prometheus ServiceMonitor opt-in label 유지.
- Grafana는 별도 admin Secret 참조, AWS Loki 조회 selector 및 기존 datasource UID 유지.
- 설정 회귀 방지: native AWS auth 해제, 자동 sync 추가를 검사기가 거부하는 것 확인.

### 설정 검증에 사용한 이미지 digest

- Loki: `sha256:1107dd5274e0ada47e42472b7a7e71f3b2a2fe878878108f3e2f9e51528f0193`
- Tempo: `sha256:3076b8dcdfb32fd6bc5ccef85e7b7313e6199b9cb84366257fc17ecb696db5fd`
- Alloy: `sha256:f111cce835516c5f99166342be7038496b52ced16667be5a11e19258a3e4cd30`

차트가 렌더링한 image tag를 내려받아 설정 검증. 위 digest는 로컬에서 관찰한 다운로드 digest이며
이 변경이 배포 image를 digest로 고정하거나 서명/공급망을 검증했다는 의미는 아님.
검증 컨테이너에는 host mount·자격정보·네트워크를 제공하지 않았고 종료 시 자동 제거.

## 남은 조건 / 수행하지 않은 작업

1. 승인된 Labbit EKS context/profile 또는 관리 호스트 미확보. 공유받은 VPC/ALBC/ACM/domain은 접속 자격정보가 아니므로 AWS 실조회 미실행.
2. 기존 배포의 release 소유권, 노드 용량, gp3 class/CSI, AWS Grafana Secret, Pod Identity admission/association 확인 필요.
3. Loki retention 미설정, Tempo 24h는 최종 보존 정책과 합의 필요.
4. 실제 앱 로그·Trace 수신, Prometheus Target UP, S3 object 저장/조회, IAM 경계와 Grafana 상관관계 탐색은 배포 후 검증 필요.
5. AWS 생성/변경/삭제, Kubernetes apply/Sync, Git push/PR, Jira 상태 변경 미수행.

이 검증만으로 LBT-146/LBT-106 Done 또는 G3/G4 Go 판정하지 않음.

# Seoul 관측 스택 자동 등록·복구

LBT-51. `apps/aws-seoul/observability.yaml`(Application `platform-observability`)이 이 Kustomization을 읽는다.
서울 Root는 `apps/aws-seoul`만 감시하고, 그 안의 이 Application이 관측 스택을 등록한다.
2026-11-18 이전에는 Root의 두 번째 source였다. Root 파일은 사람이 직접 적용하기 때문에, 11/17 클러스터 재생성 때 옛 Root 파일이 올라가면서 관측 스택이 통째로 빠졌다. 그래서 Root 파일 버전과 무관하게 등록되도록 옮겼다.
기존 `observability-bootstrap`/`observability-grafana`/`observability-restore`는 당시 수동 복구 이력으로 보존하며 자동 경로에서 사용하지 않는다.

## 자동 적용 범위

- `observability` Namespace와 표준 EBS CSI `gp3` StorageClass(Delete/WFFC/암호화).
- Grafana SecretProviderClass: Secrets Manager `labbit/seoul/grafana-admin`의 JSON `admin-password`를 CSI 파일로만 마운트. Kubernetes Secret 동기화 없음.
- 기존 이름의 관측 Application 4개를 SSH repo/main으로 등록, 자동 Sync·selfHeal·실패 재시도 활성화. 차트 버전은 기존 고정값 유지.
- Grafana/Prometheus·Alertmanager·Loki·Tempo·Alloy 및 기존 공통 Application/RDS 대시보드. Grafana 익명/자율가입 차단, HTTPS root URL 유지.
- Prometheus Operator, kube-state-metrics, admission hook은 Platform 노드에 배치(11/19 변경. Service 노드는 Pod 한도 11 중 DaemonSet 8·Backend·Web이 10을 써서 여유가 1뿐이다). Prometheus/Alertmanager/Grafana/Loki/Tempo/Alloy와 node-exporter 수집 범위는 유지.
- 관측 child Application은 자동 prune을 끄고 cascade finalizer를 추가하지 않는다. Namespace/StorageClass/child에는 Prune=false·Delete=false. Root에서 경로를 제거해도 데이터성 리소스가 자동 정리되지 않으므로 의도적 종료는 별도 exact 대상 점검 필요.
- Backend ServiceMonitor는 Prometheus CRD가 늦게 생기는 초기 환경을 위해 SkipDryRunOnMissingResource와 sync 재시도를 사용한다. Backend 이미지/replica/env는 변경하지 않는다.

## 최초 연결 — 순서 중요

1. Infra의 **보존용** `seoul/00-observability-secrets` root를 검토·apply하고 최초 1회 승인된 Grafana 비밀번호를 숨김 입력한다. 해당 Secret/state는 EKS teardown과 분리 보존한다.
2. Infra `03-data`의 Grafana 전용 secret-read IAM attachment를 적용한다. 기존 SA `observability/kube-prometheus-stack-grafana`·Pod Identity association을 사용한다.
3. EBS CSI/Pod Identity agent/Secrets Store CSI/ASCP가 설치됐는지 확인한다. 기존 gp3가 있으면 관리 주체를 확인한 뒤 단일 Owner로 인수하고 덮어쓰지 않는다.
4. 신규 배치의 노드 슬롯·CPU/메모리를 확인한다. 11/09 점검 당시 관측노드9/17·Platform10/11 및9/11로, 관측 9개를 그대로 추가하면 한 슬롯 부족. node-exporter DaemonSet이 각 노드에 1개씩 추가되는 것도 반영한다. Operator 1개, ksm 1개와 admission hook은 Platform에 배치한다(11/19 변경. 11/18 infra #62로 Platform 노드 Pod 한도가 17이 됐고, Service에 두면 DB migration Job이 뜰 자리가 없다. 뒤의 예상 합계는 11/09 기준 값이다). Operator/ksm은 node-exporter와 같은 노드의 필수 Pod affinity로 DaemonSet 슬롯을 선점하지 않으며, Operator는 Recreate로 업데이트한다. 예상 상시 관측노드16/17, Platform 합계22/22, Service 합계20/22이며 초기 hook 1개는 Service에 추가 가능하다. 실제 스케줄링·surge 여유는 배포 때 재검증한다.
5. Root는 따로 갱신하지 않아도 된다. Root가 `apps/aws-seoul`을 자동 Sync하므로 `observability.yaml`이 main에 있으면 `platform-observability`가 등록된다. 새 클러스터도 Root 파일만 적용하면 된다. 두 번째 source가 남아 있는 옛 Root 파일을 적용하면 같은 리소스를 두 Application이 관리하게 되므로 쓰지 않는다.
6. Root가 child 등록 → child 자동 Sync → Ready/PVC Bound/Target UP/실제 로그·Trace·S3 쓰기/Grafana 로그인까지 확인한다. 본 PR의 오프라인 PASS를 실배포 PASS로 표시하지 않는다.

Root sync-wave는 Namespace/SC/SPC의 제출 순서다. Application health 전파 사용자 정의가 없으므로 child 전체 Ready를 보장하는 cross-Application health gate로 설명하지 않는다. CRD 준비나 AWS IAM 전파가 재시도 한도를 넘으면 원인 해소 후 해당 Application을 재동기화한다.

## Alertmanager → Slack (LBT-200)

- SecretProviderClass `alertmanager-slack`은 Secrets Manager `labbit/seoul/alertmanager-slack`의 JSON 키 `critical-url`, `warning-url`을 `/etc/alertmanager/slack/`에 CSI 파일로만 마운트한다. Kubernetes Secret 동기화는 하지 않는다.
- 읽는 주체는 SA `observability/kube-prometheus-stack-alertmanager` 하나다. 전용 Pod Identity role(labbit-infra `03-data/alertmanager-slack-secret.tf`)을 쓰고, Grafana/Backend/Node role은 쓰지 않는다.
- 공통 route, receiver, template, Rule은 `platform/02-observability/alerting/`에 있다. Seoul values는 `externalLabels.region: seoul`만 추가한다.
- **순서:** infra `00-observability-secrets`(Secret 메타데이터) apply → URL 2개 직접 입력 → `03-data` IAM/association apply → 이 PR merge. 이 경로는 main을 자동 Sync하므로, 순서가 어긋나면 Alertmanager Pod의 CSI 마운트가 실패해 Pod가 뜨지 않는다.

## Grafana 인증과 변경

- 공용 사용자명 `admin`은 비밀값이 아니다. 비밀번호는 CSI `/etc/grafana/admin/admin-password`만 읽는다.
- 현재 고정 차트의 Grafana distroless 이미지에는 `GF_SECURITY_ADMIN_PASSWORD__FILE`을 사용할 수 없어, Grafana 기본 file provider 표현식 `GF_SECURITY_ADMIN_PASSWORD=$__file{...}`를 사용한다. env에는 파일 참조만 들어가며 실제 비밀번호는 들어가지 않는다.
- 관리자 자격증명을 sidecar의 reload API에 전달하지 않는다. dashboard/datasource는 native sidecar(initContainer의 restartPolicy: Always)로 최초 파일을 준비하고, /healthz startup probe로 초기 LIST 완료 후 Grafana를 시작한다. WATCH를 일반 initContainer에 넣으면 본체가 영구 대기하므로 금지한다. 인증 reload는 끈다. 대시보드는 Grafana 파일 provider가 감시하며 datasource 구성 변경 시 Grafana rollout/재시작 후 검증한다.
- 새 PVC/DB에서는 같은 보존 Secret으로 초기화된다. 기존 PVC/DB의 관리자 비밀번호 변경은 Secret 수정만으로 자동 반영되지 않으므로 별도 rotation/reset 절차가 필요하다.
- Secret/버전·IAM이 준비되지 않으면 마운트가 실패하며 임시 비밀번호나 Node IAM으로 우회하지 않는다.

## 포함하지 않는 것

Grafana VirtualService는 이 자동 경로가 관리한다. 공유 ALB의 Grafana source-IP allowlist는 Infra02-cluster 단일 Owner가 보존 SSM을 읽어 관리하며 먼저 적용한다. Route53 레코드는 기존 ALB를 가리키는지 확인한다. Discord webhook, DR 측정/Autoscaling은 이 경로에서 변경하지 않는다. 외부 접근 경계는 `../observability-grafana/README.md`를 따른다. Loki/Tempo 보존 기간과 비용 정책도 그대로다.

## 검증 / 복구

- `kubectl kustomize environments/aws-seoul/observability-gitops`
- `LABBIT_KPS_CHART=<91.8.0 chart directory> python -m unittest discover -s platform/02-observability/tests -p test_aws_gitops_bootstrap.py -v`
- 기존 수동 overlay 회귀 2개와 실제 pinned Helm 렌더를 검사. AWS 호출·Secret 조회·배포는 하지 않는다.
- 중지할 때 child들의 automated 정책부터 해제하고 Root를 되돌린다. Root만 되돌려도 보존 child가 계속 main을 self-heal할 수 있다. PVC/Secret/StorageClass/CRD를 롤백 명목으로 삭제하지 않는다.

공식 참고: [Argo 자동 동기화](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/), [Sync waves](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-waves/), [AWS ASCP](https://docs.aws.amazon.com/secretsmanager/latest/userguide/ascp-examples.html), [Grafana file provider](https://grafana.com/docs/grafana/latest/setup-grafana/configure-grafana/#file-provider).

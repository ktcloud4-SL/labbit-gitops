# AWS 관측 스택 선행 조건 — 수동 관리 경로

2026-11-09 자동 경로 `../observability-gitops`가 이 디렉터리의 gp3 Kustomization을 읽는다. Namespace는 자동 경로가 관리하며, 아래 Kubernetes Secret 수동 절차는 과거 수동 overlay용 이력이다. 새 자동 경로는 AWS Secrets Manager + CSI 파일을 사용한다. 기존 live Root도 최초 1회 새 source로 갱신해야 한다.
2026-10-23 승인된 실행에서는 gp3/Namespace와 Grafana 관리자 Secret을 별도로 생성했다.
아래 절차는 최초 준비용이므로 현재 클러스터에 중복 실행하지 않는다.
[최신 배포 및 한계](../../../platform/02-observability/evidence/2026-10-23-AWS-grafana-rollout.md)를 먼저 확인한다.

## gp3 StorageClass

`gp3-storageclass.yaml`은 표준 EBS CSI용 검토안이다.

| 설정 | 선택 |
| --- | --- |
| Provisioner | `ebs.csi.aws.com` (EKS Auto Mode용 아님) |
| EBS / filesystem | gp3 / ext4 / 암호화 활성화 |
| Binding | `WaitForFirstConsumer` |
| Reclaim | `Delete` — 사용자 선택, PVC 삭제 전 필요한 데이터 백업 |
| 확장 | 허용. 실제 filesystem 확장·용량 감소는 별도 제약 확인 |
| 기본 StorageClass | 아님. 관측 PVC가 `storageClassName: gp3`로 명시 |

- 클러스터 공용 객체이므로 Storage 담당자와 최종 관리 경로·소유권을 먼저 맞춘다. Terraform/다른 Application과 중복 관리하지 않는다.
- 이미 `gp3`가 생겼다면 기존 객체·관리 주체를 조회하고 비교한다. 덮어쓰기/삭제·재생성으로 강제 인수하지 않는다.
- StorageClass 선언 자체가 EBS를 생성하지는 않는다. 이 class를 사용하는 PVC와 소비 Pod에 따라 EBS가 생성되고 비용이 발생한다.
- `Delete`는 이 class로 동적 생성된 PV/EBS의 회수 정책이다. Pod 재시작만으로 EBS가 삭제되는 것은 아니다. PVC 보호 finalizer, StatefulSet PVC 보존 설정과도 구분한다.
- S3 데이터는 별도다. EBS의 Prometheus/Grafana 데이터와 Loki/Tempo의 미전송 WAL 등을 S3가 전부 백업한다고 가정하지 않는다.
- 계정의 EBS 기본 KMS 키 정책 및 CSI 권한은 실제 PVC 생성 전에 담당자가 확인한다.

## AWS Grafana 관리자 Secret

Local Grafana URL/비밀번호는 이 배포와 별개다. 사용자가 승인된 로컬 터미널에서 **AWS 전용 값**을 준비한다.

- Namespace: `observability`
- Secret: `grafana-admin-credentials`
- Keys: `admin-user`, `admin-password`
- 값은 Git/채팅/명령 인자/환경변수에 넣지 않는다. 이 저장소에는 Secret manifest나 샘플 비밀번호를 남기지 않는다.
- 아래는 **후속 실행 승인 뒤 사용할 수동 생성 절차**다. 문서 작성 중 실행하지 않았다. 기존 Secret 수정·비밀번호 rotation 절차가 아니다.
- `LABBIT_KUBECONFIG`와 `LABBIT_EKS_CONTEXT`는 승인된 서울 클러스터 전용 파일/컨텍스트로 지정하고, 계정·리전·클러스터를 먼저 확인한다. 전역 current-context는 변경하지 않는다.
- 승인된 배포 절차에서 namespace가 먼저 생성돼 있어야 한다. 이 예제는 namespace를 만들지 않는다.

먼저 Secret **이름만** 조회한다. 이미 있으면 아래 생성 명령을 실행하지 말고 기존 관리 주체와 재사용 여부를 확인한다.

```bash
kubectl --kubeconfig "$LABBIT_KUBECONFIG" --context "$LABBIT_EKS_CONTEXT" \
  -n observability get secret grafana-admin-credentials -o name
```

기존 Secret이 없음을 확인하고 실제 생성 승인을 받은 뒤, 일반 로컬 터미널에서 실행한다. 아이디·비밀번호는 숨김 입력하고 메모리/표준입력 파이프로만 전달한다. 화면 녹화·디버그 로깅·`tee`·`kubectl -v`를 사용하지 않는다. Namespace/권한 오류는 우회하지 않는다.

```bash
(
  set -euo pipefail
  : "${LABBIT_KUBECONFIG:?승인된 kubeconfig 파일을 지정하세요}"
  : "${LABBIT_EKS_CONTEXT:?승인된 서울 context를 지정하세요}"
  kubectl --kubeconfig "$LABBIT_KUBECONFIG" --context "$LABBIT_EKS_CONTEXT" \
    get namespace observability -o name >/dev/null
  python3 - <<'PY' | kubectl --kubeconfig "$LABBIT_KUBECONFIG" --context "$LABBIT_EKS_CONTEXT" create -f -
import getpass
import json
import sys
import warnings

warnings.simplefilter("error", getpass.GetPassWarning)
try:
    username = getpass.getpass("AWS Grafana admin user (hidden): ")
    password = getpass.getpass("AWS Grafana password (hidden): ")
    confirmation = getpass.getpass("Confirm password (hidden): ")
    if not username or not password or password != confirmation:
        raise ValueError("Empty input or password mismatch")
except (EOFError, KeyboardInterrupt, ValueError, getpass.GetPassWarning):
    sys.exit("Secret input cancelled; no Secret document emitted")

json.dump({
    "apiVersion": "v1",
    "kind": "Secret",
    "metadata": {"name": "grafana-admin-credentials", "namespace": "observability"},
    "type": "Opaque",
    "stringData": {"admin-user": username, "admin-password": password},
}, sys.stdout)
PY
)
```

`create`를 사용하므로 기존 Secret을 덮어쓰지 않는다.
생성 후에는 `get secret ... -o name`으로 존재만 확인하고, `-o yaml/json`으로 값을 꺼내지 않는다.
Grafana 최초 기동 후 Secret을 변경하는 것과 기존 PVC의 Grafana DB 비밀번호를 변경하는 것은 별개다.
향후 rotation/외부 Secret 관리는 담당자와 별도로 정한다.

## 최초 실행 전 확인 기준

1. Infra/Delivery: 기존 GitOps 전용 노드 계획의 적용과 Argo CD/Backend 배치 조정, Pod 슬롯·메모리 여유 재확인.
2. Storage 담당: 이 class의 최종 관리 경로와 적용 담당. 위 Delete 선택은 실제 생성 승인을 겸하지 않는다.
3. Loki/Tempo 보존 기간과 비용·실행 승인. Loki 미설정 / Tempo 24h를 최종 합의로 취급하지 않는다.
4. 위 조건 완료 후 수동 Sync 및 실제 데이터 검증. 이번 정적 설정만으로 수집·저장 성공으로 표시하지 않는다.

참고: [Kubernetes StorageClass](https://kubernetes.io/docs/concepts/storage/storage-classes/) / [EBS CSI example](https://github.com/kubernetes-sigs/aws-ebs-csi-driver/blob/master/examples/kubernetes/dynamic-provisioning/manifests/storageclass.yaml)

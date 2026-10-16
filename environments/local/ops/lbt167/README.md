# LBT-167 시험용 Backend 배포 준비
Jira: [LBT-167](https://samsunglions.atlassian.net/browse/LBT-167).
Backend/프로토콜/Provider/승인 파일의 SSOT는 [labbit-app Harness 문서](https://github.com/ktcloud4-SL/labbit-app/blob/c628031e9fb2b511f941504a29c91e1c59dbd734/docs/connector/backend-router-harness.md), runtime/contract.yaml 및 contracts/connector다. 여기에는 Local GitOps 적용·보존 절차만 둔다.

**현재 단계: Prepared 배포 (PR #52, Merge 전).** PR #49에서 Storage 프로필을 이미 연결했고, PR #52는 `apps/backend.yaml`의 `valueFiles`에 Prepared 프로필을 추가한다. 이 PR을 Merge하면 Argo CD 자동 Sync가 기존 Backend Pod를 시험용 digest-pinned 이미지로 Rolling 교체하므로 WSS 일시 단절·재접속, PVC 최초 바인딩, 이미지 Pull 및 PSA admission 영향이 발생할 수 있다. 이번 PR은 Armed 프로필 및 `LABBIT_C1_HARNESS=WAIT_FOR_OPERATOR`를 연결하지 않으므로 Operator 승인 대기나 KT Cloud Mutation은 시작되지 않는다. 실제 rollout·스토리지 영속성·Connector Session 검증과 롤백은 별도 Runtime Gate다.

## Chart 경계와 Argo 소유권
공통 Chart에는 기본값이 빈 배열인 literal 확장 5개(extraEnv, extraVolumes, extraVolumeMounts, extraInitContainers, extraObjects)만 둔다. tpl 실행이나 C1 ID/flag/검증 로직은 없다. extraObjects가 있어야 StorageClass/PVC까지 같은 Backend Helm source에서 렌더할 수 있어 이 작은 다섯 번째 hook을 선택했다.
C1 값·native StorageClass/PVC Manifest는 environments/local/ops/lbt167/profiles에만 있다. backend Argo Application의 기존 Helm renderer/release/destination은 그대로이며 저장소도 이 Application 하나가 소유한다. 별도 Application·directory source·Kustomize·두 번째 Deployment를 추가하지 않는다. apps/backend.yaml의 source를 변경하거나 root-app이 환경별 ops 디렉터리를 자동 탐색하도록 만들지 않는다.

C1 정책 검증은 environments/local/ops/lbt167/check_manifests.py로 이동했다. 공통 Helm 자체가 C1 replica/image/profile 조합을 거부하는 것은 아니다. **후속 프로필 연결 PR마다 이 시험 전용 검사를 통과시키고 검토해야 한다.** 검사는 replica1, 전용 digest pin, init/main image 일치, 원장 mount/보존, 단계별 환경변수와 단일 resource identity를 확인한다. 실제 Cloud 실행의 app 승인 gate·Pod/Session fence·O_EXCL/fsync는 변경하지 않는다.

기각한 대안: C1 전용 chart hook은 일회성 정책을 공통 Chart에 남긴다. 별도 storage Application/다중-source/static directory/Kustomize 방식은 렌더·소유권 경계를 늘린다. 별도 chart wrapper/subchart도 필요하지 않다. 이번 5개 literal hook과 기존 Helm values 조합이면 동일 manifest를 만들 수 있다.
시험 종료 후 정상 복귀는 아래 rollback 절차를 따른다. 이후 environments/local/ops/lbt167 및 profile 참조의 제거는 원장 보존·Cleanup 판정 후 별도 리뷰한다. 공통 Chart의 범용 빈 hook에는 C1 제거 작업이 남지 않는다.

## 선택한 최소 방식
기존 Deployment/Service/Ingress와 **replica1 + 기존 RollingUpdate**를 유지한다. Recreate를 추가하지 않는다.
rollout 중 두 Pod가 존재할 수 있지만 같은 PVC의 동일 디렉터리에 O_EXCL 원장 하나만 생성할 수 있다. Harness는 approval의 정확한 Pod UID 및 process-local protocol-ready Session을 검사하고 모든 Router write fence 안에서 SessionID를 비교한다. 다른 Pod에 연결된 Session은 채택하지 않는다. 이들 구현은 app PR#100을 재사용한다.

이 안전성은 RWO만으로 보장되지 않는다. RWO는 같은 노드의 여러 Pod 접근을 허용한다. **승인 파일은 rollout이 완전히 끝나 active Backend Pod가 하나이고, 해당 Pod가 실제 Session을 소유함을 확인한 후만 제출한다.** 시험 중 추가 rollout/config 변경을 금지하고 Session 교체 시 중단한다. 정상 RollingUpdate라도 기존 WSS는 old Pod 종료 시 단절·재접속하며 Browser/API 영향과 접속 복구 시간이 발생할 수 있다. 무중단을 보장하지 않는다. [Kubernetes access modes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#access-modes)

2026-10-15 read-only storage 조사: labbit namespace에 재사용할 PVC 없음. 기존 PVC는 observability 소유라 사용하지 않는다. 현재 local-path는 Delete/WaitForFirstConsumer, 기존 provisioner의 setup은0777 root directory를 만든다.
같은 provisioner를 쓰는 별도 Retain StorageClass와 단일 PVC만 opt-in으로 추가한다. 새 controller/operator/static hostPath workload는 없다. subPath c1을 UID100/0700으로 생성·검증하고 기존 경로는 chmod/chown/초기화하지 않는다.
StorageClass/PVC의 Prune=false,Delete=false는 Argo prune/app 삭제로부터 보존하고 PV의 Retain은 PVC 삭제 후에도 데이터 보존을 요구한다. **PVC 삭제·재생성은 금지**하며 삭제되면 자동 새 claim으로 실행을 이어가지 않는다. 기존 PV/claim UID·물리경로·nodeAffinity를 수동 확인한다. [Argo options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)

local-path는 노드 로컬 저장소이며1Gi 요청은 디스크 사용 상한이 아니다. node 장애 시 기존 노드/데이터를 복구하고 HOLD한다. 다른 노드의 빈 volume이나 새 디렉터리로 우회하지 않는다. [기존 provisioner](https://github.com/rancher/local-path-provisioner#readme)
Pod 교체·rollback·prune 보존은 manifest로 설계·검증했으며 **실제 cluster에서 아직 시험하지 않았다**.

## 준비된 로컬 artifact
Application 소스 변경 없이 exact Git archive에서 기존 Dockerfile의 시험용 복사본 하나를 생성한다. 일반 Dockerfile/CI/Delivery에는 변경이 없다. build_image.py는 LBT-167에만 고정된 로컬 recipe이며 login/push/deploy/server 실행을 하지 않는다.

| 값 | 식별자 |
|---|---|
| Source SHA | c628031e9fb2b511f941504a29c91e1c59dbd734 |
| Source build tag | backend_router_harness (server만) |
| Local image | labbit-backend:c1-lbt167-c628031 |
| OCI manifest digest | sha256:3c72df9456c9b4e4aabad9d86f20ad92d74eebf8c31e9178918c39aae689bf2f |
| Binary SHA256 | 65bf0b08fd86af74391a3c34211338497239a25e2bfe0c9c5674b61c35280fdf |
| 향후 GHCR 전용 tag | ghcr.io/ktcloud4-sl/backend:c1-lbt167-c628031 |
| 실행 UID/GID | 100/101 (appuser) |
| 실제 Go toolchain | go1.27.0; source go.mod의 go1.27로 auto 선택 |
| GHCR 발행 | 2026-10-16 `skopeo copy --preserve-digests`, registry digest 일치 ([Jira Evidence](https://samsunglions.atlassian.net/browse/LBT-167?focusedCommentId=10505)) |
| Backend 기동 | 미수행 |

builder/runtime base digest와 apk 버전, SOURCE_DATE_EPOCH, -trimpath/-buildvcs=false는 recipe/artifact.json에 고정한다. 소스는 clean 여부와 무관하게 지정 SHA의 git archive만 사용해 다른 Agent의 미커밋 파일을 넣지 않는다. 재빌드 시 artifact.json·binary·OCI digest를 다시 비교한다. APK 저장소의 해당 버전 가용성 및 장기 byte-identical 재빌드는 보장하지 않는다. 기존 로컬 산출물을 발행할 경우 OCI layout의 digest를 그대로 보존한다.

로컬 빌드만 필요한 경우(출력은 존재하지 않는 Git 외부 디렉터리):
```bash
python3 environments/local/ops/lbt167/build_image.py /path/to/labbit-app /absolute/new-output
go version -m /absolute/new-output/labbit-server
```

**다음 명령은 향후 이미지 발행 승인 후에만 실행하며 이 PR에서 실행하지 않았다.** 인증은 기존 안전한 registry login 절차를 사용하고 token을 명령 인자·문서에 넣지 않는다.
```bash
skopeo copy --preserve-digests \
  oci:/absolute/existing-output/oci:c1 \
  docker://ghcr.io/ktcloud4-sl/backend:c1-lbt167-c628031
skopeo inspect --format '{{.Digest}}' \
  docker://ghcr.io/ktcloud4-sl/backend:c1-lbt167-c628031
```
OCI layout을 보존해서 발행해야 아래 profile의 digest와 일치한다. docker-daemon push로 다른 manifest를 만들거나 불일치 digest를 무시하지 않는다. 발행 결과가 다르면 배포하지 않고 재검토한다. latest·sha-*·운영 tag에 발행하지 않는다.

## 향후 승인된 GitOps 적용 순서
기존 automated sync/self-heal을 유지한다. kubectl set image/patch, Argo source override를 사용하지 않는다. 각 단계는 별도 승인된 Git 변경으로 `apps/backend.yaml`의 `valueFiles`에 **아래 순서**로 추가한다. Storage 프로필은 PR #49에서 연결 완료됐고, 현재 PR #52는 Prepared 프로필을 연결한다. Armed 프로필은 아직 연결되지 않았으며 별도 승인 후에만 진행한다.

1. **Storage only**: 기존 backend-values.yaml 다음에 ../../environments/local/ops/lbt167/profiles/storage-values.yaml 추가. 기존 Backend Deployment는 완전히 동일하다. Retain StorageClass/PVC만 생성한다. WaitForFirstConsumer라 prepared Pod 전에는 PVC Pending이 정상이며 실패로 오인하지 않는다. Argo project의 cluster-scoped StorageClass 권한·보존 annotation 동작은 적용 전 확인한다.
2. **Prepared**: GHCR digest 발행·검증과 storage 적용 승인 후 ../../environments/local/ops/lbt167/profiles/prepared-values.yaml 추가. 같은 Backend를 전용 digest-pinned image로 rolling 교체하고 같은 PVC를 mount한다. Harness 활성 변수는 없으므로 승인 대기/Mutation을 시작하지 않는다. 기존 API/DB/Control WSS를 유지하며 동일 Connector identity의 자동 reconnect를 확인한다.
3. **Armed**: 최종 시험창과 비용·시간·Cleanup 주/대체 담당·정확한 대상을 승인받은 뒤 ../../environments/local/ops/lbt167/profiles/armed-values.yaml을 마지막에 추가. extraEnv 목록의 WAIT_FOR_OPERATOR 변경이 새 rollout을 만들고 **새 프로세스 시작 후 최대15분** 승인을 기다린다. Prepared 상태에서 오래 기다려도 이 timer를 소비하지 않는다.
4. rollout 완료·새 Session·60초 이상 Heartbeat·mount·fresh Provider/baseline/CIDR·부작용 영향 확인 후에만 app SSOT의 승인 파일을 operator가 제출한다. 아직 approval.json이 없으면 Mutation은 불가능하다. 이 문서/PR에는 실제 approval 파일이 없다.

주요 검증 명령(읽기 전용):
```bash
kubectl -n labbit rollout status deployment/backend
kubectl -n labbit get deployment backend -o yaml
kubectl -n labbit get pods -l app.kubernetes.io/instance=backend -o wide
kubectl -n labbit get pvc backend-c1-ledger -o yaml
kubectl get pv <PVC에-실제-바인딩된-PV> -o yaml
kubectl -n labbit get pod <실제-새-Pod> -o jsonpath='{.metadata.uid}'
kubectl -n labbit exec <실제-새-Pod> -c common-app -- \
  stat -c '%u:%a' /var/lib/labbit/c1
```
관측한 chart의 실제 selector/ownerReference로 Pod를 확인한다. deployment desired/updated/ready/available1, 실제 active/terminating Pod 목록까지 확인해 구 Pod가 사라졌는지 본다. UID100:700, symlink 없는 canonical directory, PVC UID/PV claimRef/nodeAffinity/물리경로를 기록한다. 현재 known UID·Session을 미래 승인에 복사하지 않는다.

Backend **그 Pod**의 안전한 로그에서 인증·HELLO 수립 SessionID를 얻고 Connector HELLO_ACK와 read-only DB last_seen_at60초 이상 갱신을 대조한다. 다른 Pod/Registry의 Session으로 강제 전송하지 않는다. 프로세스/Session이 교체되면 승인 또는 추가 Mutation을 중단한다.
실제 PVC 파일시스템의 O_EXCL/fsync·Pod 교체 보존은 아직 not verified다. 실행 전 이를 검증해야 한다. Harness 자체도 원장 exclusive create와 directory sync, intent fsync 성공 전 명령을 보내지 않으며 실패 시 중단한다. mock/local filesystem 테스트 통과를 cluster 스토리지 실증으로 대체하지 않는다.

Terminal0·LabInstance0을 fresh DB read-only로 재확인한다. File 내부 세션 수를 계측하지 않았으므로 활동 징후 또는 안전 판단 불가면 배포/arming 중단한다. 새 API/계측은 추가하지 않는다. trial 중 app/GitOps 자동 배포 충돌을 피하도록 작업창을 합의한다.

## 실행 gate와 UNKNOWN
실제 Provider ValidateConnection·Project affinity·Image/Flavor·Ed25519 match를 WSS로 대체하지 않는다. test-only ProviderConnection UUID9128f839-a8a0-403b-871c-a387b162ff06을 snapshot과 일치시키며 SaaS DB 등록/INSERT를 요구하지 않는다.
Linux1VM/root50GiB/internetOutbound=false, startupScript 없음. KEYPAIR2를 포함한7종 complete baseline과 DMZ networkId/refId·CIDR없는 external ID도 보존한다.
VAT 포함 추가비용 상한, 실제 과금 단위, 작업시간, Cleanup 주/대체 담당과 권한, Cinder HTTP500·NSM quota 미검증 처리 및 신규VM known_hosts 확인 계획을 확정해야 한다. 현재 승인된 돈/시간/담당 값을 이 PR에서 생성하지 않는다.

정상 경로 Provision→Reconcile→Cleanup→최종Reconcile만. UNKNOWN/timeout/연결 교체/ledger 오류/소유권 불명은 자동 재전송·자동 Cleanup·재실행하지 않는다.
attempt.jsonl이 빈/완료/UNKNOWN이어도 보존하며 새 디렉터리/PVC로 우회하지 않는다. 원장과 확인된 exact Resource ID/correlation을 안전하게 복사·해시 기록하고 read-only Reconcile/수동 확인으로 넘긴다. 삭제는 exact 소유권과 별도 승인에 따라 기존 Provider 보호 절차를 따른다. shared7종 baseline·관리 key·Connector VM은 Cleanup 대상이 아니다.
최종 known5refs 부재만으로 완료를 선언하지 않는다. 전체7종 inventory 비교, 공유자원 보존, root volume·비용 종료를 별도 확인한다.

## rollback / 원장 보존
향후 승인된 Git 변경으로 **prepared + armed 참조만 제거하고 storage 참조는 유지**한다. backend-values.yaml의 정상 image/roles/DB/ports/Service는 원래와 동일하게 렌더된다. 현재 알려진 정상 기준은 sha-6755fc1 / digest sha256:bc9d98fc009ef8a8d1ee77eef4d898dce1bef752955273cb8accb03d27e796ea (2026-10-16 main 52e526c). 적용 직전 실제 정상 image를 재확인하고 base file이 자동 delivery로 바뀌었으면 검증된 정상 tag로 Git에서 복구한다.
기본 RollingUpdate로 복귀하며 WSS 재연결 영향을 다시 확인한다. 원장 PVC·StorageClass는 렌더에 계속 남긴다. 제거하더라도 Argo 보존 annotations를 유지하며 PV Retain을 확인한다. Retain을 과신해 PVC/namespace를 삭제하지 않는다. 재바인딩/노드 유실은 자동 복구 대상이 아니며 HOLD한다.
rollout status·Ready·새 WSS/HELLO_ACK·60초 Heartbeat를 확인한다. Connector Provider config/key/credential은 그대로 둔다. **Backend rollback은 Cloud Cleanup의 증거가 아니다.** UNKNOWN 자원의 별도 수동 확인·승인 책임은 남는다.

## 로컬 검증
```bash
helm lint charts/common-app
uv run --with pyyaml --with kubernetes-validate environments/local/ops/lbt167/check_manifests.py
```
검사는 LBT-108이 반영된 baseline e9ced84와 Local/AWS Backend/Web 전체 native object 및 기존 Argo Helm owner 불변, 공통 Chart의 C1 정책 부재, storage-only 및 rollback Deployment 동등성, 전용 image/mount/arming·DownwardAPI, 동일 보존 storage, 시험 전용 validator의 unsafe profile 거부와 strict Kubernetes1.36 native schema를 확인한다. Helm extraEnv 리스트는 기존 env 뒤에 추가되며 values 파일 사이의 extraEnv 배열은 덮어쓰므로 armed 프로필은 필수 3항목 전체를 유지한다. 기존 ServiceMonitor CRD는 native schema 검사 대상이 아니다.
실제 cluster apply/Pod 교체·PV persistence/Argo prune/RBAC/admission/WSS·Cloud 수용 결과는 not verified다. 기존 Terminal backpressure 실패는 별도 Known Limit이며 이 PR에서 고치지 않는다.

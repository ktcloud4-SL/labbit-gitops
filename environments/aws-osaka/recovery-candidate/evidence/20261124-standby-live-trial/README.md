# 오사카 `standby 1/1` 격리 기동 · `0/0` 원복 RUN Evidence

- **Trial ID**: `osaka-standby-live-20261124`
- **RUN ID**: `osaka-standby-20261124-1430kst`
- **기준(원복) GitOps SHA**: `ab830d7c9e046b0621477192aca39c6b269cbf30` (`origin/main`)
- **시험 GitOps 브랜치 / SHA**: `test/LBT-60-osaka-standby-20261124` / `ad7f5f24a3781bdc4ee82835f1182df7f360b4ce`
- **대상 클러스터**: `labbit-osaka-cluster` (`ap-northeast-3`, EKS `1.36`, namespace `labbit`)
- **시험 범위**: `0/0` baseline → `standby 1/1` 격리 기동 검증 → `ab830d7` `0/0` 원복 → 시험 전용 Application 정리 (`root-app` 전체 Sync 제외)

---

## 1. 시험 전 최초 상태 및 사전 안전 확인

### 1) 최초 클러스터 상태 (`argocd` / `labbit`)
* **ArgoCD Application**: **미등록 (`0개`)** — `No resources found in argocd namespace`
* **ArgoCD Repo 인증**: 미등록 상태였으며, 서울 리전(`ap-northeast-2`) Secrets Manager `labbit/common/argocd-deploy-key`를 통해 `argocd` 네임스페이스에 `secret/repo-labbit-gitops` (`git@github.com:ktcloud4-SL/labbit-gitops.git`)를 등록해 연결했습니다. *(키 원문 비노출)*
* **`labbit` 네임스페이스 기존 자원**:
  * `serviceaccount/default` (28h)
  * `configmap/istio-ca-crl`, `configmap/istio-ca-root-cert`, `configmap/kube-root-ca.crt` (28h)
  * `secretproviderclass.secrets-store.csi.x-k8s.io/labbit-db-secret-provider` (28h, `osaka-backend-contract` Helm 릴리스)
  * `Deployment` / `Pod` / `Service` / `NetworkPolicy`: **0개**
* **노드 아키텍처**: `ip-10-20-28-146.ap-northeast-3.compute.internal` (`labbit.io/node-role=service`), **`linux/amd64`**, `containerd://2.3.7+unknown`

### 2) DB · DNS · 외부 라우팅 차단 확인
* **Backend DB 대상 (오사카 읽기 복제본)**:
  * `SecretProviderClass/labbit-db-secret-provider` → Secrets Manager `labbit/osaka/rds-dsn-a9idsV`
  * DSN 접속 대상: `host=labbit-osaka-replica.cta6gmayw2eh.ap-northeast-3.rds.amazonaws.com`, `port=5432`, `db=/labbit_db`, `sslmode=require`
  * RDS `labbit-osaka-replica` (`postgres 16.15`, `available`): `ReadReplicaSourceDBInstanceIdentifier` = `arn:aws:rds:ap-northeast-2:299311846289:db:labbit-seoul-rds`
  * EKS Pod Identity Association: `labbit`/`backend` (`a-ghqp3gsaqnrfnsz0d`) 확인
* **DNS 및 외부 유입 차단**:
  * Route53 (`Z00852631XVXNL99PNOK8`) `labbit.jinnythecloud.cloud.` `A` Alias → `labbit-seoul-alb-654596772.ap-northeast-2.elb.amazonaws.com.` (서울)
  * 오사카 ELBv2 (`ap-northeast-3`): **0개 (`[]`)**
  * 오사카 `istio-system`: `service/istio-ingressgateway`는 `ClusterIP`, `Gateway` / `VirtualService` **0개**

---

## 2. 단계별 실행 결과 (`0/0` → `standby 1/1` → `0/0` 원복)

### 1단계: `ab830d7` 기준 `0/0` Baseline 등록 및 Sync
* `root-app` 제외, `backend`·`web` 두 Application만 `targetRevision: ab830d7c9e046b0621477192aca39c6b269cbf30`으로 등록 및 수동 Sync
* 결과:
  * `application/backend`: `Synced` / `Healthy` (`rev: ab830d7c9e046b0621477192aca39c6b269cbf30`)
  * `application/web`: `Synced` / `Healthy` (`rev: ab830d7c9e046b0621477192aca39c6b269cbf30`)
  * `deployment.apps/backend`: `0/0`, `deployment.apps/web`: `0/0` (`Service`: 모두 `ClusterIP`)

### 2단계: `standby 1/1` 기동 (`ad7f5f24a3781bdc4ee82835f1182df7f360b4ce`) 및 Pod 관측값
* `backend`·`web` `targetRevision`을 `ad7f5f24a3781bdc4ee82835f1182df7f360b4ce`로 전환 후 수동 Sync
* ArgoCD 상태: `backend` `Synced/Healthy/Succeeded`, `web` `Synced/Healthy/Succeeded`
* `ConfigMap/backend-config`: `data.mode = "closed"`

| 항목 | Backend (`pod/backend-5dd779fbc8-zmzcn`) | Web (`pod/web-6ff5d97cc8-vktxw`) |
| --- | --- | --- |
| Phase / Ready | `Running` / `Ready=True` (`2/2`, `common-app` + `istio-proxy`, Restarts `0`) | `Running` / `Ready=True` (`2/2`, `common-app` + `istio-proxy`, Restarts `0`) |
| Node / Platform | `ip-10-20-28-146.ap-northeast-3.compute.internal` (`linux/amd64`) | `ip-10-20-28-146.ap-northeast-3.compute.internal` (`linux/amd64`) |
| DR Annotations | `dr-profile=standby`, `dr-run=osaka-standby-20261124-1430kst`, `dr-trial=osaka-standby-live-20261124` | `dr-profile=standby`, `dr-run=osaka-standby-20261124-1430kst`, `dr-trial=osaka-standby-live-20261124` |
| Spec Image | `299311846289.dkr.ecr.ap-northeast-3.amazonaws.com/backend-dr196-trial:sha-3d00482d5538b248dbd8a70ceb6e1991c3d403a1@sha256:0aa3cc286542d19457c076216a38f7d9a155f6786971467b3d269dcb306b99f1` | `299311846289.dkr.ecr.ap-northeast-3.amazonaws.com/web:sha-c6dce84@sha256:7d211566697cc02bb86d99d116714ce2553d35dd370f60f0d2f7ae1e23458d53` |
| `containerStatuses[0].imageID` | `...backend-dr196-trial@sha256:0aa3cc286542d19457c076216a38f7d9a155f6786971467b3d269dcb306b99f1` | `...web@sha256:7d211566697cc02bb86d99d116714ce2553d35dd370f60f0d2f7ae1e23458d53` (OCI Index Digest) |
| `containerStatuses[0].image` (Config Digest) | `sha256:1d129a3a13a80a511a49a5b931e55625fc86319ac39315258840456eeb0f30dd` (ECR `backend.config_digest` 일치) | `sha256:5ac765d5a1b1ca073c0637f13dd8f7a7eeda79348c662f760b122a8a719c2726` (ECR `linux/amd64` child manifest `sha256:6b2c03ee1fb60f291ff7ca247f1be2e95e3f01a3b6bca28d181e7bba527da95d`의 `config.digest`와 일치) |
| Probe 확인 (`port-forward`) | `/readyz` → `200 ok` | `/healthz` → `200 OK` |

* **Web `imageID`와 ECR OCI Index 대조 메모**:
  * `containerd://2.3.7+unknown`은 멀티아키텍처 OCI Index 참조(`@sha256:7d211566...`) 시 `imageID` 필드에 OCI Index digest(`sha256:7d211566697cc02bb86d99d116714ce2553d35dd370f60f0d2f7ae1e23458d53`)를, `image` 필드에 실제 실행된 `linux/amd64` child manifest(`sha256:6b2c03ee1fb60f291ff7ca247f1be2e95e3f01a3b6bca28d181e7bba527da95d`)의 **config digest**(`sha256:5ac765d5a1b1ca073c0637f13dd8f7a7eeda79348c662f760b122a8a719c2726`)를 기록했습니다. 두 값 모두 오사카 ECR `web:sha-c6dce84`의 OCI Index 및 `linux/amd64` child manifest와 일치합니다.
* **Backend `closed` · `PAUSE_NEW` 및 Worker 신규 작업 claim·dispatch 차단 근거**:
  * **라이브 Pod 주입 설정**: `ConfigMap/backend-config` `data.mode="closed"`, `LABBIT_RUNTIME_ROLES=api,worker,realtime`, `LABBIT_MAINTENANCE_FILE=/etc/config/mode`, `LABBIT_WORKER_CONTROL_MODE=PAUSE_NEW`, `LABBIT_WORKER_CONTROL_BACKEND=local`, `LABBIT_WORKER_ADMISSION_POLICY=MAINTENANCE`.
  * **App `3d00482` 코드 차단 경로**:
    1. *1차 게이트 (`Admission`)*: `internal/server/app/control_stack.go`에서 `MAINTENANCE` 정책은 `workerAdmission = gate.Enter`로 연결되며, `operation.NewWorker`가 claim 전에 `/etc/config/mode=closed`를 차단합니다.
    2. *2차 게이트 (`WorkerControl`)*: `LABBIT_WORKER_CONTROL_BACKEND=local`·`PAUSE_NEW`는 `workercontrol.New(PauseNew)`로 초기화됩니다. `internal/server/provision/reconciliation.go`의 `ClaimOperationItem`이 `AcquireMutationFor(MutationClaim)`를 호출하면 `internal/server/workercontrol/control.go`의 `acquire()`가 `c.mode != Active` 조건에서 `ErrPaused`를 반환해 DB claim 쿼리 자체를 실행하지 않고, `Executor.execute`의 `MutationPrepare`/`MutationDispatch` 역시 동일하게 `ErrPaused`로 차단합니다.
  * **라이브 Pod 관측**: `backend` 로그(`common-app`)에 `Labbit 서버 스켈레톤 시작 (roles=api,worker,realtime)` 및 HTTP listener 시작만 기록됐고, `operation_execution_unavailable` 오류나 Worker claim/dispatch·DB 쓰기 활동 없이 `/readyz` `200 ok`로 대기했습니다. *(참고: `/dr-control/status`는 `postgres` durable binding 전용이라 `local` 모드에서는 404 대상이며, 이번 RUN에서는 인위적 작업 Row를 삽입한 거절 실측은 하지 않았습니다.)*
  * **활성 프로필 검증 범위 경계**:
    * **이번 라이브 RUN 실측 범위**: `0/0` baseline → `standby 1/1` (`local`, `PAUSE_NEW`, `closed`) → `ab830d7` `0/0` 원복까지만 클러스터에서 실측했습니다.
    * **미실측 범위 (`active-paused`, `reconcile`, `active`, `serving`)**: 이번 라이브 RUN에서는 클러스터에 적용하지 않았으며(`charts/common-app/tests/test_dr_profiles.py` 오프라인 렌더링·단위 테스트만 통과), `postgres` 제어 저장소(`APPROVED_CONTROL`), `LABBIT_POD_ID`/`revision`/`epoch` 바인딩, `init`/`pause`/`resume` 및 실제 Worker claim·정산·Provider 호출은 `#196`·Fencing·Single Writer 합류 시험 범위입니다.
  * 이벤트 특이사항: `imagePullSecrets: ghcr-secret` 미존재로 `FailedToRetrieveImagePullSecret` 경고 1건씩 기록되었으나, 두 이미지 모두 오사카 ECR이므로 노드 IAM으로 정상 pull 되었습니다.

### 3단계: `ab830d7` `0/0` 원복 및 Diff 확인
* `targetRevision`을 `ab830d7c9e046b0621477192aca39c6b269cbf30`으로 되돌리고 리소스 Diff 확인:
  * `backend` 5개(`ConfigMap/backend-config`, `Service/backend`, `Service/backend-metrics`, `ServiceAccount/backend`, `Deployment/backend`) 및 `web` 3개(`Service/web`, `ServiceAccount/web`, `Deployment/web`) 모두 **`requiresPruning=False`** (삭제 대상 시험 전용 자원 없음 → `--prune` 불필요).
* 원복 Sync(`prune=false`) 결과:
  * `backend`: `Synced/Healthy/Succeeded` (`rev: ab830d7c9e046b0621477192aca39c6b269cbf30`)
  * `web`: `Synced/Healthy/Succeeded` (`rev: ab830d7c9e046b0621477192aca39c6b269cbf30`)
  * `deployment.apps/backend`: `0/0`, `deployment.apps/web`: `0/0`, `labbit` 앱 Pod **0개** 확인.

---

## 3. 시험 전용 Application 정리 및 최종 상태
시험 시작 전 ArgoCD `Application`이 0개였으므로, `0/0` 원복 확인 후 `application/backend`, `application/web`을 삭제(Cascade Finalizer로 시험 전용 Deployment/Service/ServiceAccount/ConfigMap 정리)했습니다.

* **삭제된 시험 전용 자원**: `application.argoproj.io/backend`, `application.argoproj.io/web` 및 산하 `Deployment`/`Service`/`ServiceAccount`/`ConfigMap/backend-config`
* **유지 확인된 공유/기존 자원**:
  * `argocd` 네임스페이스 Application: **0개 (`No resources found`)**
  * `argocd` repo 인증: `secret/repo-labbit-gitops` (`repository`) 및 기존 `argocd-*` 시크릿 유지
  * `labbit` 네임스페이스: `serviceaccount/default`, `istio-ca-*`, `kube-root-ca.crt`, `secretproviderclass/labbit-db-secret-provider` (`osaka-backend-contract` 릴리스) 유지
  * Helm 릴리스(`helm list -A`): 기존 10개 릴리스 모두 유지
* **원격 GitOps 참고**: `origin/main`은 `ab830d7c9e046b0621477192aca39c6b269cbf30` 그대로 유지되며, 시험 커밋 확인을 위해 임시 브랜치 `test/LBT-60-osaka-standby-20261124` (`ad7f5f24a3781bdc4ee82835f1182df7f360b4ce`)가 원격에 남아 있습니다(검토 완료 후 삭제 가능).

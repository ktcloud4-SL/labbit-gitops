# LBT-59 Osaka DR Delivery — isolated proposal (2026-10-27)

> **NOT DEPLOYABLE — DRAFT / REVIEW ONLY**. This folder is outside the existing Seoul Root App scope (`apps/aws-seoul`); it is deliberately not placed under `apps/aws-osaka`, `environments/aws-osaka`, or `bootstrap`. Do not register, apply, or copy into those active paths before G5 authorization.

## Verified baseline
- Seoul GitOps commit `9bf005e51d7e957b70ca82ea34496a193ddc5202` after PR #88: Backend **1 replica**, `api,realtime,worker`; web **2 replicas**. App SHA `aaa99d80c434910357007882bdbc614de8f1109d` and web tag `sha-5a8dd06`. The tags below are **snapshot references**, not DR golden-release approval.
- With updated Connector / 2 Backend pods, 10/27 G4 test had **READY 2/2** but Terminal `connector_unavailable/not_connected` due to process-local WSS ownership. After 1-pod change, a separate 17:02 Provision attempt ended `ERR_INFRA_OPENSTACK`; Terminal was **not retested**. Connector CIDR reservation pool was 4/4 used; do not infer it is the sole error cause.
- D-24 Pilot Light vs Warm Standby **not decided**. LBT-56 #10808 recommends Warm Standby, marked as proposal. LBT-55 G4 remains IN PROGRESS.

## Draft structure
- `argocd/*-application.yaml`: unique application names `osaka-backend` / `osaka-web`, no `syncPolicy` or prune/finalizer; revision and destination are **unresolved sentinels** that must never be replaced without approval. They refer to future `environments/aws-osaka/apps/*-values.yaml` locations, which are NOT created here.
- `values/*-values.yaml`: `replicaCount: 0`, no Osaka secrets/CSI, no live DNS binding. Backend Origin uses intentionally invalid `.invalid` host. Thus **do not scale up**. Image tags are the 10/27 source snapshot.
- The existing Helm chart binds Service/Selectors to `.Release.Name`. No `helm.releaseName` override: Argo instance/service names may differ from Seoul `backend/web`. Validate rendered Service Names, Selector labels and Osaka VirtualService after the actual Argo topology is chosen.

## Draft QA 2026-10-27 — valueFiles 경로 보정

- 초기 Application YAML은 아직 존재하지 않는 `environments/aws-osaka/apps/*-values.yaml`을 가리켰음. 실제 적용이 불가능한 것은 의도된 제한이지만, 리뷰 대상 파일 자체를 Helm이 읽지 못하는 결함이므로 정정함.
- 현재 Argo source `charts/common-app`의 `helm.valueFiles` 상대 경로를 실제 브랜치의 `../../proposals/LBT-59-osaka-delivery/values/{backend,web}-values.yaml`로 변경. Argo CD 공식 [Helm Values Files](https://argo-cd.readthedocs.io/en/latest/user-guide/helm/)에서는 같은 Git repository 내 chart 외부 상대경로 지정이 지원됨. 그러나 이 프로젝트의 **실제 Helm/Argo 렌더 성공은 아직 테스트하지 않음**.
- **최신 GitHub Actions 38개 pytest PASS** (기존 정적/계약 검사 15개 + 위험 설정 반례 23개), `helm lint` Backend/Web 0 errors, `helm template` 실제 Deployment/Service/ServiceAccount 렌더 검사 PASS. **워크플로우 run #40489858977 (2026-10-27)**. 이는 클러스터 미사용 오프라인 QA이며 G5/G6 운영 PASS가 아니다.
- 절대로 이 proposal Argo Application을 운영에서 직접 생성하지 말 것. replicas=0, invalid Origin, no DB CSI, unset cluster/revision, no automated/prune/finalizer는 유지. PR은 계속 Draft.


### ServiceAccount 충돌 완화

- 기존 proposal의 `serviceAccount.name: backend/web`은 동일 Kubernetes namespace를 쓰는 선택지에서 서울 ServiceAccount와 이름이 겹칠 수 있음.
- **별도 Osaka 검토용 이름 `osaka-backend` / `osaka-web`을 제안**하여 리소스 충돌을 방지하되, 정식 운영 설정에서 이 이름을 유지할지는 **서빈님 Pod Identity/CSI association 설계와 맞춰 결정**. 아직 IAM/SA 생성·권한 승인 없음.
- 로컬 회귀 테스트에는 두 이름 충돌 검사가 포함됨. 이 수정에도 replicas=0, Argo cluster/revision 미확정, 직접 Root 경로 밖 배치 등 비배포 정책은 유지.

## Must settle before any deployment
1. Approver for G5/G6, fixed DR mode and budget; exact G4 source release/actual Ready+Terminal+Cleanup.
2. 서빈 LBT-56/57 Osaka EKS/ALB/cluster name, RDS/Replica/PITR + KMS, Terraform State, Secrets Manager CSI, service/node capacity.
3. **Proven fencing** of former Seoul DB Writer and API Worker claims/Provider Mutations/in-flight WSS; DNS switch or Pod scale down alone does not fence.
4. Restored DB Schema & single Writer; migration PreSync must NOT run automatically until a specific run/skip decision.
5. Route53 FQDN retained versus separate DR Host; ACM TLS, ALB/Istio, Connector persisted `LABBIT_SAAS_BASE_URL`, WSS reconnect/HELLO/Terminal + File reattach.
6. ProviderResource exact UUID Reconciliation and controlled mutation reopen; failback reverse sync, re-protection, cost cleanup.
7. **Offline QA implemented**: `python -m pytest -q proposals/LBT-59-osaka-delivery/tests` (pytest/PyYAML), plus PR-only GitHub Actions Helm Lint/Template + actual rendered manifest guard. Before activation, the approved revision/cluster and role/data contract still require an additional deployable implementation, Argo diff/manual Sync review, live K8s validation and separate G5/G6 Drill.

## Jira/source linkage
- LBT-152 predesign: https://samsunglions.atlassian.net/browse/LBT-152
- LBT-59 implementation: https://samsunglions.atlassian.net/browse/LBT-59
- LBT-153 & LBT-60 drill: https://samsunglions.atlassian.net/browse/LBT-153 and https://samsunglions.atlassian.net/browse/LBT-60
- Team spec / latest evidence: https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435 and https://samsunglions.atlassian.net/wiki/spaces/SL/pages/46333961
- **Automated CI performed:** GitHub Actions workflow `LBT-59 Osaka DR inert Helm render QA` on PR #89. Latest confirmed success: run #40489858977, 38/38 unit/negative tests and Helm Lint/Template/render verification. **No real Osaka Argo CD cluster, DB, DNS, VM or Connector interaction was performed.**

**Review only**; this proposal creates **zero actual Osaka resources and zero Argo registrations**. Do not merge into an active deployment tree without documented authorization.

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

## Must settle before any deployment
1. Approver for G5/G6, fixed DR mode and budget; exact G4 source release/actual Ready+Terminal+Cleanup.
2. 서빈 LBT-56/57 Osaka EKS/ALB/cluster name, RDS/Replica/PITR + KMS, Terraform State, Secrets Manager CSI, service/node capacity.
3. **Proven fencing** of former Seoul DB Writer and API Worker claims/Provider Mutations/in-flight WSS; DNS switch or Pod scale down alone does not fence.
4. Restored DB Schema & single Writer; migration PreSync must NOT run automatically until a specific run/skip decision.
5. Route53 FQDN retained versus separate DR Host; ACM TLS, ALB/Istio, Connector persisted `LABBIT_SAAS_BASE_URL`, WSS reconnect/HELLO/Terminal + File reattach.
6. ProviderResource exact UUID Reconciliation and controlled mutation reopen; failback reverse sync, re-protection, cost cleanup.
7. **Offline QA only**: `python -m pytest -q proposals/LBT-59-osaka-delivery/tests` (pytest/PyYAML required). After authorization separately run actual `helm template`, Argo diff / manual Sync review, Kubernetes manifest validation and real G5/G6 Drill.

## Jira/source linkage
- LBT-152 predesign: https://samsunglions.atlassian.net/browse/LBT-152
- LBT-59 implementation: https://samsunglions.atlassian.net/browse/LBT-59
- LBT-153 & LBT-60 drill: https://samsunglions.atlassian.net/browse/LBT-153 and https://samsunglions.atlassian.net/browse/LBT-60
- Team spec / latest evidence: https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435 and https://samsunglions.atlassian.net/wiki/spaces/SL/pages/46333961
- No automatic CI/helm check has yet run on this branch. Offline unit tests are not proof of G5/G6 acceptance.

**Review only**; this proposal creates **zero actual Osaka resources and zero Argo registrations**. Do not merge into an active deployment tree without documented authorization.

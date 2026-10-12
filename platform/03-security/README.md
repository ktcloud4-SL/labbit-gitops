# Local application access security (LBT-108)

The `labbit` namespace runs Backend and Web with separate ServiceAccounts. Neither
application needs to call the Kubernetes API today, so `common-app` disables the
automatically mounted Kubernetes API token on both its ServiceAccount and Pod.
The GHCR image pull Secret and Backend DB Secret are separate from this API token.
Istio still receives its explicitly projected `istio-token` for mesh identity.

Do not add a Role or RoleBinding for Backend or Web without a demonstrated API
operation. In the current cluster, impersonation checks for both accounts return
`no` for `list pods` and `get secrets` in `labbit`.

```bash
for sa in backend web; do
  kubectl auth can-i list pods -n labbit --as="system:serviceaccount:labbit:$sa"
  kubectl auth can-i get secrets -n labbit --as="system:serviceaccount:labbit:$sa"
done
kubectl -n labbit get deploy backend web -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.spec.template.spec.serviceAccountName}{" "}{.spec.template.spec.automountServiceAccountToken}{"\n"}{end}'
kubectl -n labbit get pods -o wide
```

Pod Security Admission is set to `warn` and `audit` at `restricted:v1.36`, not
`enforce`. A server-side dry run of `enforce=baseline` on 2026-10-12 reported
that both existing application Pods violate Baseline due to the injected
`istio-init` container's non-default `NET_ADMIN`/`NET_RAW` capabilities. A
`restricted` dry run also reported application security-context gaps. The
cluster does not have an Istio CNI DaemonSet. Enforcing Baseline now would
reject replacement Pods during a rollout. Resolve the Istio CNI and application
security-context prerequisites, then test Backend/Web admission and health
before enabling `enforce`.

```bash
kubectl label namespace labbit pod-security.kubernetes.io/enforce=baseline \
  --overwrite --dry-run=server -o name
kubectl label namespace labbit pod-security.kubernetes.io/enforce=restricted \
  --overwrite --dry-run=server -o name
```

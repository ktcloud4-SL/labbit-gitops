# Local path storage

The Local kubeadm cluster uses Rancher Local Path Provisioner for dynamic
provisioning. The upstream Helm chart is pinned to tag `v0.0.37`:

- repository: `https://github.com/rancher/local-path-provisioner.git`
- chart path: `deploy/chart/local-path-provisioner`
- Local values: `environments/local/platform/local-path-provisioner-values.yaml`

The StorageClass is named `local-path`. It is intentionally not marked as the
cluster default; workloads must set `storageClassName: local-path` explicitly.

## Storage behavior

- Backend: node-local `hostPath`
- Root path: `/var/lib/labbit/local-path-provisioner`
- Binding: `WaitForFirstConsumer`
- Reclaim policy: `Delete`
- Access mode for current consumers: `ReadWriteOnce`

`WaitForFirstConsumer` delays volume provisioning until a Pod is scheduled.
This keeps the PV node affinity aligned with the node selected for the Pod.

Local Path Provisioner does not enforce the requested PVC capacity. Disk usage
must therefore be constrained by the application where possible and monitored
at node/filesystem level.

## Recovery boundary

This is not shared or replicated storage. A Pod can restart and reuse its PVC
on the same node, but loss or reprovisioning of that node can make the volume
unavailable or destroy the data. It is suitable for the first Local MVP, not
evidence of storage HA or backup recovery.

Before deletion of the provisioner, verify that no remaining PV uses it:

```bash
kubectl get storageclass local-path
kubectl get pvc,pv -A
```

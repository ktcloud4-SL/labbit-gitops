# Osaka 관측·Alert 후보 (LBT-200)

**후보 파일만 있다. 어떤 Root도 이 경로를 감시하지 않는다.** `root-app-osaka`는 `apps/aws-osaka`만 등록한다.
labbit-infra `osaka/preflight`의 현재 결정은 `observability_stack: not deployed in Osaka`, observability node group desired=0, EBS CSI 비활성(PVC 없음), 노드당 max_pods 17이다. 이 결정을 이 PR에서 바꾸지 않는다.

## 들어 있는 것

- `kube-prometheus-stack.yaml`: Seoul과 같은 차트 91.8.0과 공통 alerting values를 쓰고, `region: osaka` 라벨을 붙인다. 수동 sync만 한다.
- `../platform/kube-prometheus-stack-values.yaml`: Grafana를 끄고 PVC 없이(emptyDir) `observability` node-role에 배치한다. 재시작하면 데이터가 사라진다.
- `alertmanager-slack-secret-provider.yaml`: `labbit/osaka/alertmanager-slack`(ap-northeast-3)을 CSI 파일로 마운트한다. JSON 키는 `critical-url`, `warning-url`이다.
- BackendNotReady는 `spec_replicas > 0` 조건이 있어 Warm Standby(replicaCount 0)에서는 울리지 않는다. Osaka backend ServiceMonitor는 현재 꺼져 있어 BackendMetricsTargetDown과 Worker 신호도 생기지 않는다.

## 활성화 전 선행 조건 (Infra 협의, 진희 님)

1. Osaka 관측 노드 용량을 승인한다(observability desired 1 이상, node-exporter DaemonSet 슬롯 포함).
2. Osaka Secrets Manager `labbit/osaka/alertmanager-slack`을 만들고, 경훈 님이 URL 2개를 직접 입력한다.
3. labbit-infra에 Osaka Alertmanager 전용 Pod Identity role과 association(SA `observability/kube-prometheus-stack-alertmanager`)을 만들고, 이 Secret 하나만 읽게 한다. **이 PR의 infra diff는 Seoul만 다룬다.**
4. Osaka에 Secrets Store CSI와 ASCP가 있는지 확인한다(osaka bootstrap에 선언됨). Pod Identity agent도 확인한다.
5. 그다음 `kubectl kustomize environments/aws-osaka/observability-candidate`로 등록 대상을 확인하고, 승인을 받아 수동으로 등록하고 sync한다.

Secret이나 IAM이 없으면 Alertmanager Pod의 CSI 마운트가 실패해 Pod가 뜨지 않는다. 우회하지 않는다.

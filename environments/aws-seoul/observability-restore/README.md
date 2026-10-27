# AWS 관측 스택 복구 — 2026-10-27

현재 복구한 Application spec을 재현하는 수동 overlay다. 과거 bootstrap/Grafana
overlay의 기록을 바꾸지 않고 SSH repository URL과 검증한 values/dashboard SHA만 갱신한다.
기존 Argo repository credential을 사용하며 개인키나 비밀값을 포함하지 않는다.

```sh
kubectl kustomize environments/aws-seoul/observability-restore
```

- source SHA: `c8be219c2a8a343cc7399e0fca028c5089b250c2`.
- upstream chart 버전/values/배치/replica는 변경하지 않는다.
- Grafana 활성화와 HTTPS root URL, secure cookie, 익명/자율가입 금지는 상위 overlay에서 상속한다.
- `observability/grafana-admin-credentials`는 사용자 승인으로 별도 준비한 기존 Secret을 사용한다.
  Git에 Secret 값은 없으며 다시 생성하거나 덮어쓰지 않는다.
- root Application 등록·자동 Sync·prune·cascade finalizer는 추가하지 않는다.
  이 PR merge만으로 클러스터가 다시 배포되는 것은 아니다.
- 등록 전 gp3 StorageClass, EBS CSI, Loki/Tempo Pod Identity, 노드 여유를 확인한다.
  최초 관측 배포에는 CRD establishment/hook을 포함한 수동 operation이 필요하며 기존
  `observability-bootstrap/sync-kube-prometheus-stack.patch.yaml`의 안전 옵션을 참고한다.
  완료한 operation을 재요청하려면 새로운 실행 식별자로 구분한다. force/prune은 사용하지 않는다.
- 제한된 Grafana ALB/VirtualService/DNS는 이 overlay에 자동 포함하지 않는다.
  [접근 경계](../observability-grafana/README.md)의 별도 승인·수동 관리 절차를 따른다.
  복구 시에는 기존 Grafana alias가 이전 ALB를 가리킴을 확인한 뒤 해당 레코드만 갱신했다.
  일반 절차의 CREATE-only 조건과 구분하며 다른 DNS 레코드는 변경하지 않았다.
- gp3 PVC 5개/23Gi는 Delete 정책이다. 삭제 전 백업이 필요하다.
- 기존 Loki/Tempo retention과 S3 lifecycle은 이번에 재설계하거나 장기 검증하지 않았다.

[실행 증거와 미검증 범위](../../../platform/02-observability/evidence/2026-10-27-AWS-observability-restore.md)

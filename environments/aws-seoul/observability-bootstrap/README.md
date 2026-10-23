# AWS Seoul 초기 배포 — Grafana 보류

이 문서는 초기 단계를 보존한다. Grafana 승인 이후 현재 후속 구성은
[observability-grafana](../observability-grafana/README.md)를 사용한다.

사용자가 AWS Grafana Secret을 보류하고 나머지 관측 스택 우선 배포를 요청한 단계 전용 overlay.
Prometheus/Alertmanager/Operator/kube-state-metrics/node-exporter와 Loki/Tempo/Alloy를 배포한다.
Grafana는 Helm parameter `grafana.enabled=false`로 제외하므로 관리자 Secret 생성·값 조회·Local 값 복사 없음.

- 기존 root, 앱, Istio, Argo CD 배치, IAM/Pod Identity association 변경 없음.
- PR #79가 아직 Draft이고 main에 values가 없으므로 모든 Git source를 검증된 원격 commit `be0747846b6dc135017711f2bf779c134b4a2a7b`에 고정한다. main에 존재하지 않는 파일을 참조하지 않는다.
- PR을 merge한 것이 아니다. 이후 정식 merge/리뷰 후 기준 Application의 revision을 재조정해야 한다.
- 기존 Application 이름을 재사용한다. 별도 중복 Helm 설치·자동 Sync/prune·cascade finalizer를 추가하지 않는다.
- `kubectl kustomize environments/aws-seoul/observability-bootstrap`으로 등록 대상을 재현한다. 기존 후보/Local values는 그대로 유지.
- gp3는 표준 EBS CSI, Delete/WFFC/암호화·기본 class 아님. 사용자 승인 배포의 선행 설정으로 객체 부재·소유권 확인 후 생성한다. PVC 4개 총 21Gi(Prometheus10/Alertmanager1/Loki5/Tempo5), 비용 발생.
- Observability node 기존 8 Pod + 상시 추가 8(중앙 7 + 해당 노드 node-exporter1) = 16/17 예상. 전체 6개 eligible node의 node-exporter 슬롯과 설치 Hook/교체 여유를 함께 확인한다. HA/안정적 확장 용량 보장이 아니다.
- Prometheus 15d/8GB, Tempo 24h, Loki 자동 retention 미활성은 기존 후보값이다. 최종 보존 정책 합의·Loki 객체 자동 만료는 별도 잔여 조건이며 이 배포로 확정하지 않는다. 버킷 객체 삭제 정책을 임의로 추가하지 않는다.
- 실제 배포 후 PVC/Ready/Target/로그/Trace/S3를 각각 검증한다. Grafana UI와 AWS 최소권한 거부 시험은 별도 미검증으로 남길 수 있다.

## 수동 Sync 주의사항

Application 등록과 Sync 실행은 별개다. `sync-kube-prometheus-stack.patch.yaml`은
이미 등록된 해당 Application에만 사용하는 operation patch이며 Kustomization의 resource가 아니다.
명시적인 대상 kubeconfig/context로 해당 Application에 merge patch한다. 기존 operation이 진행 중이면
완료를 기다리고, 다른 syncStrategy가 남아 있으면 덮어 섞지 말고 먼저 현재 operation을 확인한다.

- 직접 `operation`을 작성할 때도 `syncOptions`의 ServerSideApply를 전달한다. 큰 Prometheus CRD는
  client-side apply의 last-applied annotation 한도를 초과할 수 있다.
- `syncStrategy: hook`을 사용한다. `apply` 전략은 Helm admission 인증서 생성/patch Hook을 건너뛴다.
- prune/force는 사용하지 않는다. CRD 삭제, webhook 비활성화로 오류를 우회하지 않는다.
- 초기 Prometheus 기동 중 resource health가 일시 Degraded여서 operation이 Failed일 수 있다.
  현재 Pod/PVC/CR 상태와 개별 Sync 결과를 확인한 뒤 정상 기동 상태에서 재시도한다.
  `Synced/Healthy`와 마지막 operation의 `Succeeded`를 따로 확인한다.

참고: [Argo CD Kubernetes API Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-kubectl/),
[Server-Side Apply Sync Options](https://argo-cd.readthedocs.io/en/latest/user-guide/sync-options/).

Secret 준비 후 Grafana를 켤 때는 revision·values·소유권을 확인하고 이 bootstrap parameter를 명시적으로 제거한다.
기존 PVC가 생성된 뒤에는 Secret 변경만으로 Grafana DB 비밀번호가 바뀐다고 가정하지 않는다.

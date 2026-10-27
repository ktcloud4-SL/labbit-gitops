# AWS Grafana / CloudWatch 수동 배포 재현

2026-10-27 적용한 Application spec을 재현한다. 기존 `observability-restore` 기록은
보존하며 kube-prometheus-stack의 values/dashboard Git revision과 dashboard 경로만 바꾼다.

- Infra [PR #32](https://github.com/ktcloud4-SL/labbit-infra/pull/32) Pod Identity 적용이 선행 조건.
- values/dashboard SHA: `7df9ce97dd77564838b2e5f3a09dc187d07d04bb` ([PR #86](https://github.com/ktcloud4-SL/labbit-gitops/pull/86)).
- 다른 Application·chart version·root app·Secret·PVC·접근 허용 IP는 변경하지 않는다.
- 자동 sync/prune/finalizer를 추가하지 않음. merge만으로 배포되지 않음.
- 렌더링: `kubectl kustomize environments/aws-seoul/observability-cloudwatch`.

최초 관측 스택 설치용 overlay가 아니다. 기존 스택이 Healthy/Synced인지 확인하고,
등록된 Application과 diff를 검토한 뒤 수동으로 적용한다. 최초 설치는 기존 bootstrap
절차를 따른다. 이번 변경에서 실제 선택 sync한 리소스는 다음 3개뿐이다.

| Group | Kind | Name | Namespace |
| --- | --- | --- | --- |
| core | ConfigMap | kube-prometheus-stack-grafana-datasource | observability |
| core | ConfigMap | labbit-rds-dashboard | observability |
| apps | Deployment | kube-prometheus-stack-grafana | observability |

`ServerSideApply=true`, `ClientSideApplyMigration=false`, `prune=false`를 사용한다.
선택 sync는 hook을 실행하지 않으므로 기존 CRD/admission 설정을 검증한 후에만 사용한다.
Grafana의 기존 Recreate 전략으로 Pod Identity env를 주입하며 앱·DB·다른 수집기는
재시작하지 않는다. Grafana 조회는 재시작 동안 잠시 중단될 수 있다.

## 판정 주의: 종합 health와 메트릭 조회 구분

현재 권한은 서울 `cloudwatch:GetMetricData`, `cloudwatch:ListMetrics`뿐이다.
Grafana의 종합 health는 메트릭과 로그를 모두 검사하므로 `logs:DescribeLogGroups`
AccessDenied로 HTTP 400/빨간 상태가 발생한다. 실제 metrics sub-check와 17개 RDS
query는 성공했다. 이를 전체 데이터소스 health PASS 또는 로그 조회 가능으로 기록하지 않는다.
상태 표시를 초록색으로 만들기 위해 불필요한 로그 권한을 추가하지 않았다.

[Grafana 공식 설명](https://grafana.com/docs/grafana/latest/datasources/aws-cloudwatch/troubleshooting/)

[실행 증거](../../../platform/02-observability/evidence/2026-10-27-AWS-rds-cloudwatch.md)

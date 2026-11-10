# AWS Alertmanager → Slack · 1차 Alert Rule — 오프라인 검증

검증일: 2026-11-10 KST. 관련 작업: LBT-200 (선행 LBT-80 Local Alert 발생·해제 검증, 관련 LBT-188 Worker Metric).

**판정: 렌더링·설정·Rule 단위 검증 PASS. 클러스터 배포, Secrets Manager·Pod Identity 실동작, Slack 실제 수신은 미검증.**
Osaka는 후보 파일만 검증했다. Osaka에는 관측 스택이 배포되지 않는다(Infra 결정). Root 등록이나 sync를 한 것이 아니다.

## 기준

- `labbit-gitops` base: `78e8affdd8d42d4768a60aa052e030e53b69c6b5` (origin/main), 브랜치 `feat/LBT-200-alertmanager-slack`
- `labbit-infra` base: `ddb849a63f706b0bb6cceee5e8055a90165eb263` (origin/main), 로컬 브랜치 `feat/LBT-200-alertmanager-slack-iam` (push 안 함)
- 실행 환경: macOS / arm64, Python 3.14.6, PyYAML 6.0.3, Helm 4.2.3, kubectl kustomize(로컬), Docker Engine 28.3.3
- 차트: kube-prometheus-stack 91.8.0 (Alertmanager `v0.34.1`, Prometheus `v3.15.0` 기본 이미지). 기존 테스트용 Loki 18.13.7 / Tempo 3.1.0 / Alloy 1.13.0
- 렌더링 Kubernetes: 1.36.0 (기존 증적과 같은 가정. 실클러스터 버전을 확인한 것은 아님)
- 검증 도구 이미지(`--network none`으로 실행):
  - `prom/alertmanager:v0.34.1` `sha256:e9733bafb1bdef9b00e25a21f8f99dc26a22224bf16641ad754d1649f4c3357a`
  - `prom/prometheus:v3.15.0` `sha256:efd719c99d83b060d9daefdcf00360461adf279f45ef5391f8d111892118753e`
  - `hashicorp/terraform:1.15` (v1.15.9) `sha256:fd5debae63188975d6febc6aa5bd1a982a588f55e4a4ddb7de28be923f250456`. 로컬 terraform 1.14.8이 `~> 1.15.0` 제약에 맞지 않아 컨테이너를 사용했다. provider는 init 때 registry에서 받았다(mock provider 사용, AWS 호출 없음).

## 수행 결과

| 검증 | 결과 | 범위/한계 |
| --- | --- | --- |
| Helm strict lint (Seoul / Osaka 후보, 공통 values 3개 적용) | 2/2 PASS | CRD admission 런타임 검증 아님 |
| Helm template | 2/2 PASS | Seoul 110개, Osaka 72개 문서 |
| `amtool check-config` (렌더링된 Secret의 `alertmanager.yaml` + `labbit-slack.tmpl`) | Seoul/Osaka PASS | receiver 3, inhibit 4, template 1. `api_url_file` 대상 파일의 실존은 확인하지 않음 |
| `amtool config routes test` | 14/14 PASS | critical → `slack-critical`, warning/라벨 없음 → `slack-warning`, Watchdog/InfoInhibitor/severity=info → `null` |
| `amtool template render` | PASS | 제목 `[FIRING:1] BackendNotReady (seoul)`. annotation이 없을 때 `(no summary)`, 링크 줄 생략, region이 없으면 `region-unknown` |
| `promtool check rules` labbit-alerts | Seoul/Osaka 3 rules PASS | lint 포함 |
| `promtool check rules --lint=none` 렌더링된 전체 Rule | 223 rules PASS | 차트 기본 `kube-apiserver-availability.rules`가 같은 recording rule을 의도적으로 반복해 duplicate lint에 걸리므로 문법/PromQL만 확인 |
| `promtool test rules` | Seoul 5개 / Osaka 2개 그룹 PASS | BackendNotReady Seoul 발생(4m 미발생/6m 발생), Osaka Warm Standby(desired 0) 미발생, Osaka scale-up 후 발생 시 Grafana 링크 없음. TargetDown 6m 발생. WorkerOperationStuck 19m 미발생/21m 발생, 중간에 0이 되면 초기화 |
| 변이 확인: BackendNotReady에서 `spec_replicas > 0` 제거 | Osaka 테스트 여전히 PASS | desired 0이면 `available < desired`가 이미 거짓이라 guard는 결과에 영향이 없다. 의도를 드러내려고 유지한다. Osaka 미발생은 guard 없이도 보장된다 |
| 관측 회귀 unittest (`platform/02-observability/tests`) | 42개 중 41 PASS, 1 FAIL, 1 skip | FAIL `test_manual_candidate_applications`는 **origin/main에서도 같은 assertion으로 실패**한다(root source 2개인데 1개를 기대). 이번 변경과 무관해서 수정하지 않았다. skip은 opt-in `LABBIT_VERIFY_BINARIES` |
| 신규 `test_alerting.py` | 7/7 PASS | receiver, route, CSI, Rule 계약, region label, Osaka 미등록, 실제 helm 렌더 |
| kustomize build | 5/5 PASS | Seoul gitops, bootstrap, grafana, restore, Osaka candidate |
| Terraform 1.15.9 `validate` / `test` | 00-observability-secrets 2/2, 03-data 28/28 PASS | 신규 `alertmanager_reads_only_its_slack_secret` 포함. plan/apply는 하지 않음 |
| Webhook 패턴 스캔 (Slack webhook 도메인, Slack token prefix, `T…/B…` 경로. 정규식은 `run_offline_checks.sh` 정의) | PASS | gitops 변경 파일 17개(untracked 포함)와 렌더링 결과, infra diff |
| `git diff --check` | PASS | gitops/infra |

## 검사한 계약

- Slack URL은 Git에 없다. SM `labbit/seoul/alertmanager-slack`(JSON `critical-url`, `warning-url`) → SecretProviderClass `alertmanager-slack` → `/etc/alertmanager/slack/<key>` CSI 파일 → `api_url_file`. Kubernetes Secret 동기화(`secretObjects`)는 없다.
  ESO는 레포에 없고, 기존 Grafana와 같은 CSI·Pod Identity 방식을 따랐다. 그래서 요청서의 `alertmanagerSpec.secrets`는 사용하지 않는다.
- Alertmanager SA 이름은 `kube-prometheus-stack-alertmanager`로 고정했다. infra association과 같은 이름이다.
- route: 기본 `slack-warning`, `group_by [alertname, namespace, region]`, 30s / 5m / 4h. 모든 Slack receiver는 `send_resolved: true`이다.
- 차트 기본 route와 inhibit 처리:
  - inhibit 4개(critical→warning/info, warning→info, InfoInhibitor 2개)와 Watchdog→null은 유지했다.
  - InfoInhibitor와 `severity=info`는 null로 보내 기본 Rule의 info 힌트가 Slack에 가지 않게 했다. warning과 critical은 차트 기본 Rule도 Slack으로 간다.
- Prometheus `externalLabels.region`: Seoul `seoul`, Osaka 후보 `osaka`. 외부 라벨은 PromQL에서 보이지 않으므로 Rule annotation에서 `$externalLabels.region`으로만 사용한다.
- Rule label은 `severity` 하나뿐이다. operation_id 같은 ID는 넣지 않았다. WorkerOperationFailed와 ConnectorOffline은 포함하지 않았다.

## 사용 값 근거

- Backend Deployment `labbit/backend`: Argo 앱 이름 = release 이름, common-app fullname 규칙
- `job="backend-metrics"`: ServiceMonitor `backend`가 Service `backend-metrics`를 선택한다. Prometheus Operator는 jobLabel이 없으면 job을 Service 이름으로 정한다. **실클러스터의 job 값은 아직 확인하지 않았다**(기존 증적은 `service="backend-metrics"`만 확인).
- Worker metric 이름과 `result` 값(`succeeded`, `failed`, `unknown`, `deferred`, `cancel`, `error`): `labbit-app/internal/observability/metrics.go`(origin/main)

## 재현 방법

```bash
helm pull prometheus-community/kube-prometheus-stack --version 91.8.0 --untar -d <charts>
LABBIT_KPS_CHART=<charts>/kube-prometheus-stack platform/02-observability/tests/alerting/run_offline_checks.sh <workdir>
LABBIT_CHART_DIR=<charts> LABBIT_KPS_CHART=<charts>/kube-prometheus-stack python -m unittest discover -s platform/02-observability/tests -p 'test_*.py' -v
```

`run_offline_checks.sh`는 docker `--network none` 컨테이너로 amtool과 promtool을 실행한다. 더미 webhook 파일은 만들지 않는다. 기존 테스트 실행에는 Loki/Tempo/Alloy 차트도 `<charts>`에 있어야 한다.

## 남은 조건 / 수행하지 않은 작업

- AWS Secret 생성, URL 입력, IAM/association apply, Argo CD sync, kubectl/helm 적용, Slack 실제 전송은 하지 않았다.
- **배포 순서 제약:** Seoul `observability-gitops`는 main을 자동 Sync한다. Secret과 IAM보다 merge가 먼저 되면 Alertmanager Pod의 CSI 마운트가 실패해 Pod가 뜨지 않는다.
- Osaka: 관측 스택 용량 승인, Osaka SM 항목, Osaka Alertmanager IAM이 없다. infra diff는 Seoul만 다룬다.
- 실클러스터에서 `up{job="backend-metrics"}` 값과 Pod Identity 토큰(CSI driver `tokenRequests`) 동작을 확인해야 한다.
- 배포 후 LBT-80 방식으로 Firing/Resolved Slack 수신 시각을 측정해야 한다(PR 본문에 절차 있음).

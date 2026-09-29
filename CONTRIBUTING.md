# Labbit GitOps 협업 규칙

이 문서는 Labbit 저장소의 최소 Git/PR 운영 규칙을 정의합니다. 일정과 작업 상태는 Jira, 구현과 검증 기록은 GitHub에서 관리합니다.

## Branch

- 기본 브랜치는 `main`이며 직접 push하지 않고 PR을 사용합니다.
- Jira Task가 있는 작업은 `<type>/LBT-<number>-<english-slug>` 형식을 사용합니다.
- 예: `feat/LBT-49-seoul-core-infra`, `fix/LBT-40-network-policy`
- Jira로 별도 추적할 필요가 없는 소규모 repository maintenance 또는 기존 review follow-up은 `<type>/<english-slug>` 형식을 허용합니다.
- 이미 관련 Jira Task가 있으면 해당 `LBT-*`를 재사용합니다.
- 작업 브랜치는 short-lived로 운영하고 merge 후 삭제합니다.

## Commit / PR

Commit은 Jira key를 강제하지 않고 다음 형식을 사용합니다.

```text
<type>(<scope>): <한글 설명>
```

PR 제목은 다음 기준을 사용합니다.

```text
# Jira Task가 있는 작업
<type>(<scope>): [LBT-<number>] <한글 설명>

# Jira가 없는 소규모 maintenance
<type>(<scope>): <한글 설명>
```

- PR 본문의 `Jira` 항목에는 관련 `LBT-*`를 적고, Jira가 없는 maintenance는 `없음`으로 표시합니다.
- 한 PR은 가능한 한 하나의 Jira Task 또는 하나의 명확한 목적에 집중합니다.
- 허용 type: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `ci`, `build`, `perf`, `revert`

## Review / 검증

- 본인 담당 영역의 일반 변경은 필요한 검증 후 merge할 수 있습니다.
- Argo CD bootstrap, cluster-wide networking/security/observability처럼 여러 워크로드에 영향을 주는 변경은 관련 담당자 리뷰를 요청합니다.
- Secret, Credential, Token, kubeconfig, 실제 `.env`, 평문 Secret은 Git에 추가하지 않습니다.

## Secret / 환경 이식성

- Application Secret의 실제 값은 Git에 저장하지 않습니다.
- Application이 읽는 Secret key와 file path는 환경에 따라 변경하지 않고 `labbit-app`의 Runtime Contract를 기준으로 유지합니다.
- Local에서는 Kubernetes Secret을 read-only volume으로 주입하고, AWS EKS에서는 AWS Secrets Manager + EKS Pod Identity + Secrets Store CSI/ASCP로 교체합니다.
- Helm/Manifest는 Local의 Kubernetes Secret 방식을 공통 구현에 고정하지 않고, Local/AWS의 Secret source 차이를 환경별 values에서 처리할 수 있게 구성합니다.
- AWS에서는 별도 요구가 없는 한 외부 Secret 값을 Kubernetes Secret 객체로 다시 복제하지 않습니다.
- ArgoCD·Grafana 등 플랫폼 제품이 자체 생성·관리하는 bootstrap/admin Secret은 해당 제품의 lifecycle을 따르며, Local credential을 AWS 환경으로 복사하지 않습니다.

## Merge

- `main` 반영은 **Squash Merge만 사용**합니다.
- Merge Commit과 Rebase Merge는 사용하지 않습니다.
- Jira 작업의 PR 제목에 `LBT-*`가 남도록 하여 PR과 최종 변경 단위를 추적합니다.
- merge 후 작업 브랜치는 삭제합니다.

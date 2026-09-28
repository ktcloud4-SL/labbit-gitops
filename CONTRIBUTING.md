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

## Merge

- `main` 반영은 **Squash Merge만 사용**합니다.
- Merge Commit과 Rebase Merge는 사용하지 않습니다.
- Jira 작업의 PR 제목에 `LBT-*`가 남도록 하여 PR과 최종 변경 단위를 추적합니다.
- merge 후 작업 브랜치는 삭제합니다.

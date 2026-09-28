# Contribution Guide

이 문서는 Labbit 저장소의 Git 협업 기준입니다. 팀 결정과 일정의 원본은 Jira/Confluence에서 관리하고, 실제 코드·설정 변경과 검증 기록은 GitHub에서 관리합니다.

## 1. Branch Strategy

- 기본 브랜치는 `main` 하나만 사용합니다. 별도의 장기 `develop` 브랜치는 두지 않습니다.
- `main`에서 직접 작업하거나 직접 push하지 않습니다.
- 모든 작업은 Jira 이슈를 먼저 만들고, 이슈 키를 포함한 short-lived 작업 브랜치에서 진행합니다.
- 형식: `<type>/<jira-key>-<english-slug>`
- 예시: `feat/LBT-42-istio-install`, `fix/LBT-30-postgres-network`, `chore/LBT-63-repository-policy`
- 허용 Type: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `ci`

GitHub Free + private repository에서는 `main` 직접 push와 PR 사용을 기술적으로 강제할 수 없으므로, 위 규칙은 팀 운영 규칙으로 반드시 지킵니다.

## 2. 작업 흐름

1. Jira 이슈와 작업 범위를 확인합니다.
2. `main`을 최신 상태로 맞춥니다.
3. Jira 키가 포함된 작업 브랜치를 생성합니다.
4. 변경과 검증을 수행합니다.
5. 작업 브랜치를 push하고 `main` 대상 Pull Request를 생성합니다.
6. PR에 Jira, 변경 내용, 영향 범위, 검증 결과를 남깁니다.
7. 필요한 리뷰를 완료한 뒤 **Squash Merge** 합니다.
8. Merge된 작업 브랜치는 삭제합니다.

긴급 수정도 `fix/<jira-key>-...` 브랜치와 PR을 사용합니다.

## 3. Commit / PR 제목

- 기본 형식: `<type>(<scope>): <한글 설명>`
- 예시: `feat(terraform): 서울 VPC 기본 구성 추가`
- Scope가 불필요한 아주 단순한 문서/저장소 관리 작업은 `docs: ...`, `chore: ...` 형태를 사용할 수 있습니다.
- PR 본문에는 관련 Jira 이슈 키를 반드시 남깁니다.

## 4. Review

- 본인 담당 영역의 일반적인 변경은 Self Review 후 Merge할 수 있습니다.
- 다른 담당자의 영역을 수정하거나 공통 플랫폼에 큰 영향을 주는 변경은 해당 Technical Owner의 리뷰를 요청합니다.
- 검증이 끝나지 않았거나 영향 범위가 불명확하면 Merge하지 않습니다.

## 5. Merge Policy

- `main` 반영은 Pull Request를 통해 수행합니다.
- **Squash Merge만 사용**합니다.
- Merge Commit과 Rebase Merge는 사용하지 않습니다.
- Merge 후 작업 브랜치는 삭제합니다.
- 하나의 Jira 작업이 `main`에서 하나의 목적 단위 commit으로 남는 것을 기본으로 합니다.

## 6. Security

다음 항목은 Git에 commit하지 않습니다.

- 실제 Credential, Access Key, Secret Key, Password
- `*.pem`, `*.key`, kubeconfig
- 실제 `.env` 및 평문 Secret
- Terraform state 및 실제 환경별 민감 변수
- 개인 PC/IDE 임시 파일

비밀값이 포함되었을 가능성이 있으면 Merge 전에 즉시 작업을 중단하고 노출 범위를 확인합니다.

## 7. PR 완료 기준

Merge 전 다음을 확인합니다.

- Jira 이슈와 작업 목적이 일치함
- 브랜치명이 규칙을 따름
- 변경 범위가 PR에 설명됨
- 필요한 검증 결과가 기록됨
- 다른 담당 영역 또는 고영향 변경이면 Owner 리뷰를 요청함
- Secret/불필요 파일이 포함되지 않음
- 필요한 rollback 또는 복구 방법이 설명됨

## 8. labbit-gitops 추가 리뷰 대상

다음 변경은 담당자 간 확인 없이 단독 Merge하지 않는 것을 원칙으로 합니다.

- Argo CD bootstrap/App of Apps 변경
- 공통 Helm chart interface 변경
- Istio/Gateway/Ingress 등 공통 networking 변경
- RBAC/NetworkPolicy/Kyverno 등 보안 정책 변경
- Observability 공통 stack 또는 cluster-wide resource 변경
- `environments/aws-seoul`, `environments/aws-osaka`의 공통 배포 구조 변경
- 여러 애플리케이션에 동시에 영향을 주는 platform 값 변경

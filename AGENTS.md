# GitOps Repository Rules for AI Agents

## 최상위 디렉터리(Root Directory) 추가 절대 금지

이 저장소는 엄격한 GitOps 표준 디렉터리 구조를 따릅니다.
**어떠한 경우에도 레포지토리 최상위(Root)에 새로운 디렉터리(예: proposals, docs, temp, tests 등)를 생성하지 마십시오.**

### 허용된 최상위 디렉터리 목록 (이 외 추가 불가):
- `.github/` : CI/CD 파이프라인 워크플로우
- `apps/` : Argo CD Application 매니페스트
- `bootstrap/` : 클러스터 초기화 및 Root App
- `charts/` : 공통 Helm 차트 (common-app 등)
- `environments/` : 환경별 values (`aws-seoul`, `aws-osaka`, `local` 등)
- `platform/` : 클러스터 공통 플랫폼 리소스 (네트워킹, 모니터링, 보안)

### 규칙:
1. **검토용/초안(Draft/Proposal) 작업 시:**
   - 루트에 임의의 폴더를 만들지 말고, 반드시 정규 경로인 `environments/aws-osaka/` 또는 해당 도메인 하위에 작성하십시오.
   - 배포를 방지하려면 `replicaCount: 0`을 설정하거나 Argo Root App에 등록하지 않는 방식으로 격리하십시오.
2. **테스트 및 검증 스크립트:**
   - 루트에 파이썬 테스트 폴더를 두지 마십시오. Helm 렌더링 검증은 `charts/` 내부 또는 지정된 CI 워크플로우 내에서 수행하십시오.
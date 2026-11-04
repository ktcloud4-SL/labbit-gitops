# Local 애플리케이션 접근 보안

이 문서는 현재 GitOps에 선언된 Local 보안 설정과 2026-10-16 당시의 검증 이력을 구분한다. 과거 검증 결과를 이후 배포에 대한 실측으로 확대하지 않으며, AWS EKS 적용 여부도 별도로 판단한다.

## 현재 선언된 설정

- [`labbit` Namespace](../../apps/namespace.yaml)의 PSA는 `enforce`, `warn`, `audit` 모두 **Restricted v1.36**이다. Baseline 강제·Restricted 경고/감사는 이전 전환 단계였으며 현재 설정이 아니다. PSA는 새 Pod 생성·갱신 요청의 사양을 검사한다.
- [`common-app` 차트](../../charts/common-app/values.yaml)는 애플리케이션 Pod의 ServiceAccount 토큰 자동 마운트를 끈다. Backend/Web은 각각 별도 ServiceAccount를 사용한다. Backend의 DB Secret 파일 마운트와 Istio 토큰은 이 설정과 별개다.
- [Backend values](../../environments/local/apps/backend-values.yaml)와 [Web values](../../environments/local/apps/web-values.yaml)는 비루트 UID, 권한 상승 금지, capability `ALL` 제거, `RuntimeDefault` seccomp를 지정한다. 실제 실행 이미지와 sidecar도 Restricted에 맞아야 한다.
- [Istio CNI 전환 values](../../environments/local/platform/istiod-cni-values.yaml)는 기존 Istiod Helm release에 적용할 입력이다. 이 파일 자체를 Argo CD가 자동 적용하지 않는다.
- Backend/Web의 실제 연결 허용 범위는 [LBT-110 Local NetworkPolicy](networkpolicy/local/README.md)에 있다. 정책은 현재 두 워크로드를 선택하며 `labbit` Namespace 전체의 default-deny는 선언하지 않았다.

## 적용 이력과 검증 범위

Local에서는 Istio CNI 준비와 Baseline 단계의 허용·거부 시험을 거친 뒤, Backend/Web 이미지·배포 설정을 Restricted에 맞추고 Namespace를 Restricted 강제로 전환했다. 이 순서는 [LBT-108](https://samsunglions.atlassian.net/browse/LBT-108)의 **완료된 작업 이력**이다. 이전의 “CNI 시험 전에는 이 변경안을 병합하면 안 된다”는 문구는 현재 배포 절차가 아니므로 제거했다.

이후 Backend/Web NetworkPolicy 네 개를 Local Cilium에 적용하고 정상 경로와 대표 차단 경로를 확인했다. 구체적인 당시 관찰값과 한계는 [LBT-110 검증 기록](evidence/2026-10-16-LBT-110-local-networkpolicy.md)에 남긴다. 2026-10-16 14:42 KST에는 당시 GitOps revision `0c25ea8`의 Argo CD Synced/Healthy, 두 Pod의 Ready, Gateway Web 200·비인증 API 401 및 Web→Backend 직접 연결 timeout을 다시 확인했다. 이 검증을 근거로 현재 배포된 Backend/Web에 대한 LBT-110 Local 범위는 완료 조건을 충족한 것으로 판단해 2026-10-16 Jira를 완료 처리했다.

2026-10-16 LBT-110 검증 당시 Local Backend의 실행 역할은 `api,realtime`이었고 Preview는 검증 범위 밖이었다. 이후 2026-10-19 [PR #68](https://github.com/ktcloud4-SL/labbit-gitops/pull/68) 병합으로 Preview 역할이 추가되어 현재 [Local Backend values](../../environments/local/apps/backend-values.yaml)는 `api,realtime,preview,worker`를 선언한다. 2026-10-20 [Pod 관측 기록](https://github.com/ktcloud4-SL/labbit-app/blob/main/docs/connector/evidence/LBT-25/2026-10-20/backend-initial.json)에서도 Preview가 포함된 기존 Backend Pod 설정을 확인했다. 다만 현재 클러스터 실행 상태는 재조회하지 않았으며, Preview 활성화 후 NetworkPolicy 정상/차단 경계 검증은 [LBT-180](https://samsunglions.atlassian.net/browse/LBT-180)의 미완료 범위다.

새 워크로드를 추가하거나 기존 워크로드의 통신 경로를 바꿀 때는 Pod 사양의 Restricted 적합성과 실제 라벨·허용 경로를 각각 확인한다. Secret 원문은 확인 명령이나 증거에 출력하지 않는다.

## 읽기 전용 확인

```bash
kubectl get ns labbit --show-labels
kubectl -n labbit get pods --show-labels
kubectl -n labbit get sa backend web -o custom-columns=NAME:.metadata.name,AUTOMOUNT:.automountServiceAccountToken
kubectl -n labbit get networkpolicy
```

Namespace 라벨은 선언된 PSA 모드를, Pod 라벨은 NetworkPolicy 선택 여부를 보여준다. 저장소 선언과 실제 클러스터 상태가 다르면 Argo CD diff와 Pod 이벤트를 먼저 확인하고 변경 원인을 구분한다. 새 Pod가 거부되거나 통신이 끊기면 앱 사양·허용 경로를 검토한 뒤 GitOps 변경으로 수정·복구한다. Istio CNI나 PSA를 임의로 낮추는 복구 절차로 취급하지 않는다.

Local은 Cilium, AWS는 VPC CNI를 사용한다. PSA와 NetworkPolicy 매니페스트가 Kubernetes 표준 API여도 AWS의 설치·집행·트래픽 결과는 해당 환경에서 별도로 재검증해야 한다.

# LBT-59 · 2026-11-05 Security Owner Osaka RDS 5432 Egress 확인 인수

**상태: 비배포 후보 / PR #89 Draft / Argo 미등록 / 운영 EKS 미적용.**
**승인 범위:** 주희(Security Owner)가 2026-11-05 팀 DM에서 *정적 후보의 통합 방향*에 동의하고, 실제 Osaka RDS subnet 및 TCP 5432를 PR #89의 정책 후보로 통합해 달라고 요청. 이는 실제 Kubernetes NetworkPolicy 활성화나 G5/G6 운영 GO를 뜻하지 않는다.

## 1. 승인된 정확한 통합 범위

[Owner-aligned NP 후보](../handoff-candidates/owner-aligned/networkpolicy-owner-aligned.yaml)의 `osaka-backend-egress` 1개 리소스에만 아래 3개 Egress 규칙을 합친다.

| Pod selector | 목적지 | 프로토콜·포트 |
| --- | --- | --- |
| `app.kubernetes.io/name=common-app` + `app.kubernetes.io/instance=backend` | `kube-system` Namespace의 `k8s-app=kube-dns` Pod | UDP·TCP 53 |
| 위 Backend Pod | `istio-system` Namespace의 `app=istiod` Pod | TCP 15012 |
| 위 Backend Pod | 서빈 Infra/Data가 확정해 주희가 인계한 `10.20.200.0/24`, `10.20.201.0/24` | TCP 5432 |

오사카 공식 Helm Argo Application의 releaseName은 `backend`이며 common-app Helm Chart Pod selector도 `common-app/backend`다. 기존 PR #89의 레거시 `osaka-backend` 이름은 **히스토리 원본**으로 보존한다. Web Egress/Ingress, Istio Gateway/VirtualService, 서울 배포 설정과 Pod replicas는 이번 승인 범위에서 변경하지 않는다.

**IP block 의미에 주의:** subnet `/24`는 개별 RDS 호스트만이 아니라 범위 내 다른 TCP 5432 목적지도 허용할 수 있다. AWS SG·NACL·route·RDS endpoint/ENI 변경을 NetworkPolicy만으로 대신 보장하지 않는다. K8s NetworkPolicy는 동일 Pod에 적용된 여러 정책의 허용 규칙이 합쳐진다. 따라서 이 한 리소스가 전체 클러스터의 'DNS/istiod/RDS 외 완전 차단'을 입증하지는 않는다.

## 2. 안전성·오프라인 검증

- 이번 변경은 Argo 루트에 등록되지 않은 `proposals/LBT-59-osaka-delivery/handoff-candidates/owner-aligned/`의 **비배포 파일**만 수정. `apps/aws-osaka/` 또는 `environments/aws-osaka/networking/` 활성 경로에는 **새 정책 추가 없음**.
- `verify_owner_aligned_render.py`의 과거 원본 정규화 비교에서 **사전에 승인된 Backend RDS 규칙만 예외**로 고정하고, DNS·Istiod·Web·Ingress·VirtualService의 원래 계약을 유지. `test_owner_aligned_render.py`는 누락된 RDS, 타 subnet, world CIDR, UDP/오포트, Web에 적용, DNS 전체 Namespace, Istiod 삭제 등을 부정 회귀로 거부.
- 전용 읽기 전용 CI `LBT-59 Osaka RDS egress offline contract QA`를 사용하여 **이번 범위의 부정 회귀**를 별도 확인. 공통 `LBT-59 Osaka DR inert Helm render QA`는 11/05 공식 #96 배포 구조가 main에 반영된 후 구 baseline 비교 검사 9개가 실패하고 있으며, 그 실패를 RDS 후보 검증 오류로 오인하거나 임의로 삭제하지 않는다.
- 실제 Kubernetes Pod 라벨 및 CNI PolicyEndpoint/Pod egress/Envoy Sidecar/ServiceAccount/SA 소유·RDS 접속성 검사는 본 오프라인 스냅샷의 결과가 아니다.

## 3. 운영 활성화에 필요한 별도 인수

1. 진욱(GitOps/Delivery Owner): 공식 **운영 적용 경로, 현재 존재하는 NetworkPolicy 전체 및 Argo 소유권**을 확인. PR #89은 과거 검토 예제가 많아 **그대로 Merge하면 안 되며**, 승인 범위의 고유 정책만 공식 코드에 선별 이식하는 작은 활성화 PR이 바람직함.
2. 서빈(Infra/Data Owner): 실제 Osaka DB 연결 상태/Replica 역할, subnet·Security Group 및 RDS TCP5432 연결 필요성, CNI 시행/롤백 가능성 확인.
3. 주희(Security Owner): 최종 적용 목록(정책 union), 실제 Pod labels, DNS·Istiod 제어면과 DB 허용 범위가 오늘 승인 범위를 지키는지 재검토.
4. 광근(PM): 변경 시간창·G5/G6 영향·롤백 및 실제 적용/Failover 승인.

**적용 시 최초 한 번에 수집할 Evidence:** 적용 전 Pod labels + NetworkPolicy 목록/Argo 대상 → 승인된 적용 commit/Sync → Backend READY/Istiod/DNS 정상 → RDS TCP5432 긍정 검사 → 불허 목적지 차단 음성 검사 → 되돌림/취소 기준. 캡처는 별도 실제 KST 시각 + G5/Osaka + `NetworkPolicy` + 실행 결과로 명명하고 Secret/토큰/DSN은 가린다.

**실행 금지:** 이 문서 또는 PR #89의 리뷰용 YAML은 `kubectl apply`, `Argo Sync`, Terraform 또는 DB/Route53 작업을 승인하지 않는다.

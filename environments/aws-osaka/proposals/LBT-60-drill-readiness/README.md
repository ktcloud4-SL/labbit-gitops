# LBT-60 · Osaka DR Drill 사전 입력 점검 (비배포 · 2026-11-02 검토)

> **PRE-G5 REVIEW ONLY / NOT EXECUTABLE / NOT APPROVED.** 이 디렉터리는 [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60)의 DR Drill *계획·증거 인수*를 오프라인으로 점검한다. AWS/Kubernetes/Argo/DB/DNS/OpenStack를 호출하지 않는다. **Terraform apply, DB Promote, Worker 재개, Provider mutation, Traffic Cutover, Failback, 유료 인프라 생성은 모두 별도 승인 전 금지**한다.

**11/02 G5 Owner Evidence 인수 현황:** [공식 G5 7개 준비 조건 ↔ LBT-57/59/60 Owner 인수표](./g5-owner-evidence-intake-20261102.md)에 확인된 설계·정적 검증과 실제 source DB/SA·SPC/실행 승인 누락을 구분했다. 이 문서는 입력 수집용이며 기존 `g5-review-template.json`을 미리 PASS로 채우거나 Gate GO를 발행하지 않는다.

## 기준과 분리

**11/02 종합검토:** 증거 URL의 끝 점이 붙은 예시 도메인(`example.com.`), IPv6 loopback(`::1` 및 IPv4-mapped loopback), 잘못된 포트가 입력 완료로 인정되는 반례를 수정했다. URL 검사는 도메인 끝 점을 정규화하고 loopback·유효하지 않은 포트를 거부한다. DNS 조회나 링크 내용 검증은 수행하지 않는다. 로컬 **23개 테스트 성공**(기존 22 + URL 반례군 회귀 1개), 기본 템플릿 `HOLD`·exit2 확인. 원격 결과는 PR의 최신 HEAD와 CI 로그로 별도 확인한다.

- [공식 G5/G6 AWS Gate](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398877/03.+AWS+Gate): G5 Entry는 **준비/승인 판정**, G6 Exit는 **실제 Drill·RTO/RPO·Failback·Cleanup 실증**이다. 입력/문서만 일치하는 것을 Gate PASS로 표시하지 않는다.
- [D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749/D-24): **Seoul Primary Multi-AZ → Osaka Warm Standby**, PostgreSQL Cross-Region Replica/PITR, 운영자 판단, DB 승격 후 DR Compute→Health→Traffic, Provider UUID 기반 Reconciliation, 불명확한 Mutation 자동 재실행 금지. **RTO≤30분·RPO≤1분은 검토 후보**, 보장값/승인된 목표 아님. 실제 Dril에서 정의한 기준으로 측정한다.
- [Ownership](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19497282/06.+Ownership+Decision+Rights): 희철 LBT-59/60, 서빈 LBT-57/Data, 광근 Ops/Backend·Gate 조율. **2026-11-02 LBT-60 기준 실행·Evidence 조율 DRI는 희철, 최종 Scope·G5/G6 판정은 광근(PM/Dev/Ops Lead)**이다. 단, 실제 실행창·비용·고영향 변경은 별도 승인 대상이며, 승인 문서·실제 GO를 이 도구가 확인한 것은 아니다. 주희 Security, 진욱 공통 Chart/Seoul 사전 인수는 구현·Gate 승인과 구분한다.
- Delivery [LBT-59 Draft PR #89](https://github.com/ktcloud4-SL/labbit-gitops/pull/89) 및 Infra [LBT-57 Draft PR #38](https://github.com/ktcloud4-SL/labbit-infra/pull/38)는 **현재 0 replicas/Root 미등록/Infra 미적용**. 이 도구는 그 설정을 활성화하지 않는다.

## 새로 추가한 실제 검증

- `g5-review-template.json`은 증거 8개 입력 분류, 순서가 정해진 Drill 10단계, 사전 RTO/RPO 측정 정의, 비용·정리 입력을 **전부 PENDING/미측정**으로 기록한다. 공식 G5 Entry는 7개 조건이며, 이 도구는 Writer/Fencing/Reconciliation 근거를 별도 입력으로 나눴다. 공식 Gate를 8개로 바꾸거나 새 승인 조건을 확정한 것이 아니다. 실제 AWS 계정·CIDR·Secret·Token·DSN/Endpoint 원문은 입력하지 않는다.
- `check_g5_preflight.py`는 evidence reference·owner 누락, Writer/Provider Fencing 누락, RTO 시작/끝·RPO Data Marker 정의 누락, Cleanup/예산 불명확, 위험한 `GO`·`activation_authorized=true`·가짜 G6 측정값/순서 변조를 거부한다.
- **예산 추가 가드:** 공식 유료 테스트 총예산 **15만 원**([Gate 원문](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398877)) 범위에서, 인수된 **승인 잔여 예산**(미확인시 null), 예산 검토 근거 URL, 예상 Osaka 비용을 따로 입력한다. 예상 비용이 승인 잔액을 초과하거나 잔액이 15만 원을 넘으면 준비 완료 판정을 거부한다. 총예산 전체를 Osaka 단독 가용액으로 가정하지 않으며 실제 소비 비용은 담당자가 확인해야 한다.
- **2026-11-02 후속 URL 경계:** `foo.example.com` 등 문서용 예시 도메인의 하위 호스트와 사설·링크 로컬·미지정 IP, IPv4-mapped 비공인 IPv6도 증거 참조로 인정하지 않는다. 실제 외부 DNS 조회/HTTP 요청은 하지 않으며 **HTTPS URL 문법 통과는 증거의 진위·승인 확인이 아니다**.
- **예시/가짜 근거 차단(후속 QA):** `REPLACE_WITH_REAL_*`·`TBD`·`PENDING`·`미정`·`예시` 같은 입력은 필수 정보로 인정하지 않는다. `example.invalid`, `example.com`, `localhost`, `.test`, `http://` 및 URL에 사용자 정보가 들어가는 형식은 근거 링크로 인정하지 않는다. 다만 **HTTPS URL 형식만 확인하고 링크의 실재성·내용은 조회하지 않는다.**
- **평가 결과 정의:** `HOLD` exit **2** = 미입수 근거가 있어 계속 준비 필요; `INVALID_INERT_CONTRACT` exit **1** = 사전 검증 계약/비배포 안전장치 위반; `INPUT_COMPLETE_NOT_GATE_GO` exit **0** = 첨부 참조/필수 필드 형태만 충족. **어떤 경우에도 G5 GO/G6 PASS/실환경 확인을 의미하지 않는다.** 참조 링크의 실제 내용·최신성은 담당자가 읽고 판단해야 한다.
- pytest/외부 SDK/AWS credential 없이 Python 3 표준 라이브러리만 사용한다. CI는 `unittest` 및 기존 PENDING 템플릿의 `HOLD` 출력을 예상·검사한다.

실행 (저장소 root에서):

```bash
python -m unittest discover -s environments/aws-osaka/proposals/LBT-60-drill-readiness -p 'test_*.py' -v
python environments/aws-osaka/proposals/LBT-60-drill-readiness/check_g5_preflight.py environments/aws-osaka/proposals/LBT-60-drill-readiness/g5-review-template.json
# 마지막 명령은 아직 미입수 입력이 있으므로 의도적으로 exit 2 (HOLD).
```

## 향후 실제 진행 — 현 상태 모두 미실행

| 순서 | 필수 확인/기록 | 소유·승인 경계 |
| --- | --- | --- |
| G5 기준선 | Seoul G4 변경 동결 근거, Warm Standby 최소 상시 용량·비용, 공식 G5 Approver/DRI/시험창 | 광근 조율, Infra/Delivery 입력 / 공식 승인별도 |
| 안전한 실패 판단 | Detection signal, Alert 지연/지속조건, 수동 승인·Abort 기준, 기존 Provider accepted/UNKNOWN의 정리와 Seoul Writer/Worker/Provider 완전 격리 | 광근 Backend+Ops, 서빈 Data/Provider |
| 데이터·배포 | 안전한 Primary 격리/Replica 상태, *승인 후* Promote, DB read/write·Schema, Osaka Infra/Secret/PSA/NP/Chart/Active values, Control-only→Business 단계별 허용 | 서빈/희철, 주희·진욱 사전 검토 |
| 측정 | RTO **어느 신호에서 시작/어느 end-to-end 정상 조건에서 종료**, RPO **어떤 실제 Ack Write/Replica Data Marker로 검증**, 시각 동기화·검증자 증거 링크를 *시험 전* 확정 | 희철 Drill 기록, 광근/서빈/검증 Owner 확인 |
| 실제 G6 | DB→Compute→Health→Traffic, 실제 HTTP+WSS reconnect/idle, Connector Reconciliation/Worker 승인, 데이터 이력·Failback 역복제→Seoul 복귀→재보호 | 승인된 시험 수행자·검증자, Gate Approver |
| 종료 | Drill 성공/실패·Known Risk, 실제 Resource inventory/원가, 미정리 리소스 승인·삭제/보존·복구 가능성 | 인프라·운영 Owner 및 Gate |

**주의:** `replicaCount:0`는 Warm Standby가 이미 운영 중이라는 뜻이 아니다. WAF Count 또는 Worker Off는 Writing/Provider Fencing이 아니다. 단순 WSS Upgrade 101은 idle 유지/재연결 PASS가 아니다. G6의 RTO/RPO는 사전 서식에 임의 수치를 미리 채우지 않는다. Drill 실측 기록은 승인 후 별도 Evidence로 작성한다.

**2026-10-30 최초 체크:** G4 최종 판정·G5 DRI/GO·실제 승인 시간/비용·계측 기준·운영 Secret·DB Promote/Fencing은 미입수. template에는 모든 증거를 PENDING으로 두었으며 **G5 HOLD를 전제로 준비 중**이다. 다른 담당자에게 이미 요청한 주희/진욱 검토를 대체하거나 재촉하지 않는다.

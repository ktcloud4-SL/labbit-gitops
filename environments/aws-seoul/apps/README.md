# AWS Seoul application placement

Backend/Web Deployment는 `labbit.io/node-role: service`인 노드에서 실행한다.
Migration Job도 이미 같은 selector를 사용한다. `common-app`은 `nodeSelector`,
`affinity`, `tolerations`를 Pod spec에 전달하며, 공통 기본값은 비어 있어 Local
배치를 변경하지 않는다. 이 변경은 실행 역할 분리나 replica 증설이 아니다.

## 반영 전 확인

- Service 역할 노드가 Ready이고 labels·Pod slots·requests 여유가 있는지 확인.
- Service 노드그룹은 현재 Spot이므로 중단·용량 부족 위험을 별도로 고려.
- 실제 앱 Application이 참조하는 revision 및 자동/수동 sync 상태 확인.
  해당 revision을 추적하는 자동 sync Application이면 merge가 rollout을 유발할 수 있다.
- Deployment Pod template 변경이므로 기존 Pod는 재생성됨. 단일 replica의
  무중단, WebSocket 세션 연속성, HA는 이 설정만으로 보장하지 않음.
- 기본 RollingUpdate의 추가 Pod와 Istio sidecar/CSI 조건을 포함해 capacity 확인.
- 배포 후 Backend/Web 실제 node role, Ready, API/HTTPS/WSS 및 metrics Target 확인.

`nodeSelector`는 앱의 목적지를 제한할 뿐 Service 노드를 독점 예약하지 않는다.
CoreDNS·EBS CSI·DaemonSet·Argo CD의 배치나 taint는 변경하지 않는다.
관측 스택 추가 전에는 전 노드 node-exporter DaemonSet까지 포함해 별도 용량 검증 필요.
관측성/Grafana 배포·Application 등록은 이 변경에 포함하지 않는다.

Istiod/Gateway의 Platform 배치는 `labbit-infra`의
`runbooks/aws-seoul-workload-placement.md`에서 별도로 관리한다.
두 저장소의 변경은 각각 리뷰·승인 후 적용하며 merge만으로 전체 반영됐다고 판단하지 않는다.

## 오프라인 검증

저장소 루트에서 별도 Python 가상환경에
`charts/common-app/tests/requirements.txt`를 설치한 뒤 실행:

```bash
python -m unittest discover -s charts/common-app/tests -v
```

Helm 3 필요. 기본/AWS/Local 렌더링, scheduling 전달, 기존 manifest 보존 및 lint를
검사한다. Kubernetes/AWS에는 접속하지 않으며 runtime 배치를 입증하지 않는다.

2026-10-26 로컬 검증: unittest 6개 통과. 별도로 변경 전 main 차트와 기본값·Local
Backend/Web·AWS Backend/Web 렌더링 5개를 비교해 Local/기본 출력은 동일하고 AWS는
Deployment의 role selector만 달라짐을 확인. 실제 sync/재배치·Spot 중단·장기 연결
종료·관측 스택 수용 가능성은 이 검증으로 입증하지 않는다.

## 복구

승인된 이전 Git revision/values로 되돌려 sync한다. selector 제거도 rollout을
유발하며 기존 Pod가 원래 노드로 돌아간다는 보장은 없다. drain/delete로 강제 이동하지 않는다.

# LBT-154 · AWS Secret 비인가 ServiceAccount 시험

이 디렉터리는 **수동·일회성 시험**이다. `bootstrap/root-app.yaml`의 Application 경로에 연결하지 않는다. G3/G4 AWS 앱 배포의 `labbit/backend` Secret 정상 주입이 확인된 뒤, 담당자가 시험 시간과 cleanup을 합의하고 실행한다. Git에는 DSN 원문이나 Secret 값을 기록하지 않는다.

## 시험 대상과 전제

- 허용 경로: `labbit/backend` Pod Identity → `labbit/seoul/rds-dsn` → `labbit-db-secret-provider` → `/var/secrets/labbit/db-dsn`.
- 거부 경로: 같은 SecretProviderClass를 사용하되 기존 `labbit/web` ServiceAccount로 띄운 **새 시험 Pod**. `web`에는 해당 Pod Identity association이 없어야 한다. 기존 Web Deployment는 변경하지 않는다.
- 시험 Pod는 Secret을 읽거나 출력하는 명령을 실행하지 않는다. 의도치 않게 mount가 성공해도 `sleep`만 실행한다.
- `labbit` Namespace의 PSA가 Restricted이면 이 Pod도 그 조건으로 Admission되어야 한다. Admission 실패, 이미지 Pull 실패, 노드/CSI/DNS timeout은 IAM 거부 증거가 아니다.

먼저 AWS 계정·리전, Backend/Web 실제 ServiceAccount, `labbit-db-secret-provider`의 `provider=aws`/`usePodIdentity=true`, Pod Identity association 목록, Backend Secret 파일의 `test -s` **종료 코드만** 확인한다. 이전 허용 경로 결과와 남은 범위는 [LBT-154](https://samsunglions.atlassian.net/browse/LBT-154)에 기록돼 있다. Secret 값은 조회하지 않는다.

## 실행과 판정

`kubectl`은 EKS API에 닿는 기존 VPC 내부 경로에서 실행한다. 저장소 루트 기준:

```bash
kubectl -n labbit get serviceaccount backend web
kubectl -n labbit get secretproviderclass labbit-db-secret-provider
aws eks list-pod-identity-associations --region ap-northeast-2 \
  --cluster-name labbit-seoul-cluster --namespace labbit --output table
kubectl apply -f platform/03-security/aws/secret-deny/pod.yaml
kubectl -n labbit get pod lbt154-secret-deny-web -o wide
kubectl -n labbit describe pod lbt154-secret-deny-web
```

성공 판정은 **동시에** 다음을 확인했을 때만 한다: `backend`의 정상 파일 mount 성공, `web` association 부재, 시험 Pod의 CSI mount가 인증/권한 문제로 실패. `describe`의 Event 원문은 공개 Evidence에 붙이지 말고 오류 종류·시각·Pod 상태만 요약한다. 시험 Pod가 `Running`으로 진입하면 비인가 mount가 성공한 것이므로 거부 시험 실패로 기록하고 즉시 조사한다. `Pending`만으로는 통과가 아니다. 네트워크 timeout, ServiceAccount/SPC 부재, 이미지 Pull 실패 등은 미검증으로 기록한다.

시험 후 **이 이름의 Pod만** 삭제하고 부재를 확인한다:

```bash
kubectl -n labbit delete pod lbt154-secret-deny-web --ignore-not-found
kubectl -n labbit get pod lbt154-secret-deny-web
```

이 시험은 LBT-154의 비인가 Secret 접근 한 항목이다. Git/Application Log/Trace 원문 비노출은 실제 배포된 수집 경로에서 별도로 검증한다. Trace exporter가 `none`이면 Trace 비노출은 미검증으로 남긴다.

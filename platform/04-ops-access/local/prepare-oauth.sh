#!/usr/bin/env bash
# OAuth 값은 화면, 명령 인자, 셸 기록, 임시 파일에 남기지 않는다.
set -euo pipefail
set +x
umask 077

if ! command -v kubectl >/dev/null 2>&1; then
  printf 'kubectl을 찾을 수 없습니다. Local 관리자 노드에서 실행하세요.\n' >&2
  exit 1
fi
if kubectl -n tailscale get secret operator-oauth >/dev/null 2>&1; then
  printf 'operator-oauth Secret이 이미 있습니다. 기존 값을 덮어쓰지 않습니다.\n' >&2
  exit 1
fi

trap 'unset local_oauth_id local_oauth_secret' EXIT
IFS= read -r -s -p 'Local Operator OAuth Client ID 입력: ' local_oauth_id
printf '\n'
IFS= read -r -s -p 'Local Operator OAuth Client Secret 입력: ' local_oauth_secret
printf '\n'
if [[ -z "$local_oauth_id" || -z "$local_oauth_secret" ]]; then
  printf '빈 값은 저장하지 않습니다.\n' >&2
  exit 1
fi

kubectl create namespace tailscale --dry-run=client -o yaml | kubectl apply -f -
kubectl -n tailscale create secret generic operator-oauth \
  --from-file=client_id=<(printf '%s' "$local_oauth_id") \
  --from-file=client_secret=<(printf '%s' "$local_oauth_secret")
unset local_oauth_id local_oauth_secret
printf 'Local tailscale/operator-oauth Secret 저장 완료. 비밀값은 출력하지 않았습니다.\n'

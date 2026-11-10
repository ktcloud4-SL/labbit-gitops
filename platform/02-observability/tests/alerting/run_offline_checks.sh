#!/usr/bin/env bash
# LBT-200 offline checks: helm render -> amtool / promtool in network-less containers.
# No cluster, AWS or Slack access. Dummy webhook files are never created; amtool does not read them.
# Usage: LABBIT_KPS_CHART=<untarred kube-prometheus-stack 91.8.0 dir> run_offline_checks.sh [workdir]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
CHART="${LABBIT_KPS_CHART:?set LABBIT_KPS_CHART to the untarred 91.8.0 chart}"
WORK="${1:-$(mktemp -d)}"
AM_IMAGE="prom/alertmanager:v0.34.1"   # chart 91.8.0 alertmanager image tag
PROM_IMAGE="prom/prometheus:v3.15.0"   # chart 91.8.0 prometheus image tag
PY="${PYTHON:-python3}"
fail=0

for env in seoul osaka; do
  out="$WORK/$env"; mkdir -p "$out"
  helm template kube-prometheus-stack "$CHART" --namespace observability --kube-version 1.36.0 \
    -f "$ROOT/platform/02-observability/alerting/alertmanager-values.yaml" \
    -f "$ROOT/platform/02-observability/alerting/labbit-alerts-values.yaml" \
    -f "$ROOT/environments/aws-$env/platform/kube-prometheus-stack-values.yaml" > "$out/render.yaml"
  "$PY" - "$out" <<'PYEOF'
import base64, pathlib, sys, yaml
out = pathlib.Path(sys.argv[1])
docs = [d for d in yaml.safe_load_all((out / "render.yaml").read_text()) if d]
sec = next(d for d in docs if d["kind"] == "Secret" and d["metadata"]["name"] == "alertmanager-kube-prometheus-stack-alertmanager")
for k, v in sec["data"].items():
    (out / k).write_bytes(base64.b64decode(v))
rules = [d for d in docs if d["kind"] == "PrometheusRule"]
lab = next(d for d in rules if d["metadata"]["name"] == "kube-prometheus-stack-labbit-alerts")
(out / "labbit-alerts.rules.yaml").write_text(yaml.safe_dump({"groups": lab["spec"]["groups"]}, sort_keys=False))
(out / "all.rules.yaml").write_text(yaml.safe_dump({"groups": [g for r in rules for g in r["spec"]["groups"]]}, sort_keys=False))
PYEOF
  cp "$ROOT"/platform/02-observability/tests/alerting/labbit-alerts-$env.promtest.yaml "$out/"
  cp "$ROOT"/platform/02-observability/tests/alerting/labbit-observability.promtest.yaml "$out/"
  am() { docker run --rm --network none -v "$out:/etc/alertmanager/config:ro" --entrypoint amtool "$AM_IMAGE" "$@"; }
  prom() { docker run --rm --network none -v "$out:/w:ro" -w /w --entrypoint promtool "$PROM_IMAGE" "$@"; }

  echo "== [$env] amtool check-config";  am check-config /etc/alertmanager/config/alertmanager.yaml || fail=1
  echo "== [$env] amtool routes"
  while read -r exp labels; do
    got=$(am config routes test --config.file=/etc/alertmanager/config/alertmanager.yaml $labels | tail -1)
    if [ "$got" = "$exp" ]; then echo "PASS $labels -> $got"; else echo "FAIL $labels -> $got (expected $exp)"; fail=1; fi
  done <<ROUTES
slack-critical alertname=BackendNotReady severity=critical namespace=labbit region=$env
slack-warning alertname=BackendMetricsTargetDown severity=warning namespace=labbit region=$env
slack-warning alertname=WorkerOperationStuck severity=warning namespace=labbit region=$env
null alertname=Watchdog severity=none
null alertname=InfoInhibitor severity=none
slack-warning alertname=LokiChunkFlushFailing severity=warning namespace=observability region=$env
null alertname=CPUThrottlingHigh severity=info namespace=labbit
slack-warning alertname=UnlabelledAlert
ROUTES
  echo "== [$env] promtool check rules (labbit-alerts + all rendered rules)"
  prom check rules labbit-alerts.rules.yaml || fail=1
  # Chart default groups intentionally repeat some recording rules (kube-apiserver-availability.rules):
  # syntax/PromQL check only for the whole rendered bundle.
  prom check rules --lint=none all.rules.yaml || fail=1
  echo "== [$env] promtool test rules"
  prom test rules "labbit-alerts-$env.promtest.yaml" labbit-observability.promtest.yaml || fail=1
done

echo "== secret pattern scan (diff vs origin/main incl. untracked files + rendered output)"
PATTERN='hooks\.slack\.com|https://hooks\.|xox[abpr]-|T[0-9A-Z]{8,}/B[0-9A-Z]{8,}'
changed=$( { git -C "$ROOT" diff --name-only origin/main; git -C "$ROOT" ls-files --others --exclude-standard; } | sort -u)
if git -C "$ROOT" diff origin/main | grep -E -i "$PATTERN" || (cd "$ROOT" && echo "$changed" | xargs grep -E -i -l "$PATTERN" 2>/dev/null | grep -v 'run_offline_checks.sh'); then
  fail=1; echo "FAIL webhook/token pattern found"
else
  echo "PASS no webhook/token pattern in diff ($(echo "$changed" | wc -l | tr -d ' ') changed files)"
fi
if grep -R -E -i 'hooks\.slack\.com|xox[abpr]-' "$WORK" ; then fail=1; echo FAIL; else echo "PASS no webhook/token pattern in render"; fi
exit $fail

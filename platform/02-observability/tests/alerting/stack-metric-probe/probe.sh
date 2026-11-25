#!/usr/bin/env bash
# LBT-200/202 offline metric-name probe. Runs the pinned Loki/Tempo/Alloy images with --network none,
# storage/export targets pointing at an unreachable local port (dummy creds, no AWS), sends 10 log lines
# and 10 spans, then saves each /metrics. Read through a curl container sharing the target network namespace.
set -u
D="$(cd "$(dirname "$0")" && pwd)"; O="${1:?usage: probe.sh <output-dir>}"; mkdir -p "$O"
docker rm -f lbt202-loki lbt202-tempo lbt202-alloy >/dev/null 2>&1
docker run -d --name lbt202-loki --network none -v "$D/loki:/etc/probe:ro" grafana/loki:3.7.8 -config.file=/etc/probe/config.yaml >/dev/null
docker run -d --name lbt202-tempo --network none -v "$D/tempo:/etc/probe:ro" grafana/tempo:3.1.0 -config.file=/etc/probe/tempo.yaml >/dev/null
docker run -d --name lbt202-alloy --network none -v "$D/alloy:/etc/probe:ro" grafana/alloy:v1.20.0 run /etc/probe/config.alloy --server.http.listen-addr=0.0.0.0:12345 --storage.path=/tmp/alloy >/dev/null
c(){ docker run --rm --network "container:$1" curlimages/curl:8.11.1 -s -m 5 "${@:2}"; }
now=$(date +%s)000000000
for i in 1 2 3 4 5 6 7 8 9 10; do
  c lbt202-loki -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -X POST http://127.0.0.1:3100/loki/api/v1/push \
    -d "{\"streams\":[{\"stream\":{\"service\":\"probe\"},\"values\":[[\"$(date +%s)000000000\",\"probe line $i\"]]}]}" | sed 's/^/loki push /'
  c lbt202-alloy -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -X POST http://127.0.0.1:3500/loki/api/v1/push \
    -d "{\"streams\":[{\"stream\":{\"service\":\"probe\"},\"values\":[[\"$(date +%s)000000000\",\"probe line $i\"]]}]}" | sed 's/^/alloy log push /'
  span="{\"resourceSpans\":[{\"resource\":{\"attributes\":[{\"key\":\"service.name\",\"value\":{\"stringValue\":\"probe\"}}]},\"scopeSpans\":[{\"spans\":[{\"traceId\":\"$(openssl rand -hex 16)\",\"spanId\":\"$(openssl rand -hex 8)\",\"name\":\"probe\",\"kind\":1,\"startTimeUnixNano\":\"$(date +%s)000000000\",\"endTimeUnixNano\":\"$(date +%s)500000000\"}]}]}]}"
  c lbt202-tempo -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -X POST http://127.0.0.1:4318/v1/traces -d "$span" | sed 's/^/tempo span /'
  c lbt202-alloy -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -X POST http://127.0.0.1:4318/v1/traces -d "$span" | sed 's/^/alloy span /'
  sleep 15
done
c lbt202-loki http://127.0.0.1:3100/metrics > "$O/loki.metrics"
c lbt202-tempo http://127.0.0.1:3200/metrics > "$O/tempo.metrics"
c lbt202-alloy http://127.0.0.1:12345/metrics > "$O/alloy.metrics"
for n in loki tempo alloy; do docker logs --tail 15 lbt202-$n > "$O/$n.log" 2>&1; done
docker rm -f lbt202-loki lbt202-tempo lbt202-alloy >/dev/null
wc -l "$O"/*.metrics

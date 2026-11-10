"""Build the Seoul "Labbit / Observability Health" Grafana dashboard (LBT-203).

Merges the live operating panels of the former LBT-60 DR overview draft (node/Pod state,
Pod -> Node placement, per-node slots/CPU/memory, alert timeline) with observability-stack
health (Alert delivery, scrape targets, Loki/Tempo/Alloy, PVC usage).

Run-specific DR snapshots (regional Canvas, RTO/RPO text, RUN_ID records) are NOT included:
they describe a torn-down 2026-11-06 environment and would read as current state.

Principle kept from the DR draft: missing data is unknown, not zero. A panel only shows 0 when
Prometheus itself is answering (`or on() (0 * count(up))`), never by inventing a value.

Usage (from the repository root):
  python3 environments/aws-seoul/observability-dashboards/build_observability_health.py \
    --output environments/aws-seoul/observability-dashboards/labbit-observability-health.json
"""
import argparse
import json
from pathlib import Path

PROM = {"type": "prometheus", "uid": "prometheus"}
UID = "labbit-observability-health"
OBS = 'namespace="observability"'
# 0 only when Prometheus answers; empty Prometheus stays "미수집".
ZERO_IF_UP = " or on() (0 * count(up))"
NODE_IP = '"$1.$2.$3.$4", "{label}", "ip-([0-9]+)-([0-9]+)-([0-9]+)-([0-9]+).*"'
ROLE = "label_labbit_io_node_role"
ZONE = "label_topology_kubernetes_io_zone"
REGION = "label_topology_kubernetes_io_region"
ITYPE = "label_node_kubernetes_io_instance_type"
CAPACITY = "label_eks_amazonaws_com_capacity_type"
# kube-state-metrics 2.x only exposes kube_node_labels when a label allowlist covers nodes.
# Fall back to kube_node_info (always present) so placement rows never vanish; the
# role/zone columns are simply empty without the allowlist.
NODE_META = (f"max by (node, {ROLE}, {ZONE}, {REGION}, {ITYPE}, {CAPACITY}) "
             f"(kube_node_labels or on(node) kube_node_info)")


def target(expr, ref="A", legend="", instant=False, fmt=None):
    t = {"refId": ref, "expr": expr, "legendFormat": legend,
         "instant": instant, "range": not instant, "editorMode": "code"}
    if fmt:
        t["format"] = fmt
    return t


class Board:
    def __init__(self):
        self.panels, self.next_id, self.y = [], 1, 0

    def add(self, kind, title, x, w, h, **extra):
        p = {"id": self.next_id, "type": kind, "title": title,
             "gridPos": {"x": x, "y": self.y, "w": w, "h": h}}
        if kind not in ("row", "text"):
            p["datasource"] = PROM
        p.update(extra)
        self.next_id += 1
        self.panels.append(p)
        return p

    def row(self, title):
        self.add("row", title, 0, 24, 1, collapsed=False, panels=[])
        self.y += 1

    def advance(self, h):
        self.y += h


def stat(board, title, expr, x, w=4, unit="short", description="", decimals=0, thresholds=None):
    defaults = {"unit": unit, "decimals": decimals, "noValue": "미수집"}
    if thresholds:
        defaults.update({"color": {"mode": "thresholds"},
                         "thresholds": {"mode": "absolute", "steps": thresholds}})
    return board.add("stat", title, x, w, 4, description=description,
                     targets=[target(expr, instant=True)],
                     fieldConfig={"defaults": defaults, "overrides": []},
                     options={"reduceOptions": {"calcs": ["lastNotNull"], "values": False},
                              "graphMode": "none", "colorMode": "value" if thresholds else "none",
                              "textMode": "value"})


def timeseries(board, title, targets, x, w, h=7, unit="short", description=""):
    return board.add("timeseries", title, x, w, h, description=description, targets=targets,
                     fieldConfig={"defaults": {"unit": unit, "noValue": "미수집",
                                               "custom": {"spanNulls": False, "insertNulls": 90000}},
                                  "overrides": []},
                     options={"legend": {"displayMode": "list", "placement": "bottom"},
                              "tooltip": {"mode": "multi"}})


def bargauge(board, title, expr, legend, x, w, h=7, unit="percent", maximum=100, description="", node_label=None):
    if node_label:
        expr = f'label_replace({expr}, "{node_label}", {NODE_IP.format(label=node_label)})'
    defaults = {"unit": unit, "min": 0, "decimals": 1 if unit == "percent" else 0, "noValue": "미수집",
                "color": {"mode": "thresholds"},
                "thresholds": {"mode": "absolute", "steps": [
                    {"color": "#0080BC", "value": None}, {"color": "orange", "value": 80}, {"color": "red", "value": 95}]}}
    if maximum is not None:
        defaults["max"] = maximum
    return board.add("bargauge", title, x, w, h, description=description,
                     targets=[target(expr, legend=legend, instant=True)],
                     fieldConfig={"defaults": defaults, "overrides": []},
                     options={"orientation": "horizontal", "displayMode": "basic", "showUnfilled": True,
                              "reduceOptions": {"calcs": ["lastNotNull"], "values": False}})


def table(board, title, expr, keep, renames, x, w, h, description=""):
    return board.add("table", title, x, w, h, description=description,
                     targets=[target(expr, instant=True, fmt="table")],
                     fieldConfig={"defaults": {"noValue": "미수집"}, "overrides": []},
                     transformations=[
                         {"id": "labelsToFields", "options": {"mode": "columns"}},
                         {"id": "merge", "options": {}},
                         {"id": "organize", "options": {
                             "includeByName": {k: True for k in keep},
                             "indexByName": {k: i for i, k in enumerate(keep)},
                             "renameByName": renames}}],
                     options={"showHeader": True, "cellHeight": "sm",
                              "sortBy": [{"displayName": renames.get(keep[0], keep[0]), "desc": False}]})


RUNNING = 'and on(namespace,pod) (kube_pod_status_phase{phase=~"Running|Pending"} == 1)'


def lr(expr, dst, src, regex="(.+)", replacement="$1"):
    return f'label_replace({expr}, "{dst}", "{replacement}", "{src}", "{regex}")'


def placement_graph(board, x, w, h):
    """Node Graph: AZ -> node -> Pod, built from kube-state-metrics in Prometheus.

    Five instant table queries become two frames: nodes (A|B|C merged) and edges (D|E merged).
    Node ids: "zone:<zone>", "<node name>", "<namespace>/<pod>". Edge id: "<source>-><target>".
    """
    pods = f'(kube_pod_info{{namespace=~"$namespace",node!=""}} {RUNNING})'
    az_nodes = lr(lr(lr(f"count by ({ZONE}) ({NODE_META})", "id", ZONE, "(.*)", "zone:$1"),
                     "title", ZONE), "title", ZONE, "^$", "zone 미확인")
    slots = (f'(100 * count by(node) (kube_pod_info{{node!=""}} {RUNNING}) '
             f'/ on(node) kube_node_status_allocatable{{resource="pods"}}) '
             f'* on(node) group_left({ROLE}) {NODE_META}')
    titled = lr(lr(lr(slots, "id", "node"), "title", "node"), "title", "node",
                "ip-([0-9]+)-([0-9]+)-([0-9]+)-([0-9]+).*", "$1.$2.$3.$4")  # full name if not ip-*
    k8s_nodes = lr(titled, "subtitle", ROLE)
    pod_nodes = lr(lr(f'label_join({pods}, "id", "/", "namespace", "pod")', "title", "pod"), "subtitle", "namespace")
    az_edges = (f'label_join({lr(lr(NODE_META, "source", ZONE, "(.*)", "zone:$1"), "target", "node")}, '
                f'"id", "->", "source", "target")')
    pod_edges = (f'label_join({lr(f"label_join({pods}, \"target\", \"/\", \"namespace\", \"pod\")", "source", "node")}, '
                 f'"id", "->", "source", "target")')
    targets = [target(e, ref, instant=True, fmt="table") for ref, e in
               [("A", az_nodes), ("B", k8s_nodes), ("C", pod_nodes), ("D", az_edges), ("E", pod_edges)]]
    # Node Graph matches stat fields by their real name. Organize "rename" only sets a display
    # name, so the fields are created with calculateField per query, before the frames are merged
    # (a merged frame no longer carries a refId to filter on).
    def stat_field(source, alias, ref):
        return {"id": "calculateField", "filter": {"id": "byRefId", "options": ref},
                "options": {"mode": "reduceRow", "reduce": {"include": [source], "reducer": "lastNotNull"},
                            "alias": alias, "replaceFields": False}}

    keep = ["id", "title", "subtitle", "mainstat", "secondarystat", "source", "target"]
    return board.add("nodeGraph", "배치 그림 · AZ → 노드 → Pod", x, w, h, targets=targets,
                     description="원: AZ(노드 수) / 노드(Pod 슬롯 사용률 %, 역할) / Pod(namespace). "
                                 "위 'Pod 배치 namespace'로 Pod를 걸러 보세요. 정확한 값은 아래 표를 봅니다.",
                     transformations=[
                         stat_field("Value #A", "secondarystat", "A"),
                         stat_field("Value #B", "mainstat", "B"),
                         {"id": "merge", "options": {}, "filter": {"id": "byRefId", "options": "/^(A|B|C)$/"}},
                         {"id": "merge", "options": {}, "filter": {"id": "byRefId", "options": "/^(D|E)$/"}},
                         {"id": "organize", "options": {"includeByName": {k: True for k in keep}}}],
                     # Node Graph ignores field units/decimals and prints "<value, 2 decimals> <unit text>".
                     # Values stay numeric so empty stats (Pods) print nothing instead of "undefined".
                     options={"nodes": {"mainStatUnit": "%", "secondaryStatUnit": "노드"}, "edges": {},
                              "layoutAlgorithm": "force", "zoomMode": "cooperative"})


def build():
    b = Board()

    # --- 1. 상태 요약 -------------------------------------------------------------------
    b.row("상태 요약 · Seoul")
    stat(b, "Ready nodes", 'sum(kube_node_status_condition{condition="Ready",status="true"})', 0)
    stat(b, "Backend 설정", 'kube_deployment_spec_replicas{namespace="labbit",deployment="backend"}', 4,
         description="desired replica 설정값. 0이면 의도한 중지일 수 있으므로 장애로 판단하기 전에 배포 상태를 확인합니다.")
    stat(b, "Backend Ready", 'kube_deployment_status_replicas_available{namespace="labbit",deployment="backend"}', 8)
    stat(b, "Web Ready", 'kube_deployment_status_replicas_available{namespace="labbit",deployment="web"}', 12)
    stat(b, "수집 대상 DOWN", "count(up == 0)" + ZERO_IF_UP, 16,
         description="up == 0 인 scrape target 수. 아래 '관측 스택' 행에서 job별로 확인합니다.",
         thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}])
    stat(b, "발생 중 경보", 'count(ALERTS{alertstate="firing",alertname!~"Watchdog|InfoInhibitor"})' + ZERO_IF_UP, 20,
         description="Watchdog/InfoInhibitor 제외. Slack으로 실제 전달됐는지는 '알림 전달' 행에서 봅니다.",
         thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}])
    b.advance(4)

    # --- 2. 알림 전달 -------------------------------------------------------------------
    b.row("알림 전달 · Prometheus → Alertmanager → Slack")
    b.add("state-timeline", "경보 발생 구간", 0, 12, 7,
          targets=[target('ALERTS{alertstate="firing",alertname!~"Watchdog|InfoInhibitor"}',
                          legend="{{alertname}} / {{severity}} / {{namespace}}")],
          fieldConfig={"defaults": {"noValue": "경보 없음 / 수집 상태 확인",
                                    "color": {"mode": "fixed", "fixedColor": "orange"}}, "overrides": []},
          options={"mergeValues": True, "showValue": "never", "rowHeight": 0.8,
                   "legend": {"showLegend": False}})
    timeseries(b, "Alertmanager 전송 결과 (integration별)", [
        target('sum by (integration) (increase(alertmanager_notifications_total{integration=~"slack|webhook"}[$__rate_interval]))', "A", "전송 {{integration}}"),
        target('sum by (integration) (increase(alertmanager_notifications_failed_total{integration=~"slack|webhook"}[$__rate_interval]))', "B", "실패 {{integration}}"),
    ], 12, 8, description="slack(LBT-200)·webhook(LBT-201 heartbeat 예정) 전송 시도와 실패. 실패가 계속되면 webhook Secret(CSI 마운트)과 Slack 쪽 상태를 확인합니다.")
    stat(b, "Watchdog (파이프라인 heartbeat)", 'count(ALERTS{alertname="Watchdog",alertstate="firing"})', 20,
         description="Prometheus가 Rule을 평가하고 있으면 1입니다. 외부 heartbeat 감시는 LBT-201에서 붙입니다. 이 패널은 Grafana·Prometheus가 살아 있어야 보입니다.",
         thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}])
    b.panels[-1]["gridPos"]["h"] = 7
    b.advance(7)

    # --- 3. Pod 배치 --------------------------------------------------------------------
    b.row("Pod 배치 · 노드")
    placement_graph(b, 0, 24, 14)
    b.advance(14)
    pod_table = (f'label_replace(kube_pod_info{{namespace=~"$namespace",node!=""}} '
                 f'* on(node) group_left({ROLE}, {ZONE}) {NODE_META}, '
                 f'"node", {NODE_IP.format(label="node")})')
    table(b, "Pod → Node 배치 (실시간)", pod_table,
          ["namespace", "pod", "node", ROLE, ZONE, "created_by_kind"],
          {ROLE: "node-role", ZONE: "zone", "created_by_kind": "owner"}, 0, 14, 11,
          description="kube_pod_info + 노드 라벨. node-role/zone은 kube-state-metrics metricLabelsAllowlist(nodes)가 있어야 채워지고, 없으면 빈 칸으로 표시됩니다.")
    node_table = (f'{NODE_META} * on(node) group_left() '
                  f'(kube_node_status_condition{{condition="Ready",status="true"}})')
    table(b, "노드 목록 (Ready = 1)", node_table,
          ["node", ROLE, ZONE, REGION, ITYPE, CAPACITY, "Value"],
          {ROLE: "node-role", ZONE: "zone", REGION: "region", ITYPE: "instance", CAPACITY: "capacity", "Value": "Ready"},
          14, 10, 11, description="Seoul 클러스터 노드만 보입니다. Osaka는 수집 경로가 없습니다(LBT-204).")
    b.advance(11)
    running = 'and on(namespace,pod) (kube_pod_status_phase{phase=~"Running|Pending"} == 1)'
    bargauge(b, "노드별 Pod 슬롯 사용률",
             f'100 * count by(node) (kube_pod_info{{node!=""}} {running}) / on(node) kube_node_status_allocatable{{resource="pods"}}',
             "{{node}}", 0, 6, node_label="node",
             description="Running/Pending Pod 수 / 노드 allocatable pods. 종료된 Job은 제외합니다.")
    bargauge(b, "node-role별 Pod 수",
             f'count by({ROLE}) ((kube_pod_info{{node!=""}} {running}) * on(node) group_left({ROLE}) {NODE_META})',
             "{{" + ROLE + "}}", 6, 6, unit="short", maximum=None,
             description="노드 라벨 labbit.io/node-role 기준. allowlist가 없으면 이름 없는 막대 하나로 묶입니다.")
    bargauge(b, "노드별 CPU",
             '(100 * (1 - avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])))) * on(instance) group_left(nodename) node_uname_info',
             "{{nodename}}", 12, 6, node_label="nodename")
    bargauge(b, "노드별 메모리",
             '(100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * on(instance) group_left(nodename) node_uname_info',
             "{{nodename}}", 18, 6, node_label="nodename")
    b.advance(7)
    b.add("state-timeline", "Backend·Web Ready replicas", 0, 16, 6,
          targets=[target('max by (deployment) (kube_deployment_status_replicas_available{namespace="labbit",deployment=~"backend|web"})',
                          legend="{{deployment}}")],
          fieldConfig={"defaults": {"noValue": "미수집", "decimals": 0, "color": {"mode": "thresholds"},
                                    "thresholds": {"mode": "absolute", "steps": [
                                        {"color": "#57686F", "value": None}, {"color": "#0080BC", "value": 1}]}},
                       "overrides": []},
          options={"mergeValues": True, "showValue": "always", "rowHeight": 0.8,
                   "legend": {"displayMode": "list", "placement": "bottom"}})
    b.add("text", "Osaka / 수집 상태", 16, 8, 6,
          options={"mode": "markdown", "content":
                   "### 미연결\n\nOsaka에는 아직 Prometheus 수집 경로가 없습니다. 이 화면의 값은 **모두 Seoul**입니다.\n\n"
                   "Failover 때 Osaka 관측을 어떻게 올릴지는 [LBT-204](https://samsunglions.atlassian.net/browse/LBT-204)에서 정합니다. "
                   "Seoul 값을 Osaka 상태로 해석하지 마세요."})
    b.advance(6)

    # --- 4. 관측 스택 -------------------------------------------------------------------
    b.row("관측 스택 · Prometheus / Loki / Tempo / Alloy")
    bargauge(b, "job별 수집 대상 UP 비율", "100 * sum by (job) (up) / count by (job) (up)", "{{job}}", 0, 8, h=8,
             description="100%가 아니면 해당 job 일부 target이 내려가 있습니다.")
    b.panels[-1]["fieldConfig"]["defaults"]["thresholds"]["steps"] = [
        {"color": "red", "value": None}, {"color": "orange", "value": 50}, {"color": "green", "value": 100}]
    timeseries(b, "Prometheus 수집·Rule 평가", [
        target("sum(rate(prometheus_tsdb_head_samples_appended_total[$__rate_interval]))", "A", "samples/s 수집"),
        target("sum(increase(prometheus_rule_evaluation_failures_total[$__rate_interval]))", "B", "Rule 평가 실패"),
    ], 8, 8, h=8)
    bargauge(b, "PVC 사용률 (observability)",
             f'100 * kubelet_volume_stats_used_bytes{{{OBS}}} / kubelet_volume_stats_capacity_bytes{{{OBS}}}',
             "{{persistentvolumeclaim}}", 16, 8, h=8, description="Prometheus 10Gi, Loki/Tempo 5Gi, Grafana 2Gi, Alertmanager 1Gi(gp3).")
    b.advance(8)
    timeseries(b, "Loki 수신·저장", [
        target(f"sum(rate(loki_distributor_lines_received_total{{{OBS}}}[$__rate_interval]))", "A", "수신 lines/s"),
        target(f"sum(increase(loki_ingester_chunks_flush_failures_total{{{OBS}}}[$__rate_interval]))", "B", "S3 flush 실패"),
    ], 0, 8, description="flush 실패가 계속되면 LokiChunkFlushFailing이 울립니다.")
    timeseries(b, "Alloy → Loki 로그 전송", [
        target(f"sum(rate(loki_write_sent_entries_total{{{OBS}}}[$__rate_interval]))", "A", "전송 entries/s"),
        target(f"sum(increase(loki_write_batch_retries_total{{{OBS}}}[$__rate_interval]))", "B", "재시도"),
        target(f"sum by (reason) (increase(loki_write_dropped_entries_total{{{OBS}}}[$__rate_interval])) > 0", "C", "drop {{reason}}"),
    ], 8, 8, description="재시도만 늘고 전송이 0이면 AlloyLogDeliveryFailing, drop이 생기면 AlloyLogEntriesDropped가 울립니다.")
    timeseries(b, "Alloy → Tempo Trace 전송", [
        target(f'sum(rate(http_client_request_duration_seconds_count{{{OBS},component_id=~"otelcol\\\\.exporter\\\\..+"}}[$__rate_interval]))', "A", "export 요청/s"),
        target(f'sum(rate(http_client_request_duration_seconds_count{{{OBS},component_id=~"otelcol\\\\.exporter\\\\..+",error_type!=""}}[$__rate_interval]))', "B", "실패 요청/s"),
        target(f"sum(rate(tempo_receiver_accepted_spans{{{OBS}}}[$__rate_interval]))", "C", "Tempo 수신 spans/s"),
        target(f"sum(rate(tempo_receiver_refused_spans{{{OBS}}}[$__rate_interval]))", "D", "Tempo 거절 spans/s"),
    ], 16, 8)
    b.advance(7)
    bargauge(b, "Alloy component 상태",
             f"sum by (health_type) (alloy_component_controller_running_components{{{OBS}}})",
             "{{health_type}}", 0, 8, h=5, unit="short", maximum=None,
             description="healthy 외 값이 보이면 AlloyComponentUnhealthy를 확인합니다.")
    b.add("text", "이 대시보드로 볼 수 없는 것", 8, 16, 5, options={"mode": "markdown", "content":
          "- **Grafana·Prometheus가 함께 죽으면 이 화면도 보이지 않습니다.** 관측 스택 전체 장애는 외부 heartbeat(LBT-201)가 알려줍니다.\n"
          "- 빈 패널은 0이 아니라 **미수집**입니다. Backend를 의도적으로 0으로 내린 경우도 '미수집'으로 보입니다.\n"
          "- 애플리케이션 지표는 [Application Metrics](/d/labbit-application), RDS는 [RDS](/d/labbit-rds) 대시보드를 봅니다."})
    b.advance(5)

    return {
        "id": None, "uid": UID, "title": "Labbit / Observability Health",
        "description": "Seoul 관측 스택·알림 전달·Pod 배치 상태. 빈 값은 0이 아니라 미수집입니다. (LBT-203)",
        "tags": ["labbit", "observability", "LBT-203"], "schemaVersion": 39, "version": 1,
        "editable": False, "timezone": "Asia/Seoul", "refresh": "30s",
        "time": {"from": "now-6h", "to": "now"}, "timepicker": {},
        "templating": {"list": [{
            "name": "namespace", "label": "Pod 배치 namespace", "type": "query", "datasource": PROM,
            "definition": "label_values(kube_pod_info, namespace)",
            "query": {"query": "label_values(kube_pod_info, namespace)", "refId": "namespace"},
            "refresh": 1, "includeAll": True, "multi": True, "allValue": ".+",
            "current": {"selected": True, "text": ["All"], "value": ["$__all"]}, "sort": 1}]},
        "annotations": {"list": []},
        "links": [
            {"title": "Application Metrics", "type": "link", "url": "/d/labbit-application", "targetBlank": True},
            {"title": "RDS", "type": "link", "url": "/d/labbit-rds", "targetBlank": True},
            {"title": "Alert Runbook", "type": "link", "targetBlank": True,
             "url": "https://github.com/ktcloud4-SL/labbit-gitops/blob/main/platform/02-observability/alerting/RUNBOOK.md"}],
        "panels": b.panels,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    a.output.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n")
    print(a.output)


if __name__ == "__main__":
    main()

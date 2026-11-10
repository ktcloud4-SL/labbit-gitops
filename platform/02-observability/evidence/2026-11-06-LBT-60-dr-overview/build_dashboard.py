"""Build a Grafana DR board from explicit, non-secret observation inputs.

No cloud writes, notifications, assumed recovery times, or default zero RPO.
"""
import argparse
import json
from pathlib import Path

PROM = {"type": "prometheus", "uid": "prometheus"}
CW = {"type": "cloudwatch", "uid": "cloudwatch-seoul"}
SOURCE = "https://samsunglions.atlassian.net/wiki/spaces/SL/pages/57311259"


def panel(number, kind, title, x, y, w, h, **extra):
    return {"id": number, "type": kind, "title": title,
            "gridPos": {"x": x, "y": y, "w": w, "h": h}, **extra}


def text_element(name, text, x, y, w, h, size=15, color="text"):
    return {"name": name, "type": "text", "placement": {
        "left": x, "top": y, "width": w, "height": h},
        "constraint": {"horizontal": "left", "vertical": "top"},
        "config": {"text": {"fixed": text, "mode": "fixed"},
                   "align": "left", "valign": "middle", "size": size,
                   "color": {"fixed": color}}}


def rectangle(name, x, y, w, h):
    return {"name": name, "type": "rectangle", "placement": {
        "left": x, "top": y, "width": w, "height": h},
        "constraint": {"horizontal": "left", "vertical": "top"},
        "background": {"color": {"fixed": "transparent"}},
        "border": {"color": {"fixed": "#57686F"}, "width": 1}}


def target(expr, ref="A", legend="", instant=False):
    return {"refId": ref, "expr": expr, "legendFormat": legend,
            "instant": instant, "range": not instant, "editorMode": "code"}


def build(inventory, evidence):
    run_id = evidence["run_id"]
    measured = inventory["observed_at_utc"]
    elements = []
    for offset, region, label in [(20, "ap-northeast-2", "SEOUL"),
                                  (590, "ap-northeast-3", "OSAKA")]:
        data = inventory["regions"].get(region, {})
        db = data.get("db", [])
        db_name = db[0]["name"] if db else "DB: UNKNOWN"
        runtime = data.get("runtime")
        placement = "Pod 배치·Ready: 현재 조회 미확인"
        if runtime:
            workloads = runtime["workloads"]
            entries = []
            for name in ["backend", "web"]:
                item = workloads.get(name)
                if item is not None:
                    state = " (중지)" if item["desired"] == 0 else ""
                    entries.append(f'{name} {item["ready"]}/{item["desired"]}{state}')
            placement = " · ".join(entries)
        elements += [rectangle(label + " frame", offset, 10, 500, 280),
                     text_element(label, label + " / " + region, offset + 20, 24, 460, 32, 20),
                     text_element(label + " eks", "EKS  " + data.get("eks_status", "UNKNOWN"), offset + 20, 78, 450, 30),
                     text_element(label + " pods", placement, offset + 20, 118, 460, 28),
                     text_element(label + " db", "RDS  " + db_name, offset + 20, 164, 460, 30),
                     text_element(label + " sql", "Writer·WAL·복구 완료: 별도 증거 필요", offset + 20, 204, 460, 28),
                     text_element(label + " source", "AWS describe snapshot · " + measured, offset + 20, 252, 465, 24, 11)]
    elements += [text_element("replication direction", "→", 532, 165, 45, 34, 28),
                 text_element("replication limitation", "복제 설정 참조 / replay·Single Writer 증명 아님", 22, 308, 1050, 25, 12)]
    panels = [panel(1, "canvas", "리전별 배치 / AWS 스냅샷과 실시간 지표를 구분", 0, 0, 24, 11,
                    options={"inlineEditing": False, "panZoom": True, "zoomToContent": True,
                             "root": {"name": "Regions", "type": "frame", "elements": elements}},
                    fieldConfig={"defaults": {"noValue": "UNKNOWN"}, "overrides": []}, targets=[])]
    pending = evidence.get("measurements", {})
    for i, (key, label, desc) in enumerate([
        ("rto", "공식 RTO", "T_recovered − T_detect"),
        ("fault_duration", "전체 장애 소요", "T_recovered − T_fault"),
        ("rpo", "RPO", "Client COMMIT ACK ↔ 복구 DB 대조")]):
        value = pending.get(key, {})
        status = value.get("status", "NOT MEASURED")
        # Numeric values are displayed only as explicitly supplied owner evidence.
        seconds = value.get("seconds")
        if seconds is not None:
            if status != "OWNER_REPORTED" or not value.get("source"):
                raise ValueError("Numeric measurement needs OWNER_REPORTED status and source")
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not (0 <= seconds < float("inf")):
                raise ValueError("Invalid measurement duration")
            headline = str(seconds) + " s · OWNER REPORTED"
        else:
            headline = status
        body = f"### {headline}\n\n{desc}\n\n{value.get('note', '유효한 원본·시각·시계 오차 확인 전 수치 없음')}"
        if value.get("source"):
            body += "\n\n[원본 증거](" + value["source"] + ")"
        panels.append(panel(2 + i, "text", label, i * 8, 11, 8, 5,
                            options={"mode": "markdown", "content": body}))
    note = (f"**RUN_ID** `{run_id}` · **Discord 연동 보류**\n\n"
            "이번 회차는 수동 전환 절차 검증. 장애 주입·자동 감지/Alert 시험은 현재 팀 기록상 범위 밖. "
            "Fencing 시작을 T_detect로 대입하지 않음. 아래 Prometheus 경보는 인프라 경보이며 사용자 서비스의 복구 판정과 구분. "
            f"[팀 Timeline·판정 원본]({SOURCE})")
    panels.append(panel(5, "text", "이번 회차의 기록 범위", 0, 16, 24, 4,
                        options={"mode": "markdown", "content": note}))
    panels.append(panel(6, "stat", "Seoul / Ready nodes", 0, 20, 6, 4,
                        datasource=PROM, targets=[target('sum(kube_node_status_condition{condition="Ready",status="true"})', instant=True)],
                        fieldConfig={"defaults": {"noValue": "미수집", "decimals": 0}, "overrides": []},
                        options={"reduceOptions": {"calcs": ["lastNotNull"], "values": False}, "graphMode": "none", "colorMode": "none"}))
    panels.append(panel(7, "stat", "Seoul / Backend scrape", 6, 20, 6, 4,
                        datasource=PROM, targets=[target('up{namespace="labbit",job="backend-metrics"}', instant=True)],
                        description="빈 결과는 0이 아님. 정상 scale-to-zero와 수집 실패는 배포 상태와 대조.",
                        fieldConfig={"defaults": {"noValue": "대상 없음 / 미수집", "decimals": 0}, "overrides": []},
                        options={"reduceOptions": {"calcs": ["lastNotNull"], "values": False}, "graphMode": "none", "colorMode": "none"}))
    for number, x, title, phase in [(8, 12, "Seoul / Firing alerts", "firing"), (9, 18, "Seoul / Pending alerts", "pending")]:
        panels.append(panel(number, "stat", title, x, 20, 6, 4, datasource=PROM,
                            targets=[target(f'count(ALERTS{{alertstate="{phase}",alertname!~"Watchdog|InfoInhibitor"}})', instant=True)],
                            fieldConfig={"defaults": {"noValue": "시리즈 없음", "decimals": 0}, "overrides": []},
                            options={"reduceOptions": {"calcs": ["lastNotNull"], "values": False}, "graphMode": "none", "colorMode": "none"}))
    panels.append(panel(10, "state-timeline", "Seoul / Backend·Web Ready replicas", 0, 24, 12, 7,
                        datasource=PROM, targets=[target('kube_deployment_status_replicas_available{namespace="labbit",deployment=~"backend|web"}', legend="{{deployment}}")],
                        fieldConfig={"defaults": {"noValue": "미수집", "decimals": 0}, "overrides": []},
                        options={"mergeValues": True, "showValue": "always", "rowHeight": 0.8, "legend": {"displayMode": "list", "placement": "bottom"}}))
    panels.append(panel(11, "state-timeline", "Seoul / 경보 발생 구간", 12, 24, 12, 7,
                        datasource=PROM, targets=[target('ALERTS{alertstate="firing",alertname!~"Watchdog|InfoInhibitor"}', legend="{{alertname}} / {{severity}}")],
                        fieldConfig={"defaults": {"noValue": "경보 시리즈 없음 / 수집 상태 확인"}, "overrides": []},
                        options={"mergeValues": True, "showValue": "never", "rowHeight": 0.8}))
    panels.append(panel(12, "table", "Seoul / Pod → Node 배치 (실시간)", 0, 31, 12, 8,
                        datasource=PROM, targets=[{**target('kube_pod_info{namespace=~"labbit|observability|argocd|istio-system"}', instant=True), "format": "table"}],
                        fieldConfig={"defaults": {"noValue": "미수집"}, "overrides": []},
                        transformations=[{"id": "labelsToFields", "options": {"mode": "columns"}},
                                         {"id": "merge", "options": {}},
                                         {"id": "filterFieldsByName", "options": {"include": {"names": ["namespace", "pod", "node", "created_by_kind"]}}}], options={"showHeader": True, "cellHeight": "sm"}))
    panels.append(panel(13, "text", "Osaka / Kubernetes 수집 경로", 12, 31, 12, 8,
                        options={"mode": "markdown", "content": "### 미연결 / UNKNOWN\n\n서울 Prometheus의 값을 오사카 상태로 표시하지 않습니다.\n\n오사카 kube-state-metrics와 수집·조회 경로가 확인되면 별도 datasource를 연결합니다. EKS API ACTIVE나 RDS available은 Pod Ready·업무 복구 증거가 아닙니다."}))
    panels.append(panel(14, "timeseries", "Seoul / API 응답 추이", 0, 39, 12, 7, datasource=PROM,
                        targets=[target('sum by (status_class) (rate(labbit_http_requests_total{namespace="labbit"}[$__rate_interval]))', legend="{{status_class}}")],
                        fieldConfig={"defaults": {"unit": "reqps", "noValue": "미수집"}, "overrides": []}, options={"legend": {"displayMode": "list", "placement": "bottom"}}))
    panels.append(panel(15, "timeseries", "Seoul / Terminal·Live 연결", 12, 39, 12, 7, datasource=PROM,
                        targets=[target('sum by (channel) (labbit_realtime_connections{namespace="labbit"})', legend="{{channel}}")],
                        fieldConfig={"defaults": {"unit": "short", "noValue": "미수집"}, "overrides": []}, options={"legend": {"displayMode": "list", "placement": "bottom"}}))
    for i, (region, name, title) in enumerate([
        ("ap-northeast-2", "labbit-seoul-rds", "Seoul"),
        ("ap-northeast-3", "labbit-osaka-replica", "Osaka")]):
        panels.append(panel(16 + i, "timeseries", title + " / RDS Connections", i * 12, 46, 12, 7,
                            datasource=CW, description=("2026-11-06 서울 CloudWatch 조회 성공. SQL Writer 판정 아님." if region == "ap-northeast-2" else "2026-11-06 오사카 CloudWatch GetMetricData 권한 거부. 권한 확인 전 미수집. SQL Writer 판정 아님."),
                            targets=[{"refId": "A", "id": "connections", "queryMode": "Metrics", "metricEditorMode": 0, "metricQueryType": 0,
                                      "region": region, "namespace": "AWS/RDS", "metricName": "DatabaseConnections", "statistic": "Maximum", "period": "60", "matchExact": True,
                                      "dimensions": {"DBInstanceIdentifier": [name]}}],
                            fieldConfig={"defaults": {"noValue": "미수집 / 권한·DB 확인", "unit": "short"}, "overrides": []}, options={"legend": {"displayMode": "list", "placement": "bottom"}}))
    rows = ["| 시각 (KST) | 사건 | 근거 수준 |", "|---|---|---|"]
    for event in evidence.get("events", []):
        rows.append("| " + " | ".join(str(event[k]).replace("|", "\\|") for k in ["time_kst", "event", "provenance"]) + " |")
    rows += ["", f"[원본 Timeline]({SOURCE}) · 보고 시각과 실제 사건 시각을 구분합니다."]
    panels.append(panel(18, "text", "DR 사건 기록 / Owner 보고 · 원본 UTC 별도", 0, 53, 24, 8,
                        options={"mode": "markdown", "content": "\n".join(rows)}))
    # Keep live operating signals above the fold; notes and snapshots are expandable.
    def stat(number, title, expr, x, y, w=4, unit="short", description=""):
        return panel(number, "stat", title, x, y, w, 4, datasource=PROM,
                     targets=[target(expr, instant=True)], description=description,
                     fieldConfig={"defaults": {"unit": unit, "decimals": 0, "noValue": "미수집"}, "overrides": []},
                     options={"reduceOptions": {"calcs": ["lastNotNull"], "values": False}, "graphMode": "none", "colorMode": "none"})

    by_id = {p["id"]: p for p in panels}
    visible = [
        stat(6, "Seoul nodes", 'sum(kube_node_status_condition{condition="Ready",status="true"})', 0, 0),
        stat(19, "Backend 설정", 'kube_deployment_spec_replicas{namespace="labbit",deployment="backend"}', 4, 0,
             description="DR 실행 중 0으로 유지한 설정값. 서비스 복구 성공 판정과 구분."),
        stat(20, "Backend Ready", 'kube_deployment_status_replicas_available{namespace="labbit",deployment="backend"}', 8, 0),
        stat(21, "Web Ready", 'kube_deployment_status_replicas_available{namespace="labbit",deployment="web"}', 12, 0),
        stat(22, "수집 대상 UP", 'sum(up)', 16, 0),
        by_id[8],
    ]
    visible[-1]["gridPos"] = {"x": 20, "y": 0, "w": 4, "h": 4}
    visible[-1]["title"] = "발생 중 경보"
    visible[-1]["description"] = "인프라 경보 수. 자동 DR 장애 감지 성공을 뜻하지 않음."
    for pid, x in [(10, 0), (11, 12)]:
        item = by_id[pid]
        item["gridPos"] = {"x": x, "y": 4, "w": 12, "h": 7}
        if pid == 10:
            item["fieldConfig"]["defaults"].update({"color": {"mode": "thresholds"},
                "thresholds": {"mode": "absolute", "steps": [{"color": "#57686F", "value": None}, {"color": "#0080BC", "value": 1}]},
                "mappings": [{"type": "value", "options": {"0": {"text": "0", "color": "#57686F"}, "1": {"text": "1", "color": "#0080BC"}, "2": {"text": "2", "color": "#0080BC"}}}]})
            item["description"] = "Ready 개수의 관측 이력. Backend 0은 현재 DR 중단 설정이며 자동 장애 판정이 아님."
        else:
            item["targets"][0]["legendFormat"] = "{{alertname}} / {{severity}} / {{node}}"
            item["fieldConfig"]["defaults"].update({"color": {"mode": "fixed", "fixedColor": "orange"}})
        visible.append(item)
    slot_expr = '100 * count by(node) (kube_pod_info{node!=""} and on(namespace,pod) (kube_pod_status_phase{phase=~"Running|Pending"} == 1)) / on(node) kube_node_status_allocatable{resource="pods"}'
    cpu_expr = '(100 * (1 - avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])))) * on(instance) group_left(nodename) node_uname_info'
    memory_expr = '(100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * on(instance) group_left(nodename) node_uname_info'
    for pid, x, title, expr, legend in [
        (25, 0, "Seoul / 노드별 Pod 슬롯 사용률", slot_expr, "{{node}}"),
        (26, 8, "Seoul / 노드별 CPU", cpu_expr, "{{nodename}}"),
        (27, 16, "Seoul / 노드별 메모리", memory_expr, "{{nodename}}"),
    ]:
        node_label = "node" if pid == 25 else "nodename"
        expr = f'label_replace({expr}, "{node_label}", "$1.$2.$3.$4", "{node_label}", "ip-([0-9]+)-([0-9]+)-([0-9]+)-([0-9]+).*")'
        visible.append(panel(pid, "bargauge", title, x, 11, 8, 7, datasource=PROM,
                             targets=[target(expr, legend=legend, instant=True)],
                             description="Running/Pending Pod만 계산; 종료된 Job은 슬롯 사용량에서 제외." if pid == 25 else "node-exporter 현재 수집값",
                             fieldConfig={"defaults": {"unit": "percent", "min": 0, "max": 100, "decimals": 1,
                                 "noValue": "미수집", "color": {"mode": "thresholds"},
                                 "thresholds": {"mode": "absolute", "steps": [{"color": "#0080BC", "value": None}, {"color": "orange", "value": 80}, {"color": "red", "value": 95}]}}, "overrides": []},
                             options={"orientation": "horizontal", "displayMode": "basic", "showUnfilled": True,
                                      "reduceOptions": {"calcs": ["lastNotNull"], "values": False}}))
    by_id[12]["gridPos"] = {"x": 0, "y": 18, "w": 16, "h": 10}
    visible.append(by_id[12])
    visible.append(stat(23, "Backend / 마지막 수집 시각 (KST)",
        '1000 * max(max_over_time(timestamp(up{namespace="labbit",service="backend-metrics"})[24h:1m]))',
        16, 18, w=8, unit="dateTimeAsLocal", description="현재 실행값이 아닌 마지막 수집 표본 시각. 조회 가능한 최근 24시간 안에서 계산."))
    by_id[7]["gridPos"] = {"x": 16, "y": 22, "w": 8, "h": 3}
    by_id[7]["title"] = "Backend / 현재 metrics target"
    by_id[7]["fieldConfig"]["defaults"]["noValue"] = "대상 없음 · desired/Ready 확인"
    visible.append(by_id[7])
    visible.append(panel(24, "text", "Osaka / 수집 연결 상태", 16, 25, 8, 3,
        options={"mode": "markdown", "content": "**Kubernetes 미연결 · RDS 조회 권한 부족**\n\n오사카가 비정상이라는 뜻은 아님. 현재 화면의 실시간 수치는 서울 전용."}))
    for pid, x in [(14, 0), (15, 12)]:
        by_id[pid]["gridPos"] = {"x": x, "y": 28, "w": 12, "h": 7}
        by_id[pid]["description"] = "선택 구간 이력. Backend가 중지되면 표본이 끊기며 0으로 채우지 않음."
        by_id[pid]["fieldConfig"]["defaults"]["custom"] = {"spanNulls": False, "insertNulls": 90000}
        visible.append(by_id[pid])
    by_id[16]["gridPos"] = {"x": 0, "y": 35, "w": 24, "h": 7}
    visible.append(by_id[16])
    details = [by_id[i] for i in [1, 2, 3, 4, 5, 13, 17, 18]]
    details[0]["gridPos"] = {"x": 0, "y": 43, "w": 24, "h": 11}
    for i, pid in enumerate([2, 3, 4]):
        by_id[pid]["gridPos"] = {"x": i * 8, "y": 54, "w": 8, "h": 5}
    for pid, y, h in [(5, 59, 4), (13, 63, 4), (17, 67, 7), (18, 74, 8)]:
        by_id[pid]["gridPos"] = {"x": 0, "y": y, "w": 24, "h": h}
    visible.append(panel(50, "row", "설계 스냅샷 · RTO/RPO 미입력 · 원본 기록 (펼치기)", 0, 42, 24, 1,
                         collapsed=True, panels=details))
    panels = visible
    return {"id": None, "uid": "labbit-dr-overview", "title": "Labbit / DR Overview",
            "description": "Regional deployment, source-aware DR evidence and live Seoul telemetry. Missing data is unknown, not zero.",
            "tags": ["labbit", "dr", "LBT-60"], "schemaVersion": 39, "version": 1,
            "editable": False, "timezone": "Asia/Seoul", "refresh": "30s", "time": {"from": "now-6h", "to": "now"},
            "templating": {"list": []}, "panels": panels,
            "annotations": {"list": [{"name": "DR operator events", "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                                      "enable": True, "hide": False, "iconColor": "#0080BC", "type": "tags", "tags": ["labbit-dr", "run:" + run_id], "matchAny": False}]},
            "links": [{"title": "LBT-60", "type": "link", "url": "https://samsunglions.atlassian.net/browse/LBT-60", "targetBlank": True},
                      {"title": "Timeline / 원본 기준", "type": "link", "url": SOURCE, "targetBlank": True},
                      {"title": "Application Metrics", "type": "link", "url": "/d/labbit-application", "targetBlank": True}]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inventory", required=True, type=Path)
    p.add_argument("--evidence", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    board = build(json.loads(a.inventory.read_text()), json.loads(a.evidence.read_text()))
    a.output.write_text(json.dumps(board, ensure_ascii=False, indent=2) + "\n")
    print(a.output)


if __name__ == "__main__":
    main()

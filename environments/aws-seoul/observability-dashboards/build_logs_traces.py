"""Build the Seoul "Labbit / Logs & Traces" Grafana dashboard (LBT-203 follow-up).

Shows the log and trace data that Seoul actually collects today, so nobody has to write
LogQL/TraceQL in Explore during an incident:

- Backend container logs (Alloy `loki.source.kubernetes`, label service="backend"; JSON lines
  with level/message/component/connector_id/session_id/error).
- Kubernetes events of the labbit and observability namespaces
  (Alloy `loki.source.kubernetes_events`; JSON with type/reason/kind/name/msg).
- Backend traces in Tempo (resource service.name="labbit-server"; span attributes
  http.route, http.response.status_code, labbit.request_id).

Field and label names were read from the live Seoul Loki/Tempo on 2026-11-11, not guessed.
Not collected today (so not shown): Web/Istio logs, per-request access logs, trace_id in logs.

Usage (from the repository root):
  python3 environments/aws-seoul/observability-dashboards/build_logs_traces.py \
    --output environments/aws-seoul/observability-dashboards/labbit-logs-traces.json
"""
import argparse
import json
from pathlib import Path

LOKI = {"type": "loki", "uid": "loki"}
TEMPO = {"type": "tempo", "uid": "tempo"}
UID = "labbit-logs-traces"

BACKEND = '{cluster="aws-seoul", service="backend"}'
EVENTS = '{cluster="aws-seoul", job="loki.source.kubernetes_events", namespace=~"$event_namespace"}'
SERVICE = 'resource.service.name="labbit-server"'
PROBLEM_LEVELS = 'level=~"WARN|ERROR"'


def loki(expr, ref="A", legend="", instant=False):
    return {"refId": ref, "datasource": LOKI, "expr": expr, "legendFormat": legend,
            "queryType": "instant" if instant else "range", "editorMode": "code"}


def traceql(query, ref="A", limit=20):
    return {"refId": ref, "datasource": TEMPO, "queryType": "traceql", "query": query,
            "limit": limit, "tableType": "traces"}


class Board:
    def __init__(self):
        self.panels, self.next_id, self.y = [], 1, 0

    def add(self, kind, title, x, w, h, datasource=None, **extra):
        p = {"id": self.next_id, "type": kind, "title": title,
             "gridPos": {"x": x, "y": self.y, "w": w, "h": h}}
        if datasource:
            p["datasource"] = datasource
        p.update(extra)
        self.next_id += 1
        self.panels.append(p)
        return p

    def row(self, title):
        self.add("row", title, 0, 24, 1, collapsed=False, panels=[])
        self.y += 1

    def advance(self, h):
        self.y += h


def logs(board, title, expr, x, w, h, description=""):
    return board.add("logs", title, x, w, h, datasource=LOKI, description=description,
                     targets=[loki(expr)],
                     options={"showTime": True, "wrapLogMessage": True, "prettifyLogMessage": False,
                              "enableLogDetails": True, "sortOrder": "Descending", "dedupStrategy": "none"})


def counts(board, title, targets, x, w, h=7, description="", stacked=True):
    return board.add("timeseries", title, x, w, h, datasource=LOKI, description=description, targets=targets,
                     fieldConfig={"defaults": {"unit": "short", "decimals": 0, "noValue": "없음",
                                               "custom": {"drawStyle": "bars", "fillOpacity": 70,
                                                          "stacking": {"mode": "normal" if stacked else "none"}}},
                                  "overrides": []},
                     options={"legend": {"displayMode": "list", "placement": "bottom"},
                              "tooltip": {"mode": "multi"}})


def stat(board, title, expr, x, w, description="", red_from=1):
    return board.add("stat", title, x, w, 7, datasource=LOKI, description=description,
                     targets=[loki(expr, instant=True)],
                     fieldConfig={"defaults": {"unit": "short", "decimals": 0, "noValue": "0",
                                               "color": {"mode": "thresholds"},
                                               "thresholds": {"mode": "absolute", "steps": [
                                                   {"color": "green", "value": None},
                                                   {"color": "orange", "value": red_from}]}},
                                  "overrides": []},
                     options={"reduceOptions": {"calcs": ["lastNotNull"], "values": False},
                              "graphMode": "none", "colorMode": "value", "textMode": "value"})


def traces(board, title, query, x, w, h, description=""):
    return board.add("table", title, x, w, h, datasource=TEMPO, description=description,
                     targets=[traceql(query)],
                     fieldConfig={"defaults": {"noValue": "해당 요청 없음"}, "overrides": []},
                     options={"showHeader": True, "cellHeight": "sm"})


def build():
    b = Board()

    # --- 1. Backend 로그 ---------------------------------------------------------------
    b.row("Backend 로그 · Loki")
    stat(b, "WARN·ERROR 수",
         f'sum(count_over_time({BACKEND} | json | {PROBLEM_LEVELS} [$__range]))', 0, 5,
         description="선택한 시간 범위 안의 Backend WARN/ERROR 로그 수입니다. Loki가 응답하지 않아도 0으로 보이므로, "
                     "아래 'level별 로그 양'에 INFO 막대가 있는지 같이 확인합니다.")
    counts(b, "level별 로그 양", [
        loki(f'sum by (level) (count_over_time({BACKEND} | json | __error__="" [$__auto]))', legend="{{level}}"),
    ], 5, 19, description="Backend 컨테이너 로그를 JSON level 필드로 셉니다. 지금은 대부분 기동·Connector 연결 로그입니다.")
    b.panels[-1]["fieldConfig"]["overrides"] = [
        {"matcher": {"id": "byName", "options": name}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]}
        for name, color in (("ERROR", "red"), ("WARN", "orange"), ("INFO", "#0080BC"), ("DEBUG", "#57686F"))]
    b.advance(7)
    logs(b, "WARN·ERROR 로그", f'{BACKEND} | json | {PROBLEM_LEVELS}', 0, 24, 9,
         description="줄을 누르면 message, component, connector_id, session_id, error 필드가 펼쳐집니다.")
    b.advance(9)
    logs(b, "Backend 전체 로그 (검색어 필터)", f'{BACKEND} |= "$search"', 0, 24, 10,
         description="상단 '로그 검색어'에 connector_id, session_id, 문구 등을 넣으면 그 문자열이 들어간 줄만 보입니다. 비우면 전체입니다.")
    b.advance(10)

    # --- 2. Kubernetes 이벤트 ----------------------------------------------------------
    b.row("Kubernetes 이벤트 · labbit / observability")
    counts(b, "Warning 이벤트 (reason별)", [
        loki(f'sum by (reason) (count_over_time({EVENTS} | json | type="Warning" [$__auto]))', legend="{{reason}}"),
    ], 0, 10, h=9, description="FailedScheduling(노드 슬롯·조건 부족), Unhealthy(probe 실패), NodeShutdown(SPOT 회수 등), "
                               "BackOff·OOMKilled 같은 이유별 Warning 이벤트 수입니다.")
    logs(b, "Warning 이벤트 목록",
         f'{EVENTS} | json | type="Warning" | line_format "{{{{.kind}}}}/{{{{.name}}}}  {{{{.reason}}}}: {{{{.msg}}}}"',
         10, 14, 9, description="kind/name  reason: message 형식입니다. 줄을 누르면 노드(sourcehost)와 count가 보입니다.")
    b.advance(9)

    # --- 3. Trace ---------------------------------------------------------------------
    b.row("Backend Trace · Tempo")
    traces(b, "느린 요청 ($slow 초과)", f'{{{SERVICE} && duration > $slow}}', 0, 12, 9,
           description="상단 '느린 요청 기준'보다 오래 걸린 요청입니다. Trace ID를 누르면 구간별 시간이 보입니다.")
    traces(b, "서버 오류 요청 (HTTP 5xx)", f'{{{SERVICE} && span.http.response.status_code >= 500}}', 12, 12, 9,
           description="응답 코드 500 이상인 요청입니다. 4xx(인증 실패, 없는 경로)는 사용자·스캐너 요청이 많아 제외했습니다.")
    b.advance(9)
    traces(b, "최근 요청", f'{{{SERVICE}}}', 0, 16, 9,
           description="가장 최근 Backend Trace입니다. http.route가 'unmatched'면 등록되지 않은 경로로 들어온 요청입니다.")
    b.add("text", "이 대시보드로 볼 수 없는 것", 16, 8, 9, options={"mode": "markdown", "content":
          "- **요청 단위 로그가 없습니다.** Backend 로그는 기동·Connector 연결 위주입니다.\n"
          "- **로그 → Trace 이동이 안 됩니다.** Backend 로그에 `trace_id`가 찍히지 않습니다. "
          "Trace의 `labbit.request_id`로는 로그를 찾을 수 없습니다.\n"
          "- Web·Istio Gateway 로그는 수집하지 않습니다.\n"
          "- 트래픽이 적어 Trace 패널은 평소 비어 있을 수 있습니다.\n"
          "- 수집 파이프라인 상태는 [Observability Health](/d/labbit-observability-health)에서 봅니다."})
    b.advance(9)

    return {
        "id": None, "uid": UID, "title": "Labbit / Logs & Traces",
        "description": "Seoul Backend 로그, Kubernetes Warning 이벤트, Backend Trace. Explore에서 쿼리를 직접 쓰지 않고 보는 화면입니다. (LBT-203)",
        "tags": ["labbit", "observability", "logs", "traces", "LBT-203"], "schemaVersion": 39, "version": 1,
        "editable": False, "timezone": "Asia/Seoul", "refresh": "1m",
        "time": {"from": "now-6h", "to": "now"}, "timepicker": {},
        "templating": {"list": [
            {"name": "search", "label": "로그 검색어", "type": "textbox", "query": "",
             "current": {"text": "", "value": ""}},
            {"name": "event_namespace", "label": "이벤트 namespace", "type": "custom",
             "query": "labbit,observability", "includeAll": True, "multi": True, "allValue": "labbit|observability",
             "current": {"selected": True, "text": ["All"], "value": ["$__all"]},
             "options": []},
            {"name": "slow", "label": "느린 요청 기준", "type": "custom", "query": "100ms,300ms,500ms,1s,3s",
             "current": {"selected": True, "text": "500ms", "value": "500ms"}, "options": []},
        ]},
        "annotations": {"list": []},
        "links": [
            {"title": "Observability Health", "type": "link", "url": "/d/labbit-observability-health", "targetBlank": True},
            {"title": "Application Metrics", "type": "link", "url": "/d/labbit-application", "targetBlank": True},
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

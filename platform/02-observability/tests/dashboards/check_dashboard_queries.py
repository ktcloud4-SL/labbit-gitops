"""Run every Prometheus query of Grafana dashboard JSON files against a Prometheus API.

Read-only (GET /api/v1/query). Reports, per panel/target, whether the query parses and how
many series it returns. Use it offline against a local Prometheus, or after deployment via
`kubectl -n observability port-forward svc/kube-prometheus-stack-prometheus 9090` (LBT-203).

  python3 check_dashboard_queries.py --url http://127.0.0.1:9090 dashboard.json [...]

Exit code: 0 if every query parses (empty results are reported, not failed), 1 on any error,
or on empty results for panels listed with --require-data.
"""
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

# Grafana macros/variables -> concrete values accepted by the Prometheus API.
SUBSTITUTIONS = {"$__rate_interval": "1m", "$__interval": "30s", "$__range": "1h"}


def walk(panels):
    for panel in panels:
        yield panel
        yield from walk(panel.get("panels", []))


def queries(board):
    variables = {v["name"]: v.get("allValue") or ".+" for v in board.get("templating", {}).get("list", [])}
    for panel in walk(board.get("panels", [])):
        if (panel.get("datasource") or {}).get("type") != "prometheus":
            continue
        for t in panel.get("targets", []):
            expr = t.get("expr", "")
            for k, v in SUBSTITUTIONS.items():
                expr = expr.replace(k, v)
            for name, value in variables.items():
                expr = expr.replace("$" + name, value)
            yield panel["title"], t["refId"], expr


def run(url, expr):
    q = urllib.parse.urlencode({"query": expr})
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/api/v1/query?{q}", timeout=20) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        body = json.loads(e.read() or b"{}")
    if body.get("status") != "success":
        return None, body.get("error", "unknown error")
    return len(body["data"]["result"]), None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", required=True)
    p.add_argument("--require-data", action="append", default=[], help="panel title that must return >=1 series")
    p.add_argument("dashboards", nargs="+")
    a = p.parse_args()
    failed = False
    for path in a.dashboards:
        board = json.load(open(path, encoding="utf-8"))
        print(f"== {board['uid']}")
        for title, ref, expr in queries(board):
            count, error = run(a.url, expr)
            if error:
                failed = True
                print(f"ERROR  {title} [{ref}]: {error}")
            elif count == 0:
                status = "EMPTY!" if title in a.require_data else "empty "
                failed |= title in a.require_data
                print(f"{status} {title} [{ref}]")
            else:
                print(f"ok {count:>3} {title} [{ref}]")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

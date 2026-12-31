"""Generate the Grafana dashboards as code. Every panel reads the mart zone with the read-only account."""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "grafana" / "dashboards"
DS = {"type": "grafana-postgresql-datasource", "uid": "itsm-mart"}
BLUE, ORANGE = "#257de0", "#f47230"


def target(sql, ref="A"):
    return {"refId": ref, "datasource": DS, "rawQuery": True, "format": "table", "rawSql": sql, "editorMode": "code"}


def panel(kind, title, sql, x, y, w, h, unit=None, decimals=None, options=None, custom=None, overrides=None,
          description="", color=BLUE, thresholds=None):
    defaults = {"color": {"mode": "fixed", "fixedColor": color}, "custom": custom or {}}
    if unit:
        defaults["unit"] = unit
    if decimals is not None:
        defaults["decimals"] = decimals
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}
        defaults["color"] = {"mode": "thresholds"}
    return {"type": kind, "title": title, "description": description, "datasource": DS, "targets": [target(sql)],
            "gridPos": {"x": x, "y": y, "w": w, "h": h}, "options": options or {},
            "fieldConfig": {"defaults": defaults, "overrides": overrides or []}}


def stat(title, sql, x, w, unit, decimals=0, y=0, description="", color=BLUE, h=4):
    return panel("stat", title, sql, x, y, w, h, unit, decimals, description=description, color=color,
                 options={"reduceOptions": {"values": True, "calcs": []}, "colorMode": "none", "graphMode": "none",
                          "textMode": "value", "justifyMode": "auto", "text": {"valueSize": 34}})


def kpi(title, kpi_id, x, w, unit, decimals=0, y=0, factor=1):
    return stat(title, f"SELECT value * {factor} AS value FROM mart.kpi_value WHERE kpi_id = '{kpi_id}'", x, w, unit, decimals, y)


def bars(title, sql, x, y, w, h, unit=None, decimals=0, horizontal=False, xfield=None, legend=False, overrides=None,
         description=""):
    return panel("barchart", title, sql, x, y, w, h, unit, decimals, description=description, overrides=overrides,
                 options={"orientation": "horizontal" if horizontal else "vertical", "xField": xfield, "showValue": "always",
                          "barWidth": 0.7, "barRadius": 0.1, "groupWidth": 0.75, "xTickLabelSpacing": 0,
                          "legend": {"showLegend": legend, "displayMode": "list", "placement": "bottom", "calcs": []},
                          "tooltip": {"mode": "multi"}},
                 custom={"fillOpacity": 90, "lineWidth": 0, "axisGridShow": False, "axisPlacement": "auto"})


def series_color(name, color):
    return {"matcher": {"id": "byName", "options": name},
            "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]}


def dec(name, n):
    return {"matcher": {"id": "byName", "options": name}, "properties": [{"id": "decimals", "value": n}]}


def width(name, px):
    return {"matcher": {"id": "byName", "options": name}, "properties": [{"id": "custom.width", "value": px}]}


def table(title, sql, x, y, w, h, overrides=None, description="", decimals=None):
    return panel("table", title, sql, x, y, w, h, decimals=decimals, description=description, overrides=overrides,
                 options={"showHeader": True, "cellHeight": "sm"}, custom={"align": "left", "wrapText": True})


def note(markdown, x, y, w, h):
    return {"type": "text", "title": "", "gridPos": {"x": x, "y": y, "w": w, "h": h}, "transparent": True,
            "options": {"mode": "markdown", "content": markdown}}


def dashboard(uid, title, panels, variables=None):
    for i, p in enumerate(panels, 1):
        p["id"] = i
    links = [{"type": "dashboards", "tags": ["it-service"], "asDropdown": False, "title": "", "includeVars": False}]
    return {"uid": uid, "title": title, "tags": ["it-service"], "schemaVersion": 41, "editable": False, "links": links,
            "timepicker": {"hidden": True}, "time": {"from": "2012-05-01T00:00:00Z", "to": "2012-05-15T23:59:59Z"},
            "templating": {"list": variables or []}, "panels": panels}


STATUS = {"matcher": {"id": "byName", "options": "Status"}, "properties": [
    {"id": "custom.cellOptions", "value": {"type": "color-text"}}, {"id": "custom.width", "value": 90},
    {"id": "mappings", "value": [{"type": "value", "options": {
        "pass": {"text": "✓ pass", "color": "#0ca30c"}, "warning": {"text": "⚠ known", "color": "#c98500"},
        "FAIL": {"text": "✕ FAIL", "color": "#d03b3b"}}}]}]}


def performance():
    return dashboard("it-service-performance", "1. IT service desk: performance", [
        note("**Incidents opened on 2, 3 and 4 May 2012**, the only complete working days of the extract. Real log of Volvo IT "
             "(BPI Challenge 2013). Definitions and known limits of each figure: dashboard 2.", 0, 0, 24, 2),
        kpi("Incidents opened", "incidents_opened", 0, 4, "locale", y=2),
        kpi("Median time to resolve", "median_hours_to_resolve", 4, 4, "suffix: min", 0, y=2, factor=60),
        kpi("Resolved within 24 hours", "resolved_within_24h", 8, 4, "percent", y=2),
        kpi("Resolved by first line", "first_line_rate", 12, 4, "percent", y=2),
        kpi("Incidents with ping-pong", "ping_pong_rate", 16, 4, "percent", 1, y=2),
        kpi("Reopened", "reopened_rate", 20, 4, "percent", 1, y=2),
        bars("Where the time goes before resolution (% of elapsed hours)",
             'SELECT state AS "State", pct AS "Share" FROM mart.state_time ORDER BY pct DESC', 0, 6, 12, 8, "percent",
             horizontal=True, xfield="State"),
        bars("Median hours to resolve, by number of teams involved",
             "SELECT CASE teams WHEN 1 THEN '1 team' WHEN 5 THEN '5 or more' ELSE teams || ' teams' END AS \"Teams\", median_hours AS \"Median hours\" "
             "FROM mart.by_teams ORDER BY teams", 12, 6, 12, 8, "suffix: h", 1, xfield="Teams"),
        table("Relays: the first destination passes the incident on to another team",
              'SELECT product AS "Product", from_team AS "From", relay_team AS "Relay", resolver_team AS "Resolved by", '
              'incidents AS "Incidents", round(median_hours::numeric, 1) AS "Median hours" FROM mart.relay '
              "ORDER BY incidents DESC, median_hours DESC LIMIT 8", 0, 14, 12, 10,
              [dec("Median hours", 1)] + [width(c, 110) for c in ("Product", "From", "Relay", "Resolved by", "Incidents", "Median hours")]),
        table("By organisation of the first team",
              'SELECT org_line AS "Organisation", incidents AS "Incidents", round(first_line_pct) AS "First line alone, %", '
              'round(ping_pong_pct, 1) AS "Ping-pong, %", round(median_hours::numeric, 1) AS "Median hours" '
              "FROM mart.by_org_line ORDER BY incidents DESC", 12, 14, 12, 10, [dec("Median hours", 1), dec("Ping-pong, %", 1)]),
        table("Support teams (30 incidents and 5 persons at least)",
              'SELECT support_team AS "Team", support_line AS "Line", incidents AS "Incidents", '
              'round(resolved_here_pct) AS "Resolved here, %", round(ping_pong_pct) AS "Ping-pong, %", '
              'round(wait_user_pct) AS "Time waiting for user, %", round(queue_pct) AS "Time in queue, %" '
              "FROM mart.team ORDER BY incidents DESC", 0, 24, 24, 10),
    ])


def trust():
    return dashboard("it-service-trust", "2. Can we trust these figures?", [
        kpi("Median time to resolve", "median_hours_to_resolve", 0, 6, "suffix: min", 0, factor=60),
        kpi("Same incidents, naive reading (last event)", "median_hours_to_close", 6, 6, "suffix: days", 1, factor="1 / 24"),
        note("The system closes many incidents **by itself about 7 days after the resolution**. Measured on the last event, the median "
             "time is counted in days; measured on the resolution, it is counted in minutes. Before any dashboard, "
             "the definition has to be agreed with the service owner.", 12, 0, 12, 4),
        bars("A trend that must not be published: median hours to resolve, by opening week",
             'SELECT to_char(opening_week, \'DD Mon\') AS "Week of", median_hours_to_resolve AS "Median hours" '
             "FROM mart.selection_effect ORDER BY opening_week", 0, 4, 12, 8, "suffix: h", 0, xfield="Week of",
             description="The extract keeps only the older incidents that were still alive in May: the slow ones."),
        table("Agreement between the three public copies of the log",
              'SELECT copy AS "Copy", count(*) FILTER (WHERE field_present) AS "Fields compared", count(*) FILTER (WHERE NOT field_present) AS "Fields missing", '
              'max(rows_matched) AS "Events matched", coalesce(sum(differences), 0) AS "Differences" '
              "FROM mart.source_reconciliation GROUP BY 1 ORDER BY 2 DESC", 12, 4, 12, 8),
        table("Data quality rules",
              'SELECT rule_id AS "Rule", status AS "Status", dimension AS "Dimension", rule AS "What is checked", '
              'failing AS "Failing", total AS "Out of", effect AS "Effect on the figures" FROM mart.quality_result ORDER BY rule_id',
              0, 12, 24, 17, [STATUS, width("Rule", 70), width("Dimension", 150), width("Failing", 80), width("Out of", 80)]),
        table("Dictionary of indicators",
              'SELECT name AS "Indicator", round(value::numeric, 2) AS "Value", unit AS "Unit", n AS "Incidents", '
              'definition AS "Definition", trap AS "How it is misread", run_id AS "Source fingerprint" FROM mart.kpi_value',
              0, 29, 24, 18, [width("Indicator", 220), dec("Value", 2), width("Value", 80), width("Unit", 80), width("Incidents", 90), width("Source fingerprint", 150)]),
    ])


def routing():
    where = "shown AND ('$team' = 'All' OR first_team = '$team')"
    team = {"name": "team", "label": "First team", "type": "query", "datasource": DS, "refresh": 1, "sort": 1,
            "query": "SELECT 'All' UNION SELECT first_team FROM mart.routing_suggestion WHERE shown",
            "current": {"text": "All", "value": "All"}}
    compare = [series_color("Assistant", BLUE), series_color("First destination", ORANGE)]
    return dashboard("it-service-routing", "3. Routing assistant (prototype)", [
        note("Replay of 3 May 2012 onwards on past incidents. When an incident leaves its first team, the assistant names the team that "
             "resolved similar ones, or says nothing. It was **never used by a team**: the figures below say what it would have "
             "suggested, not what it would have saved.", 0, 0, 24, 2),
        stat("First transfers replayed", "SELECT count(*) FROM mart.routing_suggestion", 0, 6, "locale", y=2),
        stat("The assistant speaks on", "SELECT 100.0 * avg(shown::int) FROM mart.routing_suggestion", 6, 6, "percent", y=2),
        stat("It names the resolving team in", "SELECT 100.0 * avg(hit::int) FROM mart.routing_suggestion WHERE shown", 12, 6, "percent", y=2),
        stat("First destination was the resolving team in",
             "SELECT 100.0 * avg(first_destination_hit::int) FROM mart.routing_suggestion WHERE shown", 18, 6, "percent", y=2, color=ORANGE),
        bars("Right team, by what \"similar\" means (% of the transfers where the assistant speaks)",
             'SELECT similar_on || \' (\' || count(*) || \')\' AS "Similar on", (100.0 * avg(hit::int))::float AS "Assistant", '
             '(100.0 * avg(first_destination_hit::int))::float AS "First destination" FROM mart.routing_suggestion '
             "WHERE shown GROUP BY similar_on HAVING count(*) >= 20 ORDER BY count(*) DESC",
             0, 6, 12, 8, "percent", 0, xfield="Similar on", legend=True, overrides=compare),
        bars("Who was right, when the assistant speaks (number of transfers)",
             'SELECT CASE WHEN hit AND first_destination_hit THEN \'Both right\' WHEN hit THEN \'Assistant only\' '
             "WHEN first_destination_hit THEN 'First destination only' ELSE 'Neither' END AS \"Case\", count(*) AS \"Transfers\" "
             "FROM mart.routing_suggestion WHERE shown GROUP BY 1 ORDER BY 2 DESC", 12, 6, 12, 8, None, 0, horizontal=True, xfield="Case"),
        table("Suggestions and what happened",
              'SELECT to_char(asked_at AT TIME ZONE \'Europe/Brussels\', \'DD Mon HH24:MI\') AS "Transfer", case_id AS "Incident", '
              'product AS "Product", first_team AS "First team", suggested_team AS "Suggestion", '
              'round((100 * share)::numeric) AS "Share, %", similar_incidents AS "Similar incidents", similar_on AS "Similar on", '
              'first_destination AS "Sent to", resolver_team AS "Resolved by", '
              'CASE WHEN hit THEN \'✓\' ELSE \'✕\' END AS "Right" '
              f"FROM mart.routing_suggestion WHERE {where} ORDER BY asked_at LIMIT 200", 0, 14, 24, 14,
              [width("Right", 70), width("Share, %", 90), width("Product", 110), width("First team", 110), width("Similar on", 280)]),
    ], [team])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for d in (performance(), trust(), routing()):
        (OUT / f"{d['uid']}.json").write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

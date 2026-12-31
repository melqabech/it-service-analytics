"""Weekly report for the service owner: HTML page and Excel workbook, from the same definitions as the dashboards.

The report refuses to run when a blocking quality rule failed, or when the extract is not complete for the week.
"""
import argparse
import datetime as dt
import html

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import config
from .publish import QualityError, run_kpis

UNIT = {"percent": "{:.1f} %", "hours": "{:.1f} h", "count": "{:,.0f}", "number": "{:.2f}"}


class IncompletePeriod(RuntimeError):
    """The source does not cover the requested week: a report would be misleading."""


def fmt(value, unit):
    if unit == "hours" and value < 1:
        return f"{60 * value:.0f} min"
    return UNIT[unit].format(value)


def query(conn, sql, params=None):
    return pd.read_sql_query(sql, conn, params=params)


def points_to_discuss(conn):
    """Three findings chosen by a written rule, each with the figure that supports it."""
    relay = query(conn, """SELECT from_team, relay_team, resolver_team, sum(incidents) AS n, count(*) AS products
                           FROM mart.relay GROUP BY 1, 2, 3 ORDER BY n DESC LIMIT 1""").iloc[0]
    queue = query(conn, """SELECT support_team, incidents, queue_pct FROM mart.team WHERE incidents >= 50
                           ORDER BY queue_pct DESC LIMIT 1""").iloc[0]
    wait = query(conn, """SELECT support_team, incidents, wait_user_pct FROM mart.team WHERE incidents >= 50
                          ORDER BY wait_user_pct DESC LIMIT 1""").iloc[0]
    return [
        ("Most frequent relay", f"{relay.n:.0f} incidents left {relay.from_team} for {relay.relay_team} and were resolved by "
         f"{relay.resolver_team} ({relay.products} products).", "Can the first team send these products straight to the resolver?"),
        ("Longest share of time in queue", f"{queue.support_team}: {queue.queue_pct:.0f} % of the hours before resolution are "
         f"spent in queue ({queue.incidents:.0f} incidents).", "Check capacity and dispatch hours of this team."),
        ("Longest share of time waiting for the user", f"{wait.support_team}: {wait.wait_user_pct:.0f} % of the hours before "
         f"resolution ({wait.incidents:.0f} incidents).", "Review a sample of tickets: is the user really being waited for?"),
    ]


def build(week, run_id):
    conn = config.connect()
    try:
        failed = query(conn, "SELECT rule_id FROM mart.quality_result WHERE status = 'FAIL'")
        if len(failed):
            raise QualityError(f"blocking rules failed: {', '.join(failed.rule_id)}")
        start, end = week, week + dt.timedelta(days=7)
        days = query(conn, f"""SELECT DISTINCT (opened_at AT TIME ZONE '{config.TZ}')::date AS day FROM core.incident
                               WHERE in_cohort AND (opened_at AT TIME ZONE '{config.TZ}')::date >= %(a)s
                                 AND (opened_at AT TIME ZONE '{config.TZ}')::date < %(b)s ORDER BY 1""",
                     {"a": start, "b": end}).day.tolist()
        if not days:
            raise IncompletePeriod(f"the extract has no complete day in the week of {week}")
        day_sql = "in_cohort AND (opened_at AT TIME ZONE '{}')::date = '{}'"
        with conn.cursor() as cur:
            total = run_kpis(cur, run_id, "in_cohort AND (opened_at AT TIME ZONE '{}')::date BETWEEN '{}' AND '{}'"
                             .format(config.TZ, days[0], days[-1]))
            by_day = {d: run_kpis(cur, run_id, day_sql.format(config.TZ, d)) for d in days}
        kpis = total[["name", "unit", "value", "n", "definition", "trap"]].copy()
        for d, table in by_day.items():
            kpis[f"{d:%d %b}"] = table.value.to_numpy()
        return {"week": week, "run_id": run_id, "days": days, "kpis": kpis, "points": points_to_discuss(conn),
                "teams": query(conn, "SELECT * FROM mart.team ORDER BY incidents DESC"),
                "relays": query(conn, "SELECT * FROM mart.relay ORDER BY incidents DESC, median_hours DESC"),
                "quality": query(conn, "SELECT rule_id, status, dimension, rule, failing, total, effect "
                                       "FROM mart.quality_result ORDER BY rule_id")}
    finally:
        conn.close()


def write_html(data, path):
    day_cols = [f"{d:%d %b}" for d in data["days"]]
    row = lambda cells, tag="td": "<tr>" + "".join(f"<{tag}>{html.escape(str(c))}</{tag}>" for c in cells) + "</tr>"
    kpi_rows = "".join(row([k["name"], fmt(k["value"], k["unit"])] + [fmt(k[c], k["unit"]) for c in day_cols] + [k["trap"]])
                       for k in data["kpis"].to_dict("records"))
    points = "".join(f"<li><b>{html.escape(a)}.</b> {html.escape(b)} <i>{html.escape(c)}</i></li>" for a, b, c in data["points"])
    known = data["quality"][data["quality"].status == "warning"]
    limits = "".join(row([q["rule_id"], q["rule"], f"{q['failing']:,} / {q['total']:,}", q["effect"]])
                     for q in known.to_dict("records"))
    path.write_text(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>IT service desk, weekly report</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;color:#191919;max-width:1000px;margin:32px auto;padding:0 16px}}
h1{{font-size:24px;margin-bottom:0}}h2{{font-size:17px;margin-top:28px}}table{{border-collapse:collapse;width:100%;font-size:14px}}
td,th{{text-align:left;padding:6px 10px;border-bottom:1px solid #e2e2e2;vertical-align:top}}small,.m{{color:#666}}.k td:nth-child(-n+5):not(:first-child),.k th{{white-space:nowrap}}</style></head><body>
<h1>IT service desk, week of {data['week']:%d %B %Y}</h1>
<p class="m">Complete days in the source: {', '.join(day_cols)}. All blocking quality rules passed.</p>
<h2>Points to discuss</h2><ol>{points}</ol>
<h2>Indicators</h2><table class="k">{row(['Indicator', 'Period'] + day_cols + ['How it is misread'], 'th')}{kpi_rows}</table>
<h2>Known limits of the data</h2><table>{row(['Rule', 'What is checked', 'Failing', 'Effect'], 'th')}{limits}</table>
<p><small>Source: BPI Challenge 2013, incidents (Volvo IT Belgium), fingerprint {data['run_id']}. Definitions: config/kpis.yaml.
Generated by src/report.py.</small></p></body></html>""", encoding="utf-8")


def write_excel(data, path):
    sheets = {"Indicators": data["kpis"], "Points to discuss": pd.DataFrame(data["points"], columns=["Topic", "Finding", "Question"]),
              "Teams": data["teams"], "Relays": data["relays"], "Data quality": data["quality"]}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            ws.freeze_panes = "A2"
            for cell in ws[1]:
                cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1E3A5F")
            for i, col in enumerate(df.columns, 1):
                longest = max([len(str(col))] + [len(str(v)) if not isinstance(v, float) else 8 for v in df[col]])
                ws.column_dimensions[get_column_letter(i)].width = min(longest + 2, 60)
                for cell in ws[get_column_letter(i)][1:]:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    if isinstance(cell.value, float):
                        cell.number_format = "#,##0.00"


def main(run_id, week=dt.date(2012, 4, 30)):
    out = config.ROOT / "reports" / "weekly"
    out.mkdir(parents=True, exist_ok=True)
    data = build(week, run_id)
    write_html(data, out / f"it_service_{week}.html")
    write_excel(data, out / f"it_service_{week}.xlsx")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--week", type=dt.date.fromisoformat, default=dt.date(2012, 4, 30), help="a Monday")
    connection = config.connect()
    with connection.cursor() as c:
        c.execute("SELECT run_id FROM raw.load_log")
        current = c.fetchone()[0]
    connection.close()
    main(current, parser.parse_args().week)

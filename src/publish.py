"""Fill the mart zone: quality results, indicators, suggestions. Blocking rules stop everything that follows."""
import pandas as pd
from psycopg2 import sql

from . import config
from .load import copy


class QualityError(RuntimeError):
    """A blocking data quality rule failed: nothing is published."""


def scalar(cur, query):
    cur.execute(query)
    return cur.fetchone()[0]


def run_quality(cur, run_id):
    rows = []
    for r in config.load_yaml("dq_rules.yaml"):
        failing, total = scalar(cur, r["sql"]), scalar(cur, r["total"])
        status = "pass" if failing == 0 else ("FAIL" if r["severity"] == "blocking" else "warning")
        rows.append((r["id"], r["dimension"], r["severity"], r["rule"], failing, total, status,
                     r.get("effect", ""), run_id))
    df = pd.DataFrame(rows, columns=["rule_id", "dimension", "severity", "rule", "failing", "total", "status",
                                     "effect", "run_id"])
    copy(cur, "mart.quality_result", df)
    return df


def run_kpis(cur, run_id, population="in_cohort"):
    rows = []
    for k in config.load_yaml("kpis.yaml"):
        cur.execute(f"SELECT {k['sql']}, count(*) FROM core.incident WHERE ({k['population']}) AND ({population})")
        value, n = cur.fetchone()
        rows.append((k["id"], k["name"], k["unit"], float(value), n, k["definition"], k["trap"], run_id))
    return pd.DataFrame(rows, columns=["kpi_id", "name", "unit", "value", "n", "definition", "trap", "run_id"])


def create_marts(conn):
    config.run_sql(conn, "03_marts.sql", tz=config.TZ)


def publish_suggestions(cur, res, run_id):
    test = res[res.is_test]
    out = pd.DataFrame({
        "case_id": test.case_id, "asked_at": test.asked_at.map(lambda t: t.isoformat()), "product": test["product"],
        "country": test.country, "first_team": test.first_team, "suggested_team": test.suggested_team,
        "share": test.share.round(4), "similar_incidents": test.support, "similar_on": test.basis,
        "alternatives": test.alternatives, "shown": test.shown, "first_destination": test.first_destination,
        "resolver_team": test.resolver_team, "hit": test.hit, "first_destination_hit": test.human_hit})
    copy(cur, "mart.routing_suggestion", out.assign(run_id=run_id))


def secure(conn):
    config.run_sql(conn, "04_security.sql")
    with conn.cursor() as cur:
        cur.execute(sql.SQL("ALTER ROLE bi_reader PASSWORD {}").format(sql.Literal(config.READER_PASSWORD)))
    conn.commit()


def main(run_id, reconciliation, res):
    conn = config.connect()
    create_marts(conn)
    with conn.cursor() as cur:
        quality = run_quality(cur, run_id)
        rec = reconciliation.assign(differences=reconciliation.differences.map(lambda x: "\\N" if pd.isna(x) else int(x)))
        copy(cur, "mart.source_reconciliation", rec)
        conn.commit()
        blocked = quality[quality.status == "FAIL"]
        if len(blocked):
            raise QualityError("; ".join(blocked.rule_id + " " + blocked.rule))
        kpis = run_kpis(cur, run_id)
        copy(cur, "mart.kpi_value", kpis)
        publish_suggestions(cur, res, run_id)
    conn.commit()
    secure(conn)
    conn.close()
    quality.to_csv(config.TABLES / "data_quality.csv", index=False)
    kpis.to_csv(config.TABLES / "kpis.csv", index=False)
    return quality, kpis

"""Checks on the real log (needs PostgreSQL and a completed run) and on the logic of the assistant."""
import datetime as dt

import pandas as pd
import psycopg2
import pytest

from src import config, load, publish, report, routing, suggest


def rows(sql):
    conn = config.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()
    finally:
        conn.close()


def incident(day, resolver, product="P", team="A", country="se", asked=None):
    t = pd.Timestamp(day, tz=config.TZ)
    return {"case_id": f"{day}-{resolver}", "product": product, "first_team": team, "country": country,
            "resolver_team": resolver, "resolved_at": t + pd.Timedelta(hours=1), "asked_at": t, "opened_at": t,
            "first_destination": "Z", "n_transfers": 1, "h_to_resolve": 1.0}


# --- assistant ---------------------------------------------------------------------------------------------------
def test_silent_under_three_similar_incidents():
    memory = routing.RoutingMemory()
    for _ in range(2):
        memory.learn(incident("2012-05-01", "B"))
    assert suggest.outcome(suggest.answer(memory, "P", "A", "se")) == "silent"
    memory.learn(incident("2012-05-01", "B"))
    assert suggest.outcome(suggest.answer(memory, "P", "A", "se")) == "B"


def test_widens_to_the_product_when_the_detail_is_unknown():
    memory = routing.RoutingMemory()
    for _ in range(3):
        memory.learn(incident("2012-05-01", "B", team="OTHER"))
    ranked, n, basis = memory.suggest(incident("2012-05-02", "?"))
    assert (ranked[0], n, basis) == (("B", 1.0), 3, "product")


def test_replay_never_uses_the_future():
    df = pd.DataFrame([incident("2012-05-03", "B"), incident("2012-05-04", "B"), incident("2012-05-05", "B"),
                       incident("2012-05-06", "B")])
    assert routing.replay(df).support.tolist() == [0, 0, 0, 3]
    # An incident still open when the question is asked must not be learnt.
    df.loc[2, "resolved_at"] = pd.Timestamp("2012-05-09", tz=config.TZ)
    assert routing.replay(df).support.tolist() == [0, 0, 0, 0]


def test_business_cases():
    assert suggest.run_cases().passed.all()


# --- data and indicators -----------------------------------------------------------------------------------------
def test_pseudonym_depends_on_the_key():
    assert load.pseudonym("Anna", "k1") == load.pseudonym("Anna", "k1") != load.pseudonym("Anna", "k2")


def test_no_first_name_outside_the_raw_zone():
    names = {n for (n,) in rows("SELECT owner_name FROM raw.owner_pseudonym WHERE owner_name <> 'Siebel' AND length(owner_name) > 3")}
    columns = rows("""SELECT table_schema, table_name, column_name FROM information_schema.columns
                      WHERE table_schema IN ('core', 'mart') AND data_type = 'text'""")
    assert len(names) > 1000 and columns
    for schema, table, column in columns:
        values = {v for (v,) in rows(f'SELECT DISTINCT "{column}" FROM {schema}."{table}"')}
        assert not values & names, (schema, table, column)


def test_one_event_checked_by_hand():
    """First incident of the export: opened 31/03/2010 at 15:59:42+01:00, resolved for the last time on 03/05/2012."""
    opened, resolved, transfers = rows("""SELECT opened_at AT TIME ZONE 'UTC', resolved_at AT TIME ZONE 'UTC', n_transfers
                                          FROM core.incident WHERE case_id = '1-364285768'""")[0]
    assert opened == dt.datetime(2010, 3, 31, 14, 59, 42)
    assert resolved.date() == dt.date(2012, 5, 3)
    raw = rows("SELECT support_team FROM raw.incident_event WHERE case_id = '1-364285768' ORDER BY line_no")
    assert transfers == sum(a != b for a, b in zip(raw, raw[1:]))


def test_dashboard_account_reads_the_mart_only():
    p = psycopg2.extensions.parse_dsn(config.DSN) | {"user": "bi_reader", "password": config.READER_PASSWORD}
    conn = psycopg2.connect(**p)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM mart.kpi_value")
        assert cur.fetchone()[0] == len(config.load_yaml("kpis.yaml"))
        for forbidden in ("SELECT 1 FROM core.incident", "SELECT 1 FROM raw.owner_pseudonym", "DELETE FROM mart.kpi_value"):
            with pytest.raises(psycopg2.Error):
                cur.execute(forbidden)
    conn.close()


def test_small_teams_are_hidden():
    assert rows("""SELECT count(*) FROM mart.team t JOIN (SELECT support_team, count(DISTINCT owner_key) AS n
                   FROM core.incident_event WHERE NOT is_system GROUP BY 1) p USING (support_team) WHERE p.n < 5""") == [(0,)]


# --- refusals ---------------------------------------------------------------------------------------------------
def test_report_refuses_an_incomplete_week():
    with pytest.raises(report.IncompletePeriod):
        report.build(dt.date(2012, 4, 16), "test")


def test_report_refuses_when_a_blocking_rule_failed():
    conn = config.connect()
    with conn.cursor() as cur:
        cur.execute("UPDATE mart.quality_result SET status = 'FAIL' WHERE rule_id = 'DQ01'")
    conn.commit()
    try:
        with pytest.raises(publish.QualityError):
            report.build(dt.date(2012, 4, 30), "test")
    finally:
        with conn.cursor() as cur:
            cur.execute("UPDATE mart.quality_result SET status = 'pass' WHERE rule_id = 'DQ01'")
        conn.commit()
        conn.close()


def test_a_missing_line_is_detected():
    conn = config.connect()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM core.incident_event WHERE ctid = (SELECT min(ctid) FROM core.incident_event)")
        cur.execute("TRUNCATE mart.quality_result")
        quality = publish.run_quality(cur, "test")
    conn.rollback()
    conn.close()
    assert quality.set_index("rule_id").status["DQ01"] == "FAIL"

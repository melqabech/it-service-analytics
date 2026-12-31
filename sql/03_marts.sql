-- Mart zone: the only zone that dashboards may read.
CREATE VIEW mart.daily_flow AS
SELECT d.day::date AS day,
       (SELECT count(*) FROM core.incident i WHERE (i.opened_at AT TIME ZONE '{{tz}}')::date = d.day) AS opened,
       (SELECT count(*) FROM core.incident i WHERE (i.resolved_at AT TIME ZONE '{{tz}}')::date = d.day) AS resolved
FROM generate_series('2012-05-01'::date, '2012-05-15'::date, '1 day') AS d(day);

-- Same indicator by opening week, naive and corrected reading: shows the selection effect of the extract.
CREATE VIEW mart.selection_effect AS
SELECT date_trunc('week', opened_at AT TIME ZONE '{{tz}}')::date AS opening_week,
       count(*) AS incidents,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY h_to_resolve) AS median_hours_to_resolve,
       100.0 * avg(ping_pong::int) AS ping_pong_pct
FROM core.incident WHERE opened_at >= '2012-04-02' GROUP BY 1;

CREATE VIEW mart.state_time AS
SELECT s.state, sum(s.hours) AS hours, 100.0 * sum(s.hours) / sum(sum(s.hours)) OVER () AS pct
FROM core.incident i
CROSS JOIN LATERAL (VALUES ('Waiting for user', h_wait_user), ('In queue', h_queue), ('In progress', h_progress),
                           ('Other wait', h_wait_other), ('Resolved, then reopened', h_resolved_then_reopened)) s(state, hours)
WHERE i.in_cohort AND i.resolved_at IS NOT NULL GROUP BY 1;

-- Time before resolution by number of teams involved.
CREATE VIEW mart.by_teams AS
SELECT least(n_teams, 5) AS teams, count(*) AS incidents,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY h_to_resolve) AS median_hours,
       percentile_cont(0.9) WITHIN GROUP (ORDER BY h_to_resolve) AS p90_hours
FROM core.incident WHERE in_cohort AND resolved_at IS NOT NULL GROUP BY 1;

CREATE VIEW mart.by_org_line AS
SELECT first_org_line AS org_line, count(*) AS incidents,
       100.0 * avg(first_line_only::int) AS first_line_pct, 100.0 * avg(ping_pong::int) AS ping_pong_pct,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY h_to_resolve) AS median_hours
FROM core.incident WHERE in_cohort AND resolved_at IS NOT NULL GROUP BY 1 HAVING count(*) >= 30;

-- Small teams are hidden: below 5 persons, a team indicator is an indicator on individuals.
CREATE VIEW mart.team AS
WITH people AS (
    SELECT support_team, count(DISTINCT owner_key) AS n_owners
    FROM core.incident_event WHERE NOT is_system GROUP BY 1
), visits AS (
    SELECT e.support_team, max(e.support_line) AS support_line, count(DISTINCT e.case_id) AS incidents,
           count(DISTINCT e.case_id) FILTER (WHERE i.resolver_team = e.support_team) AS resolved_here,
           count(DISTINCT e.case_id) FILTER (WHERE i.ping_pong) AS with_ping_pong,
           sum(e.hours_to_next) FILTER (WHERE e.state = 'Waiting for user' AND e.ts < i.resolved_at) AS h_wait_user,
           sum(e.hours_to_next) FILTER (WHERE e.state = 'In queue' AND e.ts < i.resolved_at) AS h_queue,
           sum(e.hours_to_next) FILTER (WHERE e.ts < i.resolved_at) AS h_total
    FROM core.incident_event e JOIN core.incident i USING (case_id) WHERE i.in_cohort GROUP BY 1
)
SELECT v.support_team, v.support_line, v.incidents,
       100.0 * resolved_here / incidents AS resolved_here_pct,
       100.0 * with_ping_pong / incidents AS ping_pong_pct,
       100.0 * coalesce(h_wait_user, 0) / nullif(h_total, 0) AS wait_user_pct,
       100.0 * coalesce(h_queue, 0) / nullif(h_total, 0) AS queue_pct
FROM visits v JOIN people p USING (support_team)
WHERE v.incidents >= 30 AND p.n_owners >= 5;

-- Relays: teams that receive an incident first, then pass it on to the team that resolves it.
CREATE VIEW mart.relay AS
SELECT t.from_team, t.to_team AS relay_team, i.resolver_team, i.product, count(*) AS incidents,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY i.h_to_resolve) AS median_hours
FROM core.transfer t JOIN core.incident i USING (case_id)
WHERE t.transfer_no = 1 AND t.to_team <> i.resolver_team AND t.from_team <> i.resolver_team AND i.in_cohort
GROUP BY 1, 2, 3, 4 HAVING count(*) >= 3;

CREATE VIEW mart.transition AS
SELECT coalesce(b.state_from, 'Opening') AS state_from, b.state_to, count(*) AS n
FROM (SELECT lag(e.status || ' / ' || e.sub_status) OVER (PARTITION BY case_id ORDER BY seq) AS state_from,
             e.status || ' / ' || e.sub_status AS state_to
      FROM core.incident_event e JOIN core.incident i USING (case_id) WHERE i.in_cohort) b
GROUP BY 1, 2;

CREATE TABLE mart.kpi_value (kpi_id text, name text, unit text, value double precision, n integer,
                             definition text, trap text, run_id text, PRIMARY KEY (kpi_id));
CREATE TABLE mart.quality_result (rule_id text PRIMARY KEY, dimension text, severity text, rule text,
                                  failing bigint, total bigint, status text, effect text, run_id text);
CREATE TABLE mart.routing_suggestion (
    case_id text PRIMARY KEY, asked_at timestamptz, product text, country text, first_team text,
    suggested_team text, share double precision, similar_incidents integer, similar_on text, alternatives text, shown boolean,
    first_destination text, resolver_team text, hit boolean, first_destination_hit boolean, run_id text);
CREATE TABLE mart.source_reconciliation (copy text, field text, rows_reference integer, rows_copy integer,
                                         rows_matched integer, field_present boolean, differences integer);

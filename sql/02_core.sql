-- Core zone: typed events, one row per incident, one row per transfer. No personal name from here on.
CREATE TABLE core.incident_event AS
WITH typed AS (
    SELECT r.line_no,
           r.case_id,
           r.ts::timestamptz AS ts,
           r.status, r.sub_status,
           r.support_team,
           CASE WHEN r.support_team LIKE '%3rd%' THEN 3
                WHEN r.support_team LIKE '%2nd%' THEN 2 ELSE 1 END AS support_line,
           NULLIF(r.function_div, '') AS function_div,
           r.org_line, r.impact, r.product,
           CASE WHEN r.country = '0' THEN 'unknown' ELSE lower(r.country) END AS country,
           NULLIF(r.owner_country, '0') AS owner_country,
           r.owner_name = 'Siebel' AS is_system,
           p.owner_key
    FROM raw.incident_event r
    JOIN raw.owner_pseudonym p USING (owner_name)
), ordered AS (
    SELECT *, row_number() OVER w AS seq, lead(ts) OVER w AS next_ts,
           lag(support_team) OVER w AS prev_team, lag(support_line) OVER w AS prev_line
    FROM typed WINDOW w AS (PARTITION BY case_id ORDER BY ts, line_no)
)
SELECT *,
       extract(epoch FROM next_ts - ts) / 3600.0 AS hours_to_next,
       CASE WHEN status = 'Queued' THEN 'In queue'
            WHEN sub_status IN ('In Progress', 'Assigned') THEN 'In progress'
            WHEN sub_status = 'Wait - User' THEN 'Waiting for user'
            WHEN sub_status LIKE 'Wait%' THEN 'Other wait'
            WHEN status = 'Completed' THEN 'Resolved, not closed'
            ELSE 'Unknown' END AS state
FROM ordered;
ALTER TABLE core.incident_event ADD PRIMARY KEY (case_id, seq);

CREATE TABLE core.transfer AS
SELECT case_id,
       row_number() OVER (PARTITION BY case_id ORDER BY seq) AS transfer_no,
       seq, ts, prev_team AS from_team, support_team AS to_team,
       prev_line AS from_line, support_line AS to_line,
       EXISTS (SELECT 1 FROM core.incident_event b
               WHERE b.case_id = e.case_id AND b.seq < e.seq AND b.support_team = e.support_team) AS is_return
FROM core.incident_event e
WHERE prev_team IS NOT NULL AND prev_team <> support_team;
ALTER TABLE core.transfer ADD PRIMARY KEY (case_id, transfer_no);

CREATE TABLE core.incident AS
WITH agg AS (
    SELECT case_id,
           min(ts) AS opened_at,
           max(ts) AS last_event_at,
           max(ts) FILTER (WHERE sub_status IN ('Resolved', 'In Call')) AS resolved_at,
           max(ts) FILTER (WHERE sub_status = 'Closed') AS closed_at,
           bool_or(sub_status = 'In Call') AS in_call,
           count(*) AS n_events,
           count(DISTINCT support_team) AS n_teams,
           max(support_line) AS max_line,
           max(product) AS product, max(impact) AS impact, max(country) AS country,
           (array_agg(status ORDER BY seq DESC))[1] AS last_status,
           (array_agg(support_team ORDER BY seq))[1] AS first_team,
           (array_agg(support_line ORDER BY seq))[1] AS first_line,
           (array_agg(org_line ORDER BY seq))[1] AS first_org_line,
           (array_agg(support_team ORDER BY seq DESC) FILTER (WHERE sub_status IN ('Resolved', 'In Call')))[1] AS resolver_team,
           (array_agg(support_line ORDER BY seq DESC) FILTER (WHERE sub_status IN ('Resolved', 'In Call')))[1] AS resolver_line,
           (array_agg(org_line ORDER BY seq DESC) FILTER (WHERE sub_status IN ('Resolved', 'In Call')))[1] AS resolver_org_line
    FROM core.incident_event GROUP BY case_id
), reopened AS (
    SELECT DISTINCT e.case_id FROM core.incident_event e
    WHERE e.status <> 'Completed'
      AND EXISTS (SELECT 1 FROM core.incident_event b
                  WHERE b.case_id = e.case_id AND b.seq < e.seq AND b.status = 'Completed')
), tr AS (
    SELECT case_id, count(*) AS n_transfers, count(*) FILTER (WHERE is_return) AS n_returns
    FROM core.transfer GROUP BY case_id
), st AS (
    -- Hours spent in each state up to the resolution.
    SELECT e.case_id,
           sum(hours_to_next) FILTER (WHERE state = 'In queue')         AS h_queue,
           sum(hours_to_next) FILTER (WHERE state = 'In progress')      AS h_progress,
           sum(hours_to_next) FILTER (WHERE state = 'Waiting for user') AS h_wait_user,
           sum(hours_to_next) FILTER (WHERE state = 'Other wait')       AS h_wait_other,
           sum(hours_to_next) FILTER (WHERE state IN ('Resolved, not closed', 'Unknown')) AS h_resolved_then_reopened
    FROM core.incident_event e JOIN agg a USING (case_id)
    WHERE e.ts < a.resolved_at GROUP BY e.case_id
)
SELECT a.*,
       r.case_id IS NOT NULL AS reopened,
       coalesce(t.n_transfers, 0) AS n_transfers,
       coalesce(t.n_returns, 0) AS n_returns,
       coalesce(t.n_returns, 0) > 0 AS ping_pong,
       max_line = 1 AS first_line_only,
       extract(epoch FROM resolved_at - opened_at) / 3600.0 AS h_to_resolve,
       extract(epoch FROM last_event_at - opened_at) / 3600.0 AS h_to_last_event,
       coalesce(h_queue, 0) AS h_queue, coalesce(h_progress, 0) AS h_progress,
       coalesce(h_wait_user, 0) AS h_wait_user, coalesce(h_wait_other, 0) AS h_wait_other,
       coalesce(h_resolved_then_reopened, 0) AS h_resolved_then_reopened,
       opened_at >= '{{cohort_start}} 00:00 {{tz}}' AND opened_at < '{{cohort_end}} 00:00 {{tz}}' AS in_cohort
FROM agg a
LEFT JOIN reopened r USING (case_id)
LEFT JOIN tr t USING (case_id)
LEFT JOIN st USING (case_id);
ALTER TABLE core.incident ADD PRIMARY KEY (case_id);

COMMENT ON COLUMN core.incident.impact IS 'Latest impact, copied by the source on every event: not known at opening, forbidden as a model input.';
COMMENT ON COLUMN core.incident.in_cohort IS 'Opened on the days for which the extract is complete. Rates are computed on this population only.';
COMMENT ON COLUMN core.incident.h_to_resolve IS 'Opening to last resolution. Excludes the automatic closing that follows about 7 days later.';

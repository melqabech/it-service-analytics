-- Raw zone: the export as received, text only, plus a load log for traceability.
DROP SCHEMA IF EXISTS mart CASCADE;
DROP SCHEMA IF EXISTS core CASCADE;
DROP SCHEMA IF EXISTS raw CASCADE;
CREATE SCHEMA raw;
CREATE SCHEMA core;
CREATE SCHEMA mart;

CREATE TABLE raw.load_log (
    run_id      text PRIMARY KEY,
    source_file text NOT NULL,
    sha256      text NOT NULL,
    n_rows      integer NOT NULL
);

CREATE TABLE raw.incident_event (
    line_no       integer PRIMARY KEY,
    case_id       text, ts text, status text, sub_status text, function_div text, org_line text,
    support_team  text, impact text, product text, country text, owner_country text, owner_name text
);

-- Pseudonyms are computed in Python (HMAC-SHA256); this table stays in the restricted zone.
CREATE TABLE raw.owner_pseudonym (owner_name text PRIMARY KEY, owner_key text UNIQUE NOT NULL);

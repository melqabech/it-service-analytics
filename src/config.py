"""Paths, connection and constants shared by every step."""
import os
from pathlib import Path

import psycopg2
import yaml

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
TABLES = ROOT / "reports" / "tables"
FIGURES = ROOT / "reports" / "figures"

DSN = os.environ.get("ITSM_DSN", "postgresql://postgres:postgres@localhost:5432/itsm")
READER_PASSWORD = os.environ.get("ITSM_READER_PASSWORD", "change-me")
PSEUDO_KEY = os.environ.get("ITSM_PSEUDO_KEY", "change-me-too")

# Day boundaries use the time zone of the log's owner (Volvo IT Belgium).
TZ = "Europe/Brussels"

# Incidents opened on these days form the only complete cohort of the extract (docs/process_analysis.md).
COHORT_START, COHORT_END = "2012-05-02", "2012-05-05"  # end excluded


def connect():
    return psycopg2.connect(DSN)


def load_yaml(name):
    return yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8"))


def run_sql(conn, name, **params):
    """Run a SQL file. `{{name}}` placeholders are replaced by constants of this project, never by user input."""
    text = (ROOT / "sql" / name).read_text(encoding="utf-8")
    for key, value in params.items():
        text = text.replace("{{" + key + "}}", str(value))
    with conn.cursor() as cur:
        cur.execute(text)
    conn.commit()

"""Load the raw zone, compute the pseudonyms, then build the core tables."""
import hashlib
import hmac
import io

from . import config
from .sources import read_vinst


def pseudonym(name, key=None):
    """Keyed hash: without the key, hashing a list of first names does not give the pseudonyms back."""
    if name == "Siebel":
        return "SYSTEM"
    digest = hmac.new((key or config.PSEUDO_KEY).encode(), name.encode("utf-8"), hashlib.sha256)
    return "P-" + digest.hexdigest()[:12]


def copy(cur, table, df):
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False)
    buffer.seek(0)
    # FORCE_NULL is not used: an empty string must stay visible as an empty string in the raw zone.
    cols = ",".join(df.columns)
    cur.copy_expert(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv, NULL '\\N')", buffer)


def main(vinst=None):
    vinst = read_vinst() if vinst is None else vinst
    source = config.RAW / "vinst_incidents.csv"
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    names = vinst[["owner_name"]].drop_duplicates()
    with config.connect() as conn:
        config.run_sql(conn, "01_raw.sql")
        with conn.cursor() as cur:
            cur.execute("INSERT INTO raw.load_log VALUES (%s, %s, %s, %s)", (sha[:12], source.name, sha, len(vinst)))
            copy(cur, "raw.incident_event", vinst.assign(line_no=range(1, len(vinst) + 1)))
            copy(cur, "raw.owner_pseudonym", names.assign(owner_key=names.owner_name.map(pseudonym)))
        conn.commit()
        config.run_sql(conn, "02_core.sql", cohort_start=config.COHORT_START, cohort_end=config.COHORT_END,
                       tz=config.TZ)
    conn.close()
    return sha[:12]


if __name__ == "__main__":
    print("run", main())

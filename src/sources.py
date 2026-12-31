"""Read the three copies of the log and measure how far they agree (source reliability)."""
import gzip
import xml.etree.ElementTree as ET

import pandas as pd

from .config import RAW, TABLES

FIELDS = ["case_id", "ts", "status", "sub_status", "function_div", "org_line", "support_team", "impact",
          "product", "country", "owner_country", "owner_name"]
XES = {"concept:name": "status", "lifecycle:transition": "sub_status", "org:role": "function_div",
       "organization involved": "org_line", "org:group": "support_team", "impact": "impact", "product": "product",
       "organization country": "country", "resource country": "owner_country", "org:resource": "owner_name",
       "time:timestamp": "ts"}


def read_vinst():
    df = pd.read_csv(RAW / "vinst_incidents.csv", sep=";", dtype=str, keep_default_na=False, encoding="cp1252")
    df.columns = ["case_id", "ts", "status", "sub_status", "function_div", "org_line", "support_team", "impact",
                  "product", "country", "owner_country", "owner_name"]
    return df[FIELDS]


def read_xes():
    rows, case = [], None
    with gzip.open(RAW / "bpic2013_incidents.xes.gz") as f:
        for _, node in ET.iterparse(f):
            tag = node.tag.split("}")[-1]
            if tag == "trace":
                case = next(c.get("value") for c in node if c.get("key") == "concept:name")
                for event in node:
                    if event.tag.endswith("event"):
                        rows.append({"case_id": case} | {XES[a.get("key")]: a.get("value")
                                                         for a in event if a.get("key") in XES})
                node.clear()
    return pd.DataFrame(rows).reindex(columns=FIELDS).fillna("")


def read_zenodo():
    df = pd.read_csv(RAW / "zenodo_incidents.csv.gz", dtype=str)
    return df.rename(columns={"Activity": "status", "end_time": "ts"})


def reconcile(vinst, xes, zenodo):
    """Compare each copy with the VINST export, field by field, after sorting on incident and instant."""
    ref = vinst.assign(ts=pd.to_datetime(vinst.ts, utc=True), n=vinst.groupby("case_id").cumcount())
    rows = []
    for name, other in [("XES log", xes), ("Zenodo research copy", zenodo)]:
        other = other.assign(ts=pd.to_datetime(other.ts, utc=True, format="ISO8601"),
                             n=other.groupby("case_id").cumcount())
        merged = ref.merge(other, on=["case_id", "n"], how="outer", suffixes=("", "_o"), indicator=True)
        both = merged[merged._merge == "both"]
        for field in FIELDS[1:]:
            present = field in other.columns
            rows.append({"copy": name, "field": field, "rows_reference": len(ref), "rows_copy": len(other),
                         "rows_matched": len(both), "field_present": present,
                         "differences": int((both[field] != both[field + "_o"]).sum()) if present else None})
    return pd.DataFrame(rows)


def main():
    vinst = read_vinst()
    table = reconcile(vinst, read_xes(), read_zenodo())
    table.to_csv(TABLES / "source_reconciliation.csv", index=False)
    return vinst, table


if __name__ == "__main__":
    print(main()[1].to_string())

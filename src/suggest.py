"""Ask the routing assistant one question, or replay the business cases.

python -m src.suggest --product PROD264 --team S42 --country se
python -m src.suggest --cases
"""
import argparse
import json

import pandas as pd

from . import config
from .routing import MIN_SHARE, RoutingMemory, load


def memory_at(df, at):
    memory = RoutingMemory()
    for row in df[df.resolved_at < at].to_dict("records"):
        memory.learn(row)
    return memory


def answer(memory, product, first_team, country):
    ranked, n, basis = memory.suggest({"product": product, "first_team": first_team, "country": country})
    if not ranked:
        return {"suggestion": None, "reason": "fewer than 3 similar incidents are known"}
    team, share = ranked[0]
    reason = f"{share:.0%} of the {n} similar incidents (same {basis}) were resolved by {team}"
    if share < MIN_SHARE:
        return {"suggestion": None, "reason": f"no clear destination: {reason}"}
    if team == first_team:
        return {"suggestion": team, "keep": True, "reason": reason + ", the team that has it now"}
    return {"suggestion": team, "keep": False, "reason": reason}


def outcome(result):
    if result["suggestion"] is None:
        return "silent"
    return "keep" if result["keep"] else result["suggestion"]


def run_cases(df=None):
    memory = memory_at(load() if df is None else df, pd.Timestamp("2012-05-05", tz=config.TZ))
    rows = []
    for case in config.load_yaml("business_cases.yaml"):
        result = answer(memory, **case["situation"])
        rows.append({"id": case["id"], "case": case["title"], "expected": case["expected"], "answer": outcome(result),
                     "passed": outcome(result) == case["expected"], "reason": result["reason"], "why": case["why"]})
    table = pd.DataFrame(rows)
    table.to_csv(config.TABLES / "business_cases.csv", index=False)
    return table


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--product"), parser.add_argument("--team"), parser.add_argument("--country", default="unknown")
    parser.add_argument("--at", default="2012-05-05", help="only incidents resolved before this date are used")
    parser.add_argument("--cases", action="store_true")
    a = parser.parse_args()
    if a.cases:
        print(run_cases()[["id", "expected", "answer", "passed", "reason"]].to_string(index=False))
    else:
        print(json.dumps(answer(memory_at(load(), pd.Timestamp(a.at, tz=config.TZ)), a.product, a.team, a.country), indent=2))

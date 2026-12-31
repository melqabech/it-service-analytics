"""Routing assistant: when an incident leaves its first team, suggest the team that will finally resolve it.

Rule, readable by a dispatcher: look at the past incidents with the same product, first team and country. If fewer
than 3 are known, widen to product and first team, then to product. If at least 80 % of them were resolved by one
team, suggest that team. Otherwise say nothing. The two numbers were set in advance, not tuned: the extract only has
one day of usable memory before the test, too little to tune anything (reports/tables/routing_sensitivity.csv shows
what other values would give).

Every evaluation is a replay: a suggestion made at time t only uses incidents resolved before t.
"""
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

from . import config

LEVELS = [("product", "first_team", "country"), ("product", "first_team"), ("product",)]
LEVEL_NAMES = ["product, first team and country", "product and first team", "product"]
MIN_SIMILAR = 3
MIN_SHARE = 0.80
TEST_START = pd.Timestamp("2012-05-03", tz=config.TZ)

QUERY = """
SELECT i.case_id, i.opened_at, i.resolved_at, i.first_team, i.resolver_team, i.product, i.country, i.in_cohort,
       i.n_transfers, i.h_to_resolve, t.ts AS asked_at, t.to_team AS first_destination
FROM core.incident i JOIN core.transfer t ON t.case_id = i.case_id AND t.transfer_no = 1
WHERE i.resolved_at IS NOT NULL ORDER BY t.ts, i.case_id
"""


class RoutingMemory:
    """Counts of resolver teams for each group of similar incidents."""

    def __init__(self, min_similar=MIN_SIMILAR):
        self.min_similar = min_similar
        self.counts = [defaultdict(Counter) for _ in LEVELS]

    def learn(self, incident):
        for level, keys in enumerate(LEVELS):
            self.counts[level][tuple(incident[c] for c in keys)][incident["resolver_team"]] += 1

    def suggest(self, incident):
        """Ranked teams with their share, number of similar incidents, and what "similar" means here."""
        for level, keys in enumerate(LEVELS):
            seen = self.counts[level].get(tuple(incident[c] for c in keys))
            n = sum(seen.values()) if seen else 0
            if n >= self.min_similar:
                ranked = sorted(((team, c / n) for team, c in seen.items()), key=lambda x: (-x[1], x[0]))
                return ranked, n, LEVEL_NAMES[level]
        return [], 0, "none"


def load():
    with config.connect() as conn:
        df = pd.read_sql_query(QUERY, conn)
    conn.close()
    for c in ("opened_at", "resolved_at", "asked_at"):
        df[c] = pd.to_datetime(df[c], utc=True).dt.tz_convert(config.TZ)
    return df


def replay(df, min_similar=MIN_SIMILAR, min_share=MIN_SHARE):
    """Walk through time: learn each incident when it is resolved, answer when it is transferred."""
    rows = df.to_dict("records")
    learn = sorted(rows, key=lambda r: r["resolved_at"])
    memory, i, out = RoutingMemory(min_similar), 0, []
    for row in rows:
        while i < len(learn) and learn[i]["resolved_at"] < row["asked_at"]:
            memory.learn(learn[i])
            i += 1
        ranked, support, basis = memory.suggest(row)
        out.append({"suggested_team": ranked[0][0] if ranked else None, "share": ranked[0][1] if ranked else 0.0,
                    "support": support, "basis": basis,
                    "alternatives": " / ".join(f"{t} {p:.0%}" for t, p in ranked[:3])})
    res = pd.concat([df.reset_index(drop=True), pd.DataFrame(out)], axis=1)
    res["hit"] = res.suggested_team == res.resolver_team
    res["human_hit"] = res.first_destination == res.resolver_team
    res["shown"] = res.share >= min_share
    res["is_test"] = res.opened_at >= TEST_START
    return res


def sensitivity(df):
    rows = []
    for m in (1, 2, 3, 5, 10):
        for share in (0.7, 0.8, 0.9):
            test = replay(df, m, share).query("is_test")
            shown = test[test.shown]
            rows.append({"min_similar": m, "min_share": share, "coverage": len(shown) / len(test),
                         "precision": shown.hit.mean(), "first_destination_right": shown.human_hit.mean()})
    return pd.DataFrame(rows)


def bootstrap(res, stat, n=2000, seed=7):
    """95 % interval, resampling whole products: incidents on the same product are not independent."""
    rng = np.random.default_rng(seed)
    groups = [g for _, g in res.groupby("product")]
    sizes = [stat(g) for g in groups]
    num, den = np.array([s[0] for s in sizes], float), np.array([s[1] for s in sizes], float)
    pick = rng.integers(0, len(groups), (n, len(groups)))
    d = den[pick].sum(1)
    values = num[pick].sum(1)[d > 0] / d[d > 0]
    return [float(x) for x in np.quantile(values, [0.025, 0.975])]


def summarise(test):
    shown = test[test.shown]
    precision = lambda g: (g.hit.sum(), len(g))
    human = lambda g: (g.human_hit.sum(), len(g))
    gap = lambda g: (g.hit.sum() - g.human_hit.sum(), len(g))
    missed = shown[shown.hit & ~shown.human_hit]
    broken = shown[~shown.hit & shown.human_hit]
    # A transfer cannot target its own team: the fair comparison leaves out incidents that end where they started.
    away, away_all = shown[shown.first_team != shown.resolver_team], test[test.first_team != test.resolver_team]
    return {
        "n_test": len(test), "right_all": float(test.hit.mean()),
        "human_first_destination_all": float(test.human_hit.mean()),
        "n_shown": len(shown), "coverage": len(shown) / len(test),
        "precision_shown": float(shown.hit.mean()), "precision_shown_ci": bootstrap(shown, precision),
        "human_on_shown": float(shown.human_hit.mean()), "human_on_shown_ci": bootstrap(shown, human),
        "gap": float(shown.hit.mean() - shown.human_hit.mean()), "gap_ci": bootstrap(shown, gap),
        "assistant_right_team_wrong": len(missed), "assistant_wrong_team_right": len(broken),
        "median_hours_when_team_wrong": float(missed.h_to_resolve.median()),
        "transfers_when_team_wrong": int(missed.n_transfers.sum()),
        "n_shown_away": len(away), "precision_shown_away": float(away.hit.mean()),
        "human_on_shown_away": float(away.human_hit.mean()), "gap_away": float(away.hit.mean() - away.human_hit.mean()),
        "gap_away_ci": bootstrap(away, gap),
        "right_all_away": float(away_all.hit.mean()), "human_all_away": float(away_all.human_hit.mean()),
        "n_products_shown": int(shown["product"].nunique()),
    }


def baselines(res):
    """Simple rules on the same test incidents."""
    test = res[res.is_test]
    past = res[res.resolved_at < TEST_START]
    by_product = past.groupby("product").resolver_team.agg(lambda s: s.value_counts().index[0])
    habit = past.groupby(["product", "first_team"]).first_destination.agg(lambda s: s.value_counts().index[0])
    rule1 = test["product"].map(by_product)
    rule2 = pd.Series([habit.get((p, t)) for p, t in zip(test["product"], test.first_team)], index=test.index)
    shown = test.shown
    rows = [("First destination chosen by the team", test.first_destination),
            ("Most frequent resolver of the product", rule1),
            ("Usual destination of the first team for the product", rule2),
            ("Routing assistant, if it always spoke", test.suggested_team)]
    return pd.DataFrame([{"rule": name, "right_on_all_test": (p == test.resolver_team).mean(),
                          "right_when_assistant_speaks": (p == test.resolver_team)[shown].mean()} for name, p in rows])


def main():
    df = load()
    grid = sensitivity(df)
    grid.to_csv(config.TABLES / "routing_sensitivity.csv", index=False)
    res = replay(df)
    base = baselines(res)
    base.to_csv(config.TABLES / "routing_baselines.csv", index=False)
    return res, summarise(res[res.is_test]), grid, base


if __name__ == "__main__":
    r, s, g, b = main()
    print(g.to_string(), "\n", b.to_string())
    for key, value in s.items():
        print(key, value)

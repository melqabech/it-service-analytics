"""Evidence for the use-case assessment: a heavier routing model, and an early warning on slow incidents."""
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

from . import config
from .routing import LEVELS, RoutingMemory, TEST_START


TRAIN_START = pd.Timestamp("2012-05-02", tz=config.TZ)


def candidate_rows(df):
    """One row per (transfer, team already seen on the product), with counts and shares at each level."""
    rows = df.to_dict("records")
    learn = sorted(rows, key=lambda r: r["resolved_at"])
    memory, i, out = RoutingMemory(), 0, []
    for row in rows:
        while i < len(learn) and learn[i]["resolved_at"] < row["asked_at"]:
            memory.learn(learn[i])
            i += 1
        seen = [memory.counts[level].get(tuple(row[c] for c in keys), {}) for level, keys in enumerate(LEVELS)]
        totals = [sum(s.values()) for s in seen]
        for team in seen[-1]:
            features = {"is_first_team": team == row["first_team"]}
            for level, (s, n) in enumerate(zip(seen, totals)):
                features |= {f"n{level}": n, f"share{level}": s.get(team, 0) / n if n else 0.0}
            out.append(features | {"case_id": row["case_id"], "team": team, "y": team == row["resolver_team"]})
    return pd.DataFrame(out)


def routing_challenger(df, coverage):
    """LightGBM ranks the candidate teams. Trained on 2 May (outcomes known that evening), tested from 3 May."""
    cand = candidate_rows(df)
    info = df.set_index("case_id")
    train_ids = info.index[(info.asked_at >= TRAIN_START) & (info.asked_at < TEST_START) & (info.resolved_at < TEST_START)]
    test_ids = info.index[info.opened_at >= TEST_START]
    features = [c for c in cand.columns if c not in ("case_id", "team", "y")]
    train, test = cand[cand.case_id.isin(train_ids)], cand[cand.case_id.isin(test_ids)].copy()
    model = lgb.LGBMClassifier(n_estimators=150, learning_rate=0.05, num_leaves=7, min_child_samples=20,
                               random_state=7, verbose=-1).fit(train[features], train.y)
    test["score"] = model.predict_proba(test[features])[:, 1]
    best = test.sort_values(["score", "team"], ascending=[False, True]).drop_duplicates("case_id")
    shown = best.head(round(coverage * len(test_ids)))
    return {"n_train_transfers": len(train_ids), "right_all": float(best.y.sum() / len(test_ids)),
            "precision_same_coverage": float(shown.y.mean())}


def slow_incident_warning():
    """Can we tell at opening that an incident will not be resolved within 24 hours?

    Trained on incidents opened on 2 May (labels complete at the end of 3 May), tested on those opened on 4 May.
    """
    with config.connect() as conn:
        df = pd.read_sql_query(f"""
            SELECT i.opened_at AT TIME ZONE '{config.TZ}' AS opened, i.product, i.country, i.first_team,
                   i.first_line::text AS first_line, i.first_org_line, e.state, h_to_resolve
            FROM core.incident i JOIN core.incident_event e ON e.case_id = i.case_id AND e.seq = 1
            WHERE in_cohort ORDER BY i.opened_at, i.case_id""", conn)
    conn.close()
    y = (df.h_to_resolve.fillna(np.inf) > 24).to_numpy()
    X = df[["product", "country", "first_team", "first_line", "first_org_line", "state"]]
    day = df.opened.dt.day
    train, test = (day == 2).to_numpy(), (day == 4).to_numpy()
    model = make_pipeline(OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10),
                          LogisticRegression(max_iter=2000)).fit(X[train], y[train])
    p = model.predict_proba(X[test])[:, 1]
    rate = pd.Series(y[train]).groupby(df.first_team[train].to_numpy()).mean()
    simple = df.first_team[test].map(rate).fillna(y[train].mean())
    top = np.argsort(-p)[: round(0.2 * len(p))]
    return {"n_train": int(train.sum()), "n_test": int(test.sum()), "slow_share_test": float(y[test].mean()),
            "auc": float(roc_auc_score(y[test], p)), "average_precision": float(average_precision_score(y[test], p)),
            "auc_team_rate_only": float(roc_auc_score(y[test], simple)),
            "slow_found_in_top20pct": float(y[test][top].sum() / y[test].sum()),
            "precision_top20pct": float(y[test][top].mean())}

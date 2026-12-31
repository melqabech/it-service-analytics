"""As-is process: conformity to the expected steps, cost of ping-pong, and the process map."""
import matplotlib
import numpy as np
import pandas as pd

from . import config

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

CONFORMITY = [
    ("Closed without a resolution step", "closed_at IS NOT NULL AND resolved_at IS NULL", "true"),
    ("Work done again after the resolution (reopened)", "reopened", "resolved_at IS NOT NULL"),
    ("Transfer from first line straight to third line",
     "EXISTS (SELECT 1 FROM core.transfer t WHERE t.case_id = i.case_id AND from_line = 1 AND to_line = 3)",
     "n_transfers > 0"),
    ("Came back to a team that had already handled it (ping-pong)", "ping_pong", "n_transfers > 0"),
    ("Escalated, then resolved by the first line",
     "max_line > 1 AND resolver_line = 1", "max_line > 1"),
]


def conformity():
    rows = []
    with config.connect() as conn, conn.cursor() as cur:
        for name, condition, population in CONFORMITY:
            cur.execute(f"SELECT count(*) FILTER (WHERE {condition}), count(*) FROM core.incident i "
                        f"WHERE in_cohort AND ({population})")
            n, total = cur.fetchone()
            rows.append({"check": name, "incidents": n, "out_of": total, "pct": 100 * n / total})
    conn.close()
    return pd.DataFrame(rows)


def ping_pong_cost(n_boot=1000, seed=7):
    """Ratio of time to resolve, with against without ping-pong, inside groups of comparable incidents.

    Groups share the product, the latest impact, the highest line and the fact of having been transferred.
    It is an association: a hard incident both travels more and takes longer.
    """
    with config.connect() as conn:
        df = pd.read_sql_query("SELECT product, impact, max_line, ping_pong, h_to_resolve FROM core.incident "
                               "WHERE in_cohort AND resolved_at IS NOT NULL AND n_transfers > 0", conn)
    conn.close()
    df["y"] = np.log(df.h_to_resolve.clip(lower=1 / 60))
    keys = ["product", "impact", "max_line"]
    df["x"] = df.ping_pong.astype(float)
    df["yd"] = df.y - df.groupby(keys).y.transform("mean")
    df["xd"] = df.x - df.groupby(keys).x.transform("mean")
    per = df.assign(xy=df.xd * df.yd, xx=df.xd ** 2).groupby("product")[["xy", "xx"]].sum().to_numpy()
    rng = np.random.default_rng(seed)
    b = per[rng.integers(0, len(per), (n_boot, len(per)))].sum(1)
    medians = df.groupby("ping_pong").h_to_resolve.median()
    return {"n": len(df), "median_hours_without": float(medians[False]), "median_hours_with": float(medians[True]),
            "ratio_raw": float(np.exp(df.y[df.ping_pong].mean() - df.y[~df.ping_pong].mean())),
            "ratio_adjusted": float(np.exp(per[:, 0].sum() / per[:, 1].sum())),
            "ratio_adjusted_ci": [float(x) for x in np.exp(np.quantile(b[:, 0] / b[:, 1], [0.025, 0.975]))]}


# Position and label of each step of the map. Rare statuses are left out and counted in the caption.
NODES = {"Opening": (0, 2, "Opening"), "Queued / Awaiting Assignment": (2.2, 0.6, "In queue"),
         "Accepted / In Progress": (4.4, 2, "In progress"), "Accepted / Assigned": (2.2, 3.4, "Assigned"),
         "Accepted / Wait - User": (6.4, 3.6, "Waiting\nfor user"), "Accepted / Wait": (6.4, 0.4, "Other wait"),
         "Completed / In Call": (8.7, 0.9, "Resolved\nduring the call"),
         "Completed / Resolved": (8.7, 2.7, "Resolved"), "Completed / Closed": (11, 2.7, "Closed")}
MERGE = {f"Accepted / Wait - {x}": "Accepted / Wait" for x in ("Implementation", "Vendor", "Customer")}


def draw_map(path, min_n=130):
    with config.connect() as conn:
        df = pd.read_sql_query("SELECT * FROM mart.transition", conn)
    conn.close()
    df["a"], df["b"] = df.state_from.replace(MERGE), df.state_to.replace(MERGE)
    edges = df.groupby(["a", "b"], as_index=False).n.sum()
    total = edges.n.sum()
    kept = edges[(edges.n >= min_n) & (edges.a != edges.b) & edges.a.isin(NODES) & edges.b.isin(NODES)]
    loops = edges[(edges.a == edges.b)].set_index("a").n
    handover = {("Accepted / In Progress", "Queued / Awaiting Assignment")}
    fig, ax = plt.subplots(figsize=(13, 5.6))
    pairs = set(zip(kept.a, kept.b))
    for r in kept.itertuples():
        (x0, y0, _), (x1, y1, _) = NODES[r.a], NODES[r.b]
        color = "#C2410C" if (r.a, r.b) in handover else "#475569"
        rad = 0.18 if (r.b, r.a) in pairs else 0.06
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), connectionstyle=f"arc3,rad={rad}", shrinkA=34, shrinkB=34,
                                     arrowstyle="-|>", mutation_scale=13, lw=0.7 + 5 * r.n / kept.n.max(),
                                     color=color, alpha=0.75, zorder=1))
        dx, dy = x1 - x0, y1 - y0
        ax.text(x0 + 0.45 * dx + rad * dy / 2, y0 + 0.45 * dy - rad * dx / 2, f"{r.n:,}", fontsize=9, ha="center",
                va="center", color=color, zorder=4, bbox=dict(fc="white", ec="none", pad=0.8))
    for key, (x, y, label) in NODES.items():
        ax.add_patch(FancyBboxPatch((x - 0.62, y - 0.27), 1.24, 0.54, boxstyle="round,pad=0.04", fc="#EEF2F7",
                                    ec="#1E3A5F", lw=1.2, zorder=3))
        ax.text(x, y, label, ha="center", va="center", fontsize=10, zorder=5, color="#0F172A")
    ax.set_xlim(-0.8, 11.8), ax.set_ylim(-0.2, 4.3), ax.axis("off")
    ax.set_title("How an incident really moves: incidents opened on 2 to 4 May 2012 (4,728)", loc="left", fontsize=13)
    shown = kept.n.sum() + loops.reindex(list(NODES)).sum()
    ax.text(-0.7, -0.15, f"Orange: handed over to another queue. Not drawn: flows under {min_n} steps, and what repeats a status, such as "
            f"{loops['Accepted / In Progress']:,} notes in progress. Flows and repeats shown or quoted here cover {shown / total:.0%} of the steps.", fontsize=9, color="#475569")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    checks = conformity()
    checks.to_csv(config.TABLES / "process_conformity.csv", index=False)
    draw_map(config.FIGURES / "01_process_map.png")
    return checks, ping_pong_cost()


if __name__ == "__main__":
    c, p = main()
    print(c.to_string(), p)

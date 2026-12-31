"""Run every step in order: python run_pipeline.py [--skip-download]"""
import argparse
import json
import time
import warnings

from src import config, download, feasibility, load, process_map, publish, report, routing, sources, suggest
from tools import build_grafana

warnings.filterwarnings("ignore", message="pandas only supports SQLAlchemy")


def step(name, fn, *args):
    t = time.time()
    out = fn(*args)
    print(f"[{time.time() - t:5.1f} s] {name}")
    return out


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--skip-download", action="store_true")
    if not args.parse_args().skip_download:
        step("download and fingerprint of the sources", download.main)
    vinst, reconciliation = step("comparison of the three copies", sources.main)
    run_id = step("raw and core zones, pseudonyms", load.main, vinst)
    suggestions, summary, grid, baselines = step("routing assistant, replay", routing.main)
    quality, kpis = step("quality rules, indicators, access rights", publish.main, run_id, reconciliation, suggestions)
    challenger = step("heavier routing model", feasibility.routing_challenger, routing.load(), summary["coverage"])
    slow = step("early warning on slow incidents", feasibility.slow_incident_warning)
    cases = step("business cases", suggest.run_cases)
    checks, ping_pong = step("process map and conformity", process_map.main)
    step("grafana dashboards", build_grafana.main)
    results = {"run_id": run_id, "kpis": dict(zip(kpis.kpi_id, kpis.value)),
               "quality": quality.status.value_counts().to_dict(), "routing": summary, "routing_challenger": challenger,
               "business_cases": f"{cases.passed.sum()}/{len(cases)}", "slow_incident_warning": slow, "ping_pong": ping_pong,
               "conformity": checks.set_index("check").pct.to_dict()}
    (config.ROOT / "reports" / "results.json").write_text(json.dumps(results, indent=2))
    step("weekly report", report.main, run_id)


if __name__ == "__main__":
    main()

"""Programmatically build and execute the 3 Zippto Night Owl Jupyter notebooks."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import nbformat as nbf

PROJECT_ROOT = Path(__file__).resolve().parent.parent
NB_DIR = PROJECT_ROOT / "notebooks"


def make_nb(cells: list[tuple[str, str]]) -> nbf.NotebookNode:
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    }
    nb.cells = [
        nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src)
        for kind, src in cells
    ]
    return nb


def build_and_execute(filename: str, cells: list[tuple[str, str]]) -> None:
    NB_DIR.mkdir(parents=True, exist_ok=True)
    path = NB_DIR / filename
    nb = make_nb(cells)
    nbf.write(nb, path)
    import os, tempfile
    tmp_j = Path(tempfile.gettempdir()) / "zippto_jupyter"
    for d in ["ipython", "config", "data", "runtime"]:
        (tmp_j / d).mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["IPYTHONDIR"] = str(tmp_j / "ipython")
    env["JUPYTER_CONFIG_DIR"] = str(tmp_j / "config")
    env["JUPYTER_DATA_DIR"] = str(tmp_j / "data")
    env["JUPYTER_RUNTIME_DIR"] = str(tmp_j / "runtime")
    cmd = [
        sys.executable, "-m", "nbconvert",
        "--to", "notebook", "--execute", "--inplace",
        "--ExecutePreprocessor.timeout=120",
        str(path),
    ]
    print(f"Executing {filename}...")
    res = subprocess.run(cmd, cwd=str(NB_DIR), env=env, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stderr)
        raise RuntimeError(f"Notebook execution failed: {filename}")
    print(f"  OK -> {path}")


def main() -> None:
    setup_code = """import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

PROJECT_ROOT = Path.cwd().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

sns.set_theme(style="whitegrid")
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
REPORTS = PROJECT_ROOT / "reports"
"""

    nb1 = [
        ("md", "# 01 — Zippto Night Owl: Data Cleaning Audit & Exploratory Data Analysis\n\nReproducible forensic audit of the raw v1.1 dataset (`340,249` raw rows) and EDA of the cleaned `316,981` delivered orders across 16 weeks (3 Aug – 22 Nov 2026 IST)."),
        ("code", setup_code),
        ("md", "## 1. Data-Quality Audit Summary"),
        ("code", """with (REPORTS / "data_cleaning_audit.json").open() as f:
    audit = json.load(f)

print("Raw row counts:", audit["raw_row_counts"])
print("\\nKey data quality issues:")
for k, v in audit["data_quality_issues"].items():
    if not isinstance(v, dict):
        print(f"  - {k}: {v}")
print("\\nCleaned row counts:", audit["cleaned_row_counts"])"""),
        ("md", "## 2. Raw City Spelling Variations Fixed"),
        ("code", """pd.Series(audit["data_quality_issues"]["raw_city_value_counts"]).rename_axis("raw_city").reset_index(name="rows")"""),
        ("md", "## 3. Load Cleaned Delivered Orders & Explore Hourly / Weekly Patterns"),
        ("code", """delivered = pd.read_parquet(DATA_PROCESSED / "orders_delivered_clean.parquet")
sl = delivered[delivered["since_launch"]].copy()
print(f"Delivered (16w): {len(delivered):,} | Post-launch (W9-W16): {len(sl):,} | Night: {sl['is_night'].sum():,}")
delivered.head(5)"""),
        ("code", """fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4))
hr = sl.groupby(["hour", "period"], as_index=False)["order_id"].count()
ax1.bar(hr["hour"], hr["order_id"], color=["#4F46E5" if p == "Night" else "#0F766E" for p in hr["period"]])
ax1.set_xticks(range(24))
ax1.set_title("Post-Launch Orders by Hour (IST)")
ax1.set_xlabel("Hour (IST)")
ax1.set_ylabel("Orders")

wk = delivered.groupby(["week_number", "period"], as_index=False)["order_id"].count()
sns.lineplot(data=wk, x="week_number", y="order_id", hue="period", marker="o", ax=ax2,
             palette={"Night": "#4F46E5", "Day": "#0F766E"})
ax2.axvline(8.5, linestyle="--", color="#D97706", label="Launch")
ax2.set_title("Weekly Order Trend (Weeks 1-16)")
ax2.set_xlabel("Week Number")
ax2.set_ylabel("Orders")
plt.tight_layout()
plt.show()"""),
        ("md", "## 4. Verify SLA Window Difference (15-min Night vs 10-min Day) & Refund Lag"),
        ("code", """print(sl.groupby(["period", "promised_minutes"]).agg(
    orders=("order_id", "count"),
    avg_delivered_min=("delivered_minutes", "mean"),
    on_time_pct=("is_on_time", lambda x: x.mean() * 100),
    refund_rate_gmv_pct=("refund_amount", lambda x: x.sum() / sl.loc[x.index, "gmv"].sum() * 100)
).round(2))"""),
    ]

    nb2 = [
        ("md", "# 02 — Business Questions, Unit Economics & A/B Experiment Analysis\n\nCross-verifies all 12 business questions against SQLite SQL, analyzes contribution margin across cities & hour bands, and evaluates the randomized free-delivery experiment including novelty decay."),
        ("code", setup_code + "\nfrom src.database import query_sql\nfrom src.analysis import SQL_QUERIES\n"),
        ("md", "## 1. Final Answer Table — All 12 Business Questions (SQL Cross-Verified)"),
        ("code", """answers = pd.read_csv(REPORTS / "business_questions_answers.csv")
answers[["question_no", "business_question", "actual_answer", "interpretation"]]"""),
        ("md", "## 2. Unit Economics & Break-Even Analysis"),
        ("code", """with (REPORTS / "analysis_summary.json").open() as f:
    summary = json.load(f)

print("Night vs Day Unit Economics (per order):")
display(pd.DataFrame(summary["unit_economics"]["by_period"])[[
    "period", "orders", "gmv_per_order", "delivery_fee_per_order", "net_revenue_per_order",
    "rider_cost_per_order", "packaging_cost_per_order", "night_store_cost_per_order", "cm_per_order", "total_cm"
]].round(2))

print("\\nNight Unit Economics by City:")
display(pd.DataFrame(summary["unit_economics"]["by_city_night"])[[
    "city", "orders", "net_revenue_per_order", "night_store_cost_per_order", "cm_per_order", "total_cm"
]].round(2))

print("\\nBreak-Even Scenarios:")
display(pd.DataFrame(summary["unit_economics"]["breakeven_scenarios"]))"""),
        ("md", "## 3. Store Consolidation Simulation (4 → 2 Night Stores)"),
        ("code", """pd.DataFrame(summary["unit_economics"]["consolidation_simulation"])"""),
        ("md", "## 4. Free-Delivery A/B Experiment: Balance, ITT Lift & Novelty Decay"),
        ("code", """exp = summary["experiment"]
print("SRM test:", exp["srm_test"])
print("City balance test:", {k: v for k, v in exp["city_balance_test"].items() if k != "table"})
print("\\nCovariate Balance:")
display(pd.DataFrame(exp["covariate_balance"])[["metric", "free_delivery", "control", "abs_diff", "p_value"]])
print("\\nITT Experiment Results (All 42,000 Assigned Users):")
display(pd.DataFrame(exp["itt_results"])[["metric", "free_delivery", "control", "lift_pct", "ci_95_low", "ci_95_high", "p_value"]])
print("\\nIncremental Economics:", exp["incremental_economics"])"""),
        ("code", """wk_exp = pd.DataFrame(exp["weekly_novelty"])
fig, ax = plt.subplots(figsize=(9, 4))
ax.errorbar(
    wk_exp["week_number"], wk_exp["lift_pct"],
    yerr=[wk_exp["lift_pct"] - wk_exp["ci_95_lift_low_pct"], wk_exp["ci_95_lift_high_pct"] - wk_exp["lift_pct"]],
    fmt="-o", color="#4F46E5", capsize=4, linewidth=2, label="Weekly Lift % (95% CI)"
)
ax.axhline(0, color="#DC2626", linestyle="--")
ax.set_title("Novelty Decay: Free-Delivery Lift Collapsed from +36.6% (W9) to -0.03% (W16)")
ax.set_xlabel("Week Number (W9 = Launch Week 1)")
ax.set_ylabel("Night Orders / Assigned User Lift (%)")
ax.legend()
plt.tight_layout()
plt.show()"""),
    ]

    nb3 = [
        ("md", "# 03 — Bonus Analysis: Day-Order Halo Check & 4-Week Night Demand Forecast\n\nTests whether Night Owl creates daytime spillover (or cannibalization) and builds a validated 28-day damped additive Holt-Winters forecast."),
        ("code", setup_code),
        ("md", "## 1. Day-Order Halo / Cannibalization Check"),
        ("code", """with (REPORTS / "analysis_summary.json").open() as f:
    summary = json.load(f)
bonus = summary["bonus"]

print(f"Total day orders pre-launch (W1-W8):  {bonus['total_day_orders_pre_8w']:,}")
print(f"Total day orders post-launch (W9-W16): {bonus['total_day_orders_post_8w']:,} ({bonus['day_orders_change_pct']:+.2f}%)")
print("\\nCausal Experiment DiD on Day Orders/User:")
print(json.dumps(bonus["halo_causal_exp_did"], indent=2))
display(pd.DataFrame(bonus["halo_observational"]).round(3))"""),
        ("md", "## 2. Four-Week Night Demand Forecast (Holt-Winters, Period = 7 Days)"),
        ("code", """print("14-Day Holdout Validation:", bonus["forecast_validation"])
fc_wk = pd.DataFrame(bonus["forecast_next_4_weeks"])
display(fc_wk.round(1))

fh = pd.DataFrame(bonus["forecast_history_daily"])
ff = pd.DataFrame(bonus["forecast_next_28d"])
fh["dt"] = pd.to_datetime(fh["date"])
ff["dt"] = pd.to_datetime(ff["date"])

fig, ax = plt.subplots(figsize=(10, 4))
ax.plot(fh["dt"], fh["actual_orders"], color="#4F46E5", label="Actual Daily Night Orders")
ax.plot(ff["dt"], ff["forecast_orders"], color="#059669", linestyle="--", label="28-Day Forecast")
ax.fill_between(ff["dt"], ff["lower_95"], ff["upper_95"], color="#059669", alpha=0.16, label="95% PI")
ax.set_title(f"Night Demand Forecast (Holdout MAPE = {bonus['forecast_validation']['mape_pct']:.2f}%)")
ax.set_ylabel("Daily Night Orders")
ax.legend()
fig.autofmt_xdate()
plt.tight_layout()
plt.show()"""),
    ]

    build_and_execute("01_data_cleaning_and_eda.ipynb", nb1)
    build_and_execute("02_kpis_unit_economics_and_experiment.ipynb", nb2)
    build_and_execute("03_bonus_analysis_and_forecast.ipynb", nb3)


if __name__ == "__main__":
    main()

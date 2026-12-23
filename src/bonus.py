"""Bonus analyses: Day-order halo/habit check, 4-week night demand forecast, and Ask-the-Data."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from src.config import DATA_PROCESSED_DIR


def run_bonus_analysis() -> dict:
    """Run (a) day-order halo/cannibalization analysis and (b) 4-week night demand forecast."""
    delivered = pd.read_parquet(DATA_PROCESSED_DIR / "orders_delivered_clean.parquet")
    customers = pd.read_parquet(DATA_PROCESSED_DIR / "customers_clean.parquet")

    pre = delivered.loc[~delivered["since_launch"]]
    post = delivered.loc[delivered["since_launch"]]
    post_night = post.loc[post["is_night"]]
    post_day = post.loc[~post["is_night"]]

    # (a) Do night users also order more during the day? (DiD-style pre vs post comparison)
    pre_day_u = pre.groupby("customer_id", as_index=False).agg(pre_day_orders=("order_id", "count"), pre_day_gmv=("gmv", "sum"))
    post_day_u = post_day.groupby("customer_id", as_index=False).agg(post_day_orders=("order_id", "count"), post_day_gmv=("gmv", "sum"))
    post_night_u = post_night.groupby("customer_id", as_index=False).agg(post_night_orders=("order_id", "count"))

    u = (
        customers[["customer_id", "city", "experiment_group"]]
        .merge(pre_day_u, on="customer_id", how="left")
        .merge(post_day_u, on="customer_id", how="left")
        .merge(post_night_u, on="customer_id", how="left")
    )
    for c in ["pre_day_orders", "pre_day_gmv", "post_day_orders", "post_day_gmv", "post_night_orders"]:
        u[c] = u[c].fillna(0)
    u["is_night_user"] = u["post_night_orders"] >= 1
    u["day_order_delta"] = u["post_day_orders"] - u["pre_day_orders"]
    u["day_gmv_delta"] = u["post_day_gmv"] - u["pre_day_gmv"]

    halo_summary = (
        u.groupby("is_night_user", as_index=False)
        .agg(
            users=("customer_id", "count"),
            pre_day_orders=("pre_day_orders", "mean"),
            post_day_orders=("post_day_orders", "mean"),
            day_order_delta=("day_order_delta", "mean"),
            pre_day_gmv=("pre_day_gmv", "mean"),
            post_day_gmv=("post_day_gmv", "mean"),
            day_gmv_delta=("day_gmv_delta", "mean"),
            post_night_orders=("post_night_orders", "mean"),
        )
    )
    night_u_delta = u.loc[u["is_night_user"], "day_order_delta"].values
    non_night_u_delta = u.loc[~u["is_night_user"], "day_order_delta"].values
    t_halo, p_halo = stats.ttest_ind(night_u_delta, non_night_u_delta, equal_var=False)

    # Also check by experiment group (causal check — avoids selection bias!)
    f_delta = u.loc[u["experiment_group"] == "free_delivery", "day_order_delta"].values
    c_delta = u.loc[u["experiment_group"] == "control", "day_order_delta"].values
    t_exp_delta, p_exp_delta = stats.ttest_ind(f_delta, c_delta, equal_var=False)

    # Pre vs post day orders across all users (overall cannibalization check)
    total_pre_day = int(len(pre))
    total_post_day = int(len(post_day))

    # (b) Four-week (28-day) daily night demand forecast using Holt-Winters Exponential Smoothing
    daily_night = (
        post_night.groupby("order_date", as_index=False)
        .agg(orders=("order_id", "count"), gmv=("gmv", "sum"))
        .sort_values("order_date")
    )
    daily_night["order_date"] = pd.to_datetime(daily_night["order_date"])
    ts = daily_night.set_index("order_date")["orders"].asfreq("D")

    hw_model = ExponentialSmoothing(
        ts,
        trend="add",
        seasonal="add",
        seasonal_periods=7,
        damped_trend=True,
    ).fit(optimized=True)

    horizon = 28
    forecast = hw_model.forecast(horizon)
    resid_std = float(np.std(hw_model.resid, ddof=1))

    fc_dates = pd.date_range(ts.index.max() + pd.Timedelta(days=1), periods=horizon, freq="D")
    # Prediction interval widens modestly with horizon sqrt(1 + 0.02*h)
    z95 = 1.96
    fc_rows = []
    for i, (dt, val) in enumerate(zip(fc_dates, forecast.values)):
        se_h = resid_std * np.sqrt(1.0 + 0.02 * i)
        fc_rows.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "forecast_orders": round(max(0.0, float(val)), 1),
                "lower_95": round(max(0.0, float(val - z95 * se_h)), 1),
                "upper_95": round(max(0.0, float(val + z95 * se_h)), 1),
                "forecast_week": int(17 + i // 7),
            }
        )

    fc_df = pd.DataFrame(fc_rows)
    fc_weekly = (
        fc_df.groupby("forecast_week", as_index=False)
        .agg(
            forecast_orders=("forecast_orders", "sum"),
            lower_95=("lower_95", "sum"),
            upper_95=("upper_95", "sum"),
        )
    )

    # Holdout validation (train on first 6 weeks = 42 days, test on last 2 weeks = 14 days)
    train = ts.iloc[:42]
    test = ts.iloc[42:]
    val_model = ExponentialSmoothing(
        train, trend="add", seasonal="add", seasonal_periods=7, damped_trend=True
    ).fit(optimized=True)
    val_pred = val_model.forecast(len(test))
    mape = float(np.mean(np.abs((test.values - val_pred.values) / test.values)) * 100.0)
    mae = float(np.mean(np.abs(test.values - val_pred.values)))

    hist_rows = [
        {"date": d.strftime("%Y-%m-%d"), "actual_orders": int(v)}
        for d, v in ts.items()
    ]

    return {
        "halo_observational": halo_summary.to_dict(orient="records"),
        "halo_obs_ttest": {"t_stat": float(t_halo), "p_value": float(p_halo)},
        "halo_causal_exp_did": {
            "free_delivery_day_delta": float(np.mean(f_delta)),
            "control_day_delta": float(np.mean(c_delta)),
            "diff": float(np.mean(f_delta) - np.mean(c_delta)),
            "t_stat": float(t_exp_delta),
            "p_value": float(p_exp_delta),
        },
        "total_day_orders_pre_8w": total_pre_day,
        "total_day_orders_post_8w": total_post_day,
        "day_orders_change_pct": float((total_post_day - total_pre_day) / total_pre_day * 100.0),
        "forecast_history_daily": hist_rows,
        "forecast_next_28d": fc_rows,
        "forecast_next_4_weeks": fc_weekly.to_dict(orient="records"),
        "forecast_validation": {
            "method": "Damped Additive Holt-Winters (period=7 days)",
            "holdout_days": 14,
            "mae_orders_per_day": round(mae, 2),
            "mape_pct": round(mape, 2),
        },
    }


def answer_data_question(question: str, df: pd.DataFrame) -> str:
    """Deterministic, zero-hallucination Q&A engine over the active cleaned DataFrame."""
    q = question.strip().lower()
    if not q:
        return "Ask a question about orders, GMV, cities, contribution margin, on-time %, refunds, repeat rate, or experiment lift."

    # Detect scope modifiers
    city_hit = None
    for c in ["bengaluru", "bangalore", "mumbai", "bombay", "gurugram", "gurgaon", "hyderabad"]:
        if c in q:
            city_map = {"bangalore": "Bengaluru", "bombay": "Mumbai", "gurgaon": "Gurugram"}
            city_hit = city_map.get(c, c.title())
            break

    sub = df.copy()
    scope_parts = []
    if city_hit:
        sub = sub.loc[sub["city"] == city_hit]
        scope_parts.append(f"city={city_hit}")
    if "night" in q and "day" not in q:
        sub = sub.loc[sub["is_night"]]
        scope_parts.append("period=Night")
    elif "day" in q and "night" not in q:
        sub = sub.loc[~sub["is_night"]]
        scope_parts.append("period=Day")
    if "free" in q and "control" not in q:
        sub = sub.loc[sub["experiment_group"] == "free_delivery"]
        scope_parts.append("group=free_delivery")
    elif "control" in q and "free" not in q:
        sub = sub.loc[sub["experiment_group"] == "control"]
        scope_parts.append("group=control")

    scope = f" (filter: {', '.join(scope_parts)})" if scope_parts else " (current filtered view)"

    if len(sub) == 0:
        return f"No delivered orders match your query{scope}."

    if "contribution" in q or "margin" in q or "profit" in q or "loss" in q or "cm" in q:
        by_c = sub.groupby("city")["contribution_margin"].agg(["count", "mean", "sum"]).sort_values("mean")
        lines = [f"**Contribution Margin{scope}:** avg **₹{sub['contribution_margin'].mean():.2f}/order**, total **₹{sub['contribution_margin'].sum():,.2f}** across {len(sub):,} orders."]
        if not city_hit and len(by_c) > 1:
            lines.append("By city:")
            for city, r in by_c.iterrows():
                lines.append(f"- {city}: ₹{r['mean']:.2f}/order (total ₹{r['sum']:,.2f}, {int(r['count']):,} orders)")
        return "\n".join(lines)

    if "refund" in q:
        rr_gmv = sub["refund_amount"].sum() / sub["gmv"].sum() * 100.0
        rr_cnt = sub["is_refunded"].mean() * 100.0
        return (
            f"**Refund Rate{scope}:** **{rr_gmv:.2f}%** of GMV "
            f"(₹{sub['refund_amount'].sum():,.2f} refunded out of ₹{sub['gmv'].sum():,.2f}); "
            f"{int(sub['is_refunded'].sum()):,} orders refunded ({rr_cnt:.2f}% of orders)."
        )

    if "on-time" in q or "on time" in q or "sla" in q or "late" in q or "delivery time" in q:
        return (
            f"**Delivery SLA{scope}:** **{sub['is_on_time'].mean()*100:.2f}%** on-time, "
            f"avg delivered time **{sub['delivered_minutes'].mean():.2f} min** "
            f"(promised avg {sub['promised_minutes'].mean():.2f} min) across {len(sub):,} orders."
        )

    if "repeat" in q or "retention" in q or "habit" in q:
        cc = sub.groupby("customer_id")["order_id"].count()
        rep = (cc >= 2).mean() * 100.0
        return (
            f"**Repeat Rate{scope}:** **{rep:.2f}%** "
            f"({int((cc >= 2).sum()):,} of {len(cc):,} unique customers placed 2+ orders)."
        )

    if "experiment" in q or "lift" in q or "free" in q or "control" in q:
        g = df.loc[df["is_night"]].groupby("experiment_group")["order_id"].count()
        return (
            f"**Experiment Night Orders (in active view):** "
            f"free_delivery = **{int(g.get('free_delivery', 0)):,}**, "
            f"control = **{int(g.get('control', 0)):,}**. "
            "Check the **Experiment Lab** tab for full ITT per-assigned-user lift, CIs, and p-values."
        )

    if "gmv" in q or "revenue" in q or "sales" in q or "aov" in q:
        by_c = sub.groupby("city")["net_gmv"].sum().sort_values(ascending=False)
        lines = [
            f"**GMV & Revenue{scope}:** Gross GMV **₹{sub['gmv'].sum():,.2f}**, "
            f"Net GMV **₹{sub['net_gmv'].sum():,.2f}**, "
            f"AOV **₹{sub['gmv'].mean():.2f}**, "
            f"Net Revenue **₹{sub['net_revenue'].sum():,.2f}**."
        ]
        if not city_hit and len(by_c) > 1:
            lines.append("Net GMV ranking: " + " > ".join(f"{c} (₹{v:,.0f})" for c, v in by_c.items()))
        return "\n".join(lines)

    # Default summary response
    return (
        f"**Summary{scope}:** **{len(sub):,}** orders | "
        f"Gross GMV **₹{sub['gmv'].sum():,.2f}** | "
        f"AOV **₹{sub['gmv'].mean():.2f}** | "
        f"CM/Order **₹{sub['contribution_margin'].mean():.2f}** | "
        f"On-Time **{sub['is_on_time'].mean()*100:.2f}%** | "
        f"Refund Rate **{sub['refund_amount'].sum()/sub['gmv'].sum()*100:.2f}%**."
    )

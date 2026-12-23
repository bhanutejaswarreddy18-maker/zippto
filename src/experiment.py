"""Statistical experiment analysis: free night delivery vs control."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.proportion import proportions_ztest

from src.config import DATA_PROCESSED_DIR


def _welch_summary(treat: np.ndarray, ctrl: np.ndarray, metric_name: str) -> dict:
    """Two-sided Welch's t-test with 95% confidence interval for difference and lift."""
    t_mean = float(np.mean(treat))
    c_mean = float(np.mean(ctrl))
    diff = t_mean - c_mean
    lift_pct = (diff / c_mean * 100.0) if c_mean != 0 else np.nan

    t_var = float(np.var(treat, ddof=1))
    c_var = float(np.var(ctrl, ddof=1))
    n_t = len(treat)
    n_c = len(ctrl)
    se = float(np.sqrt(t_var / n_t + c_var / n_c))

    # Welch-Satterthwaite degrees of freedom
    df_num = (t_var / n_t + c_var / n_c) ** 2
    df_den = ((t_var / n_t) ** 2) / (n_t - 1) + ((c_var / n_c) ** 2) / (n_c - 1)
    df_w = df_num / df_den if df_den > 0 else float(n_t + n_c - 2)

    t_stat, p_val = stats.ttest_ind(treat, ctrl, equal_var=False)
    t_crit = float(stats.t.ppf(0.975, df_w))
    ci_low = diff - t_crit * se
    ci_high = diff + t_crit * se

    return {
        "metric": metric_name,
        "free_delivery": t_mean,
        "control": c_mean,
        "abs_diff": diff,
        "lift_pct": float(lift_pct),
        "ci_95_low": float(ci_low),
        "ci_95_high": float(ci_high),
        "ci_95_lift_low_pct": float(ci_low / c_mean * 100.0) if c_mean != 0 else np.nan,
        "ci_95_lift_high_pct": float(ci_high / c_mean * 100.0) if c_mean != 0 else np.nan,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
        "significant_at_0_05": bool(p_val < 0.05),
    }


def run_experiment_analysis() -> dict:
    """Evaluate randomization balance, treatment effects, novelty, and city heterogeneity."""
    delivered = pd.read_parquet(DATA_PROCESSED_DIR / "orders_delivered_clean.parquet")
    customers = pd.read_parquet(DATA_PROCESSED_DIR / "customers_clean.parquet")

    # 1. Sample Ratio Mismatch (SRM) check (expected 50/50 split)
    grp_counts = customers["experiment_group"].value_counts()
    n_free = int(grp_counts.get("free_delivery", 0))
    n_ctrl = int(grp_counts.get("control", 0))
    n_total = n_free + n_ctrl
    srm_chi2, srm_p = stats.chisquare([n_free, n_ctrl], [n_total / 2.0, n_total / 2.0])

    # 2. Covariate balance checks (city distribution, signup tenure, pre-launch orders & GMV)
    city_ct = pd.crosstab(customers["city"], customers["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(city_ct)

    free_tenure = customers.loc[customers["experiment_group"] == "free_delivery", "tenure_days_at_launch"].values
    ctrl_tenure = customers.loc[customers["experiment_group"] == "control", "tenure_days_at_launch"].values
    tenure_bal = _welch_summary(free_tenure, ctrl_tenure, "Tenure at launch (days)")

    pre = delivered.loc[~delivered["since_launch"]]
    pre_user = (
        pre.groupby("customer_id", as_index=False)
        .agg(pre_orders=("order_id", "count"), pre_gmv=("gmv", "sum"))
    )
    cust_bal = customers.merge(pre_user, on="customer_id", how="left")
    cust_bal["pre_orders"] = cust_bal["pre_orders"].fillna(0)
    cust_bal["pre_gmv"] = cust_bal["pre_gmv"].fillna(0.0)

    pre_orders_bal = _welch_summary(
        cust_bal.loc[cust_bal["experiment_group"] == "free_delivery", "pre_orders"].values,
        cust_bal.loc[cust_bal["experiment_group"] == "control", "pre_orders"].values,
        "Pre-launch orders per user (W1–W8)",
    )
    pre_gmv_bal = _welch_summary(
        cust_bal.loc[cust_bal["experiment_group"] == "free_delivery", "pre_gmv"].values,
        cust_bal.loc[cust_bal["experiment_group"] == "control", "pre_gmv"].values,
        "Pre-launch GMV per user (₹, W1–W8)",
    )

    # 3. Post-launch user-level dataset (ITT — Intent-to-Treat across all 42,000 assigned users)
    sl = delivered.loc[delivered["since_launch"]].copy()
    sl_night = sl.loc[sl["is_night"]].copy()
    sl_day = sl.loc[~sl["is_night"]].copy()

    night_u = (
        sl_night.groupby("customer_id", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_cm=("contribution_margin", "sum"),
            night_net_rev=("net_revenue", "sum"),
        )
    )
    day_u = (
        sl_day.groupby("customer_id", as_index=False)
        .agg(
            day_orders=("order_id", "count"),
            day_gmv=("gmv", "sum"),
            day_cm=("contribution_margin", "sum"),
        )
    )
    users = customers.merge(night_u, on="customer_id", how="left").merge(day_u, on="customer_id", how="left")
    for c in ["night_orders", "night_gmv", "night_cm", "night_net_rev", "day_orders", "day_gmv", "day_cm"]:
        users[c] = users[c].fillna(0.0)
    users["converted_night"] = (users["night_orders"] >= 1).astype(int)
    users["repeat_night"] = (users["night_orders"] >= 2).astype(int)
    users["total_orders_post"] = users["night_orders"] + users["day_orders"]
    users["total_cm_post"] = users["night_cm"] + users["day_cm"]
    users["total_gmv_post"] = users["night_gmv"] + users["day_gmv"]

    uf = users.loc[users["experiment_group"] == "free_delivery"]
    uc = users.loc[users["experiment_group"] == "control"]

    # Primary & secondary ITT metrics
    itt_results = [
        _welch_summary(uf["night_orders"].values, uc["night_orders"].values, "Night orders per assigned user"),
        _welch_summary(uf["converted_night"].values * 100.0, uc["converted_night"].values * 100.0, "Night conversion rate (%)"),
        _welch_summary(uf["night_gmv"].values, uc["night_gmv"].values, "Night GMV per assigned user (₹)"),
        _welch_summary(uf["night_cm"].values, uc["night_cm"].values, "Night CM per assigned user (₹)"),
        _welch_summary(uf["day_orders"].values, uc["day_orders"].values, "Day orders per assigned user (halo check)"),
        _welch_summary(uf["total_orders_post"].values, uc["total_orders_post"].values, "Total orders per assigned user"),
        _welch_summary(uf["total_cm_post"].values, uc["total_cm_post"].values, "Total CM per assigned user (₹)"),
    ]

    # Exact two-proportion z-test for conversion rate
    conv_counts = np.array([int(uf["converted_night"].sum()), int(uc["converted_night"].sum())])
    conv_nobs = np.array([len(uf), len(uc)])
    z_conv, p_conv = proportions_ztest(conv_counts, conv_nobs)

    # Non-parametric Mann-Whitney U test for night orders per user (skewed count data)
    u_stat, p_mwu = stats.mannwhitneyu(uf["night_orders"].values, uc["night_orders"].values, alternative="two-sided")

    # Conditional (per buyer / per order) metrics — note selection bias caveat!
    bf = uf.loc[uf["night_orders"] >= 1]
    bc = uc.loc[uc["night_orders"] >= 1]
    cond_results = [
        _welch_summary(bf["night_orders"].values, bc["night_orders"].values, "Night orders per night buyer"),
        _welch_summary(bf["repeat_night"].values * 100.0, bc["repeat_night"].values * 100.0, "Night repeat rate among buyers (%)"),
        _welch_summary(
            sl_night.loc[sl_night["experiment_group"] == "free_delivery", "gmv"].values,
            sl_night.loc[sl_night["experiment_group"] == "control", "gmv"].values,
            "Night AOV (₹/order)",
        ),
        _welch_summary(
            sl_night.loc[sl_night["experiment_group"] == "free_delivery", "contribution_margin"].values,
            sl_night.loc[sl_night["experiment_group"] == "control", "contribution_margin"].values,
            "Night CM per order (₹)",
        ),
    ]

    # Incremental economics of free delivery
    extra_night_orders_per_user = float(uf["night_orders"].mean() - uc["night_orders"].mean())
    extra_night_orders_total = extra_night_orders_per_user * len(uf)
    extra_night_cm_total = float((uf["night_cm"].mean() - uc["night_cm"].mean()) * len(uf))
    cost_per_incremental_order = (
        abs(extra_night_cm_total / extra_night_orders_total) if extra_night_orders_total > 0 else np.nan
    )

    # 4. Novelty effect check across Weeks 9–16
    weekly_rows = []
    for wk in sorted(sl_night["week_number"].unique()):
        wk_df = sl_night.loc[sl_night["week_number"] == wk]
        wk_counts = wk_df.groupby("customer_id")["order_id"].count()
        u_wk = customers[["customer_id", "experiment_group"]].merge(
            wk_counts.rename("orders"), on="customer_id", how="left"
        )
        u_wk["orders"] = u_wk["orders"].fillna(0)
        f_w = u_wk.loc[u_wk["experiment_group"] == "free_delivery", "orders"].values
        c_w = u_wk.loc[u_wk["experiment_group"] == "control", "orders"].values
        res = _welch_summary(f_w, c_w, f"Week {int(wk)}")
        weekly_rows.append(
            {
                "week_number": int(wk),
                "launch_week": int(wk - 8),
                "free_delivery_opu": round(res["free_delivery"], 5),
                "control_opu": round(res["control"], 5),
                "lift_pct": round(res["lift_pct"], 2),
                "ci_95_lift_low_pct": round(res["ci_95_lift_low_pct"], 2),
                "ci_95_lift_high_pct": round(res["ci_95_lift_high_pct"], 2),
                "p_value": float(res["p_value"]),
                "free_orders": int(f_w.sum()),
                "ctrl_orders": int(c_w.sum()),
            }
        )

    # Linear trend test on weekly lift % for novelty decay
    wk_arr = np.array([r["launch_week"] for r in weekly_rows], dtype=float)
    lift_arr = np.array([r["lift_pct"] for r in weekly_rows], dtype=float)
    slope, intercept, r_val, trend_p, std_err = stats.linregress(wk_arr, lift_arr)

    # 5. Heterogeneity by city
    city_rows = []
    for city in sorted(customers["city"].unique()):
        u_c = users.loc[users["city"] == city]
        fc = u_c.loc[u_c["experiment_group"] == "free_delivery"]
        cc = u_c.loc[u_c["experiment_group"] == "control"]
        res = _welch_summary(fc["night_orders"].values, cc["night_orders"].values, city)
        cm_res = _welch_summary(fc["night_cm"].values, cc["night_cm"].values, f"{city}_cm")
        city_rows.append(
            {
                "city": city,
                "free_users": int(len(fc)),
                "ctrl_users": int(len(cc)),
                "free_opu": round(res["free_delivery"], 4),
                "ctrl_opu": round(res["control"], 4),
                "lift_pct": round(res["lift_pct"], 2),
                "p_value": float(res["p_value"]),
                "cm_diff_per_user": round(cm_res["abs_diff"], 2),
            }
        )

    return {
        "sample_sizes": {"free_delivery": n_free, "control": n_ctrl, "total": n_total},
        "srm_test": {"chi2": float(srm_chi2), "p_value": float(srm_p), "balanced": bool(srm_p >= 0.05)},
        "city_balance_test": {
            "chi2": float(city_chi2),
            "p_value": float(city_p),
            "balanced": bool(city_p >= 0.05),
            "table": city_ct.reset_index().to_dict(orient="records"),
        },
        "covariate_balance": [tenure_bal, pre_orders_bal, pre_gmv_bal],
        "itt_results": itt_results,
        "conversion_ztest": {"z_stat": float(z_conv), "p_value": float(p_conv)},
        "mann_whitney_night_orders": {"u_stat": float(u_stat), "p_value": float(p_mwu)},
        "conditional_results": cond_results,
        "incremental_economics": {
            "extra_night_orders_per_user": round(extra_night_orders_per_user, 5),
            "extra_night_orders_total_scaled": round(extra_night_orders_total, 1),
            "extra_night_cm_total_scaled": round(extra_night_cm_total, 2),
            "cm_impact_per_incremental_night_order": round(float(cost_per_incremental_order), 2),
        },
        "weekly_novelty": weekly_rows,
        "novelty_trend": {
            "slope_pp_per_week": float(slope),
            "intercept": float(intercept),
            "r_squared": float(r_val ** 2),
            "p_value": float(trend_p),
            "early_avg_lift_w9_w10": float(np.mean([r["lift_pct"] for r in weekly_rows[:2]])),
            "late_avg_lift_w15_w16": float(np.mean([r["lift_pct"] for r in weekly_rows[-2:]])),
        },
        "city_heterogeneity": city_rows,
    }

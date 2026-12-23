"""Unit economics analysis for Zippto Night Owl."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import DATA_PROCESSED_DIR, HOUR_BAND_ORDER, load_cost_sheet


def run_unit_economics() -> dict:
    """Compute detailed contribution margin breakdowns and break-even scenarios."""
    delivered = pd.read_parquet(DATA_PROCESSED_DIR / "orders_delivered_clean.parquet")
    store_nights = pd.read_parquet(DATA_PROCESSED_DIR / "store_nights.parquet")
    cost_sheet = load_cost_sheet()

    sl = delivered.loc[delivered["since_launch"]].copy()
    sl_night = sl.loc[sl["is_night"]].copy()

    def _agg(df: pd.DataFrame, group_cols: list[str] | None = None) -> pd.DataFrame:
        if group_cols:
            g = df.groupby(group_cols, as_index=False)
        else:
            df = df.assign(_all="All")
            g = df.groupby("_all", as_index=False)
        out = g.agg(
            orders=("order_id", "count"),
            gmv_total=("gmv", "sum"),
            gmv_per_order=("gmv", "mean"),
            discount_per_order=("discount", "mean"),
            delivery_fee_per_order=("delivery_fee", "mean"),
            net_revenue_per_order=("net_revenue", "mean"),
            rider_cost_per_order=("rider_cost_per_order", "mean"),
            packaging_cost_per_order=("packaging_cost", "mean"),
            night_store_cost_per_order=("night_store_cost", "mean"),
            night_store_cost_total=("night_store_cost", "sum"),
            cm_per_order=("contribution_margin", "mean"),
            total_cm=("contribution_margin", "sum"),
            refund_amt_per_order=("refund_amount", "mean"),
            cm_refund_adj_per_order=("contribution_margin_refund_adj", "mean"),
            total_cm_refund_adj=("contribution_margin_refund_adj", "sum"),
            on_time_pct=("is_on_time", lambda x: float(x.mean() * 100.0)),
            refund_rate_pct=("is_refunded", lambda x: float(x.mean() * 100.0)),
        )
        # Recompute GMV-weighted refund rate cleanly
        if group_cols:
            rr = df.groupby(group_cols, as_index=False).apply(
                lambda x: pd.Series({"refund_rate_gmv_pct": float(x["refund_amount"].sum() / x["gmv"].sum() * 100.0)}),
                include_groups=False,
            )
            out = out.merge(rr, on=group_cols, how="left")
        else:
            out["refund_rate_gmv_pct"] = float(df["refund_amount"].sum() / df["gmv"].sum() * 100.0)
            out = out.drop(columns=["_all"])
        return out

    by_period = _agg(sl, ["period"]).sort_values("period", ascending=False)
    by_city_period = _agg(sl, ["city", "period"]).sort_values(["city", "period"], ascending=[True, False])
    by_city_night = _agg(sl_night, ["city"]).sort_values("cm_per_order", ascending=True)
    by_hour_band = _agg(sl, ["hour_band"])
    by_hour_band["order_key"] = by_hour_band["hour_band"].apply(
        lambda x: HOUR_BAND_ORDER.index(x) if x in HOUR_BAND_ORDER else 99
    )
    by_hour_band = by_hour_band.sort_values("order_key").drop(columns=["order_key"])
    by_hour = _agg(sl, ["hour"]).sort_values("hour")
    by_week_period = _agg(sl, ["week_number", "period"]).sort_values(["week_number", "period"])
    by_exp_night = _agg(sl_night, ["experiment_group"]).sort_values("experiment_group")
    by_store_night_city = (
        store_nights.groupby("city", as_index=False)
        .agg(
            store_nights=("store_id", "count"),
            zero_order_nights=("is_zero_order_store_night", "sum"),
            total_orders=("night_orders", "sum"),
            avg_orders_per_store_night=("night_orders", "mean"),
            min_orders=("night_orders", "min"),
            max_orders=("night_orders", "max"),
            total_store_cost=("night_store_cost_total", "sum"),
        )
    )
    by_store_night_city["fixed_cost_per_order"] = (
        by_store_night_city["total_store_cost"] / by_store_night_city["total_orders"]
    )

    # Break-even analysis per night order and per store-night
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    fixed_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    avg_rider = float(sl_night["rider_cost_per_order"].mean())
    avg_disc = float(sl_night["discount"].mean())
    avg_fee = float(sl_night["delivery_fee"].mean())
    avg_gmv = float(sl_night["gmv"].mean())

    var_cm_current = gm_rate * (avg_gmv - avg_disc) + avg_fee - avg_rider - pkg_cost
    breakeven_orders_per_store_night_current = (
        float(fixed_cost / var_cm_current) if var_cm_current > 0 else float("inf")
    )

    # Break-even scenarios: (name, delivery_fee, discount, min_gmv_target, rider_cost, store_cost)
    scenarios = []
    for name, fee, disc, gmv, rider, scost in [
        ("Current blended actuals", avg_fee, avg_disc, avg_gmv, avg_rider, fixed_cost),
        ("Stop free delivery (₹25 fee all)", 25.0, avg_disc, avg_gmv, avg_rider, fixed_cost),
        ("₹25 fee + remove NIGHT15 promo", 25.0, 0.0, avg_gmv, avg_rider, fixed_cost),
        ("₹29 fee + no promo + ₹600 AOV", 29.0, 0.0, 600.0, avg_rider, fixed_cost),
        ("₹35 fee + no promo + ₹650 AOV + ₹50 rider", 35.0, 0.0, 650.0, 50.0, fixed_cost),
    ]:
        var_cm = gm_rate * (gmv - disc) + fee - rider - pkg_cost
        be_orders = float(scost / var_cm) if var_cm > 0 else None
        scenarios.append(
            {
                "scenario": name,
                "delivery_fee": round(fee, 2),
                "discount": round(disc, 2),
                "gmv": round(gmv, 2),
                "rider_cost": round(rider, 2),
                "variable_cm_per_order": round(var_cm, 2),
                "breakeven_orders_per_store_night": round(be_orders, 1) if be_orders is not None else None,
            }
        )

    # Check if night orders are variable-margin positive!
    by_city_breakeven = []
    for r in by_city_night.itertuples():
        var_cm_city = r.net_revenue_per_order - r.rider_cost_per_order - r.packaging_cost_per_order
        be_city = float(fixed_cost / var_cm_city) if var_cm_city > 0 else None
        actual_opsn = float(r.orders / 224.0)
        by_city_breakeven.append(
            {
                "city": r.city,
                "actual_orders_per_store_night": round(actual_opsn, 2),
                "variable_cm_per_order": round(var_cm_city, 2),
                "breakeven_orders_per_store_night": round(be_city, 1) if be_city is not None else None,
                "total_cm_per_order": round(r.cm_per_order, 2),
                "gap_orders_per_store_night": round(be_city - actual_opsn, 1) if be_city is not None else None,
            }
        )

    # Also test: what if underperforming cities (Gurugram, Hyderabad) keep only 2 stores instead of 4?
    consolidation_sim = []
    for r in by_city_night.itertuples():
        var_cm_city = r.net_revenue_per_order - r.rider_cost_per_order - r.packaging_cost_per_order
        curr_4 = float(r.total_cm)
        # Assuming 100% demand retained in remaining 2 stores (upper bound) vs 85% retained
        retained_100 = var_cm_city * r.orders - (2 * 56 * fixed_cost)
        retained_85 = var_cm_city * (r.orders * 0.85) - (2 * 56 * fixed_cost)
        consolidation_sim.append(
            {
                "city": r.city,
                "current_4_stores_total_cm": round(curr_4, 2),
                "consolidate_2_stores_100pct_demand_cm": round(retained_100, 2),
                "consolidate_2_stores_85pct_demand_cm": round(retained_85, 2),
                "savings_at_85pct_demand": round(retained_85 - curr_4, 2),
            }
        )

    return {
        "by_period": by_period.to_dict(orient="records"),
        "by_city_period": by_city_period.to_dict(orient="records"),
        "by_city_night": by_city_night.to_dict(orient="records"),
        "by_hour_band": by_hour_band.to_dict(orient="records"),
        "by_hour": by_hour.to_dict(orient="records"),
        "by_week_period": by_week_period.to_dict(orient="records"),
        "by_exp_night": by_exp_night.to_dict(orient="records"),
        "by_store_night_city": by_store_night_city.to_dict(orient="records"),
        "overall_night_variable_cm": round(var_cm_current, 2),
        "breakeven_orders_per_store_night_current": round(breakeven_orders_per_store_night_current, 1),
        "breakeven_scenarios": scenarios,
        "by_city_breakeven": by_city_breakeven,
        "consolidation_simulation": consolidation_sim,
        "total_night_store_cost_8w": float(store_nights["night_store_cost_total"].sum()),
        "total_store_nights": int(len(store_nights)),
        "zero_order_store_nights": int(store_nights["is_zero_order_store_night"].sum()),
        "total_night_cm_8w": float(sl_night["contribution_margin"].sum()),
        "total_night_cm_refund_adj_8w": float(sl_night["contribution_margin_refund_adj"].sum()),
    }

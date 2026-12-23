"""Reproducible data cleaning pipeline for Zippto Night Owl.

Steps performed and audited:
1. Load raw CSV tables and record raw row counts.
2. Standardize city spellings (case, trailing whitespace, aliases).
3. Parse timestamps and convert UTC (`legacy_pos`, trailing `Z`) to IST (`Asia/Kolkata`).
4. Identify and remove duplicate order rows (both exact duplicates and
   cross-format duplicates sharing the same `order_id` after city & IST normalization).
5. Flag and remove internal test orders (`is_test == True`, `T`-prefixed IDs).
6. Separate REFUNDED rows (negative GMV, `-R` suffix), link them to parent DELIVERED
   orders via `parent_order_id`, and prevent double-counting.
7. Separate CANCELLED orders into a dedicated cleaned table.
8. Enrich DELIVERED orders with refund amounts, dimensions (`customers`, `stores`,
   `experiment_assignment`), time features (IST hour, hour band, week 1-16, launch flag),
   on-time flag, and unit economics cost components (including full store-night
   allocation across all night-enabled stores × post-launch nights).
9. Save cleaned datasets (`data/processed/`) and audit report (`reports/data_cleaning_audit.json`).
"""

from __future__ import annotations

import json
from typing import Tuple

import numpy as np
import pandas as pd

from src.config import (
    CITY_MAPPING,
    DATA_PROCESSED_DIR,
    DATA_RAW_DIR,
    LAUNCH_DATE_IST,
    NIGHT_HOURS,
    POST_LAUNCH_END_DATE,
    POST_LAUNCH_START_DATE,
    REPORTS_DIR,
    START_DATE_IST,
    assign_hour_band,
    load_cost_sheet,
    load_rider_cost_by_hour,
)


def standardize_city(series: pd.Series) -> pd.Series:
    """Normalize whitespace, casing, and known aliases to canonical city names."""
    normalized = series.astype(str).str.strip().str.lower()
    mapped = normalized.map(CITY_MAPPING)
    if mapped.isna().any():
        unknown = sorted(series[mapped.isna()].unique().tolist())
        raise ValueError(f"Unmapped city spellings found: {unknown}")
    return mapped


def convert_created_at_to_ist(df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
    """Convert mixed UTC (`legacy_pos`) and IST (`app`) timestamps to naive IST datetimes.

    Returns:
        ist_ts: pandas Series of naive datetime64[ns] in Asia/Kolkata (IST).
        is_utc: boolean Series flagging rows originally stamped in UTC.
    """
    is_utc = (df["source_system"] == "legacy_pos") | df["created_at"].astype(str).str.endswith("Z")
    # Strict verification: confirm source_system and trailing 'Z' agree 100%
    agree = (df["source_system"] == "legacy_pos") == df["created_at"].astype(str).str.endswith("Z")
    if not agree.all():
        n_mismatch = int((~agree).sum())
        raise ValueError(f"Mismatch between source_system=='legacy_pos' and trailing 'Z': {n_mismatch} rows")

    ist_ts = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    if is_utc.any():
        utc_dt = pd.to_datetime(
            df.loc[is_utc, "created_at"],
            format="%Y-%m-%dT%H:%M:%SZ",
            utc=True,
        )
        ist_ts.loc[is_utc] = utc_dt.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)

    if (~is_utc).any():
        ist_ts.loc[~is_utc] = pd.to_datetime(
            df.loc[~is_utc, "created_at"],
            format="%Y-%m-%d %H:%M:%S",
        )

    if ist_ts.isna().any():
        raise ValueError(f"Failed to parse {int(ist_ts.isna().sum())} timestamps")

    return ist_ts, is_utc


def compute_store_night_allocation(
    delivered_df: pd.DataFrame,
    stores_df: pd.DataFrame,
    night_store_cost_per_night: float,
) -> pd.DataFrame:
    """Build complete store-night grid (including zero-order store-nights) and cost per order."""
    night_stores = stores_df.loc[stores_df["night_enabled"], ["store_id", "city"]].copy()
    post_launch_dates = pd.date_range(POST_LAUNCH_START_DATE, POST_LAUNCH_END_DATE, freq="D").date

    # Cartesian product of all night-enabled stores × all post-launch nights
    grid = pd.MultiIndex.from_product(
        [night_stores["store_id"].tolist(), post_launch_dates],
        names=["store_id", "order_date"],
    ).to_frame(index=False)
    grid = grid.merge(night_stores, on="store_id", how="left")

    night_orders = delivered_df.loc[delivered_df["since_launch"] & delivered_df["is_night"]]
    counts = (
        night_orders.groupby(["store_id", "order_date"], as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_discount=("discount", "sum"),
            night_delivery_fee=("delivery_fee", "sum"),
        )
    )

    grid = grid.merge(counts, on=["store_id", "order_date"], how="left")
    for col in ["night_orders", "night_gmv", "night_discount", "night_delivery_fee"]:
        grid[col] = grid[col].fillna(0)
    grid["night_orders"] = grid["night_orders"].astype(int)
    grid["night_store_cost_total"] = float(night_store_cost_per_night)
    grid["is_zero_order_store_night"] = grid["night_orders"] == 0
    grid["night_store_cost_per_order"] = np.where(
        grid["night_orders"] > 0,
        grid["night_store_cost_total"] / grid["night_orders"],
        np.nan,
    )
    return grid


def run_cleaning_pipeline(save_outputs: bool = True) -> dict:
    """Execute the full reproducible cleaning pipeline and return audit summary."""
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load raw data
    raw_orders = pd.read_csv(DATA_RAW_DIR / "orders.csv", low_memory=False)
    customers = pd.read_csv(DATA_RAW_DIR / "customers.csv")
    stores = pd.read_csv(DATA_RAW_DIR / "stores.csv")
    riders = pd.read_csv(DATA_RAW_DIR / "riders.csv")
    experiment = pd.read_csv(DATA_RAW_DIR / "experiment_assignment.csv")
    cost_sheet = load_cost_sheet()
    rider_costs = load_rider_cost_by_hour()

    raw_row_count = int(len(raw_orders))
    raw_nulls = {k: int(v) for k, v in raw_orders.isna().sum().items() if v > 0}
    raw_city_counts = {str(k): int(v) for k, v in raw_orders["city"].value_counts().items()}

    # 2. City spelling standardization
    orders = raw_orders.copy()
    orders["city_raw"] = orders["city"]
    orders["city"] = standardize_city(orders["city_raw"])
    n_city_misspelled = int((orders["city_raw"] != orders["city"]).sum())

    # 3. Timestamp conversion (UTC -> IST)
    orders["created_at_ist"], orders["was_utc"] = convert_created_at_to_ist(orders)
    n_raw_utc_rows = int(orders["was_utc"].sum())
    n_raw_ist_rows = int((~orders["was_utc"]).sum())

    # 4. Deduplication audit
    raw_cols = list(raw_orders.columns)
    n_exact_dups = int(raw_orders.duplicated(subset=raw_cols, keep="first").sum())

    # Verify normalized duplicates are identical across all business attributes
    biz_cols = [
        c for c in raw_cols
        if c not in ("city", "created_at", "source_system")
    ] + ["city", "created_at_ist"]
    # Replace raw city name inside biz_cols properly (unique list)
    biz_cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city", "created_at_ist",
        "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    n_norm_dups = int(orders.duplicated(subset=biz_cols, keep="first").sum())
    n_id_dups = int(orders.duplicated(subset=["order_id"], keep="first").sum())
    if n_norm_dups != n_id_dups:
        raise ValueError(
            f"Conflicting duplicate order_id records found! "
            f"norm_dups={n_norm_dups}, id_dups={n_id_dups}"
        )
    n_non_exact_dups = n_id_dups - n_exact_dups

    dup_mask = orders.duplicated(subset=["order_id"], keep="first")
    dup_by_status = {k: int(v) for k, v in orders.loc[dup_mask, "status"].value_counts().items()}
    dup_test_rows = int(orders.loc[dup_mask, "is_test"].sum())

    # Sort deterministically (prefer 'app' IST row when cross-system duplicate exists)
    orders["_sys_rank"] = np.where(orders["source_system"] == "app", 0, 1)
    orders = (
        orders.sort_values(["order_id", "_sys_rank"], kind="mergesort")
        .drop_duplicates(subset=["order_id"], keep="first")
        .drop(columns=["_sys_rank"])
        .copy()
    )
    rows_after_dedup = int(len(orders))

    # 5. Remove test orders
    n_raw_test_rows = int(raw_orders["is_test"].sum())
    test_mask = orders["is_test"].astype(bool)
    n_test_removed = int(test_mask.sum())
    test_by_status = {k: int(v) for k, v in orders.loc[test_mask, "status"].value_counts().items()}
    orders = orders.loc[~test_mask].copy()
    rows_after_test_removal = int(len(orders))

    # 6. Validate & split statuses (DELIVERED, REFUNDED, CANCELLED)
    status_counts_clean = {k: int(v) for k, v in orders["status"].value_counts().items()}
    delivered = orders.loc[orders["status"] == "DELIVERED"].copy()
    refunds = orders.loc[orders["status"] == "REFUNDED"].copy()
    cancelled = orders.loc[orders["status"] == "CANCELLED"].copy()

    # Check negative GMV anomalies outside REFUNDED
    n_non_refund_neg_gmv = int(((orders["status"] != "REFUNDED") & (orders["gmv"] <= 0)).sum())
    n_refund_pos_gmv = int((refunds["gmv"] >= 0).sum())
    if n_non_refund_neg_gmv > 0 or n_refund_pos_gmv > 0:
        raise ValueError(
            f"Unexpected GMV signs: non_refund_neg={n_non_refund_neg_gmv}, refund_pos={n_refund_pos_gmv}"
        )

    # Link refunds to parent delivered orders via stripping trailing '-R'
    refunds["parent_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
    refund_agg = (
        refunds.groupby("parent_order_id", as_index=False)
        .agg(
            refund_order_id=("order_id", "first"),
            refund_row_count=("order_id", "count"),
            refund_amount=("gmv", lambda s: float(np.abs(s.sum()))),
            refund_at_ist=("created_at_ist", "max"),
        )
    )

    orphan_refunds = int((~refund_agg["parent_order_id"].isin(delivered["order_id"])).sum())
    if orphan_refunds > 0:
        raise ValueError(f"Found {orphan_refunds} refund rows without a parent DELIVERED order")

    delivered = delivered.merge(
        refund_agg,
        left_on="order_id",
        right_on="parent_order_id",
        how="left",
    ).drop(columns=["parent_order_id"])

    delivered["refund_row_count"] = delivered["refund_row_count"].fillna(0).astype(int)
    delivered["refund_amount"] = delivered["refund_amount"].fillna(0.0).astype(float)
    delivered["is_refunded"] = delivered["refund_amount"] > 0
    delivered["net_gmv"] = delivered["gmv"] - delivered["refund_amount"]
    delivered["promo_code_clean"] = delivered["promo_code"].fillna("NONE")

    # Verify refund lag (naive timestamp shift)
    refund_lag_hours = (
        (delivered.loc[delivered["is_refunded"], "refund_at_ist"]
         - delivered.loc[delivered["is_refunded"], "created_at_ist"])
        .dt.total_seconds()
        .div(3600.0)
    )

    # Check missing/invalid delivered_minutes
    n_delivered_null_mins = int(delivered["delivered_minutes"].isna().sum())
    n_invalid_del_mins = int((delivered["delivered_minutes"] <= 0).sum())
    if n_delivered_null_mins > 0 or n_invalid_del_mins > 0:
        raise ValueError(
            f"Invalid delivered_minutes in DELIVERED orders: null={n_delivered_null_mins}, <=0={n_invalid_del_mins}"
        )

    # 7. Enrich time features & flags
    delivered["order_date"] = delivered["created_at_ist"].dt.date
    delivered["order_date_str"] = delivered["created_at_ist"].dt.strftime("%Y-%m-%d")
    delivered["hour"] = delivered["created_at_ist"].dt.hour.astype(int)
    delivered["day_of_week"] = delivered["created_at_ist"].dt.day_name()
    delivered["is_weekend"] = delivered["created_at_ist"].dt.dayofweek >= 5
    delivered["is_night"] = delivered["hour"].isin(NIGHT_HOURS)
    delivered["period"] = np.where(delivered["is_night"], "Night", "Day")
    delivered["hour_band"] = delivered["hour"].apply(assign_hour_band)
    delivered["since_launch"] = delivered["created_at_ist"] >= LAUNCH_DATE_IST
    delivered["week_number"] = (((delivered["created_at_ist"] - START_DATE_IST).dt.days // 7) + 1).astype(int)
    delivered["weeks_since_launch"] = np.where(delivered["since_launch"], delivered["week_number"] - 8, 0)
    delivered["is_on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]
    delivered["delivery_delay_minutes"] = delivered["delivered_minutes"] - delivered["promised_minutes"]

    # 8. Join dimensions
    delivered = delivered.merge(
        stores[["store_id", "night_enabled"]], on="store_id", how="left"
    )
    delivered = delivered.merge(
        customers[["customer_id", "signup_date"]], on="customer_id", how="left"
    )
    delivered = delivered.merge(
        experiment[["customer_id", "experiment_group", "assigned_at"]], on="customer_id", how="left"
    )

    # 9. Unit economics calculations (per cost_sheet.json & cost_rider_by_hour.csv)
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    night_store_cost_night = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    delivered = delivered.merge(rider_costs, on="hour", how="left")
    if delivered["rider_cost_per_order"].isna().any():
        raise ValueError("Missing hourly rider cost mapping")

    delivered["packaging_cost"] = pkg_cost

    # Complete store-night allocation grid (including zero-order store-nights)
    store_nights = compute_store_night_allocation(delivered, stores, night_store_cost_night)

    delivered = delivered.merge(
        store_nights[["store_id", "order_date", "night_store_cost_per_order"]],
        on=["store_id", "order_date"],
        how="left",
    )
    delivered["night_store_cost"] = np.where(
        delivered["since_launch"] & delivered["is_night"],
        delivered["night_store_cost_per_order"].fillna(0.0),
        0.0,
    )
    delivered = delivered.drop(columns=["night_store_cost_per_order"])

    # Primary formula directly from cost_sheet.json
    delivered["net_revenue"] = gm_rate * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
    delivered["contribution_margin"] = (
        delivered["net_revenue"]
        - delivered["rider_cost_per_order"]
        - delivered["packaging_cost"]
        - delivered["night_store_cost"]
    )
    # Sensitivity formula adjusting gross margin base for refunded GMV
    delivered["net_revenue_refund_adj"] = (
        gm_rate * (delivered["gmv"] - delivered["discount"] - delivered["refund_amount"])
        + delivered["delivery_fee"]
    )
    delivered["contribution_margin_refund_adj"] = (
        delivered["net_revenue_refund_adj"]
        - delivered["rider_cost_per_order"]
        - delivered["packaging_cost"]
        - delivered["night_store_cost"]
    )

    # Also compute customer-level metadata
    customers_clean = customers.merge(experiment, on="customer_id", how="left")
    customers_clean["signup_date"] = pd.to_datetime(customers_clean["signup_date"])
    customers_clean["assigned_at"] = pd.to_datetime(customers_clean["assigned_at"])
    customers_clean["tenure_days_at_launch"] = (LAUNCH_DATE_IST - customers_clean["signup_date"]).dt.days

    # Referential integrity checks
    assert (delivered["city"] == delivered["store_id"].map(stores.set_index("store_id")["city"])).all()
    assert (delivered["city"] == delivered["customer_id"].map(customers.set_index("customer_id")["city"])).all()
    assert (delivered["city"] == delivered["rider_id"].map(riders.set_index("rider_id")["city"])).all()

    # Build audit summary
    audit = {
        "raw_row_counts": {
            "orders": raw_row_count,
            "customers": int(len(customers)),
            "stores": int(len(stores)),
            "riders": int(len(riders)),
            "experiment_assignment": int(len(experiment)),
        },
        "data_quality_issues": {
            "raw_utc_timestamp_rows": n_raw_utc_rows,
            "raw_ist_timestamp_rows": n_raw_ist_rows,
            "raw_utc_unique_order_ids": int(orders["was_utc"].sum()),
            "city_spelling_variations_affected_rows": n_city_misspelled,
            "raw_city_value_counts": raw_city_counts,
            "exact_duplicate_rows": n_exact_dups,
            "non_exact_duplicate_order_id_rows": n_non_exact_dups,
            "total_duplicate_rows_removed": n_id_dups,
            "duplicate_rows_removed_by_status": dup_by_status,
            "duplicate_test_rows_removed": dup_test_rows,
            "raw_test_order_rows": n_raw_test_rows,
            "unique_test_orders_removed": n_test_removed,
            "test_orders_removed_by_status": test_by_status,
            "refund_negative_rows_linked": int(len(refunds)),
            "cancelled_orders_excluded": int(len(cancelled)),
            "raw_null_counts": raw_nulls,
            "orphan_refunds": orphan_refunds,
            "invalid_delivered_minutes_in_delivered": n_invalid_del_mins,
            "refund_lag_hours_median": float(refund_lag_hours.median()),
            "naive_refund_rows_with_night_ts": int((refunds["created_at_ist"].dt.hour < 4).sum()),
            "true_delivered_night_refunds": int((delivered["is_night"] & delivered["is_refunded"]).sum()),
        },
        "cleaned_row_counts": {
            "unique_non_test_orders_all_statuses": rows_after_test_removal,
            "delivered_orders_all_16_weeks": int(len(delivered)),
            "delivered_orders_pre_launch": int((~delivered["since_launch"]).sum()),
            "delivered_orders_since_launch": int(delivered["since_launch"].sum()),
            "delivered_night_orders_since_launch": int((delivered["since_launch"] & delivered["is_night"]).sum()),
            "delivered_day_orders_since_launch": int((delivered["since_launch"] & ~delivered["is_night"]).sum()),
            "refunds_table_rows": int(len(refunds)),
            "cancelled_table_rows": int(len(cancelled)),
            "store_nights_grid_rows": int(len(store_nights)),
            "zero_order_store_nights": int(store_nights["is_zero_order_store_night"].sum()),
        },
        "date_range_delivered_ist": {
            "min": delivered["created_at_ist"].min().isoformat(sep=" "),
            "max": delivered["created_at_ist"].max().isoformat(sep=" "),
        },
        "rows_after_dedup_all_statuses": rows_after_dedup,
        "status_counts_after_dedup_and_test_removal": status_counts_clean,
    }

    if save_outputs:
        delivered.to_parquet(DATA_PROCESSED_DIR / "orders_delivered_clean.parquet", index=False)
        refunds.to_parquet(DATA_PROCESSED_DIR / "orders_refunds_clean.parquet", index=False)
        cancelled.to_parquet(DATA_PROCESSED_DIR / "orders_cancelled_clean.parquet", index=False)
        store_nights.to_parquet(DATA_PROCESSED_DIR / "store_nights.parquet", index=False)
        customers_clean.to_parquet(DATA_PROCESSED_DIR / "customers_clean.parquet", index=False)
        stores.to_parquet(DATA_PROCESSED_DIR / "stores_clean.parquet", index=False)
        riders.to_parquet(DATA_PROCESSED_DIR / "riders_clean.parquet", index=False)

        with (REPORTS_DIR / "data_cleaning_audit.json").open("w", encoding="utf-8") as f:
            json.dump(audit, f, indent=2)

    return audit


if __name__ == "__main__":
    summary = run_cleaning_pipeline(save_outputs=True)
    print(json.dumps(summary, indent=2))

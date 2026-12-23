"""SQLite database builder for SQL cross-verification and portfolio queries."""

from __future__ import annotations

import sqlite3
import pandas as pd

from src.config import DATA_PROCESSED_DIR, DATA_RAW_DIR, DB_PATH, load_rider_cost_by_hour


def build_sqlite_database() -> None:
    """Populate SQLite database with raw and cleaned tables."""
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    try:
        # Raw table (for SQL audit of UTC rows, duplicates, raw counts)
        raw_orders = pd.read_csv(DATA_RAW_DIR / "orders.csv", low_memory=False)
        raw_orders.to_sql("raw_orders", conn, if_exists="replace", index=False)

        # Cleaned tables
        delivered = pd.read_parquet(DATA_PROCESSED_DIR / "orders_delivered_clean.parquet")
        delivered_sql = delivered.copy()
        delivered_sql["created_at_ist"] = delivered_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        delivered_sql["refund_at_ist"] = delivered_sql["refund_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        delivered_sql["order_date"] = delivered_sql["order_date"].astype(str)
        delivered_sql["is_night"] = delivered_sql["is_night"].astype(int)
        delivered_sql["since_launch"] = delivered_sql["since_launch"].astype(int)
        delivered_sql["is_on_time"] = delivered_sql["is_on_time"].astype(int)
        delivered_sql["is_refunded"] = delivered_sql["is_refunded"].astype(int)
        delivered_sql["is_weekend"] = delivered_sql["is_weekend"].astype(int)
        delivered_sql["night_enabled"] = delivered_sql["night_enabled"].astype(int)
        delivered_sql["was_utc"] = delivered_sql["was_utc"].astype(int)
        delivered_sql.to_sql("orders_delivered", conn, if_exists="replace", index=False)

        refunds = pd.read_parquet(DATA_PROCESSED_DIR / "orders_refunds_clean.parquet")
        refunds_sql = refunds.copy()
        refunds_sql["created_at_ist"] = refunds_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        refunds_sql["was_utc"] = refunds_sql["was_utc"].astype(int)
        refunds_sql.to_sql("orders_refunds", conn, if_exists="replace", index=False)

        cancelled = pd.read_parquet(DATA_PROCESSED_DIR / "orders_cancelled_clean.parquet")
        cancelled_sql = cancelled.copy()
        cancelled_sql["created_at_ist"] = cancelled_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        cancelled_sql["was_utc"] = cancelled_sql["was_utc"].astype(int)
        cancelled_sql.to_sql("orders_cancelled", conn, if_exists="replace", index=False)

        store_nights = pd.read_parquet(DATA_PROCESSED_DIR / "store_nights.parquet")
        sn_sql = store_nights.copy()
        sn_sql["order_date"] = sn_sql["order_date"].astype(str)
        sn_sql["is_zero_order_store_night"] = sn_sql["is_zero_order_store_night"].astype(int)
        sn_sql.to_sql("store_nights", conn, if_exists="replace", index=False)

        customers = pd.read_parquet(DATA_PROCESSED_DIR / "customers_clean.parquet")
        cust_sql = customers.copy()
        cust_sql["signup_date"] = cust_sql["signup_date"].dt.strftime("%Y-%m-%d")
        cust_sql["assigned_at"] = cust_sql["assigned_at"].dt.strftime("%Y-%m-%d")
        cust_sql.to_sql("customers", conn, if_exists="replace", index=False)

        stores = pd.read_parquet(DATA_PROCESSED_DIR / "stores_clean.parquet")
        stores_sql = stores.copy()
        stores_sql["night_enabled"] = stores_sql["night_enabled"].astype(int)
        stores_sql.to_sql("stores", conn, if_exists="replace", index=False)

        riders = pd.read_parquet(DATA_PROCESSED_DIR / "riders_clean.parquet")
        riders.to_sql("riders", conn, if_exists="replace", index=False)

        rider_costs = load_rider_cost_by_hour()
        rider_costs.to_sql("cost_rider_by_hour", conn, if_exists="replace", index=False)

        experiment = pd.read_csv(DATA_RAW_DIR / "experiment_assignment.csv")
        experiment.to_sql("experiment_assignment", conn, if_exists="replace", index=False)

        # Helpful indexes for fast SQL execution
        conn.executescript(
            """
            CREATE INDEX idx_delivered_order_id ON orders_delivered(order_id);
            CREATE INDEX idx_delivered_cust ON orders_delivered(customer_id);
            CREATE INDEX idx_delivered_city_launch ON orders_delivered(city, since_launch, is_night);
            CREATE INDEX idx_delivered_store_date ON orders_delivered(store_id, order_date);
            CREATE INDEX idx_refunds_parent ON orders_refunds(parent_order_id);
            CREATE INDEX idx_exp_cust ON experiment_assignment(customer_id);
            """
        )
        conn.commit()
    finally:
        conn.close()


def query_sql(sql: str) -> pd.DataFrame:
    """Execute a SQL query against the Zippto SQLite database and return a DataFrame."""
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(sql, conn)


if __name__ == "__main__":
    build_sqlite_database()
    print(f"SQLite database created at {DB_PATH}")

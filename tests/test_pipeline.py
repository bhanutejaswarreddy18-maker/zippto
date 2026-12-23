"""Automated data integrity and Python-vs-SQL parity tests for Zippto Night Owl."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import CANONICAL_CITIES, DATA_PROCESSED_DIR, REPORTS_DIR
from src.analysis import SQL_QUERIES
from src.database import query_sql


@pytest.fixture(scope="module")
def delivered() -> pd.DataFrame:
    return pd.read_parquet(DATA_PROCESSED_DIR / "orders_delivered_clean.parquet")


@pytest.fixture(scope="module")
def summary() -> dict:
    with (REPORTS_DIR / "analysis_summary.json").open("r", encoding="utf-8") as f:
        return json.load(f)


def test_cleaned_schema_and_integrity(delivered: pd.DataFrame) -> None:
    assert delivered["order_id"].is_unique, "Duplicate order_ids remain!"
    assert not delivered["is_test"].any(), "Test orders remain!"
    assert set(delivered["city"].unique()) == set(CANONICAL_CITIES)
    assert delivered["delivered_minutes"].isna().sum() == 0
    assert (delivered["gmv"] > 0).all()
    assert (delivered["refund_amount"] >= 0).all()
    assert (delivered["refund_amount"] <= delivered["gmv"] + 1e-6).all()


def test_zero_pre_launch_night_orders(delivered: pd.DataFrame) -> None:
    pre_night = delivered.loc[(~delivered["since_launch"]) & delivered["is_night"]]
    assert len(pre_night) == 0, "Unexpected night orders before launch date!"


def test_store_night_cost_exact_total() -> None:
    sn = pd.read_parquet(DATA_PROCESSED_DIR / "store_nights.parquet")
    assert len(sn) == 16 * 56  # 16 night-enabled stores × 56 nights
    assert sn["night_store_cost_total"].sum() == pytest.approx(16 * 56 * 2300.0)


def test_sql_matches_python_all_12_questions(summary: dict) -> None:
    q = summary["questions"]
    assert int(query_sql(SQL_QUERIES[1]).iloc[0, 0]) == q["q1_delivered_all_16w"]
    assert abs(float(query_sql(SQL_QUERIES[3]).iloc[0]["night_share_pct"]) - q["q3_night_share_pct"]) < 0.001
    q6_sql = query_sql(SQL_QUERIES[6]).set_index("period")
    assert abs(float(q6_sql.loc["Night", "cm_per_order"]) - q["q6_night_cm_per_order"]) < 0.01
    assert abs(float(q6_sql.loc["Day", "cm_per_order"]) - q["q6_day_cm_per_order"]) < 0.01
    assert query_sql(SQL_QUERIES[7]).iloc[0]["city"] == q["q7_cm_by_city_night"][0]["city"]
    assert abs(float(query_sql(SQL_QUERIES[8]).iloc[0]["repeat_rate_pct"]) - q["q8_night_repeat_rate_pct"]) < 0.01
    q9_sql = query_sql(SQL_QUERIES[9]).set_index("period")
    assert abs(float(q9_sql.loc["Night", "refund_rate_pct"]) - q["q9_night_refund_rate_pct"]) < 0.01
    assert int(query_sql(SQL_QUERIES[10]).iloc[0]["duplicate_rows_removed"]) == q["q10_duplicates_removed"]
    assert int(query_sql(SQL_QUERIES[11]).iloc[0]["raw_utc_rows"]) == q["q11_raw_utc_rows"]
    q12_sql = query_sql(SQL_QUERIES[12]).set_index("experiment_group")
    assert abs(float(q12_sql.loc["free_delivery", "night_orders_per_user"]) - q["q12_free_delivery_orders_per_user"]) < 1e-5
    assert abs(float(q12_sql.loc["control", "night_orders_per_user"]) - q["q12_control_orders_per_user"]) < 1e-5


def test_refund_double_counting_prevented(delivered: pd.DataFrame, summary: dict) -> None:
    refunds = pd.read_parquet(DATA_PROCESSED_DIR / "orders_refunds_clean.parquet")
    assert len(refunds) == int(delivered["is_refunded"].sum())
    assert delivered["refund_amount"].sum() == pytest.approx(refunds["gmv"].abs().sum(), rel=1e-6)
    assert summary["audit"]["data_quality_issues"]["orphan_refunds"] == 0

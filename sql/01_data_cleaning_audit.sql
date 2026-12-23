# =============================================================================
# 01_data_cleaning_audit.sql
# Data-quality audit queries against the raw_orders table (SQLite dialect)
# =============================================================================

-- 1. Total raw order rows
SELECT COUNT(*) AS raw_order_rows
FROM raw_orders;

-- 2. Raw rows stamped in UTC (legacy_pos / ISO-8601 trailing 'Z')
SELECT
    source_system,
    COUNT(*) AS row_count,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM raw_orders), 2) AS pct_of_raw
FROM raw_orders
GROUP BY source_system;

-- 3. Raw duplicate order_id count (catches both exact & cross-format duplicates)
SELECT
    COUNT(*) AS total_raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;

-- 4. Raw city spelling variations
SELECT
    city,
    COUNT(*) AS row_count
FROM raw_orders
GROUP BY city
ORDER BY row_count DESC;

-- 5. Test orders and status distribution in raw table
SELECT
    status,
    is_test,
    COUNT(*) AS row_count,
    ROUND(MIN(gmv), 2) AS min_gmv,
    ROUND(MAX(gmv), 2) AS max_gmv
FROM raw_orders
GROUP BY status, is_test
ORDER BY status, is_test;

-- 6. Verify refund negative rows linked to parent DELIVERED order_ids
SELECT
    COUNT(*) AS cleaned_refund_rows,
    SUM(CASE WHEN d.order_id IS NOT NULL THEN 1 ELSE 0 END) AS matched_to_delivered,
    ROUND(AVG(ABS(r.gmv) / d.gmv) * 100, 2) AS avg_refund_pct_of_parent_gmv
FROM orders_refunds r
LEFT JOIN orders_delivered d
    ON r.parent_order_id = d.order_id;

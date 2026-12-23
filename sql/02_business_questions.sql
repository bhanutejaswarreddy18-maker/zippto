# =============================================================================
# 02_business_questions.sql
# Complete SQL queries for all 12 Zippto Night Owl business questions (SQLite)
# Night = 00:00-04:00 IST | Since launch = >= 2026-09-28 00:00:00 IST
# =============================================================================

-- Q1: Total delivered orders after cleaning (all 16 weeks)
SELECT COUNT(*) AS delivered_orders_all_16w
FROM orders_delivered;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
SELECT
    city,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount), 2) AS refunds,
    ROUND(SUM(net_gmv), 2) AS net_gmv,
    COUNT(*) AS orders,
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank
FROM orders_delivered
WHERE since_launch = 1
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3: Share of orders since launch that are night orders (%)
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM orders_delivered
WHERE since_launch = 1;

-- Q4: Average order value (GMV) of night and day orders since launch
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- Q5: On-time % (delivered <= promised minutes) for night and day since launch
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    SUM(is_on_time) AS on_time_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * AVG(is_on_time), 4) AS on_time_pct
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- Q6: Contribution margin per order for night and day since launch (incl. all store-nights)
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost_per_order), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost), 2) AS avg_night_store_cost,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- Q7: City with the most negative contribution margin per night order
SELECT
    city,
    COUNT(*) AS night_orders,
    ROUND(AVG(contribution_margin), 2) AS cm_per_night_order,
    ROUND(SUM(contribution_margin), 2) AS total_night_cm
FROM orders_delivered
WHERE since_launch = 1 AND is_night = 1
GROUP BY city
ORDER BY cm_per_night_order ASC;

-- Q8: Night repeat rate (% of night customers placing 2+ night orders since launch)
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_delivered
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day since launch
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 4) AS refund_rate_pct
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- Q10: Duplicate order rows removed
SELECT
    COUNT(*) AS total_raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;

-- Q11: Raw rows with UTC timestamps
SELECT COUNT(*) AS raw_utc_rows
FROM raw_orders
WHERE source_system = 'legacy_pos' OR created_at LIKE '%Z';

-- Q12: Experiment: night orders per assigned user (free_delivery vs control) & % lift
WITH user_orders AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(SUM(CASE WHEN o.since_launch = 1 AND o.is_night = 1 THEN 1 ELSE 0 END), 0) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN orders_delivered o
        ON e.customer_id = o.customer_id
        AND o.since_launch = 1
        AND o.is_night = 1
    GROUP BY e.customer_id, e.experiment_group
),
summary AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        1.0 * SUM(night_orders) / COUNT(*) AS opu
    FROM user_orders
    GROUP BY experiment_group
)
SELECT
    s.experiment_group,
    s.assigned_users,
    s.total_night_orders,
    ROUND(s.opu, 6) AS night_orders_per_user,
    ROUND(100.0 * (s.opu - c.opu) / c.opu, 2) AS pct_lift_vs_control
FROM summary s
CROSS JOIN (SELECT opu FROM summary WHERE experiment_group = 'control') c
ORDER BY s.experiment_group DESC;

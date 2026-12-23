# =============================================================================
# 04_experiment_analysis.sql
# Randomization checks, weekly novelty trend, and city-level experiment breakdown
# =============================================================================

-- 1. Assignment balance by city
SELECT
    c.city,
    SUM(CASE WHEN e.experiment_group = 'free_delivery' THEN 1 ELSE 0 END) AS free_delivery_users,
    SUM(CASE WHEN e.experiment_group = 'control' THEN 1 ELSE 0 END) AS control_users,
    COUNT(*) AS total_users
FROM customers c
JOIN experiment_assignment e ON c.customer_id = e.customer_id
GROUP BY c.city
ORDER BY c.city;

-- 2. Weekly night orders per assigned user (novelty decay check, weeks 9-16)
WITH assigned_counts AS (
    SELECT experiment_group, COUNT(*) AS users
    FROM experiment_assignment
    GROUP BY experiment_group
),
wk AS (
    SELECT
        o.week_number,
        o.experiment_group,
        COUNT(*) AS night_orders
    FROM orders_delivered o
    WHERE o.since_launch = 1 AND o.is_night = 1
    GROUP BY o.week_number, o.experiment_group
)
SELECT
    wk.week_number,
    wk.week_number - 8 AS launch_week,
    wk.experiment_group,
    wk.night_orders,
    a.users,
    ROUND(1.0 * wk.night_orders / a.users, 5) AS night_orders_per_user
FROM wk
JOIN assigned_counts a ON wk.experiment_group = a.experiment_group
ORDER BY wk.week_number, wk.experiment_group;

-- 3. Post-launch day & night order summary by experiment group (halo check)
WITH assigned_counts AS (
    SELECT experiment_group, COUNT(*) AS users
    FROM experiment_assignment
    GROUP BY experiment_group
)
SELECT
    o.experiment_group,
    ROUND(1.0 * SUM(CASE WHEN o.is_night = 1 THEN 1 ELSE 0 END) / a.users, 4) AS night_opu,
    ROUND(1.0 * SUM(CASE WHEN o.is_night = 0 THEN 1 ELSE 0 END) / a.users, 4) AS day_opu,
    ROUND(SUM(CASE WHEN o.is_night = 1 THEN o.contribution_margin ELSE 0 END) / a.users, 2) AS night_cm_per_user,
    ROUND(SUM(CASE WHEN o.is_night = 0 THEN o.contribution_margin ELSE 0 END) / a.users, 2) AS day_cm_per_user
FROM orders_delivered o
JOIN assigned_counts a ON o.experiment_group = a.experiment_group
WHERE o.since_launch = 1
GROUP BY o.experiment_group, a.users;

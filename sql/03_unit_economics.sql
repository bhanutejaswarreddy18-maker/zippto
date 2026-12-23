# =============================================================================
# 03_unit_economics.sql
# Contribution margin & store-night allocation queries
# =============================================================================

-- 1. Unit economics bridge by hour band (since launch)
SELECT
    hour_band,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost_per_order), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost), 2) AS avg_night_store_cost,
    ROUND(AVG(contribution_margin), 2) AS avg_cm,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM orders_delivered
WHERE since_launch = 1
GROUP BY hour_band
ORDER BY MIN(hour);

-- 2. Night unit economics by city & experiment group
SELECT
    city,
    experiment_group,
    COUNT(*) AS night_orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM orders_delivered
WHERE since_launch = 1 AND is_night = 1
GROUP BY city, experiment_group
ORDER BY city, experiment_group;

-- 3. Store-night utilization & fixed cost allocation (includes zero-order store-nights)
SELECT
    city,
    COUNT(*) AS store_nights,
    SUM(is_zero_order_store_night) AS zero_order_nights,
    SUM(night_orders) AS total_night_orders,
    ROUND(AVG(night_orders), 2) AS avg_orders_per_store_night,
    MIN(night_orders) AS min_orders,
    MAX(night_orders) AS max_orders,
    ROUND(SUM(night_store_cost_total), 2) AS total_store_cost,
    ROUND(SUM(night_store_cost_total) / SUM(night_orders), 2) AS fixed_cost_per_order
FROM store_nights
GROUP BY city
ORDER BY fixed_cost_per_order DESC;

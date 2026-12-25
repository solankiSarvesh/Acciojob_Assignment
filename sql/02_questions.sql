-- ============================================================================
-- Zippto Night Owl v1.1 - The 12 Business Questions (DuckDB SQL)
-- ============================================================================
-- All questions answered on cleaned, deduplicated, non-test DELIVERED orders
-- with timestamps in IST and refunds joined via base_order_id.
-- Night = 00:00 to 04:00 IST (hour IN 0,1,2,3). Day = everything else.
-- Since launch = created_at_ist >= '2026-09-28 00:00:00'.
-- ============================================================================

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_clean;

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv
FROM orders_clean
WHERE is_since_launch
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3: What share of orders since launch are night orders (%)?
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
FROM orders_clean
WHERE is_since_launch;

-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    period,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(AVG(gmv), 2) AS aov_gmv
FROM orders_clean
WHERE is_since_launch
GROUP BY period
ORDER BY period;

-- Q5: What is the on-time % (delivered within promised minutes) for night and day orders since launch?
SELECT
    period,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min
FROM orders_clean
WHERE is_since_launch
GROUP BY period
ORDER BY period;

-- Q6: Contribution margin per order for night and day orders since launch
-- (net revenue after discounts, minus rider, packaging and night store cost,
--  including store-nights with no orders via store_night_spine).
WITH period_orders AS (
    SELECT
        period,
        COUNT(*) AS orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost
    FROM orders_clean
    WHERE is_since_launch
    GROUP BY period
),
night_store_total AS (
    SELECT SUM(store_night_fixed_cost) AS total_night_store_cost
    FROM store_night_spine
)
SELECT
    p.period,
    p.orders,
    ROUND(p.total_net_revenue / p.orders, 2) AS net_rev_per_order,
    ROUND(p.total_rider_cost / p.orders, 2) AS rider_cost_per_order,
    ROUND(p.total_packaging_cost / p.orders, 2) AS packaging_per_order,
    ROUND(CASE WHEN p.period = 'Night' THEN n.total_night_store_cost / p.orders ELSE 0 END, 2) AS night_store_cost_per_order,
    ROUND((p.total_net_revenue - p.total_rider_cost - p.total_packaging_cost
           - CASE WHEN p.period = 'Night' THEN n.total_night_store_cost ELSE 0 END) / p.orders, 2) AS contribution_margin_per_order,
    ROUND((p.total_net_revenue - p.total_rider_cost - p.total_packaging_cost
           - CASE WHEN p.period = 'Night' THEN n.total_night_store_cost ELSE 0 END), 2) AS total_contribution_margin
FROM period_orders p
CROSS JOIN night_store_total n
ORDER BY p.period;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost
    FROM orders_clean
    WHERE is_since_launch AND is_night
    GROUP BY city
),
city_store_costs AS (
    SELECT city, SUM(store_night_fixed_cost) AS total_night_store_cost
    FROM store_night_spine
    GROUP BY city
)
SELECT
    co.city,
    co.night_orders,
    ROUND((co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - csc.total_night_store_cost) / co.night_orders, 2) AS cm_per_night_order,
    ROUND((co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - csc.total_night_store_cost), 2) AS total_night_cm
FROM city_orders co
JOIN city_store_costs csc ON co.city = csc.city
ORDER BY cm_per_night_order ASC;

-- Q8: Night repeat rate: of customers with >=1 night order since launch, what % placed 2 or more?
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE is_since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT
    period,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM orders_clean
WHERE is_since_launch
GROUP BY period
ORDER BY period;

-- Q10: How many duplicate order rows did you remove?
SELECT
    (SELECT COUNT(*) FROM raw_standardized) AS raw_rows,
    (SELECT COUNT(*) FROM orders_dedup) AS unique_order_ids,
    (SELECT COUNT(*) FROM raw_standardized) - (SELECT COUNT(*) FROM orders_dedup) AS duplicate_rows_removed;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT COUNT(*) AS raw_utc_rows
FROM raw_standardized
WHERE is_utc_timestamp = TRUE;

-- Q12: Experiment: night orders per assigned user in free_delivery vs control since launch, and % lift.
WITH assigned AS (
    SELECT customer_id, experiment_group
    FROM raw.experiment_assignment
),
user_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM orders_clean
    WHERE is_since_launch AND is_night
    GROUP BY customer_id
),
by_group AS (
    SELECT
        a.experiment_group,
        COUNT(*) AS assigned_users,
        COALESCE(SUM(un.night_orders), 0) AS total_night_orders,
        CAST(COALESCE(SUM(un.night_orders), 0) AS DOUBLE) / COUNT(*) AS night_orders_per_user
    FROM assigned a
    LEFT JOIN user_night un ON a.customer_id = un.customer_id
    GROUP BY a.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    total_night_orders,
    ROUND(night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(100.0 * (night_orders_per_user - MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ())
          / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER (), 2) AS pct_lift_vs_control
FROM by_group
ORDER BY experiment_group DESC;

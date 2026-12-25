-- ============================================================================
-- Zippto Night Owl v1.1 - Data Cleaning & Analytical Layer (DuckDB SQL)
-- ============================================================================
-- Raw source tables loaded into schema `raw`:
--   raw.orders (340,249 rows)
--   raw.customers (42,000 rows)
--   raw.stores (28 rows: 16 night_enabled, 12 day-only)
--   raw.riders (240 rows: 60 per city)
--   raw.experiment_assignment (42,000 rows)
--   raw.cost_rider_by_hour (24 rows)
--   Cost constants (from cost_sheet.json):
--     gross_margin_on_goods = 0.22
--     packaging_cost_per_order = 7.0 INR
--     night_store_cost_per_store_per_night_inr = 2300.0 INR
-- ============================================================================

CREATE OR REPLACE TABLE raw_standardized AS
SELECT
    TRIM(order_id) AS order_id,
    TRIM(customer_id) AS customer_id,
    TRIM(store_id) AS store_id,
    TRIM(rider_id) AS rider_id,
    city AS city_raw,
    CASE LOWER(TRIM(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'bombay' THEN 'Mumbai'
        WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd' THEN 'Hyderabad'
        ELSE 'UNKNOWN'
    END AS city,
    created_at AS created_at_raw,
    TRIM(source_system) AS source_system,
    (RIGHT(TRIM(created_at), 1) = 'Z') AS is_utc_timestamp,
    -- Convert UTC legacy_pos timestamps (+5:30) to naive IST TIMESTAMP;
    -- parse app timestamps directly as naive IST TIMESTAMP.
    CASE
        WHEN RIGHT(TRIM(created_at), 1) = 'Z' THEN
            CAST(REPLACE(REPLACE(TRIM(created_at), 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL 330 MINUTE
        ELSE
            CAST(TRIM(created_at) AS TIMESTAMP)
    END AS created_at_ist,
    UPPER(TRIM(status)) AS status,
    CAST(gmv AS DOUBLE) AS gmv,
    CAST(discount AS DOUBLE) AS discount,
    CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    NULLIF(TRIM(promo_code), '') AS promo_code,
    CAST(promised_minutes AS INTEGER) AS promised_minutes,
    CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    CAST(is_test AS BOOLEAN) AS is_test
FROM raw.orders;

-- Deduplicate by order_id (prefer 'app' IST row over 'legacy_pos' UTC row when identical)
CREATE OR REPLACE TABLE orders_dedup AS
SELECT
    * EXCLUDE (rn)
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at_raw
        ) AS rn
    FROM raw_standardized
)
WHERE rn = 1;

-- Clean non-test orders (all statuses kept here for audit completeness)
CREATE OR REPLACE TABLE orders_valid_all AS
SELECT *
FROM orders_dedup
WHERE is_test = FALSE;

-- Clean refund ledger (negative rows linked to base order_id)
CREATE OR REPLACE TABLE refunds_clean AS
SELECT
    order_id AS refund_order_id,
    REGEXP_REPLACE(order_id, '-R$', '') AS base_order_id,
    customer_id,
    store_id,
    city,
    created_at_ist AS refund_created_at_ist,
    ABS(gmv) AS refund_amount,
    gmv AS refund_gmv_signed
FROM orders_valid_all
WHERE status = 'REFUNDED';

-- Night-enabled store x launch night calendar spine (16 stores x 56 nights = 896 store-nights)
CREATE OR REPLACE TABLE store_night_spine AS
WITH night_dates AS (
    SELECT CAST(d AS DATE) AS order_date_ist
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
night_stores AS (
    SELECT store_id, city
    FROM raw.stores
    WHERE night_enabled = TRUE
)
SELECT
    ns.store_id,
    ns.city,
    nd.order_date_ist,
    CAST(2300.0 AS DOUBLE) AS store_night_fixed_cost
FROM night_stores ns
CROSS JOIN night_dates nd;

-- Base delivered orders (cleaned, non-test, deduplicated) enriched with dimensions & refunds
-- IMPORTANT: Refunds are joined on base_order_id so refund GMV always inherits the
--            base order's city, timestamp, day/night flag, and post-launch flag
--            (refund rows are stamped exactly +6h after the base order!).
CREATE OR REPLACE TABLE orders_clean AS
WITH base_delivered AS (
    SELECT
        o.*,
        CAST(o.created_at_ist AS DATE) AS order_date_ist,
        EXTRACT(HOUR FROM o.created_at_ist)::INTEGER AS order_hour_ist,
        EXTRACT(DOW FROM o.created_at_ist)::INTEGER AS order_dow_ist,
        DAYNAME(o.created_at_ist) AS order_day_name,
        (o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS is_since_launch,
        (EXTRACT(HOUR FROM o.created_at_ist) >= 0 AND EXTRACT(HOUR FROM o.created_at_ist) < 4) AS is_night,
        CASE
            WHEN EXTRACT(HOUR FROM o.created_at_ist) < 4 THEN 'Night'
            ELSE 'Day'
        END AS period,
        CASE
            WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3 THEN '00-04 Night'
            WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 6 AND 11 THEN '06-12 Morning'
            WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 12 AND 16 THEN '12-17 Afternoon'
            WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 17 AND 21 THEN '17-22 Evening'
            ELSE '22-24 Late Eve'
        END AS hour_band,
        -- Weeks 1..16 starting Monday 2026-08-03 (launch week = Week 9 starting 2026-09-28)
        (DATEDIFF('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) // 7) + 1 AS week_num,
        DATE '2026-08-03' + ((DATEDIFF('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) // 7) * 7) * INTERVAL 1 DAY AS week_start,
        (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
        COALESCE(r.refund_amount, 0.0) AS refund_amount,
        (r.refund_amount IS NOT NULL) AS is_refunded,
        s.night_enabled AS store_night_enabled,
        c.signup_date,
        e.experiment_group,
        e.assigned_at AS experiment_assigned_at,
        rc.rider_cost_per_order AS rider_cost,
        CAST(7.0 AS DOUBLE) AS packaging_cost
    FROM orders_valid_all o
    LEFT JOIN refunds_clean r ON o.order_id = r.base_order_id
    LEFT JOIN raw.stores s ON o.store_id = s.store_id
    LEFT JOIN raw.customers c ON o.customer_id = c.customer_id
    LEFT JOIN raw.experiment_assignment e ON o.customer_id = e.customer_id
    LEFT JOIN raw.cost_rider_by_hour rc ON EXTRACT(HOUR FROM o.created_at_ist)::INTEGER = rc.hour
    WHERE o.status = 'DELIVERED'
),
store_night_counts AS (
    SELECT
        store_id,
        order_date_ist,
        COUNT(*) AS store_night_orders
    FROM base_delivered
    WHERE is_since_launch AND is_night
    GROUP BY 1, 2
)
SELECT
    bd.*,
    (bd.gmv - bd.refund_amount) AS net_gmv,
    -- Cost-sheet formula: Net revenue = 22% of (GMV - discount) + delivery fee
    (0.22 * (bd.gmv - bd.discount) + bd.delivery_fee) AS net_revenue,
    -- Allocated night store fixed cost (Rs 2,300 per night-enabled store-night spread over its night orders)
    CASE
        WHEN bd.is_since_launch AND bd.is_night AND bd.store_night_enabled THEN
            2300.0 / NULLIF(snc.store_night_orders, 0)
        ELSE 0.0
    END AS allocated_night_store_cost,
    -- Contribution margin per order (exact cost_sheet.json definition)
    (0.22 * (bd.gmv - bd.discount) + bd.delivery_fee)
        - bd.rider_cost
        - bd.packaging_cost
        - CASE
            WHEN bd.is_since_launch AND bd.is_night AND bd.store_night_enabled THEN
                2300.0 / NULLIF(snc.store_night_orders, 0)
            ELSE 0.0
          END AS contribution_margin,
    -- Refund-adjusted sensitivity: deduct 22% gross margin on refunded GMV
    (0.22 * (bd.gmv - bd.discount - bd.refund_amount) + bd.delivery_fee)
        - bd.rider_cost
        - bd.packaging_cost
        - CASE
            WHEN bd.is_since_launch AND bd.is_night AND bd.store_night_enabled THEN
                2300.0 / NULLIF(snc.store_night_orders, 0)
            ELSE 0.0
          END AS contribution_margin_refund_adj,
    -- Full-refund-loss sensitivity: deduct 100% of refunded GMV (worst case if non-recoverable)
    (0.22 * (bd.gmv - bd.discount) + bd.delivery_fee - bd.refund_amount)
        - bd.rider_cost
        - bd.packaging_cost
        - CASE
            WHEN bd.is_since_launch AND bd.is_night AND bd.store_night_enabled THEN
                2300.0 / NULLIF(snc.store_night_orders, 0)
            ELSE 0.0
          END AS contribution_margin_full_refund_loss
FROM base_delivered bd
LEFT JOIN store_night_counts snc
    ON bd.store_id = snc.store_id
   AND bd.order_date_ist = snc.order_date_ist;

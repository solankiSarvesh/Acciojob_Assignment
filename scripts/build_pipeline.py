"""End-to-end Zippto Night Owl v1.1 analytical pipeline using DuckDB + SciPy/Statsmodels."""
import os
import json
import duckdb
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm

BASE = r"D:\acciojob_assignment"
RAW = os.path.join(BASE, "data", "raw")
PROC = os.path.join(BASE, "data", "processed")
OUT = os.path.join(BASE, "outputs")
SQL_DIR = os.path.join(BASE, "sql")

os.makedirs(PROC, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

DB_PATH = os.path.join(PROC, "zippto.duckdb")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

con = duckdb.connect(DB_PATH)
con.execute("CREATE SCHEMA IF NOT EXISTS raw;")

print("1) Loading raw CSVs into DuckDB...")
for tbl, fname in [
    ("orders", "orders.csv"),
    ("customers", "customers.csv"),
    ("stores", "stores.csv"),
    ("riders", "riders.csv"),
    ("experiment_assignment", "experiment_assignment.csv"),
    ("cost_rider_by_hour", "cost_rider_by_hour.csv"),
]:
    fpath = os.path.join(RAW, fname).replace("\\", "/")
    if tbl == "orders":
        con.execute(f"""
            CREATE TABLE raw.{tbl} AS
            SELECT * FROM read_csv('{fpath}', header=true, all_varchar=true);
        """)
    else:
        con.execute(f"""
            CREATE TABLE raw.{tbl} AS
            SELECT * FROM read_csv_auto('{fpath}', header=true);
        """)

print("2) Running sql/01_clean.sql...")
with open(os.path.join(SQL_DIR, "01_clean.sql"), "r", encoding="utf-8") as f:
    con.execute(f.read())

# Export clean parquet tables for Streamlit & portability
print("3) Exporting clean parquet tables...")
for tbl in ["orders_clean", "orders_valid_all", "refunds_clean", "store_night_spine"]:
    out_p = os.path.join(PROC, f"{tbl}.parquet").replace("\\", "/")
    con.execute(f"COPY {tbl} TO '{out_p}' (FORMAT PARQUET);")
for tbl in ["customers", "stores", "riders", "experiment_assignment", "cost_rider_by_hour"]:
    out_p = os.path.join(PROC, f"{tbl}.parquet").replace("\\", "/")
    con.execute(f"COPY raw.{tbl} TO '{out_p}' (FORMAT PARQUET);")

# Also load cost_sheet.json
with open(os.path.join(RAW, "cost_sheet.json"), "r", encoding="utf-8") as f:
    cost_sheet = json.load(f)

results = {"cost_sheet": cost_sheet}

# ============================================================================
# M1: DATA QUALITY AUDIT
# ============================================================================
print("4) Running M1 data quality audit...")
dq_summary = con.execute("""
SELECT
    (SELECT COUNT(*) FROM raw_standardized) AS raw_rows,
    (SELECT COUNT(*) FROM raw_standardized WHERE is_utc_timestamp) AS raw_utc_rows,
    (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw.orders)) AS distinct_full_rows,
    (SELECT COUNT(*) FROM orders_dedup) AS unique_order_ids,
    (SELECT COUNT(*) FROM raw_standardized) - (SELECT COUNT(*) FROM orders_dedup) AS dup_order_ids_removed,
    (SELECT COUNT(*) FROM orders_dedup WHERE is_test = TRUE) AS test_rows_after_dedup,
    (SELECT COUNT(*) FROM raw_standardized WHERE is_test = TRUE) AS test_rows_raw,
    (SELECT COUNT(*) FROM orders_valid_all) AS non_test_unique_rows,
    (SELECT COUNT(*) FROM orders_valid_all WHERE status = 'DELIVERED') AS clean_delivered,
    (SELECT COUNT(*) FROM orders_valid_all WHERE status = 'REFUNDED') AS clean_refunded,
    (SELECT COUNT(*) FROM orders_valid_all WHERE status = 'CANCELLED') AS clean_cancelled,
    (SELECT COUNT(*) FROM raw_standardized WHERE status = 'CANCELLED') AS raw_cancelled,
    (SELECT COUNT(*) FROM raw_standardized WHERE status = 'REFUNDED') AS raw_refunded,
    (SELECT COUNT(*) FROM raw_standardized WHERE status = 'DELIVERED') AS raw_delivered,
    (SELECT COUNT(*) FROM raw_standardized WHERE city_raw != city) AS city_noncanonical_raw,
    (SELECT COUNT(*) FROM orders_valid_all WHERE city_raw != city) AS city_noncanonical_clean
""").fetchdf().iloc[0].to_dict()

# Naive UTC bug check: how many post-launch delivered orders change night/day flag if UTC isn't converted?
tz_shift_impact = con.execute("""
WITH parsed AS (
    SELECT
        order_id,
        status,
        is_test,
        created_at_ist,
        is_utc_timestamp,
        CAST(REPLACE(REPLACE(TRIM(created_at_raw), 'T', ' '), 'Z', '') AS TIMESTAMP) AS naive_ts
    FROM orders_dedup
    WHERE is_test = FALSE AND status = 'DELIVERED'
)
SELECT
    COUNT(*) AS total_clean_delivered,
    SUM(CASE WHEN is_utc_timestamp THEN 1 ELSE 0 END) AS utc_delivered,
    SUM(CASE WHEN created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
              AND (EXTRACT(HOUR FROM created_at_ist) < 4) != (EXTRACT(HOUR FROM naive_ts) < 4)
             THEN 1 ELSE 0 END) AS night_day_flipped_post_launch,
    SUM(CASE WHEN (EXTRACT(HOUR FROM created_at_ist) < 4) != (EXTRACT(HOUR FROM naive_ts) < 4)
             THEN 1 ELSE 0 END) AS night_day_flipped_all,
    SUM(CASE WHEN created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
              AND EXTRACT(HOUR FROM created_at_ist) < 4
              AND EXTRACT(HOUR FROM naive_ts) >= 4
             THEN 1 ELSE 0 END) AS true_night_misclassified_as_day_if_unconverted,
    SUM(CASE WHEN created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
              AND EXTRACT(HOUR FROM created_at_ist) >= 4
              AND EXTRACT(HOUR FROM naive_ts) < 4
             THEN 1 ELSE 0 END) AS true_day_misclassified_as_night_if_unconverted
FROM parsed
""").fetchdf().iloc[0].to_dict()

# Refund +6h trap check
refund_trap = con.execute("""
SELECT
    COUNT(*) AS total_clean_refunds,
    SUM(CASE WHEN (EXTRACT(HOUR FROM r.refund_created_at_ist) < 4) != (EXTRACT(HOUR FROM o.created_at_ist) < 4)
             THEN 1 ELSE 0 END) AS refund_night_day_flipped,
    SUM(CASE WHEN (r.refund_created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') != (o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00')
             THEN 1 ELSE 0 END) AS refund_launch_boundary_crossed,
    SUM(CASE WHEN o.is_since_launch AND o.is_night THEN r.refund_amount ELSE 0 END) AS true_night_refund_gmv,
    SUM(CASE WHEN r.refund_created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
              AND EXTRACT(HOUR FROM r.refund_created_at_ist) < 4 THEN r.refund_amount ELSE 0 END) AS naive_night_refund_gmv
FROM refunds_clean r
JOIN orders_clean o ON r.base_order_id = o.order_id
""").fetchdf().iloc[0].to_dict()

city_variants = con.execute("""
SELECT city_raw, city AS city_clean, COUNT(*) AS raw_rows
FROM raw_standardized
GROUP BY 1, 2
ORDER BY city_clean, raw_rows DESC
""").fetchdf()
city_variants.to_csv(os.path.join(OUT, "city_variants.csv"), index=False)

# Breakdown of duplicates removed by status / is_test
dup_breakdown = con.execute("""
WITH ranked AS (
    SELECT *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at_raw
        ) AS rn
    FROM raw_standardized
)
SELECT status, is_test, source_system, COUNT(*) AS rows_removed
FROM ranked
WHERE rn > 1
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
""").fetchdf()
dup_breakdown.to_csv(os.path.join(OUT, "dup_breakdown.csv"), index=False)

# Step-by-step funnel
results["data_quality"] = {
    "summary": {k: int(v) for k, v in dq_summary.items()},
    "tz_shift_impact": {k: int(v) for k, v in tz_shift_impact.items()},
    "refund_trap": {k: float(v) if "gmv" in k else int(v) for k, v in refund_trap.items()},
    "naive_full_row_dups_removed": int(dq_summary["raw_rows"] - dq_summary["distinct_full_rows"]),
    "extra_dups_caught_by_order_id": int((dq_summary["raw_rows"] - dq_summary["unique_order_ids"]) - (dq_summary["raw_rows"] - dq_summary["distinct_full_rows"])),
}

# ============================================================================
# M3: EXECUTE ALL 12 BUSINESS QUESTIONS
# ============================================================================
print("5) Running M3: 12 business questions...")
q_results = {}
q1 = con.execute("SELECT COUNT(*) AS delivered_orders FROM orders_clean").fetchdf()
q2 = con.execute("""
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
    ORDER BY net_gmv DESC
""").fetchdf()
q3 = con.execute("""
    SELECT
        COUNT(*) AS total_orders_since_launch,
        SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
        ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
    FROM orders_clean
    WHERE is_since_launch
""").fetchdf()
q4 = con.execute("""
    SELECT period, COUNT(*) AS orders, ROUND(SUM(gmv), 2) AS total_gmv, ROUND(AVG(gmv), 2) AS aov_gmv
    FROM orders_clean WHERE is_since_launch GROUP BY period ORDER BY period
""").fetchdf()
q5 = con.execute("""
    SELECT period, COUNT(*) AS orders,
           SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
           ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct,
           ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
           ROUND(AVG(promised_minutes), 2) AS avg_promised_min
    FROM orders_clean WHERE is_since_launch GROUP BY period ORDER BY period
""").fetchdf()
q6 = con.execute("""
    WITH period_orders AS (
        SELECT period, COUNT(*) AS orders,
               SUM(net_revenue) AS total_net_revenue,
               SUM(rider_cost) AS total_rider_cost,
               SUM(packaging_cost) AS total_packaging_cost
        FROM orders_clean WHERE is_since_launch GROUP BY period
    ),
    night_store_total AS (SELECT SUM(store_night_fixed_cost) AS total_night_store_cost FROM store_night_spine)
    SELECT p.period, p.orders,
           ROUND(p.total_net_revenue / p.orders, 2) AS net_rev_per_order,
           ROUND(p.total_rider_cost / p.orders, 2) AS rider_cost_per_order,
           ROUND(p.total_packaging_cost / p.orders, 2) AS packaging_per_order,
           ROUND(CASE WHEN p.period = 'Night' THEN n.total_night_store_cost / p.orders ELSE 0 END, 2) AS night_store_cost_per_order,
           ROUND((p.total_net_revenue - p.total_rider_cost - p.total_packaging_cost
                  - CASE WHEN p.period = 'Night' THEN n.total_night_store_cost ELSE 0 END) / p.orders, 2) AS cm_per_order,
           ROUND((p.total_net_revenue - p.total_rider_cost - p.total_packaging_cost
                  - CASE WHEN p.period = 'Night' THEN n.total_night_store_cost ELSE 0 END), 2) AS total_cm
    FROM period_orders p CROSS JOIN night_store_total n ORDER BY p.period
""").fetchdf()
q7 = con.execute("""
    WITH city_orders AS (
        SELECT city, COUNT(*) AS night_orders,
               SUM(net_revenue) AS total_net_revenue,
               SUM(rider_cost) AS total_rider_cost,
               SUM(packaging_cost) AS total_packaging_cost
        FROM orders_clean WHERE is_since_launch AND is_night GROUP BY city
    ),
    city_store_costs AS (SELECT city, SUM(store_night_fixed_cost) AS total_night_store_cost FROM store_night_spine GROUP BY city)
    SELECT co.city, co.night_orders,
           ROUND((co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - csc.total_night_store_cost) / co.night_orders, 2) AS cm_per_night_order,
           ROUND((co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - csc.total_night_store_cost), 2) AS total_night_cm
    FROM city_orders co JOIN city_store_costs csc ON co.city = csc.city ORDER BY cm_per_night_order ASC
""").fetchdf()
q8 = con.execute("""
    WITH cust_night AS (
        SELECT customer_id, COUNT(*) AS night_orders
        FROM orders_clean WHERE is_since_launch AND is_night GROUP BY customer_id
    )
    SELECT COUNT(*) AS night_customers,
           SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
           ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
    FROM cust_night
""").fetchdf()
q9 = con.execute("""
    SELECT period, COUNT(*) AS orders,
           SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
           ROUND(SUM(gmv), 2) AS gross_gmv,
           ROUND(SUM(refund_amount), 2) AS refunded_gmv,
           ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
    FROM orders_clean WHERE is_since_launch GROUP BY period ORDER BY period
""").fetchdf()
q10 = con.execute("""
    SELECT (SELECT COUNT(*) FROM raw_standardized) AS raw_rows,
           (SELECT COUNT(*) FROM orders_dedup) AS unique_order_ids,
           (SELECT COUNT(*) FROM raw_standardized) - (SELECT COUNT(*) FROM orders_dedup) AS duplicate_rows_removed
""").fetchdf()
q11 = con.execute("SELECT COUNT(*) AS raw_utc_rows FROM raw_standardized WHERE is_utc_timestamp = TRUE").fetchdf()
q12 = con.execute("""
    WITH assigned AS (SELECT customer_id, experiment_group FROM raw.experiment_assignment),
    user_night AS (
        SELECT customer_id, COUNT(*) AS night_orders
        FROM orders_clean WHERE is_since_launch AND is_night GROUP BY customer_id
    ),
    by_group AS (
        SELECT a.experiment_group, COUNT(*) AS assigned_users,
               COALESCE(SUM(un.night_orders), 0) AS total_night_orders,
               CAST(COALESCE(SUM(un.night_orders), 0) AS DOUBLE) / COUNT(*) AS night_orders_per_user
        FROM assigned a LEFT JOIN user_night un ON a.customer_id = un.customer_id GROUP BY a.experiment_group
    )
    SELECT experiment_group, assigned_users, total_night_orders,
           ROUND(night_orders_per_user, 6) AS night_orders_per_user,
           ROUND(100.0 * (night_orders_per_user - MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ())
                 / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER (), 2) AS pct_lift_vs_control
    FROM by_group ORDER BY experiment_group DESC
""").fetchdf()

results["questions"] = {
    "q1": q1.to_dict(orient="records"),
    "q2": q2.to_dict(orient="records"),
    "q3": q3.to_dict(orient="records"),
    "q4": q4.to_dict(orient="records"),
    "q5": q5.to_dict(orient="records"),
    "q6": q6.to_dict(orient="records"),
    "q7": q7.to_dict(orient="records"),
    "q8": q8.to_dict(orient="records"),
    "q9": q9.to_dict(orient="records"),
    "q10": q10.to_dict(orient="records"),
    "q11": q11.to_dict(orient="records"),
    "q12": q12.to_dict(orient="records"),
}

# Save clean answer table CSV
answer_rows = [
    (1, "Delivered orders after cleaning (all 16 weeks)", f"{int(q1.iloc[0]['delivered_orders']):,}", "SELECT COUNT(*) FROM orders_clean;"),
    (2, "Net GMV by city since launch (ranked)",
     "; ".join([f"#{int(r['city_rank'])} {r['city']}: Rs {r['net_gmv']:,.2f}" for _, r in q2.iterrows()]),
     "SELECT RANK() OVER (ORDER BY SUM(net_gmv) DESC), city, ROUND(SUM(net_gmv),2) FROM orders_clean WHERE is_since_launch GROUP BY city;"),
    (3, "Share of orders since launch that are night (%)",
     f"{q3.iloc[0]['night_order_share_pct']:.2f}% ({int(q3.iloc[0]['night_orders']):,} / {int(q3.iloc[0]['total_orders_since_launch']):,})",
     "SELECT ROUND(100.0*SUM(CASE WHEN is_night THEN 1 ELSE 0 END)/COUNT(*),4) FROM orders_clean WHERE is_since_launch;"),
    (4, "AOV (GMV) of night and day orders since launch",
     f"Night: Rs {q4[q4.period=='Night'].iloc[0]['aov_gmv']:,.2f} | Day: Rs {q4[q4.period=='Day'].iloc[0]['aov_gmv']:,.2f}",
     "SELECT period, ROUND(AVG(gmv),2) AS aov_gmv FROM orders_clean WHERE is_since_launch GROUP BY period;"),
    (5, "On-time % for night and day orders since launch",
     f"Night: {q5[q5.period=='Night'].iloc[0]['on_time_pct']:.2f}% | Day: {q5[q5.period=='Day'].iloc[0]['on_time_pct']:.2f}%",
     "SELECT period, ROUND(100.0*SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END)/COUNT(*),2) FROM orders_clean WHERE is_since_launch GROUP BY period;"),
    (6, "Contribution margin per order (night and day)",
     f"Night: Rs {q6[q6.period=='Night'].iloc[0]['cm_per_order']:,.2f} | Day: Rs {q6[q6.period=='Day'].iloc[0]['cm_per_order']:,.2f}",
     "See sql/02_questions.sql Q6 (cost_sheet formula incl. store_night_spine fixed cost)"),
    (7, "City with most negative CM per night order",
     f"{q7.iloc[0]['city']} (Rs {q7.iloc[0]['cm_per_night_order']:,.2f} / night order)",
     "See sql/02_questions.sql Q7 (city-level night CM incl. 4 night stores x 56 nights x Rs 2,300)"),
    (8, "Night repeat rate (>=2 night orders since launch)",
     f"{q8.iloc[0]['night_repeat_rate_pct']:.2f}% ({int(q8.iloc[0]['repeat_night_customers']):,} / {int(q8.iloc[0]['night_customers']):,})",
     "WITH cust_night AS (SELECT customer_id, COUNT(*) n FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1) SELECT ROUND(100.0*SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END)/COUNT(*),2) FROM cust_night;"),
    (9, "Refund rate (refunded GMV / GMV) night and day",
     f"Night: {q9[q9.period=='Night'].iloc[0]['refund_rate_pct']:.2f}% | Day: {q9[q9.period=='Day'].iloc[0]['refund_rate_pct']:.2f}%",
     "SELECT period, ROUND(100.0*SUM(refund_amount)/SUM(gmv),2) FROM orders_clean WHERE is_since_launch GROUP BY period;"),
    (10, "Duplicate order rows removed",
     f"{int(q10.iloc[0]['duplicate_rows_removed']):,} (raw {int(q10.iloc[0]['raw_rows']):,} -> {int(q10.iloc[0]['unique_order_ids']):,} unique order_ids)",
     "SELECT (SELECT COUNT(*) FROM raw_standardized) - (SELECT COUNT(*) FROM orders_dedup);"),
    (11, "Raw rows with UTC timestamps",
     f"{int(q11.iloc[0]['raw_utc_rows']):,}",
     "SELECT COUNT(*) FROM raw_standardized WHERE is_utc_timestamp = TRUE;"),
    (12, "Experiment: night orders/assigned user & % lift",
     f"free_delivery: {q12[q12.experiment_group=='free_delivery'].iloc[0]['night_orders_per_user']:.4f} | control: {q12[q12.experiment_group=='control'].iloc[0]['night_orders_per_user']:.4f} | Lift: +{q12[q12.experiment_group=='free_delivery'].iloc[0]['pct_lift_vs_control']:.2f}%",
     "See sql/02_questions.sql Q12"),
]
pd.DataFrame(answer_rows, columns=["Q#", "Question", "Answer", "SQL Query"]).to_csv(os.path.join(OUT, "answer_table.csv"), index=False)

# ============================================================================
# M2: DEEP UNIT ECONOMICS
# ============================================================================
print("6) Running M2 unit economics...")
ue_period = con.execute("""
    SELECT
        period,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS avg_gmv,
        ROUND(AVG(discount), 2) AS avg_discount,
        ROUND(AVG(gmv - discount), 2) AS avg_net_goods,
        ROUND(AVG(0.22 * (gmv - discount)), 2) AS avg_goods_margin,
        ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
        ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
        ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
        ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
        ROUND(AVG(allocated_night_store_cost), 2) AS avg_store_cost,
        ROUND(AVG(contribution_margin), 2) AS cm_per_order,
        ROUND(SUM(contribution_margin), 2) AS total_cm,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
        ROUND(AVG(contribution_margin_refund_adj), 2) AS cm_refund_adj_per_order,
        ROUND(AVG(contribution_margin_full_refund_loss), 2) AS cm_full_refund_loss_per_order,
        ROUND(AVG(refund_amount), 2) AS avg_refund_amount
    FROM orders_clean
    WHERE is_since_launch
    GROUP BY period
    ORDER BY period
""").fetchdf()
ue_period.to_csv(os.path.join(OUT, "ue_period.csv"), index=False)

ue_hour_band = con.execute("""
    SELECT
        hour_band,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS avg_gmv,
        ROUND(AVG(discount), 2) AS avg_discount,
        ROUND(AVG(0.22 * (gmv - discount)), 2) AS avg_goods_margin,
        ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
        ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
        ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
        ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
        ROUND(AVG(allocated_night_store_cost), 2) AS avg_store_cost,
        ROUND(AVG(contribution_margin), 2) AS cm_per_order,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
        ROUND(SUM(contribution_margin), 2) AS total_cm,
        ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct,
        ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
    FROM orders_clean
    WHERE is_since_launch
    GROUP BY hour_band
    ORDER BY hour_band
""").fetchdf()
ue_hour_band.to_csv(os.path.join(OUT, "ue_hour_band.csv"), index=False)

ue_city_period = con.execute("""
    SELECT
        city, period,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS avg_gmv,
        ROUND(AVG(discount), 2) AS avg_discount,
        ROUND(AVG(0.22 * (gmv - discount)), 2) AS avg_goods_margin,
        ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
        ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
        ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
        ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
        ROUND(AVG(allocated_night_store_cost), 2) AS avg_store_cost,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
        ROUND(AVG(contribution_margin), 2) AS cm_per_order,
        ROUND(AVG(contribution_margin_refund_adj), 2) AS cm_refund_adj_per_order,
        ROUND(SUM(contribution_margin), 2) AS total_cm,
        ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct,
        ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct,
        ROUND(COUNT(*) / (4.0 * 56.0), 2) AS avg_orders_per_store_night
    FROM orders_clean
    WHERE is_since_launch
    GROUP BY city, period
    ORDER BY period DESC, cm_per_order ASC
""").fetchdf()
ue_city_period.to_csv(os.path.join(OUT, "ue_city_period.csv"), index=False)

ue_city_hour_band = con.execute("""
    SELECT
        city, hour_band,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS avg_gmv,
        ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
        ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
        ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
        ROUND(AVG(allocated_night_store_cost), 2) AS avg_store_cost,
        ROUND(AVG(contribution_margin), 2) AS cm_per_order,
        ROUND(SUM(contribution_margin), 2) AS total_cm
    FROM orders_clean
    WHERE is_since_launch
    GROUP BY city, hour_band
    ORDER BY city, hour_band
""").fetchdf()
ue_city_hour_band.to_csv(os.path.join(OUT, "ue_city_hour_band.csv"), index=False)

# Night by single hour (0, 1, 2, 3) + Night by experiment group
ue_night_hour = con.execute("""
    SELECT
        order_hour_ist,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS avg_gmv,
        ROUND(AVG(discount), 2) AS avg_discount,
        ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
        ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
        ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
        ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
        ROUND(AVG(allocated_night_store_cost), 2) AS avg_store_cost,
        ROUND(AVG(contribution_margin), 2) AS cm_per_order,
        ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct,
        ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
    FROM orders_clean
    WHERE is_since_launch AND is_night
    GROUP BY order_hour_ist
    ORDER BY order_hour_ist
""").fetchdf()
ue_night_hour.to_csv(os.path.join(OUT, "ue_night_hour.csv"), index=False)

# Store-night distribution (orders per store-night)
sn_dist = con.execute("""
    SELECT
        sp.city,
        sp.store_id,
        sp.order_date_ist,
        COALESCE(c.cnt, 0) AS night_orders
    FROM store_night_spine sp
    LEFT JOIN (
        SELECT store_id, order_date_ist, COUNT(*) AS cnt
        FROM orders_clean
        WHERE is_since_launch AND is_night
        GROUP BY 1, 2
    ) c ON sp.store_id = c.store_id AND sp.order_date_ist = c.order_date_ist
""").fetchdf()
sn_dist.to_csv(os.path.join(OUT, "store_nights_actual.csv"), index=False)

# Breakeven analysis for night stores
night_ue = ue_period[ue_period["period"] == "Night"].iloc[0]
breakeven_orders_per_store_night = 2300.0 / night_ue["var_cm_per_order"] if night_ue["var_cm_per_order"] > 0 else None

# City-level night breakeven & fee/store consolidation
be_city = []
for _, r in ue_city_period[ue_city_period["period"] == "Night"].iterrows():
    vcm = r["var_cm_per_order"]
    be_city.append({
        "city": r["city"],
        "night_orders": int(r["orders"]),
        "orders_per_store_night": float(r["avg_orders_per_store_night"]),
        "var_cm_per_order": float(vcm),
        "store_cost_per_order": float(r["avg_store_cost"]),
        "cm_per_order": float(r["cm_per_order"]),
        "total_cm": float(r["total_cm"]),
        "breakeven_orders_per_store_night": round(2300.0 / vcm, 1) if vcm > 0 else None,
        "orders_needed_vs_actual_ratio": round((2300.0 / vcm) / r["avg_orders_per_store_night"], 2) if vcm > 0 else None,
    })

# Check GMV bands for night profitability
ue_gmv_band = con.execute("""
    SELECT
        CASE
            WHEN gmv < 250 THEN '< Rs 250'
            WHEN gmv < 400 THEN 'Rs 250-399'
            WHEN gmv < 600 THEN 'Rs 400-599'
            WHEN gmv < 800 THEN 'Rs 600-799'
            ELSE 'Rs 800+'
        END AS gmv_band,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS avg_gmv,
        ROUND(AVG(discount), 2) AS avg_discount,
        ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
        ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
        ROUND(AVG(contribution_margin), 2) AS cm_per_order,
        ROUND(SUM(contribution_margin), 2) AS total_cm
    FROM orders_clean
    WHERE is_since_launch AND is_night
    GROUP BY 1
    ORDER BY MIN(gmv)
""").fetchdf()
ue_gmv_band.to_csv(os.path.join(OUT, "ue_night_gmv_band.csv"), index=False)

results["unit_economics"] = {
    "period": ue_period.to_dict(orient="records"),
    "city_period": ue_city_period.to_dict(orient="records"),
    "hour_band": ue_hour_band.to_dict(orient="records"),
    "night_hour": ue_night_hour.to_dict(orient="records"),
    "breakeven_overall_orders_per_store_night": round(float(breakeven_orders_per_store_night), 1) if breakeven_orders_per_store_night else None,
    "breakeven_by_city": be_city,
    "zero_order_store_nights": int((sn_dist["night_orders"] == 0).sum()),
    "total_store_nights": int(len(sn_dist)),
    "avg_orders_per_store_night": round(float(sn_dist["night_orders"].mean()), 2),
    "median_orders_per_store_night": round(float(sn_dist["night_orders"].median()), 2),
    "min_orders_per_store_night": int(sn_dist["night_orders"].min()),
    "max_orders_per_store_night": int(sn_dist["night_orders"].max()),
}

# Also check night orders by experiment_group & delivery_fee consistency
fee_check = con.execute("""
    SELECT experiment_group, delivery_fee, COUNT(*) AS orders,
           ROUND(AVG(gmv), 2) AS avg_gmv,
           ROUND(AVG(discount), 2) AS avg_discount,
           ROUND(AVG(net_revenue), 2) AS avg_net_rev,
           ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS avg_var_cm,
           ROUND(AVG(contribution_margin), 2) AS avg_cm
    FROM orders_clean
    WHERE is_since_launch AND is_night
    GROUP BY 1, 2
    ORDER BY 1, 2
""").fetchdf()
print("Night fee check:\n", fee_check.to_string(index=False))

# ============================================================================
# M4: EXPERIMENT READOUT (free_delivery vs control)
# ============================================================================
print("7) Running M4 experiment analysis...")
user_exp = con.execute("""
    WITH pre AS (
        SELECT
            customer_id,
            COUNT(*) AS pre_orders,
            SUM(gmv) AS pre_gmv,
            SUM(refund_amount) AS pre_refund,
            AVG(gmv) AS pre_aov,
            SUM(discount) AS pre_discount
        FROM orders_clean
        WHERE NOT is_since_launch
        GROUP BY 1
    ),
    post_night AS (
        SELECT
            customer_id,
            COUNT(*) AS night_orders,
            SUM(gmv) AS night_gmv,
            SUM(discount) AS night_discount,
            SUM(delivery_fee) AS night_delivery_fee,
            SUM(net_revenue) AS night_net_rev,
            SUM(rider_cost) AS night_rider_cost,
            SUM(packaging_cost) AS night_pkg_cost,
            SUM(allocated_night_store_cost) AS night_store_cost,
            SUM(contribution_margin) AS night_cm,
            SUM(net_revenue - rider_cost - packaging_cost) AS night_var_cm,
            SUM(refund_amount) AS night_refund,
            SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS night_on_time,
            SUM(CASE WHEN promo_code IS NOT NULL THEN 1 ELSE 0 END) AS night_promo_orders
        FROM orders_clean
        WHERE is_since_launch AND is_night
        GROUP BY 1
    ),
    post_day AS (
        SELECT
            customer_id,
            COUNT(*) AS day_orders,
            SUM(gmv) AS day_gmv,
            SUM(contribution_margin) AS day_cm,
            SUM(refund_amount) AS day_refund
        FROM orders_clean
        WHERE is_since_launch AND NOT is_night
        GROUP BY 1
    )
    SELECT
        e.customer_id,
        e.experiment_group,
        c.city,
        c.signup_date,
        DATEDIFF('day', c.signup_date, DATE '2026-09-28') AS tenure_days_at_launch,
        COALESCE(p.pre_orders, 0) AS pre_orders,
        COALESCE(p.pre_gmv, 0.0) AS pre_gmv,
        COALESCE(p.pre_refund, 0.0) AS pre_refund,
        COALESCE(pn.night_orders, 0) AS night_orders,
        CASE WHEN COALESCE(pn.night_orders, 0) > 0 THEN 1 ELSE 0 END AS night_converted,
        CASE WHEN COALESCE(pn.night_orders, 0) >= 2 THEN 1 ELSE 0 END AS night_repeat,
        COALESCE(pn.night_gmv, 0.0) AS night_gmv,
        COALESCE(pn.night_discount, 0.0) AS night_discount,
        COALESCE(pn.night_delivery_fee, 0.0) AS night_delivery_fee,
        COALESCE(pn.night_net_rev, 0.0) AS night_net_rev,
        COALESCE(pn.night_var_cm, 0.0) AS night_var_cm,
        COALESCE(pn.night_cm, 0.0) AS night_cm,
        COALESCE(pn.night_refund, 0.0) AS night_refund,
        COALESCE(pn.night_on_time, 0) AS night_on_time,
        COALESCE(pn.night_promo_orders, 0) AS night_promo_orders,
        COALESCE(pd.day_orders, 0) AS day_orders,
        COALESCE(pd.day_gmv, 0.0) AS day_gmv,
        COALESCE(pd.day_cm, 0.0) AS day_cm,
        COALESCE(pd.day_refund, 0.0) AS day_refund
    FROM raw.experiment_assignment e
    JOIN raw.customers c ON e.customer_id = c.customer_id
    LEFT JOIN pre p ON e.customer_id = p.customer_id
    LEFT JOIN post_night pn ON e.customer_id = pn.customer_id
    LEFT JOIN post_day pd ON e.customer_id = pd.customer_id
""").fetchdf()

def welch_test(t, c, label, is_prop=False):
    nt, nc = len(t), len(c)
    mt, mc = float(np.mean(t)), float(np.mean(c))
    diff = mt - mc
    if is_prop:
        p_pool = (np.sum(t) + np.sum(c)) / (nt + nc)
        se_diff = np.sqrt(mt*(1-mt)/nt + mc*(1-mc)/nc)
        se_pool = np.sqrt(p_pool*(1-p_pool)*(1/nt + 1/nc))
        z = diff / se_pool
        pval = 2 * (1 - stats.norm.cdf(abs(z)))
        ci_low, ci_high = diff - 1.96*se_diff, diff + 1.96*se_diff
    else:
        vt, vc = float(np.var(t, ddof=1)), float(np.var(c, ddof=1))
        se_diff = np.sqrt(vt/nt + vc/nc)
        if se_diff == 0.0:
            pval = 0.0 if diff != 0.0 else 1.0
            ci_low, ci_high = diff, diff
        else:
            t_stat, pval = stats.ttest_ind(t, c, equal_var=False)
            # Welch-Satterthwaite df
            df_w = (vt/nt + vc/nc)**2 / ((vt/nt)**2/(nt-1) + (vc/nc)**2/(nc-1))
            crit = stats.t.ppf(0.975, df_w)
            ci_low, ci_high = diff - crit*se_diff, diff + crit*se_diff
    lift_pct = (100.0 * diff / mc) if mc != 0 else np.nan
    return {
        "metric": label,
        "free_delivery": round(mt, 6),
        "control": round(mc, 6),
        "diff": round(diff, 6),
        "ci_95_low": round(ci_low, 6),
        "ci_95_high": round(ci_high, 6),
        "lift_pct": round(lift_pct, 2) if np.isfinite(lift_pct) else None,
        "p_value": float(pval),
        "significant_05": bool(pval < 0.05),
    }

t_grp = user_exp[user_exp["experiment_group"] == "free_delivery"]
c_grp = user_exp[user_exp["experiment_group"] == "control"]

# 1. SRM test
n_t, n_c = len(t_grp), len(c_grp)
chi2_srm, p_srm = stats.chisquare([n_t, n_c], f_exp=[(n_t+n_c)/2, (n_t+n_c)/2])

# 2. City balance test
ct_city = pd.crosstab(user_exp["city"], user_exp["experiment_group"])
chi2_city, p_city, _, _ = stats.chi2_contingency(ct_city)

# 3. Pre-launch balance checks
balance_checks = [
    welch_test(t_grp["tenure_days_at_launch"], c_grp["tenure_days_at_launch"], "Tenure at launch (days)"),
    welch_test(t_grp["pre_orders"], c_grp["pre_orders"], "Pre-launch orders / user"),
    welch_test(t_grp["pre_gmv"], c_grp["pre_gmv"], "Pre-launch GMV / user (Rs)"),
    welch_test(t_grp["pre_refund"], c_grp["pre_refund"], "Pre-launch refund / user (Rs)"),
]

# 4. Primary ITT metrics (all 42,000 assigned users)
exp_metrics_itt = [
    welch_test(t_grp["night_converted"], c_grp["night_converted"], "Night conversion rate", is_prop=True),
    welch_test(t_grp["night_orders"], c_grp["night_orders"], "Night orders / assigned user"),
    welch_test(t_grp["night_repeat"], c_grp["night_repeat"], "Night repeat user rate (>=2 orders / all assigned)", is_prop=True),
    welch_test(t_grp["night_gmv"], c_grp["night_gmv"], "Night GMV / assigned user (Rs)"),
    welch_test(t_grp["night_net_rev"], c_grp["night_net_rev"], "Night net revenue / assigned user (Rs)"),
    welch_test(t_grp["night_var_cm"], c_grp["night_var_cm"], "Night variable CM / assigned user (Rs)"),
    welch_test(t_grp["night_cm"], c_grp["night_cm"], "Night total CM / assigned user (Rs)"),
    welch_test(t_grp["day_orders"], c_grp["day_orders"], "Day orders / assigned user (spillover check)"),
    welch_test(t_grp["day_gmv"], c_grp["day_gmv"], "Day GMV / assigned user (Rs, spillover check)"),
    welch_test(t_grp["day_cm"], c_grp["day_cm"], "Day CM / assigned user (Rs, spillover check)"),
]

# 5. Conditional metrics among night buyers (note: subject to selection bias, clearly labeled!)
tb = t_grp[t_grp["night_orders"] > 0]
cb = c_grp[c_grp["night_orders"] > 0]
exp_metrics_buyers = [
    welch_test(tb["night_orders"], cb["night_orders"], "Night orders / night buyer (frequency)"),
    welch_test(tb["night_repeat"], cb["night_repeat"], "Night repeat rate among buyers", is_prop=True),
    welch_test(tb["night_gmv"]/tb["night_orders"], cb["night_gmv"]/cb["night_orders"], "Buyer-avg Night AOV (Rs)"),
]

# Order-level metrics (AOV, net rev/order, CM/order, on-time, refund, promo)
night_orders_df = con.execute("""
    SELECT * FROM orders_clean WHERE is_since_launch AND is_night
""").fetchdf()
to = night_orders_df[night_orders_df["experiment_group"] == "free_delivery"]
co = night_orders_df[night_orders_df["experiment_group"] == "control"]

exp_metrics_order = [
    welch_test(to["gmv"], co["gmv"], "Night AOV / order (Rs)"),
    welch_test(to["discount"], co["discount"], "Night discount / order (Rs)"),
    welch_test(to["delivery_fee"], co["delivery_fee"], "Delivery fee / order (Rs)"),
    welch_test(to["net_revenue"], co["net_revenue"], "Net revenue / order (Rs)"),
    welch_test((to["net_revenue"] - to["rider_cost"] - to["packaging_cost"]),
               (co["net_revenue"] - co["rider_cost"] - co["packaging_cost"]), "Variable CM / order (Rs)"),
    welch_test(to["contribution_margin"], co["contribution_margin"], "Total CM / order (Rs)"),
    welch_test(to["is_on_time"].astype(int), co["is_on_time"].astype(int), "On-time % (order level)", is_prop=True),
    welch_test(to["is_refunded"].astype(int), co["is_refunded"].astype(int), "Refunded order % (order level)", is_prop=True),
    welch_test(to["promo_code"].notna().astype(int), co["promo_code"].notna().astype(int), "Promo usage % (order level)", is_prop=True),
]

# Mann-Whitney U non-parametric check for skewed count metric (night_orders/user)
mwu_stat, mwu_p = stats.mannwhitneyu(t_grp["night_orders"], c_grp["night_orders"], alternative="two-sided")

# Bootstrap 95% CI on relative % lift of night_orders/user (5000 draws)
rng = np.random.default_rng(42)
t_arr = t_grp["night_orders"].to_numpy()
c_arr = c_grp["night_orders"].to_numpy()
# Fast vectorized bootstrap using mean/std approximations? Exact Poisson/multinomial is fast on 21k? Just 2000 draws or analytical delta method + 2000 draws
boot_lifts = []
for _ in range(2000):
    tm = rng.choice(t_arr, size=len(t_arr), replace=True).mean()
    cm = rng.choice(c_arr, size=len(c_arr), replace=True).mean()
    boot_lifts.append(100.0 * (tm - cm) / cm)
boot_ci = [round(float(np.percentile(boot_lifts, 2.5)), 2), round(float(np.percentile(boot_lifts, 97.5)), 2)]

# Incremental unit economics of free delivery waiver
inc_orders = int(t_grp["night_orders"].sum() - (n_t / n_c) * c_grp["night_orders"].sum())
inc_var_cm = float(t_grp["night_var_cm"].sum() - (n_t / n_c) * c_grp["night_var_cm"].sum())
inc_total_cm = float(t_grp["night_cm"].sum() - (n_t / n_c) * c_grp["night_cm"].sum())
inc_gmv = float(t_grp["night_gmv"].sum() - (n_t / n_c) * c_grp["night_gmv"].sum())
inc_day_gmv = float(t_grp["day_gmv"].sum() - (n_t / n_c) * c_grp["day_gmv"].sum())
inc_day_cm = float(t_grp["day_cm"].sum() - (n_t / n_c) * c_grp["day_cm"].sum())

# Weekly novelty effect (Weeks 9 to 16)
weekly_exp = con.execute("""
    WITH users AS (
        SELECT experiment_group, COUNT(*) AS assigned_users
        FROM raw.experiment_assignment GROUP BY 1
    ),
    wk_orders AS (
        SELECT
            week_num,
            CAST(week_start AS DATE) AS week_start,
            experiment_group,
            COUNT(*) AS night_orders,
            COUNT(DISTINCT customer_id) AS active_night_users,
            SUM(gmv) AS night_gmv,
            AVG(gmv) AS night_aov,
            AVG(net_revenue - rider_cost - packaging_cost) AS var_cm_per_order,
            AVG(contribution_margin) AS cm_per_order,
            SUM(contribution_margin) AS total_cm
        FROM orders_clean
        WHERE is_since_launch AND is_night
        GROUP BY 1, 2, 3
    )
    SELECT
        w.week_num,
        w.week_start,
        w.experiment_group,
        u.assigned_users,
        w.night_orders,
        w.active_night_users,
        CAST(w.night_orders AS DOUBLE) / u.assigned_users AS orders_per_user,
        CAST(w.active_night_users AS DOUBLE) / u.assigned_users AS conv_rate,
        ROUND(w.night_aov, 2) AS night_aov,
        ROUND(w.var_cm_per_order, 2) AS var_cm_per_order,
        ROUND(w.cm_per_order, 2) AS cm_per_order,
        ROUND(w.total_cm, 2) AS total_cm
    FROM wk_orders w JOIN users u ON w.experiment_group = u.experiment_group
    ORDER BY w.week_num, w.experiment_group
""").fetchdf()
weekly_exp.to_csv(os.path.join(OUT, "weekly_experiment.csv"), index=False)

# Compute weekly lift table with Welch p-values & CIs
wk_cust = con.execute("""
    WITH weeks AS (SELECT DISTINCT week_num, CAST(week_start AS DATE) AS week_start FROM orders_clean WHERE is_since_launch ORDER BY 1),
    cust_wk AS (
        SELECT week_num, customer_id, COUNT(*) AS orders
        FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1, 2
    )
    SELECT w.week_num, w.week_start, e.customer_id, e.experiment_group, COALESCE(c.orders, 0) AS orders
    FROM weeks w CROSS JOIN raw.experiment_assignment e
    LEFT JOIN cust_wk c ON w.week_num = c.week_num AND e.customer_id = c.customer_id
""").fetchdf()
wk_lift_rows = []
for wk in sorted(wk_cust["week_num"].unique()):
    sub = wk_cust[wk_cust["week_num"] == wk]
    ws = sub["week_start"].iloc[0]
    res = welch_test(sub[sub.experiment_group=="free_delivery"]["orders"],
                     sub[sub.experiment_group=="control"]["orders"], f"Week {wk}")
    res["week_num"] = int(wk)
    res["week_start"] = str(ws)[:10]
    res["lift_ci_low_pct"] = round(100.0 * res["ci_95_low"] / res["control"], 2)
    res["lift_ci_high_pct"] = round(100.0 * res["ci_95_high"] / res["control"], 2)
    wk_lift_rows.append(res)
wk_lift_df = pd.DataFrame(wk_lift_rows)
wk_lift_df.to_csv(os.path.join(OUT, "weekly_experiment_lift.csv"), index=False)

# Test novelty slope (linear regression of weekly lift % vs week index 1..8)
slope, intercept, r_val, p_slope, std_err = stats.linregress(np.arange(1, len(wk_lift_df)+1), wk_lift_df["lift_pct"])

# City-level experiment heterogeneity
city_exp_rows = []
for city in sorted(user_exp["city"].unique()):
    sub = user_exp[user_exp["city"] == city]
    res = welch_test(sub[sub.experiment_group=="free_delivery"]["night_orders"],
                     sub[sub.experiment_group=="control"]["night_orders"], city)
    res_cm = welch_test(sub[sub.experiment_group=="free_delivery"]["night_var_cm"],
                        sub[sub.experiment_group=="control"]["night_var_cm"], f"{city} var CM/user")
    res["city"] = city
    res["assigned_t"] = int((sub.experiment_group=="free_delivery").sum())
    res["assigned_c"] = int((sub.experiment_group=="control").sum())
    res["var_cm_diff_per_user"] = res_cm["diff"]
    res["var_cm_p_value"] = res_cm["p_value"]
    city_exp_rows.append(res)
city_exp_df = pd.DataFrame(city_exp_rows)
city_exp_df.to_csv(os.path.join(OUT, "city_experiment.csv"), index=False)

# Check if free_delivery changed order-level CM / GMV ratio or refund rate
# Also check total revenue & CM in free_delivery vs control scaled
results["experiment"] = {
    "srm": {
        "n_free_delivery": int(n_t),
        "n_control": int(n_c),
        "share_free_delivery_pct": round(100.0 * n_t / (n_t + n_c), 3),
        "chi2": round(float(chi2_srm), 4),
        "p_value": round(float(p_srm), 4),
        "pass": bool(p_srm > 0.01),
    },
    "city_balance": {"chi2": round(float(chi2_city), 4), "p_value": round(float(p_city), 4)},
    "balance_checks": balance_checks,
    "itt_metrics": exp_metrics_itt,
    "buyer_metrics": exp_metrics_buyers,
    "order_metrics": exp_metrics_order,
    "mann_whitney_orders_per_user": {"u_stat": float(mwu_stat), "p_value": float(mwu_p)},
    "bootstrap_95_ci_lift_pct": boot_ci,
    "incremental_economics_scaled": {
        "incremental_night_orders": inc_orders,
        "incremental_night_gmv": round(inc_gmv, 2),
        "incremental_night_var_cm": round(inc_var_cm, 2),
        "incremental_night_total_cm": round(inc_total_cm, 2),
        "incremental_day_gmv": round(inc_day_gmv, 2),
        "incremental_day_cm": round(inc_day_cm, 2),
        "total_fee_waived_on_treatment_orders": round(float(len(to) * 25.0), 2),
        "cost_per_incremental_night_order_in_var_cm": round(float(-inc_var_cm / inc_orders), 2) if inc_orders else None,
    },
    "novelty_trend": {
        "slope_pct_pt_per_week": round(float(slope), 2),
        "intercept_pct": round(float(intercept), 2),
        "r_squared": round(float(r_val**2), 3),
        "p_value": round(float(p_slope), 4),
    },
    "weekly_lift": wk_lift_rows,
    "city_heterogeneity": city_exp_rows,
}

# ============================================================================
# BONUS 1: DO NIGHT USERS ORDER MORE DURING THE DAY TOO? (DiD + Causal Check)
# ============================================================================
print("8) Running Bonus 1: Day-order habit / spillover (DiD)...")
did_df = user_exp[["customer_id", "experiment_group", "city", "pre_orders", "pre_gmv", "night_orders", "day_orders", "day_gmv", "day_cm"]].copy()
did_df["is_night_user"] = (did_df["night_orders"] > 0).astype(int)
did_df["delta_day_orders"] = did_df["day_orders"] - did_df["pre_orders"]
did_df["delta_day_gmv"] = did_df["day_gmv"] - did_df["pre_gmv"]

nu = did_df[did_df["is_night_user"] == 1]
nnu = did_df[did_df["is_night_user"] == 0]
did_orders_test = welch_test(nu["delta_day_orders"], nnu["delta_day_orders"], "DiD: Change in day orders (night vs non-night users)")
did_gmv_test = welch_test(nu["delta_day_gmv"], nnu["delta_day_gmv"], "DiD: Change in day GMV (night vs non-night users)")

# Also check pre-launch baseline difference (selection!)
pre_diff_test = welch_test(nu["pre_orders"], nnu["pre_orders"], "Pre-launch orders (night vs non-night users)")

# Also check causal free_delivery -> day_orders DiD (intent-to-treat removes selection bias!)
did_exp_day = welch_test(
    did_df[did_df.experiment_group=="free_delivery"]["delta_day_orders"],
    did_df[did_df.experiment_group=="control"]["delta_day_orders"],
    "Causal ITT DiD: Change in day orders (free_delivery vs control)"
)

results["bonus_day_habit"] = {
    "night_users_count": int(len(nu)),
    "non_night_users_count": int(len(nnu)),
    "night_user_pre_day_orders": round(float(nu["pre_orders"].mean()), 4),
    "night_user_post_day_orders": round(float(nu["day_orders"].mean()), 4),
    "non_night_user_pre_day_orders": round(float(nnu["pre_orders"].mean()), 4),
    "non_night_user_post_day_orders": round(float(nnu["day_orders"].mean()), 4),
    "night_user_pre_day_gmv": round(float(nu["pre_gmv"].mean()), 2),
    "night_user_post_day_gmv": round(float(nu["day_gmv"].mean()), 2),
    "non_night_user_pre_day_gmv": round(float(nnu["pre_gmv"].mean()), 2),
    "non_night_user_post_day_gmv": round(float(nnu["day_gmv"].mean()), 2),
    "pre_baseline_test": pre_diff_test,
    "did_orders_obs": did_orders_test,
    "did_gmv_obs": did_gmv_test,
    "did_orders_causal_itt": did_exp_day,
}

# ============================================================================
# BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (Weeks 17-20: 2026-11-23 to 2026-12-20)
# ============================================================================
print("9) Running Bonus 2: 4-week night demand forecast...")
daily_night = con.execute("""
    SELECT
        order_date_ist,
        EXTRACT(DOW FROM order_date_ist)::INTEGER AS dow,
        DAYNAME(order_date_ist) AS day_name,
        COUNT(*) AS night_orders,
        SUM(gmv) AS night_gmv,
        SUM(net_revenue) AS night_net_rev,
        SUM(contribution_margin) AS night_cm
    FROM orders_clean
    WHERE is_since_launch AND is_night
    GROUP BY 1, 2, 3
    ORDER BY 1
""").fetchdf()
daily_night["order_date_ist"] = pd.to_datetime(daily_night["order_date_ist"])
daily_night["t"] = np.arange(len(daily_night))

# Design matrix: intercept + linear trend t + day-of-week dummies (drop Sunday=0)
def make_X(df_in):
    X = pd.DataFrame({"const": 1.0, "t": df_in["t"].astype(float)}, index=df_in.index)
    for d in range(1, 7):
        X[f"dow_{d}"] = (df_in["dow"] == d).astype(float)
    return X

# Out-of-sample backtest: train on first 42 days (Weeks 9-14), test on last 14 days (Weeks 15-16)
train_bt = daily_night.iloc[:42]
test_bt = daily_night.iloc[42:]
m_bt = sm.OLS(train_bt["night_orders"], make_X(train_bt)).fit()
pred_bt = m_bt.predict(make_X(test_bt))
bt_mae = float(np.mean(np.abs(test_bt["night_orders"] - pred_bt)))
bt_mape = float(np.mean(np.abs((test_bt["night_orders"] - pred_bt) / test_bt["night_orders"])) * 100.0)
bt_rmse = float(np.sqrt(np.mean((test_bt["night_orders"] - pred_bt)**2)))

# Full model fit on all 56 days
m_full = sm.OLS(daily_night["night_orders"], make_X(daily_night)).fit()
future_dates = pd.date_range("2026-11-23", "2026-12-20", freq="D")
future_df = pd.DataFrame({
    "order_date_ist": future_dates,
    "dow": future_dates.dayofweek.map({0:1, 1:2, 2:3, 3:4, 4:5, 5:6, 6:0}), # match DuckDB DOW (0=Sun)
    "day_name": future_dates.day_name(),
    "t": np.arange(len(daily_night), len(daily_night) + len(future_dates)),
})
fc_sf = m_full.get_prediction(make_X(future_df)).summary_frame(alpha=0.05)
future_df["pred_orders"] = fc_sf["mean"].clip(lower=0).round(1)
future_df["pi_low"] = fc_sf["obs_ci_lower"].clip(lower=0).round(1)
future_df["pi_high"] = fc_sf["obs_ci_upper"].clip(lower=0).round(1)
future_df["week_num"] = 17 + (np.arange(len(future_df)) // 7)

# Combine history + forecast
daily_night["is_forecast"] = False
daily_night["pred_orders"] = m_full.fittedvalues.round(1)
daily_night["pi_low"] = np.nan
daily_night["pi_high"] = np.nan
daily_night.to_csv(os.path.join(OUT, "daily_night_history.csv"), index=False)
future_df.to_csv(os.path.join(OUT, "daily_night_forecast.csv"), index=False)

fc_weekly = future_df.groupby("week_num", as_index=False).agg(
    start_date=("order_date_ist", "min"),
    end_date=("order_date_ist", "max"),
    pred_orders=("pred_orders", "sum"),
    pi_low=("pi_low", "sum"),
    pi_high=("pi_high", "sum"),
)
fc_weekly["start_date"] = fc_weekly["start_date"].dt.strftime("%Y-%m-%d")
fc_weekly["end_date"] = fc_weekly["end_date"].dt.strftime("%Y-%m-%d")
fc_weekly["pred_orders_per_store_night"] = (fc_weekly["pred_orders"] / (16 * 7)).round(2)

results["bonus_forecast"] = {
    "model": "OLS Linear Trend + Day-of-Week Seasonality (56 daily obs)",
    "r_squared": round(float(m_full.rsquared), 3),
    "adj_r_squared": round(float(m_full.rsquared_adj), 3),
    "trend_orders_per_day": round(float(m_full.params["t"]), 3),
    "trend_p_value": round(float(m_full.pvalues["t"]), 4),
    "trend_orders_per_week": round(float(m_full.params["t"] * 7), 2),
    "backtest_weeks_15_16": {
        "mae_orders": round(bt_mae, 2),
        "rmse_orders": round(bt_rmse, 2),
        "mape_pct": round(bt_mape, 2),
        "actual_14d_total": int(test_bt["night_orders"].sum()),
        "pred_14d_total": round(float(pred_bt.sum()), 1),
    },
    "forecast_4w_total_orders": round(float(future_df["pred_orders"].sum()), 0),
    "forecast_4w_avg_daily": round(float(future_df["pred_orders"].mean()), 1),
    "forecast_4w_avg_orders_per_store_night": round(float(future_df["pred_orders"].mean() / 16.0), 2),
    "historical_last_2w_avg_daily": round(float(test_bt["night_orders"].mean()), 1),
    "weekly_forecast": fc_weekly.to_dict(orient="records"),
}

# Save weekly overall trend (all 16 weeks) for dashboard & charts
weekly_all = con.execute("""
    SELECT
        week_num,
        CAST(week_start AS DATE) AS week_start,
        period,
        COUNT(*) AS orders,
        SUM(gmv) AS gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(net_revenue) AS net_revenue,
        SUM(contribution_margin) AS total_cm,
        AVG(contribution_margin) AS cm_per_order,
        AVG(gmv) AS aov,
        100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*) AS on_time_pct,
        100.0 * SUM(refund_amount) / SUM(gmv) AS refund_rate_pct
    FROM orders_clean
    GROUP BY 1, 2, 3
    ORDER BY 1, 3
""").fetchdf()
weekly_all.to_csv(os.path.join(OUT, "weekly_all.csv"), index=False)

# Scenario modeling for CFO memo (What-if matrix!)
scenarios = []
# Baseline night post-launch (8 weeks)
night_df = con.execute("SELECT * FROM orders_clean WHERE is_since_launch AND is_night").fetchdf()
n_orders_total = len(night_df)
n_store_nights = 16 * 56
store_cost_total = n_store_nights * 2300.0

def calc_scenario(label, df_sub, fixed_stores_per_city, min_fee=None, min_gmv=None, fee_override=None, cut_hours=None):
    d = df_sub.copy()
    if cut_hours:
        d = d[~d["order_hour_ist"].isin(cut_hours)]
    if min_gmv is not None:
        d = d[d["gmv"] >= min_gmv]
    if fee_override is not None:
        d["sim_fee"] = fee_override
    else:
        d["sim_fee"] = d["delivery_fee"]
    sim_net_rev = 0.22 * (d["gmv"] - d["discount"]) + d["sim_fee"]
    sim_var_cm = sim_net_rev - d["rider_cost"] - d["packaging_cost"]
    sim_fixed = fixed_stores_per_city * 4 * 56 * 2300.0
    sim_total_cm = sim_var_cm.sum() - sim_fixed
    return {
        "scenario": label,
        "orders": int(len(d)),
        "stores_open": fixed_stores_per_city * 4,
        "var_cm_per_order": round(float(sim_var_cm.mean()), 2),
        "fixed_cost_total": round(float(sim_fixed), 2),
        "store_cost_per_order": round(float(sim_fixed / len(d)), 2),
        "cm_per_order": round(float(sim_total_cm / len(d)), 2),
        "total_cm_8w": round(float(sim_total_cm), 2),
        "annualized_cm_lakhs": round(float((sim_total_cm / 56.0) * 365.0 / 1e5), 2),
    }

# Also compute city-filtered scenario (Bengaluru + Mumbai only, 2 stores/city vs 4 stores/city)
bm_df = night_df[night_df["city"].isin(["Bengaluru", "Mumbai"])]
scenarios = [
    calc_scenario("Status quo (4 cities, 16 stores, 00-04, current fee mix)", night_df, 4),
    calc_scenario("End free delivery (Rs 25 fee for all, 16 stores)", night_df, 4, fee_override=25.0),
    calc_scenario("Consolidate to 2 stores/city (8 stores) + Rs 25 fee", night_df, 2, fee_override=25.0),
    calc_scenario("Consolidate to 1 store/city (4 stores) + Rs 25 fee", night_df, 1, fee_override=25.0),
    calc_scenario("Cut 02-04 AM (run 00-02 only) + 8 stores + Rs 25 fee", night_df, 2, fee_override=25.0, cut_hours=[2, 3]),
    calc_scenario("Min cart Rs 400 + Rs 25 fee + 8 stores (no vol loss)", night_df, 2, min_gmv=400.0, fee_override=25.0),
    calc_scenario("Rs 35 fee + 8 stores (illustrative, no elasticity)", night_df, 2, fee_override=35.0),
]
# Custom: Bengaluru + Mumbai only, 4 stores total (2/city) + Rs 25 fee (if 100% demand retained)
d_bm = bm_df.copy()
bm_var_cm = 0.22 * (d_bm["gmv"] - d_bm["discount"]) + 25.0 - d_bm["rider_cost"] - d_bm["packaging_cost"]
bm_fixed = 4 * 56 * 2300.0
bm_total_cm = bm_var_cm.sum() - bm_fixed
scenarios.append({
    "scenario": "BLR + MUM only (4 stores, 2/city) + Rs 25 fee",
    "orders": int(len(d_bm)),
    "stores_open": 4,
    "var_cm_per_order": round(float(bm_var_cm.mean()), 2),
    "fixed_cost_total": round(float(bm_fixed), 2),
    "store_cost_per_order": round(float(bm_fixed / len(d_bm)), 2),
    "cm_per_order": round(float(bm_total_cm / len(d_bm)), 2),
    "total_cm_8w": round(float(bm_total_cm), 2),
    "annualized_cm_lakhs": round(float((bm_total_cm / 56.0) * 365.0 / 1e5), 2),
})

# Add realistic demand-retention note for shutting down stores/cities / raising fee
results["scenarios"] = scenarios

# Also save night repeat distribution
repeat_dist = con.execute("""
    WITH c AS (
        SELECT customer_id, experiment_group, COUNT(*) AS n
        FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1, 2
    )
    SELECT
        experiment_group,
        CASE WHEN n >= 5 THEN '5+' ELSE CAST(n AS VARCHAR) END AS order_bucket,
        COUNT(*) AS customers
    FROM c
    GROUP BY 1, 2
    ORDER BY 1, 2
""").fetchdf()
repeat_dist.to_csv(os.path.join(OUT, "night_repeat_dist.csv"), index=False)

# Save full JSON
with open(os.path.join(OUT, "analysis_results.json"), "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2, default=str)

print("\n=== DONE! KEY SUMMARY ===")
print("\n--- 12 QUESTIONS ---")
for qnum, qtext, ans, _ in answer_rows:
    print(f"Q{qnum:2d}: {qtext} => {ans}")

print("\n--- DATA QUALITY ---")
print(json.dumps(results["data_quality"], indent=2))

print("\n--- UNIT ECONOMICS (PERIOD) ---")
print(ue_period.to_string(index=False))

print("\n--- UNIT ECONOMICS (CITY NIGHT) ---")
print(ue_city_period[ue_city_period.period=="Night"].to_string(index=False))

print("\n--- UNIT ECONOMICS (HOUR BAND) ---")
print(ue_hour_band.to_string(index=False))

print("\n--- EXPERIMENT SRM & NOVELTY ---")
print("SRM:", results["experiment"]["srm"])
print("Bootstrap 95% CI lift %:", results["experiment"]["bootstrap_95_ci_lift_pct"])
print("Novelty trend:", results["experiment"]["novelty_trend"])
print("Weekly lift:\n", wk_lift_df[["week_num","week_start","free_delivery","control","lift_pct","lift_ci_low_pct","lift_ci_high_pct","p_value"]].to_string(index=False))

print("\n--- SCENARIOS ---")
print(pd.DataFrame(scenarios).to_string(index=False))

print("\n--- BONUS 1 (DAY HABIT DiD) ---")
print(json.dumps(results["bonus_day_habit"], indent=2))

print("\n--- BONUS 2 (FORECAST) ---")
print(json.dumps(results["bonus_forecast"], indent=2))

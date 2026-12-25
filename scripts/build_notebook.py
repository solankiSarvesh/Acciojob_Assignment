"""Build reproducible Jupyter Notebook (notebooks/zippto_night_owl_analysis.ipynb)."""
import os
import nbformat as nbf

BASE = r"D:\acciojob_assignment"
NB_DIR = os.path.join(BASE, "notebooks")
os.makedirs(NB_DIR, exist_ok=True)

nb = nbf.v4.new_notebook()
cells = []

cells.append(nbf.v4.new_markdown_cell("""# Zippto Night Owl — End-to-End Analytics Notebook

**Decision:** **FIX & KEEP** — End the free-delivery waiver (charge ₹25 on all night orders), consolidate night dark stores from **16 → 6** (2/city in Bengaluru & Mumbai, 1/city in Gurugram & Hyderabad), and keep **00:00–04:00 IST** open.

This notebook runs directly against the cleaned DuckDB warehouse (`data/processed/zippto.duckdb`) built by `sql/01_clean.sql` and `scripts/build_pipeline.py`.
"""))

cells.append(nbf.v4.new_code_cell("""import os, json
import duckdb
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm

ROOT = os.path.abspath(os.path.join(os.getcwd(), '..'))
DB_PATH = os.path.join(ROOT, 'data', 'processed', 'zippto.duckdb')
con = duckdb.connect(DB_PATH, read_only=True)
print('Connected to:', DB_PATH)
print('Tables:', con.execute("SHOW TABLES").fetchdf()['name'].tolist())
"""))

cells.append(nbf.v4.new_markdown_cell("## M1 · Data Quality Audit & Cleaning Summary"))
cells.append(nbf.v4.new_code_cell("""dq = con.execute('''
SELECT
    (SELECT COUNT(*) FROM raw_standardized) AS raw_rows,
    (SELECT COUNT(*) FROM raw_standardized WHERE is_utc_timestamp) AS raw_utc_rows,
    (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw.orders)) AS distinct_full_rows,
    (SELECT COUNT(*) FROM orders_dedup) AS unique_order_ids,
    (SELECT COUNT(*) FROM orders_dedup WHERE is_test) AS test_rows_after_dedup,
    (SELECT COUNT(*) FROM orders_valid_all WHERE status = 'DELIVERED') AS clean_delivered,
    (SELECT COUNT(*) FROM orders_valid_all WHERE status = 'REFUNDED') AS clean_refunded,
    (SELECT COUNT(*) FROM orders_valid_all WHERE status = 'CANCELLED') AS clean_cancelled
''').fetchdf()
dq
"""))

cells.append(nbf.v4.new_markdown_cell("### City Spelling Standardization (13 Raw Variants → 4 Canonical Cities)"))
cells.append(nbf.v4.new_code_cell("""con.execute('''
SELECT city_raw, city AS city_clean, COUNT(*) AS raw_rows
FROM raw_standardized GROUP BY 1, 2 ORDER BY 2, 3 DESC
''').fetchdf()
"""))

cells.append(nbf.v4.new_markdown_cell("## M2 · Unit Economics Build-Up (Since Launch, Weeks 9–16)"))
cells.append(nbf.v4.new_code_cell("""con.execute('''
SELECT
    period, COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(0.22 * (gmv - discount)), 2) AS goods_gm,
    ROUND(AVG(delivery_fee), 2) AS avg_fee,
    ROUND(AVG(net_revenue), 2) AS net_rev,
    ROUND(AVG(rider_cost), 2) AS rider_cost,
    ROUND(AVG(packaging_cost), 2) AS pkg_cost,
    ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
    ROUND(AVG(allocated_night_store_cost), 2) AS store_cost_per_order,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm,
    ROUND(AVG(contribution_margin_refund_adj), 2) AS cm_refund_adj_22pct
FROM orders_clean WHERE is_since_launch GROUP BY 1 ORDER BY 1
''').fetchdf()
"""))

cells.append(nbf.v4.new_markdown_cell("### City × Experiment Group Night Unit Economics"))
cells.append(nbf.v4.new_code_cell("""con.execute('''
SELECT
    city, experiment_group, COUNT(*) AS orders,
    ROUND(AVG(delivery_fee), 2) AS fee,
    ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order
FROM orders_clean WHERE is_since_launch AND is_night
GROUP BY 1, 2 ORDER BY 1, 2
''').fetchdf()
"""))

cells.append(nbf.v4.new_markdown_cell("## M3 · The 12 Business Questions (Exact SQL Answers)"))
cells.append(nbf.v4.new_code_cell("""pd.set_option('display.max_colwidth', 120)
pd.read_csv(os.path.join(ROOT, 'outputs', 'answer_table.csv'))
"""))

cells.append(nbf.v4.new_markdown_cell("## M4 · Free-Delivery Experiment Readout & Novelty Effect"))
cells.append(nbf.v4.new_code_cell("""wk_lift = pd.read_csv(os.path.join(ROOT, 'outputs', 'weekly_experiment_lift.csv'))
wk_lift[['week_num','week_start','free_delivery','control','lift_pct','lift_ci_low_pct','lift_ci_high_pct','p_value']]
"""))

cells.append(nbf.v4.new_code_cell("""# Confirm covariate-adjusted OLS (tenure imbalance check)
reg_df = con.execute('''
    WITH pre AS (SELECT customer_id, COUNT(*) AS pre_orders FROM orders_clean WHERE NOT is_since_launch GROUP BY 1),
    pn AS (SELECT customer_id, COUNT(*) AS night_orders FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1)
    SELECT (e.experiment_group = 'free_delivery')::INT AS treat, c.city,
           DATEDIFF('day', c.signup_date, DATE '2026-09-28') AS tenure_days,
           COALESCE(p.pre_orders, 0) AS pre_orders,
           COALESCE(pn.night_orders, 0) AS night_orders
    FROM raw.experiment_assignment e
    JOIN raw.customers c ON e.customer_id = c.customer_id
    LEFT JOIN pre p ON e.customer_id = p.customer_id
    LEFT JOIN pn ON e.customer_id = pn.customer_id
''').fetchdf()
X = sm.add_constant(pd.get_dummies(reg_df[['treat','tenure_days','pre_orders','city']], drop_first=True, dtype=float))
ols = sm.OLS(reg_df['night_orders'].astype(float), X).fit(cov_type='HC3')
print(f"HC3 Adjusted Treatment Effect: {ols.params['treat']:.6f} (SE={ols.bse['treat']:.6f}, p={ols.pvalues['treat']:.2e})")
"""))

cells.append(nbf.v4.new_markdown_cell("## Bonus · Elasticity-Adjusted Scenarios & 4-Week Forecast"))
cells.append(nbf.v4.new_code_cell("""pd.read_csv(os.path.join(ROOT, 'outputs', 'smart_scenarios.csv'))"""))
cells.append(nbf.v4.new_code_cell("""with open(os.path.join(ROOT, 'outputs', 'analysis_results.json')) as f:
    res = json.load(f)
print('Day-Order Habit DiD (obs):', res['bonus_day_habit']['did_orders_obs'])
print('Day-Order Habit DiD (causal ITT):', res['bonus_day_habit']['did_orders_causal_itt'])
print('4-Week Forecast Summary:', {k: res['bonus_forecast'][k] for k in ['forecast_4w_total_orders','forecast_4w_avg_daily','backtest_weeks_15_16']})
con.close()
"""))

nb.cells = cells
nb_path = os.path.join(NB_DIR, "zippto_night_owl_analysis.ipynb")
with open(nb_path, "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print("Saved notebook:", nb_path)

"""Supplemental deep checks for CFO memo, M4 robustness, and scenario modeling."""
import os, json
import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

BASE = r"D:\acciojob_assignment"
DB = os.path.join(BASE, "data", "processed", "zippto.duckdb")
OUT = os.path.join(BASE, "outputs")
con = duckdb.connect(DB, read_only=True)

# 1. City x Experiment Group night CM/order & breakeven
city_exp_cm = con.execute("""
    WITH co AS (
        SELECT
            city, experiment_group,
            COUNT(*) AS orders,
            AVG(gmv) AS avg_gmv,
            AVG(delivery_fee) AS avg_fee,
            AVG(net_revenue) AS avg_net_rev,
            AVG(net_revenue - rider_cost - packaging_cost) AS var_cm_per_order,
            AVG(contribution_margin) AS cm_per_order
        FROM orders_clean
        WHERE is_since_launch AND is_night
        GROUP BY 1, 2
    )
    SELECT * FROM co ORDER BY city, experiment_group
""").fetchdf()
print("=== CITY x EXPERIMENT GROUP (NIGHT) ===")
print(city_exp_cm.round(2).to_string(index=False))

# Control-only city-level economics if free delivery ends (scaled to all 42,000 users!)
ctrl_city = con.execute("""
    WITH assigned AS (
        SELECT c.city, e.experiment_group, COUNT(*) AS users
        FROM raw.experiment_assignment e
        JOIN raw.customers c ON e.customer_id = c.customer_id
        GROUP BY 1, 2
    ),
    city_tot_users AS (
        SELECT city, COUNT(*) AS tot_users FROM raw.customers GROUP BY 1
    ),
    ctrl_orders AS (
        SELECT
            city,
            COUNT(*) AS ctrl_orders,
            AVG(gmv) AS avg_gmv,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_fee,
            AVG(net_revenue - rider_cost - packaging_cost) AS var_cm_per_order
        FROM orders_clean
        WHERE is_since_launch AND is_night AND experiment_group = 'control'
        GROUP BY 1
    )
    SELECT
        co.city,
        a.users AS ctrl_users,
        ctu.tot_users,
        co.ctrl_orders,
        ROUND(co.ctrl_orders * (ctu.tot_users::DOUBLE / a.users), 0) AS proj_orders_no_waiver,
        ROUND(co.ctrl_orders * (ctu.tot_users::DOUBLE / a.users) / (4.0 * 56.0), 2) AS proj_ord_per_store_night_4st,
        ROUND(co.var_cm_per_order, 2) AS var_cm_per_order,
        ROUND(2300.0 / co.var_cm_per_order, 1) AS breakeven_ord_per_sn,
        ROUND((co.ctrl_orders * (ctu.tot_users::DOUBLE / a.users)) * co.var_cm_per_order - 4*56*2300, 0) AS proj_cm_4st_8w,
        ROUND((co.ctrl_orders * (ctu.tot_users::DOUBLE / a.users)) * co.var_cm_per_order - 2*56*2300, 0) AS proj_cm_2st_8w,
        ROUND((co.ctrl_orders * (ctu.tot_users::DOUBLE / a.users)) * co.var_cm_per_order - 1*56*2300, 0) AS proj_cm_1st_8w
    FROM ctrl_orders co
    JOIN assigned a ON co.city = a.city AND a.experiment_group = 'control'
    JOIN city_tot_users ctu ON co.city = ctu.city
    ORDER BY co.city
""").fetchdf()
print("\n=== PROJECTED CITY ECONOMICS AT Rs 25 FEE (CONTROL DEMAND RATE, NO WAIVER) ===")
print(ctrl_city.to_string(index=False))
ctrl_city.to_csv(os.path.join(OUT, "projected_city_no_waiver.csv"), index=False)

# 2. Elasticity-adjusted + consolidation-retention scenario matrix
# Control rate across 42,000 users = 27,305 orders (no waiver)
# Check actual control totals by city
def build_smart_scenario(name, cities, stores_map, retention, use_ctrl_rate=True, extra_fee=0.0):
    tot_ord = 0.0
    tot_var_cm = 0.0
    tot_fixed = 0.0
    for _, r in ctrl_city.iterrows():
        c = r["city"]
        if c not in cities:
            continue
        base_ord = r["proj_orders_no_waiver"] if use_ctrl_rate else con.execute(
            f"SELECT COUNT(*) FROM orders_clean WHERE is_since_launch AND is_night AND city='{c}'"
        ).fetchone()[0]
        base_vcm = r["var_cm_per_order"] + extra_fee if use_ctrl_rate else con.execute(
            f"SELECT AVG(net_revenue - rider_cost - packaging_cost) FROM orders_clean WHERE is_since_launch AND is_night AND city='{c}'"
        ).fetchone()[0]
        n_ord = base_ord * retention
        tot_ord += n_ord
        tot_var_cm += n_ord * base_vcm
        tot_fixed += stores_map[c] * 56 * 2300.0
    tot_cm = tot_var_cm - tot_fixed
    n_stores = sum(stores_map[c] for c in cities)
    return {
        "scenario": name,
        "stores": n_stores,
        "retention_pct": int(retention * 100),
        "orders_8w": round(tot_ord),
        "orders_per_store_night": round(tot_ord / (n_stores * 56), 1),
        "var_cm_per_order": round(tot_var_cm / tot_ord, 2),
        "fixed_cost_per_order": round(tot_fixed / tot_ord, 2),
        "cm_per_order": round(tot_cm / tot_ord, 2),
        "total_cm_8w_inr": round(tot_cm, 0),
        "annualized_cm_lakhs": round((tot_cm / 56.0) * 365.0 / 1e5, 2),
    }

all4 = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
smart_scenarios = [
    build_smart_scenario("Status quo (16 stores, blended fee)", all4, {c:4 for c in all4}, 1.0, use_ctrl_rate=False),
    build_smart_scenario("End free delivery only (16 stores, Rs 25)", all4, {c:4 for c in all4}, 1.0, use_ctrl_rate=True),
    build_smart_scenario("Tiered: BLR/MUM 2 st + GUR/HYD 1 st (6 st, 100% ret)", all4, {"Bengaluru":2,"Mumbai":2,"Gurugram":1,"Hyderabad":1}, 1.0),
    build_smart_scenario("Tiered: BLR/MUM 2 st + GUR/HYD 1 st (6 st, 85% ret)", all4, {"Bengaluru":2,"Mumbai":2,"Gurugram":1,"Hyderabad":1}, 0.85),
    build_smart_scenario("Tiered: BLR/MUM 2 st + GUR/HYD 1 st (6 st, 75% ret)", all4, {"Bengaluru":2,"Mumbai":2,"Gurugram":1,"Hyderabad":1}, 0.75),
    build_smart_scenario("2 stores/city (8 st, Rs 25, 100% ret)", all4, {c:2 for c in all4}, 1.0),
    build_smart_scenario("2 stores/city (8 st, Rs 25, 85% ret)", all4, {c:2 for c in all4}, 0.85),
    build_smart_scenario("BLR+MUM only (4 st, 2/city, Rs 25, 90% ret)", ["Bengaluru","Mumbai"], {"Bengaluru":2,"Mumbai":2}, 0.90),
    build_smart_scenario("Tiered 6 st + Rs 25 + Shutdown night entirely", all4, {c:0 for c in all4}, 1.0) if False else {
        "scenario": "Shut down night entirely (0 stores)", "stores": 0, "retention_pct": 0,
        "orders_8w": 0, "orders_per_store_night": 0.0, "var_cm_per_order": 0.0,
        "fixed_cost_per_order": 0.0, "cm_per_order": 0.0, "total_cm_8w_inr": 0.0, "annualized_cm_lakhs": 0.0
    },
]
smart_df = pd.DataFrame(smart_scenarios)
smart_df.to_csv(os.path.join(OUT, "smart_scenarios.csv"), index=False)
print("\n=== SMART ELASTICITY-ADJUSTED SCENARIOS ===")
print(smart_df.to_string(index=False))

# 3. Covariate-adjusted (OLS with tenure + city + pre_orders) check for experiment
reg_df = con.execute("""
    WITH pre AS (
        SELECT customer_id, COUNT(*) AS pre_orders
        FROM orders_clean WHERE NOT is_since_launch GROUP BY 1
    ),
    post_n AS (
        SELECT customer_id, COUNT(*) AS night_orders
        FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1
    )
    SELECT
        e.customer_id,
        (e.experiment_group = 'free_delivery')::INT AS treat,
        c.city,
        DATEDIFF('day', c.signup_date, DATE '2026-09-28') AS tenure_days,
        COALESCE(p.pre_orders, 0) AS pre_orders,
        COALESCE(pn.night_orders, 0) AS night_orders
    FROM raw.experiment_assignment e
    JOIN raw.customers c ON e.customer_id = c.customer_id
    LEFT JOIN pre p ON e.customer_id = p.customer_id
    LEFT JOIN post_n pn ON e.customer_id = pn.customer_id
""").fetchdf()
X = pd.get_dummies(reg_df[["treat", "tenure_days", "pre_orders", "city"]], drop_first=True, dtype=float)
X = sm.add_constant(X)
ols = sm.OLS(reg_df["night_orders"].astype(float), X).fit(cov_type="HC3")
print("\n=== COVARIATE-ADJUSTED EXPERIMENT CHECK (HC3 robust SE) ===")
print(f"Treat coef (unadj ~0.096577): {ols.params['treat']:.6f}, SE={ols.bse['treat']:.6f}, p={ols.pvalues['treat']:.3e}, 95% CI=[{ols.conf_int().loc['treat',0]:.6f}, {ols.conf_int().loc['treat',1]:.6f}]")
print(f"Tenure coef: {ols.params['tenure_days']:.6f}, p={ols.pvalues['tenure_days']:.4f}")
print(f"Pre-orders coef: {ols.params['pre_orders']:.6f}, p={ols.pvalues['pre_orders']:.4f}")

# 4. Separate trend lines for Control vs Free Delivery (weekly orders/user!)
wk_grp = con.execute("""
    WITH u AS (SELECT experiment_group, COUNT(*) AS n_users FROM raw.experiment_assignment GROUP BY 1)
    SELECT o.week_num, o.experiment_group, COUNT(*) AS orders,
           COUNT(*)::DOUBLE / u.n_users AS orders_per_user
    FROM orders_clean o JOIN u ON o.experiment_group = u.experiment_group
    WHERE o.is_since_launch AND o.is_night
    GROUP BY 1, 2, u.n_users
    ORDER BY 2, 1
""").fetchdf()
print("\n=== WEEKLY SLOPE BY EXPERIMENT GROUP ===")
for grp in ["control", "free_delivery"]:
    s = wk_grp[wk_grp.experiment_group == grp]
    sl, ic, r, p, se = stats.linregress(s["week_num"], s["orders_per_user"])
    print(f"{grp:14s}: slope={sl:+.5f} orders/user/wk, p={p:.4f}, R2={r**2:.3f}, wk9={s.iloc[0]['orders_per_user']:.4f}, wk16={s.iloc[-1]['orders_per_user']:.4f}")

# 5. Control-only daily forecast check
ctrl_daily = con.execute("""
    SELECT order_date_ist, EXTRACT(DOW FROM order_date_ist)::INT AS dow,
           COUNT(*) AS orders
    FROM orders_clean
    WHERE is_since_launch AND is_night AND experiment_group = 'control'
    GROUP BY 1, 2 ORDER BY 1
""").fetchdf()
ctrl_daily["t"] = np.arange(len(ctrl_daily))
Xc = pd.DataFrame({"const": 1.0, "t": ctrl_daily["t"].astype(float)})
for d in range(1, 7): Xc[f"dow_{d}"] = (ctrl_daily["dow"] == d).astype(float)
mc = sm.OLS(ctrl_daily["orders"], Xc).fit()
print(f"\nControl-only daily trend: slope={mc.params['t']:+.4f} orders/day (p={mc.pvalues['t']:.4f}), avg={ctrl_daily['orders'].mean():.1f}/day")

# 6. Check dedup order sensitivity (dedup first vs filter is_test first)
test_first_dup_removed = con.execute("""
    WITH non_test AS (SELECT * FROM raw_standardized WHERE is_test = FALSE)
    SELECT (SELECT COUNT(*) FROM non_test) - (SELECT COUNT(DISTINCT order_id) FROM non_test)
""").fetchone()[0]
print(f"\nSensitivity: dup removed if is_test filtered FIRST = {test_first_dup_removed} (vs 3,702 dedup-all-first; diff = {3702 - test_first_dup_removed} test dup pairs)")

# Save key supplemental stats into JSON
supp = {
    "ols_treat_adj": {
        "coef": round(float(ols.params["treat"]), 6),
        "se": round(float(ols.bse["treat"]), 6),
        "p_value": float(ols.pvalues["treat"]),
        "ci_low": round(float(ols.conf_int().loc["treat", 0]), 6),
        "ci_high": round(float(ols.conf_int().loc["treat", 1]), 6),
    },
    "ctrl_daily_trend": {
        "slope_per_day": round(float(mc.params["t"]), 4),
        "p_value": round(float(mc.pvalues["t"]), 4),
        "avg_daily_orders": round(float(ctrl_daily["orders"].mean()), 1),
    },
    "city_exp_cm": city_exp_cm.round(2).to_dict(orient="records"),
    "proj_city_no_waiver": ctrl_city.to_dict(orient="records"),
    "smart_scenarios": smart_scenarios,
    "test_first_dup_removed": int(test_first_dup_removed),
}
with open(os.path.join(OUT, "supplemental_results.json"), "w", encoding="utf-8") as f:
    json.dump(supp, f, indent=2, default=str)

# Also update naive/control-only weekly orders check in CSV
wk_grp.to_csv(os.path.join(OUT, "weekly_orders_by_group.csv"), index=False)

# Store-level performance
store_perf = con.execute("""
    SELECT
        store_id, city, COUNT(*) AS night_orders,
        ROUND(COUNT(*)::DOUBLE / 56.0, 2) AS orders_per_night,
        ROUND(AVG(gmv), 2) AS aov,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
        ROUND(SUM(contribution_margin), 0) AS total_cm,
        ROUND(AVG(contribution_margin), 2) AS cm_per_order
    FROM orders_clean
    WHERE is_since_launch AND is_night
    GROUP BY 1, 2
    ORDER BY city, store_id
""").fetchdf()
print("\n=== STORE-LEVEL NIGHT PERFORMANCE (16 STORES) ===")
print(store_perf.to_string(index=False))
store_perf.to_csv(os.path.join(OUT, "store_night_performance.csv"), index=False)

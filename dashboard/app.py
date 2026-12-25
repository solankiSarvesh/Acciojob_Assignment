"""Zippto Night Owl Analytics Dashboard — Interactive Streamlit App (M5 + Bonus)."""
import os
import json
import re
import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Resolve paths relative to this script so it works anywhere (including Streamlit Cloud!)
APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(APP_DIR)
PROC_DIR = os.path.join(ROOT_DIR, "data", "processed")
OUT_DIR = os.path.join(ROOT_DIR, "outputs")
DB_PATH = os.path.join(PROC_DIR, "zippto.duckdb")

NAVY = "#1B2A4A"
BLUE = "#2563EB"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
SLATE = "#64748B"

# Subtle executive styling
st.markdown("""
<style>
    .block-container { padding-top: 1.2rem; padding-bottom: 1.5rem; }
    .metric-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 12px 14px;
        text-align: left;
    }
    .metric-label { font-size: 0.78rem; color: #64748B; font-weight: 600; text-transform: uppercase; letter-spacing: 0.03em; }
    .metric-value { font-size: 1.48rem; color: #1B2A4A; font-weight: 700; margin-top: 2px; }
    .metric-sub { font-size: 0.75rem; color: #475569; margin-top: 2px; }
    .verdict-banner {
        background: linear-gradient(90deg, #1B2A4A 0%, #2563EB 100%);
        color: white; padding: 14px 20px; border-radius: 10px; margin-bottom: 1rem;
    }
    .verdict-banner h3 { margin: 0; color: white; font-size: 1.15rem; }
    .verdict-banner p { margin: 4px 0 0 0; color: #E2E8F0; font-size: 0.88rem; }
    div[data-testid="stTabs"] button { font-weight: 600; }
</style>
""", unsafe_allow_html=True)

@st.cache_data(show_spinner=False)
def load_data():
    orders = pd.read_parquet(os.path.join(PROC_DIR, "orders_clean.parquet"))
    spine = pd.read_parquet(os.path.join(PROC_DIR, "store_night_spine.parquet"))
    # DuckDB exports numeric literals (7.0, 2300.0) as Decimal; cast to float64 for pandas arithmetic
    for col in [
        "gmv", "discount", "delivery_fee", "delivered_minutes", "refund_amount",
        "rider_cost", "packaging_cost", "net_gmv", "net_revenue",
        "allocated_night_store_cost", "contribution_margin",
        "contribution_margin_refund_adj", "contribution_margin_full_refund_loss",
    ]:
        if col in orders.columns:
            orders[col] = pd.to_numeric(orders[col], errors="coerce").astype("float64")
    if "store_night_fixed_cost" in spine.columns:
        spine["store_night_fixed_cost"] = pd.to_numeric(spine["store_night_fixed_cost"], errors="coerce").astype("float64")
    exp_df = pd.read_parquet(os.path.join(PROC_DIR, "experiment_assignment.parquet"))
    answers = pd.read_csv(os.path.join(OUT_DIR, "answer_table.csv"))
    with open(os.path.join(OUT_DIR, "analysis_results.json"), "r") as f:
        res = json.load(f)
    with open(os.path.join(OUT_DIR, "supplemental_results.json"), "r") as f:
        supp = json.load(f)
    fc_hist = pd.read_csv(os.path.join(OUT_DIR, "daily_night_history.csv"))
    fc_fut = pd.read_csv(os.path.join(OUT_DIR, "daily_night_forecast.csv"))
    smart_sc = pd.read_csv(os.path.join(OUT_DIR, "smart_scenarios.csv"))
    city_vars = pd.read_csv(os.path.join(OUT_DIR, "city_variants.csv"))
    return orders, spine, exp_df, answers, res, supp, fc_hist, fc_fut, smart_sc, city_vars

orders, spine, exp_df, answers_df, res, supp, fc_hist, fc_fut, smart_sc, city_vars = load_data()

# Make sure date columns are date-typed cleanly
orders["order_date_ist"] = pd.to_datetime(orders["order_date_ist"]).dt.date
spine["order_date_ist"] = pd.to_datetime(spine["order_date_ist"]).dt.date

# ----------------------------------------------------------------------------
# SIDEBAR FILTERS (M5: City, Hour Band, Week, Experiment Group)
# ----------------------------------------------------------------------------
st.sidebar.markdown("## 🦉 Zippto Night Owl")
st.sidebar.caption("16-week data · Launch: 28 Sep 2026 (Wk 9) · IST")

since_launch_only = st.sidebar.toggle("Since launch only (Wks 9–16)", value=True)
min_wk, max_wk = (9, 16) if since_launch_only else (1, 16)
wk_range = st.sidebar.slider("Week range", min_value=1, max_value=16, value=(min_wk, max_wk))

all_cities = sorted(orders["city"].unique().tolist())
sel_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)

all_bands = ["00-04 Night", "06-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late Eve"]
sel_bands = st.sidebar.multiselect("Hour band (IST)", all_bands, default=all_bands)

all_groups = ["free_delivery", "control"]
sel_groups = st.sidebar.multiselect("Experiment group", all_groups, default=all_groups)

include_fixed = st.sidebar.checkbox("Include ₹2,300/store-night fixed cost", value=True,
                                    help="Applies full store-night fixed cost for selected cities & launch weeks when '00-04 Night' is selected.")

st.sidebar.divider()
st.sidebar.markdown("**Core Definitions**")
st.sidebar.caption(
    "- **Night**: 00:00–04:00 IST (`promised`: 15m)\n"
    "- **Day**: 06:00–24:00 IST (`promised`: 10m)\n"
    "- **Net GMV**: GMV − linked refund\n"
    "- **Net Rev**: 22% × (GMV − discount) + fee\n"
    "- **CM**: Net Rev − Rider − Pkg (₹7) − Night Store (₹2,300/sn)"
)

# Apply filters
mask = (
    orders["week_num"].between(wk_range[0], wk_range[1])
    & orders["city"].isin(sel_cities)
    & orders["hour_band"].isin(sel_bands)
    & orders["experiment_group"].isin(sel_groups)
)
f_df = orders.loc[mask].copy()

# Compute exact fixed store cost for filtered slice (including 0-order store-nights!)
night_selected = "00-04 Night" in sel_bands
sel_night_dates = sorted(orders.loc[
    orders["is_since_launch"] & orders["week_num"].between(wk_range[0], wk_range[1]),
    "order_date_ist"
].unique())
f_spine = spine[(spine["city"].isin(sel_cities)) & (spine["order_date_ist"].isin(sel_night_dates))]
# When filtering to a single experiment group, allocate store fixed cost proportionally to order share in that store-night
if include_fixed and night_selected and len(f_spine) > 0:
    if set(sel_groups) == set(all_groups):
        total_fixed_store_cost = float(f_spine["store_night_fixed_cost"].sum())
    else:
        total_fixed_store_cost = float(f_df["allocated_night_store_cost"].sum())
else:
    total_fixed_store_cost = 0.0

def kpi_card(label, value, sub=""):
    st.markdown(
        f'<div class="metric-card"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div>'
        f'<div class="metric-sub">{sub}</div></div>',
        unsafe_allow_html=True,
    )

# Header Banner
st.markdown("""
<div class="verdict-banner">
    <h3>Recommendation: FIX & KEEP — End Free Delivery, Consolidate 16 → 6 Night Stores, Keep 00:00–04:00 IST</h3>
    <p>Night orders are margin-negative today (-₹21.52/order, -₹6.32L/8w) solely due to thin fixed-cost absorption (32.8 vs 47.2 breakeven orders/store-night). Free delivery's +36.6% launch lift collapsed to -0.03% by Week 16. Tiered consolidation + ₹25 fee turns -₹41L/yr into +₹43L/yr (at 85% retention).</p>
</div>
""", unsafe_allow_html=True)

if len(f_df) == 0:
    st.warning("No orders match the current filters. Please broaden your selection in the sidebar.")
    st.stop()

# Tabs
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Overview & Drill-Down",
    "💰 Unit Economics",
    "🧪 Experiment & Novelty",
    "🔮 Scenarios & Forecast",
    "📋 12 Questions & Data Quality",
    "💬 Ask the Data (Bonus)",
])

# ============================================================================
# TAB 1: OVERVIEW & DRILL-DOWN
# ============================================================================
with tab1:
    n_ord = len(f_df)
    gross_gmv = float(f_df["gmv"].sum())
    refund_gmv = float(f_df["refund_amount"].sum())
    net_gmv = float(f_df["net_gmv"].sum())
    aov = gross_gmv / n_ord
    net_rev_sum = float(f_df["net_revenue"].sum())
    rider_sum = float(f_df["rider_cost"].sum())
    pkg_sum = float(f_df["packaging_cost"].sum())
    var_cm_total = net_rev_sum - rider_sum - pkg_sum
    total_cm = var_cm_total - total_fixed_store_cost
    cm_per_ord = total_cm / n_ord
    on_time_pct = 100.0 * float(f_df["is_on_time"].mean())
    refund_rate = 100.0 * refund_gmv / gross_gmv if gross_gmv else 0.0
    cust_counts = f_df.groupby("customer_id").size()
    repeat_rate = 100.0 * float((cust_counts >= 2).mean()) if len(cust_counts) else 0.0

    c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
    with c1: kpi_card("Orders", f"{n_ord:,}", f"{cust_counts.size:,} unique users")
    with c2: kpi_card("Net GMV", f"₹{net_gmv/1e6:.2f}M", f"Gross ₹{gross_gmv/1e6:.2f}M")
    with c3: kpi_card("AOV (GMV)", f"₹{aov:,.0f}", f"Disc avg ₹{f_df['discount'].mean():.1f}")
    with c4: kpi_card("CM / Order", f"₹{cm_per_ord:+,.2f}", f"Var CM ₹{var_cm_total/n_ord:+,.2f}")
    with c5: kpi_card("Repeat Rate", f"{repeat_rate:.1f}%", f"{int((cust_counts>=2).sum()):,} ≥2 orders")
    with c6: kpi_card("On-Time %", f"{on_time_pct:.1f}%", f"Avg {f_df['delivered_minutes'].mean():.1f} min")
    with c7: kpi_card("Refund Rate", f"{refund_rate:.2f}%", f"₹{refund_gmv/1e5:.2f}L refunded")

    st.markdown("")
    col_l, col_r = st.columns([1.45, 1])
    with col_l:
        wk_agg = f_df.groupby(["week_num", "period"], as_index=False).agg(
            orders=("order_id", "count"),
            net_gmv=("net_gmv", "sum"),
            cm=("contribution_margin", "sum"),
        )
        fig_wk = px.bar(
            wk_agg, x="week_num", y="orders", color="period",
            color_discrete_map={"Day": "#94A3B8", "Night": NAVY},
            title="Delivered Orders by Week (Day vs. Night)",
            labels={"week_num": "Week (9 = Launch Sep 28)", "orders": "Orders", "period": "Period"},
        )
        if wk_range[0] <= 8 <= wk_range[1]:
            fig_wk.add_vline(x=8.5, line_dash="dash", line_color=RED, annotation_text="Night Launch")
        fig_wk.update_layout(height=360, legend_title_text="", margin=dict(t=45, b=35, l=40, r=20))
        st.plotly_chart(fig_wk, width="stretch")

    with col_r:
        city_agg = f_df.groupby(["city", "period"], as_index=False).agg(
            orders=("order_id", "count"),
            net_gmv=("net_gmv", "sum"),
            cm=("contribution_margin", "sum"),
        )
        city_agg["cm_per_ord"] = city_agg["cm"] / city_agg["orders"]
        fig_city = px.bar(
            city_agg, x="city", y="net_gmv", color="period", barmode="stack",
            color_discrete_map={"Day": "#CBD5E1", "Night": TEAL},
            title="Net GMV by City (₹)",
            labels={"city": "City", "net_gmv": "Net GMV (₹)", "period": "Period"},
        )
        fig_city.update_layout(height=360, legend_title_text="", margin=dict(t=45, b=35, l=40, r=20))
        st.plotly_chart(fig_city, width="stretch")

    # Interactive Drill-down: City -> Store -> Period
    st.markdown("### 🔎 Drill-Down Explorer")
    dd_level = st.radio("Group by:", ["City", "City × Period", "Store (Night-enabled & Day-only)", "Hour (IST)", "Week"], horizontal=True)
    grp_cols = {
        "City": ["city"],
        "City × Period": ["city", "period"],
        "Store (Night-enabled & Day-only)": ["city", "store_id", "store_night_enabled"],
        "Hour (IST)": ["order_hour_ist", "period"],
        "Week": ["week_num", "period"],
    }[dd_level]

    dd_df = f_df.groupby(grp_cols, as_index=False).agg(
        orders=("order_id", "count"),
        users=("customer_id", "nunique"),
        gross_gmv=("gmv", "sum"),
        refunded_gmv=("refund_amount", "sum"),
        net_gmv=("net_gmv", "sum"),
        avg_gmv=("gmv", "mean"),
        avg_fee=("delivery_fee", "mean"),
        avg_net_rev=("net_revenue", "mean"),
        var_cm_sum=("net_revenue", "sum"),
        rider_sum=("rider_cost", "sum"),
        pkg_sum=("packaging_cost", "sum"),
        cm_sum=("contribution_margin", "sum"),
        on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
        avg_del_min=("delivered_minutes", "mean"),
    )
    dd_df["var_cm_per_order"] = (dd_df["var_cm_sum"] - dd_df["rider_sum"] - dd_df["pkg_sum"]) / dd_df["orders"]
    dd_df["cm_per_order"] = dd_df["cm_sum"] / dd_df["orders"] if include_fixed else dd_df["var_cm_per_order"]
    dd_df["refund_rate_pct"] = 100.0 * dd_df["refunded_gmv"] / dd_df["gross_gmv"]
    dd_df["orders_per_user"] = dd_df["orders"] / dd_df["users"]
    disp_cols = grp_cols + [
        "orders", "users", "orders_per_user", "net_gmv", "avg_gmv", "avg_fee",
        "var_cm_per_order", "cm_per_order", "cm_sum", "on_time_pct", "avg_del_min", "refund_rate_pct"
    ]
    st.dataframe(
        dd_df[disp_cols].round(2).rename(columns={
            "avg_gmv": "aov_gmv", "cm_sum": "total_cm", "orders_per_user": "ord/user",
            "var_cm_per_order": "var_cm/ord", "cm_per_order": "cm/ord", "avg_del_min": "avg_min"
        }),
        width="stretch", hide_index=True,
    )

# ============================================================================
# TAB 2: UNIT ECONOMICS
# ============================================================================
with tab2:
    st.markdown("### Contribution Margin Waterfall (Dynamic to Filters)")
    ue_l, ue_r = st.columns([1.2, 1])

    with ue_l:
        avg_gm = float((0.22 * (f_df["gmv"] - f_df["discount"])).mean())
        avg_fee = float(f_df["delivery_fee"].mean())
        avg_nr = avg_gm + avg_fee
        avg_rider = float(f_df["rider_cost"].mean())
        avg_pkg = float(f_df["packaging_cost"].mean())
        avg_vcm = avg_nr - avg_rider - avg_pkg
        avg_sc = total_fixed_store_cost / len(f_df)
        avg_cm = avg_vcm - avg_sc

        fig_wf = go.Figure(go.Waterfall(
            name="CM Build-up",
            orientation="v",
            measure=["relative", "relative", "total", "relative", "relative", "total", "relative", "total"],
            x=["Goods GM (22%)", "Delivery Fee", "Net Revenue", "Rider Cost", "Packaging", "Variable CM", "Night Store Fixed", "Total CM"],
            y=[avg_gm, avg_fee, 0, -avg_rider, -avg_pkg, 0, -avg_sc, 0],
            text=[f"+₹{avg_gm:.2f}", f"+₹{avg_fee:.2f}", f"₹{avg_nr:.2f}",
                  f"-₹{avg_rider:.2f}", f"-₹{avg_pkg:.2f}", f"₹{avg_vcm:.2f}",
                  f"-₹{avg_sc:.2f}", f"₹{avg_cm:+.2f}"],
            textposition="outside",
            increasing={"marker": {"color": TEAL}},
            decreasing={"marker": {"color": RED}},
            totals={"marker": {"color": BLUE if avg_cm >= 0 else NAVY}},
        ))
        fig_wf.update_layout(height=400, title="Per-Order Unit Economics Bridge (₹)", yaxis_title="₹ / Order", margin=dict(t=45, b=40))
        st.plotly_chart(fig_wf, width="stretch")

    with ue_r:
        hb_agg = f_df.groupby("hour_band", as_index=False).agg(
            orders=("order_id", "count"),
            var_cm=("net_revenue", "sum"),
            rider=("rider_cost", "sum"),
            pkg=("packaging_cost", "sum"),
            cm=("contribution_margin", "sum"),
            on_time=("is_on_time", lambda s: 100.0 * s.mean()),
        )
        hb_agg["cm_per_order"] = hb_agg["cm"] / hb_agg["orders"] if include_fixed else (hb_agg["var_cm"] - hb_agg["rider"] - hb_agg["pkg"]) / hb_agg["orders"]
        fig_hb = px.bar(
            hb_agg, x="hour_band", y="cm_per_order", color=hb_agg["cm_per_order"] >= 0,
            color_discrete_map={True: TEAL, False: RED},
            text=hb_agg["cm_per_order"].map(lambda v: f"₹{v:+.1f}"),
            title="CM per Order by Hour Band (₹)",
            labels={"hour_band": "Hour Band (IST)", "cm_per_order": "CM / Order (₹)"},
        )
        fig_hb.update_traces(textposition="outside")
        fig_hb.update_layout(height=400, showlegend=False, margin=dict(t=45, b=40))
        fig_hb.add_hline(y=0, line_color=NAVY)
        st.plotly_chart(fig_hb, width="stretch")

    # Heatmap: City x Hour Band CM/order
    hm_df = f_df.groupby(["city", "hour_band"], as_index=False).agg(
        orders=("order_id", "count"),
        cm=("contribution_margin", "sum"),
    )
    hm_df["cm_per_order"] = (hm_df["cm"] / hm_df["orders"]).round(1)
    piv = hm_df.pivot(index="city", columns="hour_band", values="cm_per_order")
    fig_hm = px.imshow(
        piv, text_auto=True, color_continuous_scale="RdYlGn", color_continuous_midpoint=0,
        title="City × Hour Band Heatmap: Contribution Margin per Order (₹)",
        aspect="auto",
    )
    fig_hm.update_layout(height=280, margin=dict(t=45, b=30))
    st.plotly_chart(fig_hm, width="stretch")

    # Refund sensitivity & Night breakeven table
    st.markdown("#### Refund Sensitivity & Store-Night Breakeven (Post-Launch Fixed Reference)")
    s_l, s_r = st.columns(2)
    with s_l:
        ue_p = pd.DataFrame(res["unit_economics"]["period"])
        st.dataframe(
            ue_p[["period", "orders", "avg_gmv", "avg_net_revenue", "var_cm_per_order", "avg_store_cost", "cm_per_order", "cm_refund_adj_per_order", "cm_full_refund_loss_per_order"]].rename(columns={
                "avg_gmv": "AOV", "avg_net_revenue": "Net Rev", "var_cm_per_order": "Var CM",
                "avg_store_cost": "Store Cost", "cm_per_order": "CM (Cost Sheet)",
                "cm_refund_adj_per_order": "CM (22% Ref Adj)", "cm_full_refund_loss_per_order": "CM (100% Ref Loss)"
            }),
            width="stretch", hide_index=True,
        )
    with s_r:
        be_df = pd.DataFrame(res["unit_economics"]["breakeven_by_city"])
        st.dataframe(
            be_df[["city", "night_orders", "orders_per_store_night", "breakeven_orders_per_store_night", "cm_per_order", "total_cm"]].rename(columns={
                "orders_per_store_night": "Actual Ord/SN", "breakeven_orders_per_store_night": "Breakeven Ord/SN",
                "cm_per_order": "CM/Ord (₹)", "total_cm": "Total CM 8w (₹)"
            }),
            width="stretch", hide_index=True,
        )

    st.info(
        "**Key Operations Insight:** Night on-time % looks higher than Day (**80.31%** vs **66.58%**) only because Night has a **15-minute promised SLA** vs **10 minutes during Day**. "
        "Actual average delivery time is **3.39 min slower at night** (12.51 vs 9.12 min)."
    )

# ============================================================================
# TAB 3: EXPERIMENT & NOVELTY
# ============================================================================
with tab3:
    exp = res["experiment"]
    st.markdown("### Free Delivery vs. Control A/B Test Readout (n = 42,000 Assigned Users)")
    e1, e2, e3, e4 = st.columns(4)
    with e1: kpi_card("Orders / User Lift", "+14.85%", "0.7467 vs 0.6501 (p=1.7e-10)")
    with e2: kpi_card("Bootstrap 95% CI", "[+10.3%, +19.9%]", "2,000 resamples · MWU p=0.016")
    with e3: kpi_card("Var CM / User Impact", "-₹12.48 (-31%)", "₹27.82 vs ₹40.30 (p=5.5e-48)")
    with e4: kpi_card("Novelty Decay (Wk 9→16)", "+36.6% → -0.03%", "Slope -4.26 pp/wk (R²=0.81)")

    st.markdown("")
    col_n1, col_n2 = st.columns(2)
    wk_lift = pd.DataFrame(exp["weekly_lift"])
    wkg = pd.read_csv(os.path.join(OUT_DIR, "weekly_orders_by_group.csv"))
    with col_n1:
        fig_traj = px.line(
            wkg, x="week_num", y="orders_per_user", color="experiment_group", markers=True,
            color_discrete_map={"free_delivery": BLUE, "control": NAVY},
            title="Weekly Night Orders per Assigned User",
            labels={"week_num": "Week", "orders_per_user": "Orders / Assigned User", "experiment_group": "Group"},
        )
        fig_traj.update_layout(height=360, margin=dict(t=45, b=35))
        st.plotly_chart(fig_traj, width="stretch")

    with col_n2:
        fig_lift = go.Figure()
        fig_lift.add_trace(go.Scatter(
            x=wk_lift["week_num"], y=wk_lift["lift_pct"],
            error_y=dict(
                type="data", symmetric=False,
                array=wk_lift["lift_ci_high_pct"] - wk_lift["lift_pct"],
                arrayminus=wk_lift["lift_pct"] - wk_lift["lift_ci_low_pct"],
            ),
            mode="lines+markers", name="Weekly % Lift (95% CI)", line=dict(color=BLUE, width=2.5), marker=dict(size=8),
        ))
        sl = exp["novelty_trend"]["slope_pct_pt_per_week"]
        ic = exp["novelty_trend"]["intercept_pct"]
        fig_lift.add_trace(go.Scatter(
            x=wk_lift["week_num"], y=ic + sl * (wk_lift["week_num"] - 8),
            mode="lines", name=f"Linear Trend ({sl:.2f} pp/wk)", line=dict(color=AMBER, dash="dot", width=2),
        ))
        fig_lift.add_hline(y=0, line_dash="dash", line_color=RED)
        fig_lift.update_layout(height=360, title="Novelty Effect Collapse (% Lift with 95% CI)",
                               xaxis_title="Week", yaxis_title="% Lift vs Control", margin=dict(t=45, b=35))
        st.plotly_chart(fig_lift, width="stretch")

    c_m1, c_m2 = st.columns([1.3, 1])
    with c_m1:
        st.markdown("#### Primary & Secondary Metrics (ITT, All 42,000 Users)")
        itt_df = pd.DataFrame(exp["itt_metrics"])
        itt_df["95% CI"] = itt_df.apply(lambda r: f"[{r['ci_95_low']:.4f}, {r['ci_95_high']:.4f}]", axis=1)
        itt_df["p_value"] = itt_df["p_value"].map(lambda p: f"{p:.2e}" if p < 0.001 else f"{p:.4f}")
        st.dataframe(
            itt_df[["metric", "free_delivery", "control", "diff", "lift_pct", "95% CI", "p_value", "significant_05"]],
            width="stretch", hide_index=True,
        )
    with c_m2:
        st.markdown("#### City Heterogeneity (% Lift in Orders/User)")
        ch = pd.DataFrame(exp["city_heterogeneity"])
        fig_ch = px.bar(
            ch, x="city", y="lift_pct", color="significant_05",
            color_discrete_map={True: BLUE, False: "#94A3B8"},
            text=ch["lift_pct"].map(lambda v: f"{v:+.1f}%"),
            labels={"lift_pct": "% Lift", "city": "City"},
        )
        fig_ch.update_traces(textposition="outside")
        fig_ch.update_layout(height=310, margin=dict(t=15, b=25), showlegend=False)
        st.plotly_chart(fig_ch, width="stretch")

    with st.expander("🔍 Randomization, SRM, Balance Checks & Robustness (OLS Tenure Adjustment)"):
        srm = exp["srm"]
        st.write(f"**SRM Check**: `free_delivery = {srm['n_free_delivery']:,}` ({srm['share_free_delivery_pct']:.2f}%) vs `control = {srm['n_control']:,}` — χ² = `{srm['chi2']}`, p = `{srm['p_value']}` (**PASS**)")
        st.write(f"**City Balance**: χ² = `{exp['city_balance']['chi2']}`, p = `{exp['city_balance']['p_value']}` (**PASS**)")
        bal = pd.DataFrame(exp["balance_checks"])
        st.dataframe(bal[["metric", "free_delivery", "control", "diff", "p_value", "significant_05"]], width="stretch", hide_index=True)
        adj = supp["ols_treat_adj"]
        st.write(
            f"**Tenure Imbalance Check**: Tenure differed by -2.95 days (p = 0.0088, borderline across 5 checks). "
            f"OLS regression controlling for tenure + city + pre-launch orders gives **treatment coef = +{adj['coef']:.6f}** (SE={adj['se']:.6f}, p={adj['p_value']:.2e}), "
            f"virtually identical to unadjusted **+0.096577**. No material bias!"
        )
        st.write("**Order-level metrics (Zero contamination: 100% of treatment paid ₹0, 100% of control paid ₹25)**")
        st.dataframe(pd.DataFrame(exp["order_metrics"])[["metric", "free_delivery", "control", "diff", "lift_pct", "p_value", "significant_05"]],
                     width="stretch", hide_index=True)

# ============================================================================
# TAB 4: SCENARIOS & FORECAST
# ============================================================================
with tab4:
    st.markdown("### 🎛️ Interactive Night Profitability Simulator")
    sc_col1, sc_col2, sc_col3, sc_col4 = st.columns(4)
    with sc_col1:
        t1_stores = st.slider("Tier-1 stores/city (BLR, MUM)", 0, 4, 2)
    with sc_col2:
        t2_stores = st.slider("Tier-2 stores/city (GUR, HYD)", 0, 4, 1)
    with sc_col3:
        sim_fee = st.slider("Night delivery fee (₹)", 0, 40, 25, step=5)
    with sc_col4:
        sim_ret = st.slider("Demand retention %", 50, 100, 85, step=5,
                            help="Accounts for longer delivery radius after closing stores or raising fee.")

    cut_late = st.checkbox("Operate 00:00–02:00 AM only (drop 02:00–04:00 AM, ~28.2% fewer orders)")

    # Calculate dynamically from control-rate baseline (no free-delivery waiver distortion)
    proj = pd.DataFrame(supp["proj_city_no_waiver"])
    late_factor = 0.7183 if cut_late else 1.0  # 21077 / 29343 = 0.7183
    sim_rows = []
    for _, r in proj.iterrows():
        c = r["city"]
        st_cnt = t1_stores if c in ("Bengaluru", "Mumbai") else t2_stores
        if st_cnt == 0:
            sim_rows.append({"City": c, "Stores": 0, "Orders (8w)": 0, "Ord/SN": 0.0, "Var CM/Ord": 0.0, "Fixed Cost": 0.0, "CM (8w)": 0.0})
            continue
        ords = r["proj_orders_no_waiver"] * (sim_ret / 100.0) * late_factor
        vcm_ord = r["var_cm_per_order"] + (sim_fee - 25.0)
        fixed = st_cnt * 56 * 2300.0
        tot_cm = ords * vcm_ord - fixed
        sim_rows.append({
            "City": c, "Stores": st_cnt, "Orders (8w)": round(ords),
            "Ord/SN": round(ords / (st_cnt * 56), 1),
            "Var CM/Ord": round(vcm_ord, 2), "Fixed Cost": fixed, "CM (8w)": round(tot_cm, 0),
        })
    sim_df = pd.DataFrame(sim_rows)
    sim_tot_cm = float(sim_df["CM (8w)"].sum())
    sim_tot_ord = int(sim_df["Orders (8w)"].sum())
    sim_ann_l = (sim_tot_cm / 56.0) * 365.0 / 1e5
    sim_stores_tot = int(sim_df["Stores"].sum())

    k1, k2, k3, k4 = st.columns(4)
    with k1: kpi_card("Simulated Night Stores", f"{sim_stores_tot} / 16", f"Saving {(16-sim_stores_tot)*56*2300/1e5:.1f}L / 8w fixed")
    with k2: kpi_card("Simulated Orders (8w)", f"{sim_tot_ord:,}", f"{sim_tot_ord/max(sim_stores_tot*56,1):.1f} ord/store-night")
    with k3: kpi_card("8-Week Night CM", f"₹{sim_tot_cm/1e5:+.2f}L", f"vs Status Quo -₹6.32L")
    with k4: kpi_card("Annualized Swing", f"₹{sim_ann_l + 41.16:+.1f}L / yr", f"Run-rate ₹{sim_ann_l:+.1f}L/yr")

    st.dataframe(sim_df, width="stretch", hide_index=True)

    st.divider()
    st.markdown("### 📈 Bonus: 4-Week Night Demand Forecast (Weeks 17–20)")
    fc_h = fc_hist.copy(); fc_h["order_date_ist"] = pd.to_datetime(fc_h["order_date_ist"])
    fc_f = fc_fut.copy(); fc_f["order_date_ist"] = pd.to_datetime(fc_f["order_date_ist"])

    fig_fc = go.Figure()
    fig_fc.add_trace(go.Scatter(x=fc_h["order_date_ist"], y=fc_h["night_orders"], mode="lines+markers",
                                name="Actual Daily Night Orders", line=dict(color=NAVY, width=1.8)))
    fig_fc.add_trace(go.Scatter(x=fc_h["order_date_ist"], y=fc_h["pred_orders"], mode="lines",
                                name="OLS Fit (Trend + DOW)", line=dict(color=SLATE, dash="dash")))
    fig_fc.add_trace(go.Scatter(x=fc_f["order_date_ist"], y=fc_f["pred_orders"], mode="lines+markers",
                                name="Forecast (Weeks 17–20)", line=dict(color=BLUE, width=2.4)))
    fig_fc.add_trace(go.Scatter(
        x=pd.concat([fc_f["order_date_ist"], fc_f["order_date_ist"][::-1]]),
        y=pd.concat([fc_f["pi_high"], fc_f["pi_low"][::-1]]),
        fill="toself", fillcolor="rgba(37,99,235,0.18)", line=dict(color="rgba(255,255,255,0)"),
        name="95% Prediction Interval",
    ))
    fig_fc.update_layout(height=360, title="Daily Night Orders: Actuals & 28-Day Forecast (Backtest MAPE = 4.61%)",
                         yaxis_title="Night Orders / Day", margin=dict(t=45, b=35))
    st.plotly_chart(fig_fc, width="stretch")
    bf = res["bonus_forecast"]
    st.caption(
        f"**Forecast insight:** Projected 4-week total = **{bf['forecast_4w_total_orders']:,.0f} orders** ({bf['forecast_4w_avg_daily']:.1f}/day, {bf['forecast_4w_avg_orders_per_store_night']:.1f}/store-night across 16 stores). "
        f"Note: the blended downward trend ({bf['trend_orders_per_day']:.3f}/day, p<0.001) is driven by **`free_delivery` novelty decay** (-0.00291 ord/user/wk, p=0.0017), "
        f"while the **control group trend is flat/slightly positive** (+{supp['ctrl_daily_trend']['slope_per_day']:.3f}/day, p={supp['ctrl_daily_trend']['p_value']:.3f})."
    )

# ============================================================================
# TAB 5: 12 QUESTIONS & DATA QUALITY
# ============================================================================
with tab5:
    st.markdown("### ✅ The 12 Business Questions — Answer Table (M3)")
    st.dataframe(answers_df, width="stretch", hide_index=True)

    st.markdown("### 🧹 Data Quality Audit Summary (M1)")
    dq_s = res["data_quality"]["summary"]
    tz_s = res["data_quality"]["tz_shift_impact"]
    rf_s = res["data_quality"]["refund_trap"]
    dq_tbl = pd.DataFrame([
        ["Duplicate order_id across app (IST) & legacy_pos (UTC)", f"{dq_s['dup_order_ids_removed']:,} removed",
         "3,702 duplicate pairs (1,133 exact; 2,569 hidden by city/TZ format mismatch). ROW_NUMBER() keeping `app` row."],
        ["UTC timestamps mixed with IST", f"{dq_s['raw_utc_rows']:,} raw rows",
         f"100% of `legacy_pos` rows end in `Z`. Converted +5:30 to IST; prevented {tz_s['night_day_flipped_post_launch']:,} post-launch night/day misclassifications."],
        ["Non-canonical city spellings", f"{dq_s['city_noncanonical_raw']:,} raw rows",
         "13 variants mapped cleanly to 4 canonical cities (e.g. BLR/Bangalore/bengaluru → Bengaluru; Bombay/mumbai → Mumbai)."],
        ["QA test orders", f"{dq_s['test_rows_after_dedup']:,} removed",
         "All `is_test = TRUE` rows belong to `C_TEST_QA` (917 raw; 17 dup pairs removed earlier → 900 unique)."],
        ["Refund rows as negative GMV (+6h timestamp lag)", f"{dq_s['clean_refunded']:,} unique rows",
         f"Separate `-R` rows stamped exactly +6h after base order. Joined on `base_order_id`; prevented {rf_s['refund_night_day_flipped']:,} night/day flips."],
        ["Cancelled orders", f"{dq_s['clean_cancelled']:,} excluded",
         "Excluded from delivered-order KPIs per brief definitions (delivered orders = 316,981 all 16 weeks)."],
    ], columns=["Issue", "Rows Affected", "Fix & Impact"])
    st.dataframe(dq_tbl, width="stretch", hide_index=True)

    with st.expander("View all 13 raw city spellings mapped to 4 canonical cities"):
        st.dataframe(city_vars, width="stretch", hide_index=True)

def get_duckdb_con():
    """Create lightweight in-memory DuckDB backed by Parquet files (works on Streamlit Cloud without the 94MB .duckdb file)."""
    con = duckdb.connect(":memory:")
    for name in ["orders_clean", "refunds_clean", "store_night_spine"]:
        p = os.path.join(PROC_DIR, f"{name}.parquet").replace("\\", "/")
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{p}');")
    con.execute("CREATE SCHEMA IF NOT EXISTS raw;")
    for name in ["customers", "stores", "riders", "experiment_assignment"]:
        p = os.path.join(PROC_DIR, f"{name}.parquet").replace("\\", "/")
        con.execute(f"CREATE VIEW raw.{name} AS SELECT * FROM read_parquet('{p}');")
    return con

# ============================================================================
# TAB 6: ASK THE DATA (BONUS CHAT!)
# ============================================================================
with tab6:
    st.markdown("### 💬 Ask the Data (Bonus — Safe Read-Only DuckDB SQL Assistant)")
    st.caption("Ask a question in plain English or pick a sample prompt. Every answer runs live SQL over the cleaned Parquet tables via DuckDB and shows the exact query.")

    PRESETS = {
        "Which store had the best night contribution margin?": (
            "SELECT store_id, city, COUNT(*) AS night_orders, ROUND(COUNT(*)/56.0,1) AS ord_per_night, "
            "ROUND(AVG(contribution_margin),2) AS cm_per_order, ROUND(SUM(contribution_margin),2) AS total_cm "
            "FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1,2 ORDER BY total_cm DESC LIMIT 16"
        ),
        "Compare night AOV and margin by promo code": (
            "SELECT COALESCE(promo_code,'NO_PROMO') AS promo, COUNT(*) AS orders, ROUND(AVG(gmv),2) AS aov, "
            "ROUND(AVG(discount),2) AS avg_disc, ROUND(AVG(contribution_margin),2) AS cm_per_order "
            "FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1 ORDER BY orders DESC"
        ),
        "Which hour of the night (0–3 AM) has the highest refund rate?": (
            "SELECT order_hour_ist AS hour_ist, COUNT(*) AS orders, ROUND(100.0*SUM(refund_amount)/SUM(gmv),2) AS refund_rate_pct, "
            "ROUND(100.0*AVG(CASE WHEN is_on_time THEN 1 ELSE 0 END),2) AS on_time_pct "
            "FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1 ORDER BY 1"
        ),
        "Show day-of-week pattern for night orders": (
            "SELECT order_day_name AS day, COUNT(*) AS night_orders, ROUND(COUNT(*)/8.0,1) AS avg_per_night, "
            "ROUND(AVG(gmv),2) AS aov, ROUND(AVG(contribution_margin),2) AS cm_per_order "
            "FROM orders_clean WHERE is_since_launch AND is_night GROUP BY order_dow_ist, 1 ORDER BY order_dow_ist"
        ),
        "Who are the top 10 night customers by total orders?": (
            "SELECT customer_id, city, experiment_group, COUNT(*) AS night_orders, ROUND(SUM(net_gmv),2) AS net_gmv, "
            "ROUND(SUM(contribution_margin),2) AS total_cm FROM orders_clean WHERE is_since_launch AND is_night "
            "GROUP BY 1,2,3 ORDER BY night_orders DESC LIMIT 10"
        ),
    }

    def nl_to_sql(q: str):
        ql = q.lower()
        for k, v in PRESETS.items():
            if ql.strip() == k.lower():
                return v, k
        if "promo" in ql or "discount" in ql or "night15" in ql or "save15" in ql:
            return PRESETS["Compare night AOV and margin by promo code"], "Promo code breakdown (Night, post-launch)"
        if "store" in ql:
            return PRESETS["Which store had the best night contribution margin?"], "Store-level night performance"
        if "day of week" in ql or "weekend" in ql or "friday" in ql or "saturday" in ql:
            return PRESETS["Show day-of-week pattern for night orders"], "Day-of-week pattern (Night)"
        if "refund" in ql:
            return (
                "SELECT city, period, COUNT(*) AS orders, ROUND(100.0*SUM(refund_amount)/SUM(gmv),2) AS refund_rate_pct, "
                "ROUND(SUM(refund_amount),2) AS refunded_gmv FROM orders_clean WHERE is_since_launch "
                "GROUP BY 1,2 ORDER BY period DESC, refund_rate_pct DESC"
            ), "Refund rate by city and period"
        if "top" in ql and ("customer" in ql or "user" in ql):
            return PRESETS["Who are the top 10 night customers by total orders?"], "Top 10 night customers"
        if "on-time" in ql or "on time" in ql or "late" in ql or "sla" in ql or "delivered" in ql:
            return (
                "SELECT city, period, ROUND(100.0*AVG(CASE WHEN is_on_time THEN 1 ELSE 0 END),2) AS on_time_pct, "
                "ROUND(AVG(delivered_minutes),2) AS avg_del_min, ROUND(AVG(promised_minutes),1) AS avg_sla_min "
                "FROM orders_clean WHERE is_since_launch GROUP BY 1,2 ORDER BY period DESC, on_time_pct DESC"
            ), "On-time % and delivery speed by city & period"
        if "experiment" in ql or "control" in ql or "free" in ql:
            return (
                "SELECT experiment_group, COUNT(*) AS night_orders, COUNT(DISTINCT customer_id) AS buyers, "
                "ROUND(AVG(gmv),2) AS aov, ROUND(AVG(delivery_fee),2) AS avg_fee, "
                "ROUND(AVG(net_revenue - rider_cost - packaging_cost),2) AS var_cm_per_order, "
                "ROUND(AVG(contribution_margin),2) AS cm_per_order "
                "FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1"
            ), "Experiment group summary (Night, post-launch)"
        if "hour" in ql:
            return PRESETS["Which hour of the night (0–3 AM) has the highest refund rate?"], "Hourly night metrics"
        if "city" in ql or "margin" in ql or "cm" in ql or "gmv" in ql:
            return (
                "SELECT city, COUNT(*) AS night_orders, ROUND(SUM(net_gmv),2) AS net_gmv, "
                "ROUND(AVG(gmv),2) AS aov, ROUND(AVG(net_revenue - rider_cost - packaging_cost),2) AS var_cm_per_ord, "
                "ROUND(AVG(contribution_margin),2) AS cm_per_order, ROUND(SUM(contribution_margin),2) AS total_cm "
                "FROM orders_clean WHERE is_since_launch AND is_night GROUP BY 1 ORDER BY cm_per_order DESC"
            ), "City-level night summary"
        return PRESETS["Which store had the best night contribution margin?"], "Default summary: Store-level night performance"

    preset_pick = st.selectbox("Quick questions:", ["-- Type your own below --"] + list(PRESETS.keys()))
    user_q = st.text_input("Or ask in plain English:", value="" if preset_pick.startswith("--") else preset_pick,
                           placeholder="e.g., Compare promo codes, refund rate by city, on-time SLA by city, weekend night orders...")

    mode = st.radio("Mode:", ["Natural Language", "Custom Read-Only SQL"], horizontal=True)
    if mode == "Natural Language":
        if user_q.strip():
            sql_q, desc = nl_to_sql(user_q)
            st.markdown(f"**Interpreted as:** {desc}")
            st.code(sql_q, language="sql")
            con_q = get_duckdb_con()
            out_df = con_q.execute(sql_q).fetchdf()
            con_q.close()
            st.dataframe(out_df, width="stretch", hide_index=True)
            num_cols = out_df.select_dtypes(include=[np.number]).columns.tolist()
            cat_cols = [c for c in out_df.columns if c not in num_cols]
            if len(cat_cols) >= 1 and len(num_cols) >= 1 and len(out_df) <= 30:
                fig_q = px.bar(out_df, x=cat_cols[0], y=num_cols[-1], color_discrete_sequence=[BLUE],
                               title=f"{num_cols[-1]} by {cat_cols[0]}")
                fig_q.update_layout(height=300, margin=dict(t=40, b=30))
                st.plotly_chart(fig_q, width="stretch")
    else:
        custom_sql = st.text_area(
            "Enter a SELECT / WITH query against `orders_clean`, `refunds_clean`, `store_night_spine`, `raw.customers`, `raw.stores`, `raw.experiment_assignment`:",
            value="SELECT city, period, COUNT(*) AS orders, ROUND(AVG(gmv),2) AS aov FROM orders_clean WHERE is_since_launch GROUP BY 1,2 ORDER BY 1,2;",
            height=110,
        )
        if st.button("Run SQL"):
            clean_sql = custom_sql.strip().rstrip(";")
            if not re.match(r"^(SELECT|WITH)\b", clean_sql, flags=re.IGNORECASE):
                st.error("Only read-only SELECT / WITH queries are permitted.")
            else:
                forbidden = re.search(r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|COPY|ATTACH|EXPORT)\b", clean_sql, flags=re.IGNORECASE)
                if forbidden:
                    st.error(f"Disallowed SQL keyword: `{forbidden.group(1)}`.")
                else:
                    con_q = get_duckdb_con()
                    try:
                        out_df = con_q.execute(clean_sql).fetchdf()
                        st.success(f"Returned {len(out_df):,} rows.")
                        st.dataframe(out_df.head(500), width="stretch", hide_index=True)
                    except Exception as ex:
                        st.error(f"SQL Error: {ex}")
                    finally:
                        con_q.close()

"""Generate publication-grade matplotlib charts for Zippto Night Owl report & CFO memo."""
import os
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import duckdb

BASE = r"D:\acciojob_assignment"
OUT = os.path.join(BASE, "outputs")
CHART_DIR = os.path.join(OUT, "charts")
os.makedirs(CHART_DIR, exist_ok=True)

with open(os.path.join(OUT, "analysis_results.json"), "r") as f:
    res = json.load(f)
with open(os.path.join(OUT, "supplemental_results.json"), "r") as f:
    supp = json.load(f)

con = duckdb.connect(os.path.join(BASE, "data", "processed", "zippto.duckdb"), read_only=True)

# Clean modern palette (Stripe / McKinsey inspired)
NAVY = "#1B2A4A"
BLUE = "#2563EB"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
SLATE = "#64748B"
LIGHT_BG = "#F8FAFC"
GRID = "#E2E8F0"

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": GRID,
    "axes.linewidth": 0.8,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "grid.alpha": 0.8,
    "axes.axisbelow": True,
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlecolor": NAVY,
    "axes.labelcolor": "#334155",
    "xtick.color": "#475569",
    "ytick.color": "#475569",
    "legend.frameon": True,
    "legend.facecolor": "white",
    "legend.edgecolor": GRID,
})

# ---------------------------------------------------------------------------
# CHART 1: Data Quality Cleaning Funnel & Hidden Traps Impact
# ---------------------------------------------------------------------------
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4), gridspec_kw={"width_ratios": [1.25, 1]})
dq = res["data_quality"]["summary"]
stages = [
    "Raw orders.csv",
    "After order_id dedup\n(-3,702 dups)",
    "After test removal\n(-900 C_TEST_QA)",
    "Excl. refunds & cancels\n(-10,005 R, -8,661 C)",
]
vals = [dq["raw_rows"], dq["unique_order_ids"], dq["non_test_unique_rows"], dq["clean_delivered"]]
colors = [SLATE, BLUE, TEAL, NAVY]
bars = ax1.barh(stages[::-1], vals[::-1], color=colors[::-1], height=0.58)
ax1.set_xlim(0, 395000)
ax1.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{int(x/1000)}k"))
for b, v in zip(bars, vals[::-1]):
    ax1.text(v + 4000, b.get_y() + b.get_height()/2, f"{v:,}", va="center", fontweight="bold", color=NAVY, fontsize=9)
ax1.set_title("Data Cleaning Funnel (16 Weeks)", pad=10, loc="left")
ax1.spines[["top", "right"]].set_visible(False)

traps = [
    "UTC rows needing\n+5:30 IST shift",
    "Non-canonical city\nspellings (raw)",
    "Post-launch night/day\nflips if UTC ignored",
    "Refund rows flipping\nnight/day (+6h lag)",
    "Extra dups missed by\nnaive drop_duplicates()",
]
trap_vals = [
    dq["raw_utc_rows"],
    dq["city_noncanonical_raw"],
    res["data_quality"]["tz_shift_impact"]["night_day_flipped_post_launch"],
    res["data_quality"]["refund_trap"]["refund_night_day_flipped"],
    res["data_quality"]["extra_dups_caught_by_order_id"],
]
tbars = ax2.barh(traps[::-1], trap_vals[::-1], color=[RED, AMBER, AMBER, BLUE, NAVY], height=0.58)
ax2.set_xlim(0, 128000)
ax2.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{int(x/1000)}k"))
for b, v in zip(tbars, trap_vals[::-1]):
    ax2.text(v + 1800, b.get_y() + b.get_height()/2, f"{v:,}", va="center", fontweight="bold", color=NAVY, fontsize=9)
ax2.set_title("Impact of Planted Data Mess", pad=10, loc="left")
ax2.spines[["top", "right"]].set_visible(False)

plt.tight_layout(pad=2.0)
plt.savefig(os.path.join(CHART_DIR, "01_data_quality.png"), dpi=200)
plt.close()

# ---------------------------------------------------------------------------
# CHART 2: Night Order Unit Economics Waterfall (Per Order, Since Launch)
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(10.2, 4.8))
night_ue = [r for r in res["unit_economics"]["period"] if r["period"] == "Night"][0]
day_ue = [r for r in res["unit_economics"]["period"] if r["period"] == "Day"][0]

labels = [
    "Goods GM\n(22% of\nnet goods)",
    "Delivery\nFee\n(blended)",
    "Net\nRevenue",
    "Rider\nCost",
    "Packaging\nCost",
    "Variable\nCM",
    "Night Store\nFixed Cost\n(₹2,300/sn)",
    "Total CM\n(Night)",
    "Total CM\n(Day\nBenchmk)",
]
# Waterfall logic
amounts = [
    night_ue["avg_goods_margin"],       # +102.13
    night_ue["avg_delivery_fee"],       # +11.58
    night_ue["avg_net_revenue"],        # total = 113.71
    -night_ue["avg_rider_cost"],        # -58.00
    -night_ue["avg_packaging_cost"],    # -7.00
    night_ue["var_cm_per_order"],       # subtotal = +48.71
    -night_ue["avg_store_cost"],        # -70.23
    night_ue["cm_per_order"],           # total = -21.52
    day_ue["cm_per_order"],             # benchmark = +97.17
]
bottoms = [0, night_ue["avg_goods_margin"], 0,
           night_ue["avg_net_revenue"] - night_ue["avg_rider_cost"],
           night_ue["avg_net_revenue"] - night_ue["avg_rider_cost"] - night_ue["avg_packaging_cost"],
           0,
           night_ue["var_cm_per_order"] - night_ue["avg_store_cost"],
           0, 0]
heights = [
    night_ue["avg_goods_margin"],
    night_ue["avg_delivery_fee"],
    night_ue["avg_net_revenue"],
    night_ue["avg_rider_cost"],
    night_ue["avg_packaging_cost"],
    night_ue["var_cm_per_order"],
    night_ue["avg_store_cost"],
    night_ue["cm_per_order"],
    day_ue["cm_per_order"],
]
bar_colors = [TEAL, TEAL, BLUE, RED, AMBER, TEAL, RED, RED, NAVY]

x = np.arange(len(labels))
for i in range(len(labels)):
    if i == 7:
        ax.bar(x[i], heights[i], bottom=0, color=bar_colors[i], width=0.62, edgecolor="white")
        ax.text(x[i], heights[i] - 4, f"-₹{abs(amounts[i]):.2f}", ha="center", va="top", fontweight="bold", color=RED, fontsize=9)
    else:
        ax.bar(x[i], heights[i], bottom=bottoms[i], color=bar_colors[i], width=0.62, edgecolor="white")
        y_pos = bottoms[i] + heights[i] + 2.5 if amounts[i] >= 0 else bottoms[i] + heights[i] + 2.5
        txt = f"+₹{amounts[i]:.2f}" if i in (0,1,5,8) else (f"₹{amounts[i]:.2f}" if i == 2 else f"-₹{abs(amounts[i]):.2f}")
        ax.text(x[i], y_pos, txt, ha="center", va="bottom", fontweight="bold", color=NAVY, fontsize=8.8)

ax.axhline(0, color=NAVY, linewidth=1.0)
ax.axvline(7.5, color=SLATE, linestyle="--", linewidth=0.9, alpha=0.7)
ax.set_xticks(x)
ax.set_xticklabels(labels, fontsize=8.5)
ax.set_ylim(-40, 132)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"₹{int(v)}"))
ax.set_ylabel("INR per Delivered Order")
ax.set_title("Night Unit Economics Waterfall: Variable CM Is +₹48.71, Fixed Store Cost Drives -₹21.52 Loss", pad=12, loc="left")
ax.spines[["top", "right"]].set_visible(False)

plt.tight_layout(pad=1.6)
plt.savefig(os.path.join(CHART_DIR, "02_night_waterfall.png"), dpi=200)
plt.close()

# ---------------------------------------------------------------------------
# CHART 3: CM per Night Order by City (Blended vs Control vs Free Delivery)
# ---------------------------------------------------------------------------
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.5))
city_exp = pd.DataFrame(supp["city_exp_cm"])
city_order = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
xp = np.arange(len(city_order))
w = 0.27

ctrl_vals = [city_exp[(city_exp.city==c)&(city_exp.experiment_group=="control")]["cm_per_order"].values[0] for c in city_order]
ft_vals = [city_exp[(city_exp.city==c)&(city_exp.experiment_group=="free_delivery")]["cm_per_order"].values[0] for c in city_order]
blend_map = {r["city"]: r["cm_per_order"] for r in res["unit_economics"]["city_period"] if r["period"] == "Night"}
bl_vals = [blend_map[c] for c in city_order]

b1 = ax1.bar(xp - w, ctrl_vals, width=w, color=TEAL, label="Control (₹25 fee)")
b2 = ax1.bar(xp, bl_vals, width=w, color=BLUE, label="Blended actual")
b3 = ax1.bar(xp + w, ft_vals, width=w, color=RED, label="Free delivery (₹0)")
ax1.axhline(0, color=NAVY, linewidth=1.0)
for bars in (b1, b2, b3):
    for bar in bars:
        v = bar.get_height()
        ax1.text(bar.get_x()+bar.get_width()/2, v + (1.5 if v >= 0 else -2.0),
                 f"₹{v:.0f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=7.8, fontweight="bold", color=NAVY)
ax1.set_xticks(xp); ax1.set_xticklabels(city_order)
ax1.set_ylim(-80, 26)
ax1.set_ylabel("CM per Night Order (₹)")
ax1.set_title("Night CM/Order by City & Fee Group", loc="left", pad=10)
ax1.legend(loc="lower left", fontsize=8.2)
ax1.spines[["top", "right"]].set_visible(False)

# Right panel: Actual vs Breakeven Orders / Store-Night (Blended & Control)
actual_sn = [r["avg_orders_per_store_night"] for r in sorted(
    [x for x in res["unit_economics"]["city_period"] if x["period"] == "Night"],
    key=lambda z: city_order.index(z["city"]))]
be_blended = [r["breakeven_orders_per_store_night"] for r in sorted(
    res["unit_economics"]["breakeven_by_city"], key=lambda z: city_order.index(z["city"]))]
proj_ctrl = pd.read_csv(os.path.join(OUT, "projected_city_no_waiver.csv"))
be_ctrl = [proj_ctrl[proj_ctrl.city==c]["breakeven_ord_per_sn"].values[0] for c in city_order]

ax2.bar(xp - 0.18, actual_sn, width=0.35, color=NAVY, label="Actual orders / store-night")
ax2.scatter(xp + 0.18, be_blended, color=RED, s=90, zorder=5, label="Breakeven (blended fee)")
ax2.scatter(xp + 0.18, be_ctrl, color=TEAL, s=90, marker="D", zorder=5, label="Breakeven (₹25 fee)")
for i in range(len(city_order)):
    ax2.plot([xp[i]+0.18, xp[i]+0.18], [be_ctrl[i], be_blended[i]], color=SLATE, linewidth=1.3, zorder=3)
    ax2.text(xp[i]-0.18, actual_sn[i]+1.2, f"{actual_sn[i]:.1f}", ha="center", fontsize=8.2, fontweight="bold", color=NAVY)
    ax2.text(xp[i]+0.24, be_blended[i], f"{be_blended[i]:.0f}", va="center", fontsize=7.6, color=RED)
    ax2.text(xp[i]+0.24, be_ctrl[i]-1.8, f"{be_ctrl[i]:.0f}", va="center", fontsize=7.6, color=TEAL)

ax2.set_xticks(xp); ax2.set_xticklabels(city_order)
ax2.set_ylim(0, 64)
ax2.set_ylabel("Orders / Store-Night (4 stores/city)")
ax2.set_title("Store Utilization vs. Breakeven Threshold", loc="left", pad=10)
ax2.legend(loc="upper right", fontsize=7.8, ncol=1, framealpha=0.95)
ax2.spines[["top", "right"]].set_visible(False)

plt.tight_layout(pad=2.0)
plt.savefig(os.path.join(CHART_DIR, "03_city_economics.png"), dpi=200)
plt.close()

# ---------------------------------------------------------------------------
# CHART 4: Unit Economics by Hour Band (CM/order & Order Volume)
# ---------------------------------------------------------------------------
hb = pd.read_csv(os.path.join(OUT, "ue_hour_band.csv"))
fig, ax1 = plt.subplots(figsize=(9.8, 4.4))
xh = np.arange(len(hb))
bar_c = [RED if v < 0 else TEAL for v in hb["cm_per_order"]]
bars = ax1.bar(xh, hb["cm_per_order"], width=0.52, color=bar_c, alpha=0.92, label="CM per Order (₹)")
ax1.axhline(0, color=NAVY, linewidth=1.0)
for b, v in zip(bars, hb["cm_per_order"]):
    ax1.text(b.get_x()+b.get_width()/2, v + (2.5 if v >= 0 else -4.0),
             f"₹{v:.2f}", ha="center", va="bottom" if v >= 0 else "top", fontweight="bold", color=NAVY, fontsize=9)
ax1.set_xticks(xh); ax1.set_xticklabels(hb["hour_band"], fontsize=9)
ax1.set_ylabel("Contribution Margin / Order (₹)")
ax1.set_ylim(-42, 122)

ax2 = ax1.twinx()
ax2.plot(xh, hb["orders"], color=NAVY, marker="o", linewidth=2.2, markersize=7, label="Delivered Orders (8w)")
for xi, ov in zip(xh, hb["orders"]):
    ax2.annotate(f"{int(ov/1000)}k", (xi, ov), textcoords="offset points", xytext=(0, 8),
                 ha="center", fontsize=8, color=NAVY)
ax2.set_ylabel("Delivered Orders (Since Launch)", color=NAVY)
ax2.set_ylim(0, 76000)
ax2.grid(False)
ax1.set_title("Contribution Margin & Volume by Hour Band (Weeks 9–16)", loc="left", pad=12)
ax1.spines[["top"]].set_visible(False); ax2.spines[["top"]].set_visible(False)

h1, l1 = ax1.get_legend_handles_labels()
h2, l2 = ax2.get_legend_handles_labels()
ax1.legend(h1+h2, l1+l2, loc="upper left", fontsize=8.5)
plt.tight_layout(pad=1.6)
plt.savefig(os.path.join(CHART_DIR, "04_hour_band_economics.png"), dpi=200)
plt.close()

# ---------------------------------------------------------------------------
# CHART 5: EXPERIMENT NOVELTY EFFECT (THE SMOKING GUN!)
# ---------------------------------------------------------------------------
wk = pd.DataFrame(res["experiment"]["weekly_lift"])
wkg = pd.read_csv(os.path.join(OUT, "weekly_orders_by_group.csv"))
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.6))

# Left: Weekly orders/assigned user trajectories
for grp, col, lbl in [("free_delivery", BLUE, "Free Delivery (₹0)"), ("control", NAVY, "Control (₹25)")]:
    sub = wkg[wkg.experiment_group == grp].sort_values("week_num")
    ax1.plot(sub["week_num"], sub["orders_per_user"], marker="o", linewidth=2.3, color=col, label=lbl)
    ax1.text(sub["week_num"].iloc[0]-0.15, sub["orders_per_user"].iloc[0]+0.002,
             f"{sub['orders_per_user'].iloc[0]:.3f}", fontsize=8, color=col, fontweight="bold")
    ax1.text(sub["week_num"].iloc[-1]+0.12, sub["orders_per_user"].iloc[-1]+(0.0025 if grp=="control" else -0.0035),
             f"{sub['orders_per_user'].iloc[-1]:.3f}", fontsize=8, color=col, fontweight="bold")
ax1.set_xticks(range(9, 17))
ax1.set_xticklabels([f"Wk {w}" for w in range(9, 17)])
ax1.set_xlim(8.6, 16.7)
ax1.set_ylim(0.068, 0.118)
ax1.set_ylabel("Night Orders per Assigned User")
ax1.set_title("Weekly Orders/User: Treatment Converges to Control", loc="left", pad=10)
ax1.legend(loc="upper right", fontsize=8.5)
ax1.spines[["top", "right"]].set_visible(False)

# Right: Weekly % Lift with 95% CI + Linear Trend
x_wk = wk["week_num"].to_numpy()
y_lift = wk["lift_pct"].to_numpy()
yerr_low = y_lift - wk["lift_ci_low_pct"].to_numpy()
yerr_high = wk["lift_ci_high_pct"].to_numpy() - y_lift

ax2.errorbar(x_wk, y_lift, yerr=[yerr_low, yerr_high], fmt="o-", color=BLUE, ecolor="#93C5FD",
             elinewidth=2.5, capsize=4, markersize=7, linewidth=2.2, label="Weekly % lift (95% CI)")
ax2.axhline(0, color=RED, linestyle="--", linewidth=1.2, label="No effect (0%)")
# Linear trendline
sl = res["experiment"]["novelty_trend"]["slope_pct_pt_per_week"]
ic = res["experiment"]["novelty_trend"]["intercept_pct"]
r2 = res["experiment"]["novelty_trend"]["r_squared"]
ax2.plot(x_wk, ic + sl * (x_wk - 8), color=AMBER, linestyle=":", linewidth=2.0,
         label=f"Trend: {sl:.2f} pp/wk (R²={r2:.2f})")
for xi, yi, pval in zip(x_wk, y_lift, wk["p_value"]):
    star = "*" if pval < 0.05 else ""
    dx = 0.0
    dy = 2.0
    if xi == 10:
        dx, dy = 0.35, 1.5
    elif xi in (11, 13):
        dy = -5.5
    elif xi == 16:
        dy = 2.0
    lbl = f"{yi:.2f}%" if abs(yi) < 0.1 else f"{yi:+.1f}%{star}"
    ax2.text(xi + dx, yi + dy, lbl, ha="center", fontsize=7.6, fontweight="bold", color=NAVY)
ax2.set_xticks(range(9, 17))
ax2.set_xticklabels([f"Wk {w}" for w in range(9, 17)])
ax2.set_ylim(-14, 52)
ax2.set_ylabel("% Lift in Night Orders/User vs. Control")
ax2.set_title("Novelty Effect Collapse: +36.6% → -0.03% by Week 16", loc="left", pad=10)
ax2.legend(loc="upper right", fontsize=8.0)
ax2.spines[["top", "right"]].set_visible(False)

plt.tight_layout(pad=2.0)
plt.savefig(os.path.join(CHART_DIR, "05_experiment_novelty.png"), dpi=200)
plt.close()

# ---------------------------------------------------------------------------
# CHART 6: Scenario Matrix (8-Week & Annualized Night CM)
# ---------------------------------------------------------------------------
sc = pd.read_csv(os.path.join(OUT, "smart_scenarios.csv"))
fig, ax = plt.subplots(figsize=(10.5, 4.9))
short_labels = [
    "Status quo (16 st, blended fee)",
    "End waiver only (16 st, ₹25 fee)",
    "Shut down night (0 stores)",
    "Tiered 6 st, ₹25 fee (75% ret)",
    "2 st/city = 8 st, ₹25 (85% ret)",
    "BLR+MUM only 4 st, ₹25 (90% ret)",
    "2 st/city = 8 st, ₹25 (100% ret)",
    "Tiered 6 st, ₹25 fee (85% ret)",
    "Tiered 6 st, ₹25 fee (100% ret)",
]
sc_plot = sc.sort_values("total_cm_8w_inr").reset_index(drop=True)
lbl_map = dict(zip(sc["scenario"], [
    "Status quo (16 st, blended fee)",
    "End waiver only (16 st, ₹25)",
    "Tiered 6 st, ₹25 (100% ret)",
    "Tiered 6 st, ₹25 (85% ret)",
    "Tiered 6 st, ₹25 (75% ret)",
    "2/city = 8 st, ₹25 (100% ret)",
    "2/city = 8 st, ₹25 (85% ret)",
    "BLR+MUM 4 st, ₹25 (90% ret)",
    "Shut down night (0 stores)",
]))
sc_plot["label"] = sc_plot["scenario"].map(lbl_map)
sc_lakhs = sc_plot["total_cm_8w_inr"] / 1e5
sc_colors = [RED if v < 0 else (SLATE if v == 0 else (TEAL if "Tiered 6 st, ₹25 (85%" in l else BLUE))
             for v, l in zip(sc_lakhs, sc_plot["label"])]

bars = ax.barh(sc_plot["label"], sc_lakhs, color=sc_colors, height=0.6)
ax.axvline(0, color=NAVY, linewidth=1.0)
for b, v, ann in zip(bars, sc_lakhs, sc_plot["annualized_cm_lakhs"]):
    xpos = v + 0.22 if v >= 0 else v - 0.22
    ha = "left" if v >= 0 else "right"
    v_str = f"+₹{v:.2f}L" if v > 0 else (f"-₹{abs(v):.2f}L" if v < 0 else "₹0.00L")
    ann_str = f"+{ann:.1f}L/yr" if ann > 0 else (f"-{abs(ann):.1f}L/yr" if ann < 0 else "0.0L/yr")
    ax.text(xpos, b.get_y()+b.get_height()/2, f"{v_str}  ({ann_str})",
            va="center", ha=ha, fontsize=8.1, fontweight="bold", color=NAVY)
ax.set_xlim(-12.6, 14.5)
ax.set_xlabel("Total Night Contribution Margin — 8 Weeks (₹ Lakhs)")
ax.set_title("Strategic Options: Tiered Consolidation Turns -₹41L/yr into +₹43L/yr (85% Ret)", loc="left", pad=12, fontsize=11)
ax.spines[["top", "right"]].set_visible(False)

plt.tight_layout(pad=1.6)
plt.savefig(os.path.join(CHART_DIR, "06_strategic_scenarios.png"), dpi=200)
plt.close()

# ---------------------------------------------------------------------------
# CHART 7: Bonus — 4-Week Night Demand Forecast + Day Order DiD Check
# ---------------------------------------------------------------------------
hist = pd.read_csv(os.path.join(OUT, "daily_night_history.csv"))
fc = pd.read_csv(os.path.join(OUT, "daily_night_forecast.csv"))
hist["order_date_ist"] = pd.to_datetime(hist["order_date_ist"])
fc["order_date_ist"] = pd.to_datetime(fc["order_date_ist"])

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.4), gridspec_kw={"width_ratios": [1.5, 1]})
ax1.plot(hist["order_date_ist"], hist["night_orders"], color=NAVY, linewidth=1.6, marker=".", markersize=5, label="Actual daily night orders")
ax1.plot(hist["order_date_ist"], hist["pred_orders"], color=SLATE, linestyle="--", linewidth=1.2, alpha=0.8, label="OLS fit (trend + DOW)")
ax1.plot(fc["order_date_ist"], fc["pred_orders"], color=BLUE, linewidth=2.2, label="Forecast (Weeks 17–20)")
ax1.fill_between(fc["order_date_ist"], fc["pi_low"], fc["pi_high"], color="#93C5FD", alpha=0.35, label="95% prediction interval")
ax1.axvline(pd.Timestamp("2026-11-22 12:00"), color=AMBER, linestyle=":", linewidth=1.4)
ax1.text(pd.Timestamp("2026-11-23"), 645, "Forecast\n(MAPE 4.6%)", fontsize=8, color=AMBER, fontweight="bold")
ax1.set_ylim(340, 680)
ax1.set_ylabel("Night Orders / Day")
ax1.set_title("Bonus: 4-Week Night Demand Forecast (13,433 Orders)", loc="left", pad=10)
ax1.legend(loc="lower left", fontsize=7.8)
ax1.tick_params(axis="x", rotation=25)
ax1.spines[["top", "right"]].set_visible(False)

# Right: Day-order Habit DiD comparison (pre vs post)
dh = res["bonus_day_habit"]
cats = ["Night Users\n(n=8,968)", "Non-Night Users\n(n=33,032)"]
pre_v = [dh["night_user_pre_day_orders"], dh["non_night_user_pre_day_orders"]]
post_v = [dh["night_user_post_day_orders"], dh["non_night_user_post_day_orders"]]
xd = np.arange(2)
b_pre = ax2.bar(xd - 0.17, pre_v, width=0.33, color=SLATE, label="Pre-launch (Wks 1–8)")
b_post = ax2.bar(xd + 0.17, post_v, width=0.33, color=TEAL, label="Post-launch (Wks 9–16)")
for bars in (b_pre, b_post):
    for b in bars:
        ax2.text(b.get_x()+b.get_width()/2, b.get_height()+0.04, f"{b.get_height():.2f}",
                 ha="center", fontsize=8.5, fontweight="bold", color=NAVY)
ax2.set_xticks(xd); ax2.set_xticklabels(cats)
ax2.set_ylim(2.8, 3.85)
ax2.set_ylabel("Day Orders per Customer (8w)")
ax2.set_title("Bonus: Day-Order Habit (DiD: -0.05, p=0.089)", loc="left", pad=10)
ax2.legend(loc="upper right", fontsize=8)
ax2.spines[["top", "right"]].set_visible(False)

plt.tight_layout(pad=2.0)
plt.savefig(os.path.join(CHART_DIR, "07_forecast_and_habit.png"), dpi=200)
plt.close()

# ---------------------------------------------------------------------------
# CHART 8: Weekly Overall Night & Day Orders + On-Time / Refund Comparison
# ---------------------------------------------------------------------------
wk_all = pd.read_csv(os.path.join(OUT, "weekly_all.csv"))
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.2), gridspec_kw={"width_ratios": [1.55, 1]})
wk_day = wk_all[wk_all.period == "Day"].sort_values("week_num")
wk_night = wk_all[wk_all.period == "Night"].sort_values("week_num")
ax1.bar(wk_day["week_num"], wk_day["orders"], color="#CBD5E1", label="Day Orders (06–24 IST)")
ax1.bar(wk_night["week_num"], wk_night["orders"], bottom=wk_day[wk_day.week_num.isin(wk_night.week_num)]["orders"].values,
        color=NAVY, label="Night Orders (00–04 IST)")
ax1.axvline(8.5, color=RED, linestyle="--", linewidth=1.3)
ax1.text(8.7, 23200, "Night Launch\n(Sep 28, Wk 9)", fontsize=7.8, color=RED, fontweight="bold")
ax1.set_xticks(range(1, 17))
ax1.set_ylim(0, 26000)
ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{int(v/1000)}k"))
ax1.set_xlabel("Week (1 = Aug 3, 2026)")
ax1.set_ylabel("Delivered Orders")
ax1.set_title("16-Week Order Trend: Night Adds ~17% Incremental Volume", loc="left", pad=10)
ax1.legend(loc="upper left", fontsize=8.2)
ax1.spines[["top", "right"]].set_visible(False)

# Right: Night vs Day Ops Scorecard (normalized bars with exact labels)
metrics = ["On-time %\n(15m vs 10m SLA)", "Avg Delivery\nTime (min)", "Refund Rate\n(% of GMV)", "Promo Share\n(% of orders)"]
night_m = [80.31, 12.51, 2.72, 18.12]
day_m = [66.58, 9.12, 1.81, 17.89]
# Calculate exact promo share from DuckDB
ps = con.execute("""
    SELECT period, ROUND(100.0*SUM(CASE WHEN promo_code IS NOT NULL THEN 1 ELSE 0 END)/COUNT(*),2) AS ps
    FROM orders_clean WHERE is_since_launch GROUP BY 1 ORDER BY 1
""").fetchdf()
day_m[3] = float(ps[ps.period=="Day"]["ps"].iloc[0])
night_m[3] = float(ps[ps.period=="Night"]["ps"].iloc[0])

# Display clean grouped table-style comparison on ax2
ax2.axis("off")
ax2.set_title("Ops Scorecard (Weeks 9–16)", loc="left", pad=10, fontweight="bold", color=NAVY)
rows = [
    ["Metric", "Night (00–04)", "Day (06–24)", "Gap"],
    ["Orders (8w)", "29,343", "144,383", "16.9% share"],
    ["AOV (GMV)", "₹475.08", "₹575.30", "-₹100.22"],
    ["Promised SLA", "15 min", "10 min", "+5 min buffer"],
    ["Avg Delivery", "12.51 min", "9.12 min", "+3.39 min"],
    ["On-Time %", "80.31%", "66.58%", "+13.73 pp*"],
    ["Refund Rate", "2.72%", "1.81%", "+0.91 pp"],
    ["Promo Usage", f"{night_m[3]:.2f}%", f"{day_m[3]:.2f}%", f"{night_m[3]-day_m[3]:+.2f} pp"],
    ["CM / Order", "-₹21.52", "+₹97.17", "-₹118.69"],
    ["Var CM / Order", "+₹48.71", "+₹97.17", "-₹48.46"],
]
tbl = ax2.table(cellText=rows[1:], colLabels=rows[0], loc="center", cellLoc="center", bbox=[0, 0.08, 1, 0.86])
tbl.auto_set_font_size(False)
tbl.set_fontsize(8.3)
for (r, c), cell in tbl.get_celld().items():
    cell.set_edgecolor(GRID)
    if r == 0:
        cell.set_facecolor(NAVY)
        cell.set_text_props(color="white", fontweight="bold")
    elif r % 2 == 0:
        cell.set_facecolor(LIGHT_BG)
    if r == 8 and c == 1:
        cell.set_text_props(color=RED, fontweight="bold")
    if r == 9 and c == 1:
        cell.set_text_props(color=TEAL, fontweight="bold")
ax2.text(0.0, 0.01, "*Higher Night on-time % is driven by its looser 15-min SLA vs 10-min Day SLA.", fontsize=7.2, color=SLATE, style="italic")

plt.tight_layout(pad=2.0)
plt.savefig(os.path.join(CHART_DIR, "08_weekly_and_ops.png"), dpi=200)
plt.close()

print("All 8 charts generated successfully in", CHART_DIR)
for f in sorted(os.listdir(CHART_DIR)):
    print(" -", f, os.path.getsize(os.path.join(CHART_DIR, f)), "bytes")

# Zippto Night Owl — 1-Page CFO Decision Memo

**TO:** Chief Financial Officer, Zippto  
**FROM:** Analytics Team (Night Owl Review)  
**DATE:** 23 November 2026 (Post-Week 16)  
**SUBJECT:** Fix & Keep Midnight-to-4 AM Delivery — End Free Delivery, Consolidate 16 → 6 Stores

---

## Decision

**Do not shut down 00:00–04:00 IST delivery.** Execute three changes immediately:
1. **End the free-delivery fee waiver** and charge **₹25 on all night orders**.
2. **Consolidate active night dark stores from 16 to 6** (2/city in Bengaluru & Mumbai; 1/city in Gurugram & Hyderabad).
3. **Keep the full 00:00–04:00 IST window open.**

**Projected financial swing:** **-₹41.2L/yr loss → +₹43.4L/yr profit** (+₹6.66L over 8 weeks) even under a conservative **85% demand retention** assumption.

| Night CM / Order (Today) | Night Var CM / Order | Free-Delivery Lift (Wk 16) | Status Quo Run-Rate | Tiered 6-Store Run-Rate |
|---|---|---|---|---|
| **-₹21.52** (-₹6.32L / 8w) | **+₹48.71** (+₹61.99 ctrl) | **-0.03%** (p = 0.994) | **-₹41.2L / yr** | **+₹43.4L / yr** (85% ret) |

---

## Three Pieces of Evidence

1. **Night orders are variable-margin positive; fixed-cost sprawl causes 100% of the loss.**  
   Across 29,343 post-launch night orders (16.9% of total volume), every order earns **+₹48.71** before fixed store cost (**+₹61.99** in the ₹25-fee control group). The **-₹21.52/order** headline loss comes entirely from spreading **₹2,300/store-night** across 16 under-utilized stores (**32.8** actual vs **47.2** breakeven orders/store-night). Under ₹25 control pricing alone, **Bengaluru (+₹10.58/order)** and **Mumbai (+₹4.31/order)** are already profitable, while **Gurugram (-₹37.14)** and **Hyderabad (-₹38.24)** account for **83.8%** of total night losses.

2. **Growth's free-delivery habit thesis failed — the lift was a novelty spike that vanished by Week 16.**  
   In the balanced A/B test (`n = 42,000`; SRM p = 0.339; zero fee contamination), free delivery lifted 8-week night orders/user by **+14.85%** (p = 1.7×10⁻¹⁰, bootstrap 95% CI `[+10.3%, +19.9%]`). However, it did **not** convert new night users (21.53% vs 21.18%, p = 0.377), and weekly lift decayed linearly at **-4.26 pp/week** (R² = 0.81, p = 0.0022): **+36.6% (Wk 9) → +27.2% (Wk 10) → +12.1% (Wk 11) → +7.5% (Wk 15, n.s.) → -0.03% (Wk 16, p = 0.994)**. Waiving ₹3.94L in fees destroyed **₹129.23 of variable CM per incremental order** (var CM/user fell **-31.0%**, p = 5.5×10⁻⁴⁸).

3. **No day-order habit spillover — evaluate Night on standalone profitability.**  
   Difference-in-Differences on day orders finds no statistically significant spillover from either adopting night delivery (-0.053 orders/user, p = 0.089) or receiving free night delivery (ITT +0.039 orders/user, p = 0.125). With control-group night demand flat/slightly growing (+0.20 orders/day, p = 0.155) and an **85.7% repeat rate**, night is a durable standalone niche worth optimizing — not subsidizing.

---

## Projected Impact (Elasticity-Adjusted to Control Demand = 27,308 Orders / 8 Weeks)

| Option | Stores | Retention | Ord / SN | CM / Order | 8-Wk CM | Annualized |
|---|---|---|---|---|---|---|
| Status quo (blended fee) | 16 | 100% | 32.7 | -₹21.52 | -₹6.32L | -₹41.2L/yr |
| End waiver only (₹25 fee) | 16 | 100% | 30.5 | -₹13.48 | -₹3.68L | -₹24.0L/yr |
| Tiered 6 st (BLR/MUM 2, GUR/HYD 1) | 6 | 100% | 81.3 | +₹33.69 | +₹9.20L | +₹60.0L/yr |
| **Tiered 6 st — Base Case** | **6** | **85%** | **69.1** | **+₹28.69** | **+₹6.66L** | **+₹43.4L/yr** |
| Tiered 6 st — Downside | 6 | 75% | 61.0 | +₹24.25 | +₹4.97L | +₹32.4L/yr |
| 2 stores/city (8 st, ₹25 fee) | 8 | 85% | 51.8 | +₹17.59 | +₹4.08L | +₹26.6L/yr |
| Shut down night entirely | 0 | 0% | 0.0 | ₹0.00 | ₹0.00L | ₹0.0L/yr |

---

## Risks & 30-Day Execution Guardrails

- **Delivery radius & SLA risk:** Fewer stores widen delivery zones (69 ord/SN vs 33 today), risking Night on-time % falling below 80% and raising refunds (already 2.72% vs 1.81% day). *Mitigation:* 2-week pilot in Gurugram/Hyderabad (1 store each) with SLA/capacity monitoring.
- **Competitive churn risk:** Even with Week 16 lift at 0%, rival ₹0-fee promos could siphon repeat buyers. *Mitigation:* Offer free delivery only on high-margin carts (₹700+) or loyalty passes.
- **Unmodeled overheads & refund recovery:** Cost sheet excludes night security, utilities, and shrinkage; full unrecovered refund loss reduces Night CM by ₹12.92/order (vs ₹2.84 at 22% GM loss). *Mitigation:* Audit night opex and 2–4 AM refund spikes (3.26% at 3 AM).
- **Rollback trigger:** Review at Day 30; pause consolidation if Night on-time % drops below **65%** or demand retention falls below **70%**.

# 🦉 Zippto Night Owl Analytics (00:00–04:00 IST)

**Executive Verdict: FIX & KEEP — Do not shut down night delivery.**  
Immediately **(1) end the free-delivery waiver** (charge ₹25 on all night orders), **(2) consolidate active night dark stores from 16 → 6** (2/city in Bengaluru & Mumbai; 1/city in Gurugram & Hyderabad), and **(3) keep the full 00:00–04:00 IST window open**.

Projected swing: **-₹41.2L/yr loss → +₹43.4L/yr profit** (+₹6.66L over 8 weeks) even under conservative **85% demand retention**.

---

## Key Deliverables

| Deliverable | Path | Description |
|---|---|---|
| **1-Page CFO Memo (M6)** | [docs/CFO_Memo_1Page.pdf](docs/CFO_Memo_1Page.pdf) · [docs/cfo_memo.md](docs/cfo_memo.md) | Decision, 3 pieces of evidence, scenario table, and 30-day guardrails |
| **Full Report PDF (M1–M7 + Bonus)** | [docs/Zippto_Night_Owl_Report.pdf](docs/Zippto_Night_Owl_Report.pdf) | Complete report with embedded charts, audit funnel, unit economics, A/B readout, and AI judgment |
| **Interactive Dashboard (M5 + Bonus Chat)** | [dashboard/app.py](dashboard/app.py) | 6-tab Streamlit app with City/Hour/Week/Experiment filters, drill-down, What-If simulator, forecast, and **Ask the Data** SQL chat |
| **SQL Cleaning & 12 Queries (M1, M3)** | [sql/01_clean.sql](sql/01_clean.sql) · [sql/02_questions.sql](sql/02_questions.sql) | Auditable DuckDB SQL pipeline and exact queries for Q1–Q12 |
| **Reproducible Pipeline & Notebook** | [scripts/build_pipeline.py](scripts/build_pipeline.py) · [notebooks/zippto_night_owl_analysis.ipynb](notebooks/zippto_night_owl_analysis.ipynb) | End-to-end data cleaning, statistics, bootstrap CIs, DiD, HC3 OLS, forecast, and scenarios |
| **Answer Table & Charts** | [outputs/answer_table.csv](outputs/answer_table.csv) · [outputs/charts/](outputs/charts/) | Q1–Q12 CSV + 8 publication-ready PNG charts |

---

## The 12 Business Questions — Summary Table (M3)

All answers computed in DuckDB SQL on cleaned, deduplicated, non-test `DELIVERED` orders (IST), with refunds linked via `base_order_id`. Full SQL in [`sql/02_questions.sql`](sql/02_questions.sql).

| Q# | Question | Answer |
|---|---|---|
| **Q1** | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| **Q2** | Net GMV by city since launch (ranked) | **#1 Bengaluru** ₹32,123,771.74 · **#2 Mumbai** ₹29,164,027.49 · **#3 Gurugram** ₹17,017,372.66 · **#4 Hyderabad** ₹16,815,852.52 |
| **Q3** | Share of orders since launch that are night (%) | **16.89%** (29,343 / 173,726) |
| **Q4** | AOV (GMV) of night and day orders since launch | Night: **₹475.08** · Day: **₹575.30** |
| **Q5** | On-time % for night and day orders since launch | Night: **80.31%** (15m SLA) · Day: **66.58%** (10m SLA) |
| **Q6** | Contribution margin per order (night and day) | Night: **-₹21.52** · Day: **+₹97.17** |
| **Q7** | City with most negative CM per night order | **Hyderabad** (-₹52.14 / night order) |
| **Q8** | Night repeat rate (≥2 night orders since launch) | **85.72%** (7,687 / 8,968) |
| **Q9** | Refund rate (refunded GMV / GMV) night and day | Night: **2.72%** · Day: **1.81%** |
| **Q10** | Duplicate order rows removed | **3,702** (raw 340,249 → 336,547 unique `order_id`s)* |
| **Q11** | Raw rows with timestamps in UTC | **102,224** (100% of `legacy_pos` rows) |
| **Q12** | Experiment: night orders/assigned user & % lift | `free_delivery`: **0.7467** · `control`: **0.6501** · Lift: **+14.85%** (collapsed to **-0.03%** by Wk 16!) |

*\*Sensitivity: deduplicating all rows first removes 3,702 pairs (incl. 17 test-order pairs); removing `is_test = TRUE` first removes 3,685. Both yield the exact same 316,981 delivered orders.*

---

## Key Insights at a Glance

- **Variable margin is positive (+₹48.71 blended, +₹61.99 control)** — fixed store cost (`₹2,300/store-night × 16 stores = ₹70.23/order`) causes 100% of the headline loss.
- **Free delivery novelty collapse:** +36.6% (Wk 9) → +27.2% (Wk 10) → +12.1% (Wk 11) → +7.5% (Wk 15, n.s.) → **-0.03% (Wk 16, p = 0.994)**. Slope: **-4.26 pp/wk (R² = 0.81, p = 0.0022)**.
- **No day-order spillover (Bonus):** DiD observational (`-0.053`, p = 0.089) and causal ITT (`+0.039`, p = 0.125) are both insignificant.
- **4-week forecast (Bonus):** **13,433** night orders (Weeks 17–20; holdout MAPE **4.61%**). Control-only demand is flat/growing (+0.20/day, p = 0.155).
- **Hidden data traps caught:** 2,569 cross-system duplicates missed by naive `drop_duplicates()`, 12,071 post-launch night/day flips from unconverted UTC, and 4,303 refund night/day flips from the +6h refund timestamp lag.

---

## How to Run Locally

```bash
pip install -r requirements.txt
python scripts/build_pipeline.py
python scripts/supplemental_checks.py
python scripts/generate_charts.py
python scripts/generate_reports.py
streamlit run dashboard/app.py
```

## Deploying Public Links (Submission Checklist)

1. **GitHub repo:** `git init`, commit, create a **public** GitHub repo, and push (`git push -u origin main`). Note: `data/raw/orders.csv` (36.9 MB) and `data/raw/*.zip` can be kept or excluded via `.gitignore` if you prefer lighter cloning; `data/processed/*.parquet` + `zippto.duckdb` are compact and power the Streamlit app directly!
2. **Live Dashboard (Streamlit Community Cloud):** Go to https://share.streamlit.io, connect your public GitHub repo, set Main file path to `dashboard/app.py`, and deploy!
3. **Public Report Link:** Link directly to `docs/Zippto_Night_Owl_Report.pdf` and `docs/CFO_Memo_1Page.pdf` inside your public GitHub repo (or upload to Google Drive with public view access).

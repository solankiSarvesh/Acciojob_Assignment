"""Generate polished PDF deliverables:
1) docs/CFO_Memo_1Page.pdf (strictly 1 page — M6!)
2) docs/Zippto_Night_Owl_Report.pdf (comprehensive executive report: M1–M7 + Bonus!)
Uses matplotlib's bundled DejaVuSans TTF so the INR symbol (₹) renders crisply everywhere.
"""
import os
import json
import matplotlib
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, HRFlowable
)

BASE = r"D:\acciojob_assignment"
OUT = os.path.join(BASE, "outputs")
CHARTS = os.path.join(OUT, "charts")
DOCS = os.path.join(BASE, "docs")
os.makedirs(DOCS, exist_ok=True)

# Register DejaVuSans fonts (full Unicode incl. ₹, ±, →, χ², —)
ttf_dir = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
pdfmetrics.registerFont(TTFont("DV", os.path.join(ttf_dir, "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DV-Bold", os.path.join(ttf_dir, "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DV-Italic", os.path.join(ttf_dir, "DejaVuSans-Oblique.ttf")))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-Bold", italic="DV-Italic", boldItalic="DV-Bold")

NAVY = colors.HexColor("#1B2A4A")
BLUE = colors.HexColor("#2563EB")
TEAL = colors.HexColor("#0D9488")
RED = colors.HexColor("#DC2626")
AMBER = colors.HexColor("#D97706")
SLATE = colors.HexColor("#475569")
LIGHT = colors.HexColor("#F8FAFC")
BORDER = colors.HexColor("#CBD5E1")
GREEN_BG = colors.HexColor("#ECFDF5")

with open(os.path.join(OUT, "analysis_results.json"), "r") as f:
    res = json.load(f)
with open(os.path.join(OUT, "supplemental_results.json"), "r") as f:
    supp = json.load(f)
answers_df = pd.read_csv(os.path.join(OUT, "answer_table.csv"))
smart_sc = pd.read_csv(os.path.join(OUT, "smart_scenarios.csv"))
ue_hb = pd.read_csv(os.path.join(OUT, "ue_hour_band.csv"))
ue_cp = pd.read_csv(os.path.join(OUT, "ue_city_period.csv"))

def build_styles():
    s = getSampleStyleSheet()
    return {
        "kicker": ParagraphStyle("kicker", fontName="DV-Bold", fontSize=8, textColor=BLUE, spaceAfter=2),
        "title": ParagraphStyle("title", fontName="DV-Bold", fontSize=17, textColor=NAVY, leading=21, spaceAfter=4),
        "subtitle": ParagraphStyle("subtitle", fontName="DV", fontSize=9.2, textColor=SLATE, leading=13, spaceAfter=8),
        "h1": ParagraphStyle("h1", fontName="DV-Bold", fontSize=12.5, textColor=NAVY, spaceBefore=11, spaceAfter=4),
        "h2": ParagraphStyle("h2", fontName="DV-Bold", fontSize=10, textColor=BLUE, spaceBefore=7, spaceAfter=3),
        "body": ParagraphStyle("body", fontName="DV", fontSize=8.5, textColor=colors.HexColor("#1E293B"), leading=12.2, spaceAfter=4),
        "body_sm": ParagraphStyle("body_sm", fontName="DV", fontSize=7.5, textColor=colors.HexColor("#1E293B"), leading=10.2, spaceAfter=2.5),
        "bullet": ParagraphStyle("bullet", fontName="DV", fontSize=8.4, textColor=colors.HexColor("#1E293B"), leading=11.8, leftIndent=11, spaceAfter=2.5),
        "callout": ParagraphStyle("callout", fontName="DV-Bold", fontSize=8.8, textColor=NAVY, leading=12.2),
        "caption": ParagraphStyle("caption", fontName="DV-Italic", fontSize=7.4, textColor=SLATE, spaceBefore=2, spaceAfter=6),
    }

ST = build_styles()

def styled_table(data, col_widths, font_size=7.4, header_bg=NAVY, align_left_cols=(0,)):
    t = Table(data, colWidths=col_widths, repeatRows=1)
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "DV-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "DV"),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("LEADING", (0, 0), (-1, -1), font_size + 2.8),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]
    for c in align_left_cols:
        cmds.append(("ALIGN", (c, 0), (c, -1), "LEFT"))
    t.setStyle(TableStyle(cmds))
    return t

def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("DV", 7)
    canvas.setFillColor(SLATE)
    canvas.drawString(1.5*cm, 0.9*cm, "Zippto Night Owl Analysis  ·  Cleaned Data (316,981 delivered orders, 16 weeks IST)")
    canvas.drawRightString(A4[0] - 1.5*cm, 0.9*cm, f"Page {doc.page}")
    canvas.restoreState()

# ===========================================================================
# 1) STRICTLY 1-PAGE CFO MEMO (M6)
# ===========================================================================
memo_path = os.path.join(DOCS, "CFO_Memo_1Page.pdf")
memo_doc = SimpleDocTemplate(
    memo_path, pagesize=A4,
    leftMargin=1.3*cm, rightMargin=1.3*cm, topMargin=0.85*cm, bottomMargin=0.85*cm,
    title="Zippto Night Owl — CFO Decision Memo",
)
m_story = []
m_story.append(Paragraph("EXECUTIVE DECISION MEMORANDUM  ·  ZIPPTO NIGHT OWL", ST["kicker"]))
m_story.append(Paragraph("Fix & Keep Night Delivery — End Free Delivery, Consolidate 16 → 6 Stores", ParagraphStyle("mt", fontName="DV-Bold", fontSize=14.8, textColor=NAVY, leading=18, spaceAfter=4)))

meta = Table([
    ["TO:", "Chief Financial Officer, Zippto", "DATE:", "23 November 2026 (Post-Week 16)"],
    ["FROM:", "Analytics Team (Night Owl Review)", "PERIOD:", "28 Sep – 22 Nov 2026 (8 Weeks)"],
], colWidths=[1.3*cm, 7.6*cm, 1.8*cm, 7.4*cm])
meta.setStyle(TableStyle([
    ("FONTNAME", (0,0), (0,-1), "DV-Bold"), ("FONTNAME", (2,0), (2,-1), "DV-Bold"),
    ("FONTNAME", (1,0), (1,-1), "DV"), ("FONTNAME", (3,0), (3,-1), "DV"),
    ("FONTSIZE", (0,0), (-1,-1), 8), ("TEXTCOLOR", (0,0), (-1,-1), SLATE),
    ("LINEBELOW", (0,-1), (-1,-1), 1.0, NAVY), ("BOTTOMPADDING", (0,-1), (-1,-1), 5),
    ("TOPPADDING", (0,0), (-1,-1), 1.5),
]))
m_story.append(meta)
m_story.append(Spacer(1, 7))

# Decision Callout Box
dec_tbl = Table([[Paragraph(
    "<b>DECISION: DO NOT SHUT DOWN 00:00–04:00 IST.</b> Immediately (1) <b>end the free-delivery fee waiver</b> and charge ₹25 on all night orders, "
    "(2) <b>consolidate active night dark stores from 16 to 6</b> (2/city in Bengaluru & Mumbai; 1/city in Gurugram & Hyderabad), and "
    "(3) <b>keep the full 00:00–04:00 window open</b>. Projected swing: <b>-₹41.2L/yr loss → +₹43.4L/yr profit</b> (at conservative 85% demand retention).",
    ParagraphStyle("dc", fontName="DV", fontSize=8.6, textColor=NAVY, leading=12.4)
)]], colWidths=[18.1*cm])
dec_tbl.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,-1), GREEN_BG),
    ("LINEBEFORE", (0,0), (0,-1), 3.5, TEAL),
    ("BOX", (0,0), (-1,-1), 0.5, TEAL),
    ("TOPPADDING", (0,0), (-1,-1), 7), ("BOTTOMPADDING", (0,0), (-1,-1), 7),
    ("LEFTPADDING", (0,0), (-1,-1), 9), ("RIGHTPADDING", (0,0), (-1,-1), 9),
]))
m_story.append(dec_tbl)
m_story.append(Spacer(1, 6))

# KPI Strip
kpi_strip = Table([
    ["Night CM / Order (Today)", "Night Var CM / Order", "Free-Delivery Lift (Wk 16)", "Status Quo Annual Loss", "Tiered 6-Store Run-Rate"],
    ["-₹21.52 (-₹6.32L / 8w)", "+₹48.71 (+₹61.99 ctrl)", "-0.03% (p = 0.994)", "-₹41.2 Lakh / yr", "+₹43.4 Lakh / yr (85% ret)"],
], colWidths=[3.62*cm]*5)
kpi_strip.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,0), NAVY), ("TEXTCOLOR", (0,0), (-1,0), colors.white),
    ("BACKGROUND", (0,1), (-1,1), LIGHT),
    ("FONTNAME", (0,0), (-1,0), "DV-Bold"), ("FONTNAME", (0,1), (-1,1), "DV-Bold"),
    ("FONTSIZE", (0,0), (-1,0), 6.6), ("FONTSIZE", (0,1), (-1,1), 6.9),
    ("TEXTCOLOR", (0,1), (0,1), RED), ("TEXTCOLOR", (1,1), (1,1), TEAL),
    ("TEXTCOLOR", (2,1), (2,1), AMBER), ("TEXTCOLOR", (3,1), (3,1), RED), ("TEXTCOLOR", (4,1), (4,1), TEAL),
    ("ALIGN", (0,0), (-1,-1), "CENTER"), ("GRID", (0,0), (-1,-1), 0.4, BORDER),
    ("TOPPADDING", (0,0), (-1,-1), 4), ("BOTTOMPADDING", (0,0), (-1,-1), 4),
]))
m_story.append(kpi_strip)
m_story.append(Spacer(1, 6))

m_story.append(Paragraph("Three Pieces of Evidence", ParagraphStyle("mh", fontName="DV-Bold", fontSize=10.5, textColor=NAVY, spaceAfter=3)))
ev = [
    ("<b>1. Night orders are variable-margin positive; fixed-cost sprawl causes 100% of the loss.</b> "
     "Across 29,343 post-launch night orders (16.9% of volume), every order earns <b>+₹48.71</b> before fixed store cost "
     "(<b>+₹61.99</b> in the ₹25-fee control group). The -₹21.52/order headline loss comes entirely from spreading ₹2,300/store-night "
     "across 16 under-utilized stores (32.8 vs. 47.2 breakeven orders/store-night). Under control pricing alone, Bengaluru (+₹10.58/order) "
     "and Mumbai (+₹4.31/order) are already positive, while Gurugram (-₹37.14) and Hyderabad (-₹38.24) drive 83.8% of total night losses."),
    ("<b>2. Growth’s free-delivery habit thesis failed — the lift was a novelty spike that vanished by Week 16.</b> "
     "In the balanced A/B test (n=42,000; SRM p=0.339), free delivery lifted 8-week night orders/user by +14.85% (p=1.7×10⁻¹⁰, "
     "bootstrap 95% CI [+10.3%, +19.9%]). However, it did <b>not</b> convert new night users (21.53% vs 21.18%, p=0.377) and weekly lift "
     "decayed monotonically at <b>-4.26 pp/week</b> (R²=0.81, p=0.0022): <b>+36.6% (Wk 9) → +12.1% (Wk 11) → +7.5% (Wk 15, n.s.) → -0.03% (Wk 16, p=0.994)</b>. "
     "Meanwhile, waiving ₹3.94L in fees destroyed <b>₹129.23 of variable CM per incremental order</b> (var CM/user fell -31.0%, p=5.5×10⁻⁴⁸)."),
    ("<b>3. No day-order habit spillover — evaluate Night on standalone profitability.</b> "
     "Difference-in-Differences on day-time orders shows no statistically significant spillover from either adopting night delivery "
     "(-0.053 orders/user, p=0.089) or receiving free night delivery (ITT +0.039 orders/user, p=0.125). With control-group night demand "
     "stable (+0.20 orders/day, p=0.155) and <b>85.7% repeat rate</b>, night is a durable standalone niche worth optimizing — not subsidizing."),
]
for e in ev:
    m_story.append(Paragraph(e, ParagraphStyle("eb", fontName="DV", fontSize=7.4, leading=10.1, leftIndent=5, spaceAfter=2.4, textColor=colors.HexColor("#1E293B"))))

# Side-by-side embedded mini-charts
img_wf = Image(os.path.join(CHARTS, "02_night_waterfall.png"), width=8.75*cm, height=3.85*cm)
img_nov = Image(os.path.join(CHARTS, "05_experiment_novelty.png"), width=8.75*cm, height=3.3*cm)
img_row = Table([[img_wf, img_nov]], colWidths=[9.05*cm, 9.05*cm])
img_row.setStyle(TableStyle([("VALIGN", (0,0), (-1,-1), "MIDDLE"), ("LEFTPADDING",(0,0),(-1,-1),0), ("RIGHTPADDING",(0,0),(-1,-1),0)]))
m_story.append(img_row)
m_story.append(Spacer(1, 3))

# Scenario summary table (compact)
m_story.append(Paragraph("Projected Impact by Option (Elasticity-Adjusted to Control Demand Rate = 27,308 Orders / 8 Weeks)", ParagraphStyle("ms", fontName="DV-Bold", fontSize=8.8, textColor=NAVY, spaceAfter=3)))
sc_data = [["Option", "Stores", "Retention", "Ord / SN", "CM / Order", "8-Wk CM", "Annualized"]]
for idx in [0, 1, 2, 3, 4, 6, 8]:
    r = smart_sc.iloc[idx]
    lbl = r["scenario"].replace("Tiered: BLR/MUM 2 st + GUR/HYD 1 st", "Tiered 6 st (BLR/MUM 2, GUR/HYD 1)").replace("Rs ", "₹")
    cm_tot = f"{'+' if r['total_cm_8w_inr']>0 else ('-' if r['total_cm_8w_inr']<0 else '')}₹{abs(r['total_cm_8w_inr'])/1e5:.2f}L"
    ann = f"{'+' if r['annualized_cm_lakhs']>0 else ('-' if r['annualized_cm_lakhs']<0 else '')}₹{abs(r['annualized_cm_lakhs']):.1f}L/yr"
    cmo = r["cm_per_order"]
    cmo_s = f"+₹{cmo:.2f}" if cmo > 0 else (f"-₹{abs(cmo):.2f}" if cmo < 0 else "₹0.00")
    sc_data.append([lbl, str(int(r["stores"])), f"{int(r['retention_pct'])}%", f"{r['orders_per_store_night']:.1f}",
                    cmo_s, cm_tot, ann])
stbl = styled_table(sc_data, [6.9*cm, 1.3*cm, 1.7*cm, 1.6*cm, 2.0*cm, 2.2*cm, 2.4*cm], font_size=6.7, align_left_cols=(0,))
stbl.setStyle(TableStyle([("BACKGROUND", (0, 4), (-1, 4), GREEN_BG), ("FONTNAME", (0, 4), (-1, 4), "DV-Bold"), ("TOPPADDING",(0,0),(-1,-1),2.3), ("BOTTOMPADDING",(0,0),(-1,-1),2.3)]))
m_story.append(stbl)
m_story.append(Spacer(1, 3))

m_story.append(Paragraph("Key Risks & 30-Day Execution Guardrails", ParagraphStyle("mr", fontName="DV-Bold", fontSize=9.2, textColor=NAVY, spaceAfter=1.8)))
risks = [
    ("<b>• Delivery Radius & SLA Risk:</b> Consolidating 16 → 6 stores widens catchment area (69 ord/SN vs 33 today), risking Night on-time % dropping below 80% "
     "and driving refunds (already 2.72% vs 1.81% day). <i>Mitigation:</i> Test 2-week pilot in Gurugram/Hyderabad (1 store each) with a 20-min SLA check before full rollout."),
    ("<b>• Churn & Competitive Risk on Ending Free Delivery:</b> Even though Wk 16 lift hit 0%, competitor ₹0-fee promos could siphon price-sensitive repeat users. "
     "<i>Mitigation:</i> Retain ₹0 fee only for high-margin carts (₹700+ threshold) or loyalty pass members, where goods margin absorbs the ₹25 waiver."),
    ("<b>• Unmodeled Night Overheads & Refund Recovery:</b> Cost sheet excludes dark-store security, electricity, and shrinkage; full unrecovered refund loss lowers Night CM by ₹12.92/order "
     "(vs ₹2.84 at 22% GM loss). <i>Mitigation:</i> Audit true night opex and refund root causes (2–4 AM spikes to 3.26% at 3 AM) before expanding beyond 6 stores."),
    ("<b>• Next Action:</b> Switch off free delivery on Monday (Day 1); pilot 1 store each in GUR/HYD and 2 in BLR/MUM (Weeks 17–20); review on-time %, refund %, and orders/SN at Day 30. "
     "Rollback trigger: Night on-time % &lt; 65% or demand retention &lt; 70%."),
]
for rk in risks:
    m_story.append(Paragraph(rk, ParagraphStyle("rb", fontName="DV", fontSize=7.1, leading=9.5, spaceAfter=1.6, textColor=colors.HexColor("#1E293B"))))

memo_doc.build(m_story)
print("Saved:", memo_path)

# ===========================================================================
# 2) COMPREHENSIVE TECHNICAL & BUSINESS REPORT PDF (M1–M7 + Bonus)
# ===========================================================================
rep_path = os.path.join(DOCS, "Zippto_Night_Owl_Report.pdf")
rep_doc = SimpleDocTemplate(
    rep_path, pagesize=A4,
    leftMargin=1.5*cm, rightMargin=1.5*cm, topMargin=1.5*cm, bottomMargin=1.6*cm,
    title="Zippto Night Owl — Full Analytics Report",
)
r_story = []

# Cover / Title Block
r_story.append(Paragraph("ZIPPTO NIGHT OWL · ROUND 2 DATA ANALYST SUBMISSION", ST["kicker"]))
r_story.append(Paragraph("Should Zippto Kill, Keep, or Fix Midnight-to-4 AM Delivery?", ST["title"]))
r_story.append(Paragraph(
    "A full-stack data audit, unit economics build-up, causal A/B experiment readout, scenario simulation, "
    "and strategic recommendation across 340,249 raw order rows (16 weeks, 4 cities, 42,000 customers).",
    ST["subtitle"]
))
r_story.append(HRFlowable(width="100%", thickness=1.5, color=NAVY, spaceAfter=10))

# Executive Verdict Table
v_tbl = Table([[Paragraph(
    "<b>Executive Verdict — FIX & KEEP:</b> Night delivery currently loses <b>-₹21.52/order (-₹6.32L over 8 weeks; -₹41.2L/yr)</b>, "
    "but variable margin is strongly positive (<b>+₹48.71/order blended; +₹61.99 control</b>). "
    "Ending the free-delivery waiver (whose +36.6% novelty lift vanished to <b>-0.03% by Week 16</b>) and consolidating active night stores "
    "from <b>16 to 6</b> (2/city in Bengaluru & Mumbai, 1/city in Gurugram & Hyderabad) flips the business to "
    "<b>+₹6.66L / 8 weeks (+₹43.4L/yr) even at 85% demand retention</b>.",
    ST["body"]
)]], colWidths=[18.0*cm])
v_tbl.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,-1), GREEN_BG),
    ("LINEBEFORE", (0,0), (0,-1), 4, TEAL),
    ("BOX", (0,0), (-1,-1), 0.5, TEAL),
    ("TOPPADDING", (0,0), (-1,-1), 8), ("BOTTOMPADDING", (0,0), (-1,-1), 8),
    ("LEFTPADDING", (0,0), (-1,-1), 10), ("RIGHTPADDING", (0,0), (-1,-1), 10),
]))
r_story.append(v_tbl)
r_story.append(Spacer(1, 8))

# M3: Answer Table right up front for easy grading!
r_story.append(Paragraph("M3 · The 12 Business Questions — Answer Table", ST["h1"]))
r_story.append(Paragraph("All answers computed in DuckDB SQL on cleaned, deduplicated, non-test DELIVERED orders (IST), with refunds linked to base orders.", ST["body_sm"]))
ans_data = [["Q#", "Business Question", "Answer"]]
for _, row in answers_df.iterrows():
    ans_text = str(row["Answer"]).replace("Rs ", "₹")
    ans_data.append([f"Q{int(row['Q#'])}", str(row["Question"]), ans_text])
r_story.append(styled_table(ans_data, [0.9*cm, 7.6*cm, 9.5*cm], font_size=7.4, align_left_cols=(1, 2)))
r_story.append(Spacer(1, 4))
r_story.append(Paragraph("Full SQL queries for Q1–Q12 are stored in <b>sql/02_questions.sql</b> and replicated interactively inside the Streamlit dashboard.", ST["caption"]))

r_story.append(PageBreak())

# M1: Data Quality
r_story.append(Paragraph("M1 · Data Quality Audit & Cleaning Pipeline", ST["h1"]))
r_story.append(Paragraph(
    "Raw dataset (`orders.csv`: 340,249 rows, `customers.csv`: 42,000, `stores.csv`: 28, `riders.csv`: 240, `experiment_assignment.csv`: 42,000) "
    "contained <b>five deliberate real-world data traps</b> — four of which materially distort night-vs-day conclusions if missed.", ST["body"]
))
dq_rows = [
    ["Issue", "Raw / Affected", "Fix Applied", "Impact if Missed"],
    ["Mixed UTC & IST\ntimestamps", "102,224 raw rows\n(100% legacy_pos)", "Detect trailing `Z` and add +330 min (+5:30) to convert UTC → IST.", "12,071 post-launch delivered orders flip night/day (8,769 night→day, 3,302 day→night)."],
    ["Duplicate order_id\nacross systems", "3,702 dup pairs\n(340,249 → 336,547)", "ROW_NUMBER() partitioned by order_id keeping `app` row over `legacy_pos`.", "Naive drop_duplicates() removes only 1,133 exact rows, leaving 2,569 hidden dups!"],
    ["Inconsistent city\nspellings", "102,359 raw rows\n(13 raw values)", "LOWER(TRIM()) + mapping to Bengaluru, Mumbai, Gurugram, Hyderabad.", "City splits into 13 fragments (e.g. BLR/Bangalore/bengaluru , Bombay/mumbai)."],
    ["QA test orders\n(is_test = TRUE)", "917 raw rows\n(900 after dedup)", "Exclude `is_test = TRUE` (100% are `customer_id = C_TEST_QA`).", "Inflates delivered count by 869 orders & adds orphan IDs absent from customers.csv."],
    ["Refund negative rows\n(+6h timestamp lag)", "10,128 raw rows\n(10,005 unique -R)", "Strip `-R` suffix; join on base `order_id` to inherit base date, city & night flag.", "4,303 refunds flip night/day & 33 cross launch boundary; night refund GMV inflates ₹3.79L → ₹5.17L!"],
    ["Cancelled orders\n(non-delivered)", "8,793 raw rows\n(8,661 after dedup)", "Exclude from delivered-order KPIs per brief definitions.", "Distorts AOV, on-time % (NULL delivered_minutes), and order counts."],
]
r_story.append(styled_table(dq_rows, [3.1*cm, 2.8*cm, 5.9*cm, 6.2*cm], font_size=7.0, align_left_cols=(0, 2, 3)))
r_story.append(Spacer(1, 6))
r_story.append(Image(os.path.join(CHARTS, "01_data_quality.png"), width=17.8*cm, height=6.8*cm))
r_story.append(Paragraph("Note on Q10 dedup ordering: deduplicating all rows first removes 3,702 duplicate rows (17 of which are test-order pairs). Filtering `is_test=TRUE` first removes 3,685 duplicates. Both produce the identical 316,981 cleaned delivered orders (143,255 pre-launch; 173,726 post-launch). Post-cleaning checks confirm 0 order-vs-store city mismatches, 0 unmapped cities, 0 NULL delivered_minutes, and 0 difference within duplicate pairs after standardization.", ST["caption"]))

# M2: Unit Economics
r_story.append(Paragraph("M2 · Unit Economics & Contribution Margin Build-Up", ST["h1"]))
r_story.append(Paragraph(
    "Formula per `cost_sheet.json`: <b>Net Revenue = 22% × (GMV − Discount) + Delivery Fee</b>. "
    "<b>Contribution Margin = Net Revenue − Rider Cost (₹58 night / ₹42 late-eve / ₹34 day) − Packaging (₹7) − Night Store Fixed Cost (₹2,300/store-night across 16 stores × 56 nights = ₹20,60,800)</b>. "
    "All 896 possible store-nights had ≥10 orders (min 10, max 66, avg 32.75), yet we still compute fixed cost via a full calendar spine (`store_night_spine`) so zero-order store-nights are never silently dropped.",
    ST["body"]
))
r_story.append(Image(os.path.join(CHARTS, "02_night_waterfall.png"), width=17.6*cm, height=8.2*cm))

r_story.append(Paragraph("City × Period & Refund Sensitivity Summary (Since Launch, Weeks 9–16)", ST["h2"]))
c_rows = [["City", "Period", "Orders", "Ord/SN", "AOV", "Fee", "Net Rev", "Rider+Pkg", "Var CM", "Store Cost", "CM/Ord", "CM (22% Ref Adj)"]]
for _, rr in ue_cp.sort_values(["period", "cm_per_order"], ascending=[False, True]).iterrows():
    c_rows.append([
        rr["city"], rr["period"], f"{int(rr['orders']):,}",
        f"{rr['avg_orders_per_store_night']:.1f}" if rr["period"]=="Night" else "—",
        f"₹{rr['avg_gmv']:.0f}", f"₹{rr['avg_delivery_fee']:.1f}", f"₹{rr['avg_net_revenue']:.1f}",
        f"₹{rr['avg_rider_cost']+rr['avg_packaging_cost']:.1f}", f"₹{rr['var_cm_per_order']:+.2f}",
        f"₹{rr['avg_store_cost']:.2f}", f"₹{rr['cm_per_order']:+.2f}", f"₹{rr['cm_refund_adj_per_order']:+.2f}"
    ])
r_story.append(styled_table(c_rows, [2.0*cm, 1.1*cm, 1.3*cm, 1.2*cm, 1.2*cm, 1.1*cm, 1.4*cm, 1.5*cm, 1.5*cm, 1.6*cm, 1.6*cm, 2.5*cm], font_size=6.6, align_left_cols=(0, 1)))
r_story.append(Spacer(1, 5))
r_story.append(Image(os.path.join(CHARTS, "03_city_economics.png"), width=17.8*cm, height=6.9*cm))
r_story.append(Paragraph("Key insight: Under blended fees, EVERY city looks negative — but Bengaluru is only ₹1.77 shy of breakeven, and store SBEN01 is already profitable (+₹0.25/order). Under control ₹25 fee, Bengaluru (+₹10.58) and Mumbai (+₹4.31) are positive while Gurugram (-₹37.14) and Hyderabad (-₹38.24) generate 83.8% of losses.", ST["caption"]))

r_story.append(Image(os.path.join(CHARTS, "04_hour_band_economics.png"), width=17.2*cm, height=7.6*cm))
r_story.append(Image(os.path.join(CHARTS, "08_weekly_and_ops.png"), width=17.6*cm, height=6.5*cm))
r_story.append(Paragraph("Critical SLA caveat: Night's higher on-time % (80.31% vs 66.58% day) is an artifact of its looser 15-minute promised SLA (vs 10-minute day SLA). Actual average delivery time is 3.39 minutes slower at night (12.51 min vs 9.12 min).", ST["caption"]))

r_story.append(PageBreak())

# M4: Experiment Readout
r_story.append(Paragraph("M4 · Free-Delivery Experiment Readout & Novelty Analysis", ST["h1"]))
exp = res["experiment"]
r_story.append(Paragraph(
    f"<b>Setup & Randomization:</b> 42,000 customers randomized on 28 Sep 2026 into <b>free_delivery</b> (₹0 fee, n={exp['srm']['n_free_delivery']:,}, {exp['srm']['share_free_delivery_pct']:.2f}%) "
    f"vs <b>control</b> (₹25 fee, n={exp['srm']['n_control']:,}). <b>Zero contamination:</b> 100% of treatment night orders paid ₹0; 100% of control paid ₹25. "
    f"<b>SRM check:</b> χ²={exp['srm']['chi2']}, p={exp['srm']['p_value']} (PASS). City balance: χ²={exp['city_balance']['chi2']}, p={exp['city_balance']['p_value']} (PASS). "
    f"Pre-launch orders (p=0.826), GMV (p=0.534), and refunds (p=0.136) are balanced. "
    f"<b>Tenure check:</b> Treatment users had -2.95 fewer days of tenure (p=0.0088, borderline across 5 checks). "
    f"A covariate-adjusted HC3 OLS regression (controlling for tenure + city + pre-launch orders) gives treatment coef = <b>+{supp['ols_treat_adj']['coef']:.6f}</b> (p={supp['ols_treat_adj']['p_value']:.2e}) vs unadjusted <b>+0.096577</b> — confirming zero material bias.",
    ST["body"]
))
exp_rows = [["Metric (8 Weeks, ITT / Order)", "Free Delivery", "Control", "Diff", "Lift %", "95% CI", "p-value"]]
for m in exp["itt_metrics"][:8] + [exp["order_metrics"][0], exp["order_metrics"][4], exp["order_metrics"][6], exp["order_metrics"][7]]:
    pv = f"{m['p_value']:.2e}" if m["p_value"] < 0.001 else f"{m['p_value']:.4f}"
    ci = f"[{m['ci_95_low']:.3f}, {m['ci_95_high']:.3f}]"
    lf = f"{m['lift_pct']:+.2f}%" if m["lift_pct"] is not None else "—"
    exp_rows.append([m["metric"], f"{m['free_delivery']:.4f}", f"{m['control']:.4f}", f"{m['diff']:+.4f}", lf, ci, pv])
r_story.append(styled_table(exp_rows, [5.6*cm, 2.0*cm, 1.9*cm, 1.8*cm, 1.6*cm, 3.0*cm, 2.1*cm], font_size=6.5, align_left_cols=(0,)))
r_story.append(Spacer(1, 5))
r_story.append(Image(os.path.join(CHARTS, "05_experiment_novelty.png"), width=17.8*cm, height=7.0*cm))
r_story.append(Paragraph(
    "<b>Why the experiment tells a cautionary tale:</b> Pooling all 8 weeks reports a glowing +14.85% lift (bootstrap 95% CI [+10.27%, +19.91%]; Mann-Whitney U p=0.016). "
    "Disaggregating by week exposes a textbook <b>novelty effect</b>: linear slope = <b>-4.26 pp/week (R²=0.814, p=0.0022)</b>. "
    "The treatment group fell from 0.1084 orders/user (Wk 9) to 0.0842 (Wk 16), converging exactly onto control's flat baseline (0.0794 → 0.0843, slope p=0.228). "
    "Across the treatment arm, waiving ₹3,93,850 in delivery fees yielded ~2,037 incremental orders at a cost of <b>₹129.23 in lost variable CM per incremental order</b>.",
    ST["body"]
))

# Strategic Scenarios
r_story.append(Paragraph("Strategic Options & Elasticity-Adjusted Scenario Analysis", ST["h1"]))
r_story.append(Image(os.path.join(CHARTS, "06_strategic_scenarios.png"), width=17.6*cm, height=8.1*cm))
r_story.append(Paragraph(
    "Scenarios above use the <b>control-group ordering rate</b> (27,308 orders / 8 weeks across 42,000 users) whenever free delivery is removed, "
    "rather than naively holding treatment volume constant. Retaining 85% of control volume after consolidating from 16 → 6 night stores "
    "(to account for wider delivery radii) still delivers <b>+₹6.66L over 8 weeks (+₹43.4L/yr)</b> — an <b>+₹84.6L/yr swing</b> versus status quo.",
    ST["body_sm"]
))

# Bonus Analyses
r_story.append(PageBreak())
r_story.append(Paragraph("Bonus Analyses · Day-Order Habit (DiD) & 4-Week Demand Forecast", ST["h1"]))
r_story.append(Image(os.path.join(CHARTS, "07_forecast_and_habit.png"), width=17.8*cm, height=6.8*cm))
r_story.append(Paragraph(
    "<b>1. Do night users order more during the day too?</b> Neither an observational pre/post Difference-in-Differences "
    "(night buyers vs non-night buyers: Δday orders = <b>-0.053, p=0.089</b>; Δday GMV = -₹31.69, p=0.110) nor the causal ITT DiD "
    "(free_delivery vs control: Δday orders = <b>+0.039, p=0.125</b>) finds statistically significant day-time habit spillover or cannibalization.",
    ST["body"]
))
r_story.append(Paragraph(
    "<b>2. 4-Week Night Demand Forecast (Weeks 17–20):</b> OLS with linear trend + day-of-week seasonality achieves "
    "<b>MAE = 23.6 orders/day, MAPE = 4.61%</b> on Weeks 15–16 holdout backtest. Forecast = <b>13,433 night orders</b> (~479.8/day, 30.0/store-night). "
    "Crucial caveat: the negative blended trend (-1.053 orders/day, p&lt;0.001) comes from free-delivery novelty decay; control demand alone is flat/slightly growing (+0.199/day, p=0.155).",
    ST["body"]
))
r_story.append(Paragraph(
    "<b>3. Interactive 'Ask the Data' Chat (Bonus):</b> Built into Tab 6 of the Streamlit dashboard (`dashboard/app.py`), supporting plain-English questions "
    "and safe read-only custom SQL (`SELECT`/`WITH`) executed live against `zippto.duckdb` with instant charts.",
    ST["body"]
))

# M7: AI Judgment
r_story.append(Paragraph("M7 · AI Judgment: Where AI Helped, How We Checked It, & Where It Was Wrong", ST["h1"]))
ai_rows = [
    ["Area", "Specific Example"],
    ["Where AI Helped",
     "Accelerated DuckDB SQL scaffolding for the 12 questions, vectorized SciPy/Statsmodels experiment checks (Welch t-test, bootstrap CIs, HC3 OLS, DiD), "
     "publication-quality matplotlib/Plotly layouts, and building the 6-tab Streamlit dashboard + read-only SQL chat assistant in one reproducible pipeline."],
    ["How We Verified Everything",
     "(1) Cross-checked duplicate pair equality across all 13 columns after city + timezone standardization (0 differences across all 3,702 pairs). "
     "(2) Asserted 0 order-vs-store city mismatches, 0 unmapped cities, and 0 treatment/control fee contamination (100% ₹0 vs 100% ₹25). "
     "(3) Confirmed dedup-order sensitivity (3,702 vs 3,685 removing test first — same 316,981 delivered orders). "
     "(4) Verified tenure imbalance via HC3 covariate-adjusted OLS (+0.0968 vs +0.0966 unadjusted). "
     "(5) Visually inspected rendered PNG charts to catch overlapping legend/axis labels and clipped titles."],
    ["One Place AI Was Wrong\n(Caught & Corrected)",
     "<b>Error 1 — Naive elasticity in first scenario pass:</b> In the initial draft of `build_pipeline.py`, our 'End free delivery (₹25 fee for all)' "
     "scenario held total orders fixed at 29,343 — implicitly assuming ZERO demand drop after removing a ₹25 waiver that lifted 8-week orders by +14.85%! "
     "We caught this contradiction, wrote `supplemental_checks.py`, and re-anchored all scenarios to the actual control demand rate (27,308 orders / 8 weeks) "
     "plus 85% and 75% retention sensitivities for store consolidation. "
     "<b>Error 2 — Zero-variance crash & blended forecast interpretation:</b> `welch_test()` initially threw a ZeroDivisionError on `delivery_fee` because treatment had exact variance 0. "
     "More subtly, the blended forecast initially showed a -1.05 orders/day decline; checking control vs treatment separately proved organic demand is actually flat (+0.20/day, p=0.155)."],
]
r_story.append(styled_table(ai_rows, [3.6*cm, 14.4*cm], font_size=7.4, align_left_cols=(0, 1)))

r_story.append(Spacer(1, 8))
r_story.append(Paragraph("Deliverables & Reproducibility Map", ST["h2"]))
repo_map = [
    ["File / Folder", "Contents"],
    ["sql/01_clean.sql & 02_questions.sql", "Full DuckDB cleaning pipeline & exact SQL queries for Q1–Q12"],
    ["scripts/build_pipeline.py & supplemental_checks.py", "End-to-end analysis, stats, bootstrap, DiD, OLS, forecast & scenarios"],
    ["dashboard/app.py", "6-tab interactive Streamlit app (M5 filters, drill-down, simulator, Ask the Data chat)"],
    ["notebooks/zippto_night_owl_analysis.ipynb", "Reproducible Jupyter notebook walkthrough"],
    ["docs/CFO_Memo_1Page.pdf & cfo_memo.md", "1-page executive CFO decision memorandum (M6)"],
    ["outputs/ & data/processed/zippto.duckdb", "Clean Parquet/DuckDB tables, answer_table.csv, JSON results, 8 PNG charts"],
]
r_story.append(styled_table(repo_map, [7.2*cm, 10.8*cm], font_size=7.3, align_left_cols=(0, 1)))

rep_doc.build(r_story, onFirstPage=footer, onLaterPages=footer)
print("Saved:", rep_path)

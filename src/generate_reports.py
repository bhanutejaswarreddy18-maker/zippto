"""Generate publication-grade Matplotlib/Seaborn figures and ReportLab PDF reports.

Outputs:
- reports/figures/*.png
- reports/Zippto_Night_Owl_CFO_Memo.pdf       (strictly 1 page)
- reports/Zippto_Night_Owl_Final_Report.pdf   (comprehensive multi-page portfolio report)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DATA_PROCESSED_DIR, FIGURES_DIR, HOUR_BAND_ORDER, REPORTS_DIR

# Brand palette
DARK_NAVY = "#0F172A"
TEAL = "#0F766E"
INDIGO = "#4F46E5"
CRIMSON = "#DC2626"
AMBER = "#D97706"
EMERALD = "#059669"
SLATE_BG = "#F8FAFC"
BORDER_HEX = "#CBD5E1"


def _register_unicode_fonts() -> tuple[str, str]:
    """Register a Unicode TTF font so the Indian Rupee symbol (₹) renders cleanly."""
    mpl_fonts = Path(matplotlib.__file__).resolve().parent / "mpl-data" / "fonts" / "ttf"
    regular = mpl_fonts / "DejaVuSans.ttf"
    bold = mpl_fonts / "DejaVuSans-Bold.ttf"
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("DejaVu", str(regular)))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(bold)))
        return "DejaVu", "DejaVu-Bold"
    return "Helvetica", "Helvetica-Bold"


def generate_figures(summary: dict) -> dict[str, Path]:
    """Generate clean, high-DPI Matplotlib/Seaborn charts for reports and README."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", font_scale=0.95)
    plt.rcParams["axes.edgecolor"] = "#CBD5E1"
    plt.rcParams["axes.linewidth"] = 0.8
    plt.rcParams["figure.facecolor"] = "white"

    delivered = pd.read_parquet(DATA_PROCESSED_DIR / "orders_delivered_clean.parquet")
    sl = delivered.loc[delivered["since_launch"]].copy()
    paths: dict[str, Path] = {}

    # 1. Orders by Hour (Night vs Day)
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    hr = sl.groupby(["hour", "period"], as_index=False)["order_id"].count()
    bar_colors = [INDIGO if p == "Night" else TEAL for p in hr["period"]]
    ax.bar(hr["hour"], hr["order_id"], color=bar_colors, edgecolor="none", width=0.78)
    ax.axvspan(-0.5, 3.5, color=INDIGO, alpha=0.07, label="Night Window (00:00–04:00 IST)")
    ax.axvspan(3.5, 5.5, color="#94A3B8", alpha=0.14, label="Closed (04:00–06:00 IST)")
    ax.set_xticks(range(24))
    ax.set_xlabel("Hour of Day (IST)")
    ax.set_ylabel("Delivered Orders (W9–W16)")
    ax.set_title("Post-Launch Order Distribution by Hour (Night = 16.89% of Orders)", fontweight="bold", color=DARK_NAVY)
    ax.legend(frameon=False, loc="upper left", fontsize=8.5)
    sns.despine(ax=ax)
    p1 = FIGURES_DIR / "01_orders_by_hour.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=180)
    plt.close(fig)
    paths["orders_by_hour"] = p1

    # 2. Night Contribution Margin by City + Store-Night Fixed Cost
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.8, 3.7))
    cn = pd.DataFrame(summary["unit_economics"]["by_city_night"]).sort_values("cm_per_order")
    colors_cm = [CRIMSON if v < -20 else AMBER for v in cn["cm_per_order"]]
    bars = ax1.barh(cn["city"], cn["cm_per_order"], color=colors_cm, height=0.58)
    ax1.axvline(0, color=DARK_NAVY, linewidth=1)
    for bar, val in zip(bars, cn["cm_per_order"]):
        if val > -15:
            ax1.text(val - 1.5, bar.get_y() + bar.get_height()/2, f"₹{val:.2f}", va="center", ha="right", fontsize=8.0, fontweight="bold", color=DARK_NAVY)
        else:
            ax1.text(val + 1.5, bar.get_y() + bar.get_height()/2, f"₹{val:.2f}", va="center", ha="left", fontsize=8.0, fontweight="bold", color="white")
    ax1.set_xlim(-66, 6)
    ax1.set_title("CM per Night Order by City (₹)", fontweight="bold", color=DARK_NAVY)
    ax1.set_xlabel("Contribution Margin / Order (₹)")
    sns.despine(ax=ax1)

    sn = pd.DataFrame(summary["unit_economics"]["by_store_night_city"]).sort_values("avg_orders_per_store_night")
    b2 = ax2.barh(sn["city"], sn["avg_orders_per_store_night"], color=[CRIMSON, CRIMSON, TEAL, TEAL], height=0.58)
    ax2.axvline(summary["unit_economics"]["breakeven_orders_per_store_night_current"], color=DARK_NAVY, linestyle="--", linewidth=1.2, label="Current BE (47.2)")
    ax2.axvline(37.0, color=EMERALD, linestyle=":", linewidth=1.5, label="₹25 Fee BE (37.0)")
    for bar, val in zip(b2, sn["avg_orders_per_store_night"]):
        ax2.text(val + 0.8, bar.get_y() + bar.get_height()/2, f"{val:.1f}", va="center", fontsize=8.5, fontweight="bold")
    ax2.set_xlim(0, 58)
    ax2.set_title("Orders per Store-Night vs Break-Even", fontweight="bold", color=DARK_NAVY)
    ax2.set_xlabel("Avg Orders / Store-Night (4 stores × 56 nights)")
    ax2.legend(frameon=True, facecolor="white", framealpha=0.92, edgecolor="#E2E8F0", fontsize=7.5, loc="lower right")
    sns.despine(ax=ax2)

    p2 = FIGURES_DIR / "02_city_night_economics.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=180)
    plt.close(fig)
    paths["city_night_economics"] = p2

    # 3. Night Order Unit Economics Bridge
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    night_r = next(r for r in summary["unit_economics"]["by_period"] if r["period"] == "Night")
    gm_goods = 0.22 * (night_r["gmv_per_order"] - night_r["discount_per_order"])
    steps = [
        ("Goods GM\n(22%)", gm_goods, EMERALD),
        ("+ Delivery\nFee", night_r["delivery_fee_per_order"], EMERALD),
        ("= Net\nRevenue", night_r["net_revenue_per_order"], INDIGO),
        ("- Rider\nCost", -night_r["rider_cost_per_order"], CRIMSON),
        ("- Pack-\naging", -night_r["packaging_cost_per_order"], CRIMSON),
        ("- Night\nStore", -night_r["night_store_cost_per_order"], CRIMSON),
        ("= CM /\nOrder", night_r["cm_per_order"], CRIMSON),
    ]
    running = 0.0
    bottoms, heights, cols, labels = [], [], [], []
    for name, val, col in steps:
        if name.startswith("="):
            bottoms.append(min(0, val))
            heights.append(abs(val))
            running = val
        else:
            bottoms.append(running if val >= 0 else running + val)
            heights.append(abs(val))
            running += val
        cols.append(col)
        labels.append(name)
    x = np.arange(len(steps))
    ax.bar(x, heights, bottom=bottoms, color=cols, width=0.62, edgecolor="white")
    ax.axhline(0, color=DARK_NAVY, linewidth=0.9)
    for i, (name, val, _) in enumerate(steps):
        top = bottoms[i] + heights[i]
        y_txt = top + 3 if val >= 0 else bottoms[i] - 9
        ax.text(i, y_txt, f"₹{val:+.1f}" if not name.startswith("=") else f"₹{val:.1f}",
                ha="center", va="bottom" if val >= 0 else "top", fontsize=8.3, fontweight="bold", color=DARK_NAVY)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8.5)
    ax.set_ylim(-38, 138)
    ax.set_ylabel("₹ per Night Order")
    ax.set_title("Night Order Contribution Margin Bridge (Variable CM = +₹48.71 | Final CM = -₹21.52)", fontweight="bold", color=DARK_NAVY)
    sns.despine(ax=ax)
    p3 = FIGURES_DIR / "03_unit_economics_bridge.png"
    fig.tight_layout()
    fig.savefig(p3, dpi=180)
    plt.close(fig)
    paths["unit_economics_bridge"] = p3

    # 4. Experiment Novelty Decay (Weeks 9–16)
    fig, ax = plt.subplots(figsize=(8.6, 3.7))
    wk_exp = pd.DataFrame(summary["experiment"]["weekly_novelty"])
    yerr_low = wk_exp["lift_pct"] - wk_exp["ci_95_lift_low_pct"]
    yerr_high = wk_exp["ci_95_lift_high_pct"] - wk_exp["lift_pct"]
    ax.errorbar(
        wk_exp["week_number"],
        wk_exp["lift_pct"],
        yerr=[yerr_low, yerr_high],
        fmt="-o",
        color=INDIGO,
        ecolor="#94A3B8",
        elinewidth=1.6,
        capsize=4,
        linewidth=2.4,
        markersize=7,
        label="Weekly Lift % (with 95% CI)",
    )
    trend = summary["experiment"]["novelty_trend"]
    x_tr = wk_exp["week_number"].values
    y_tr = trend["intercept"] + trend["slope_pp_per_week"] * (wk_exp["launch_week"].values)
    ax.plot(x_tr, y_tr, "--", color=CRIMSON, linewidth=1.6, label=f"Linear Trend ({trend['slope_pp_per_week']:.2f} pp/wk, R²={trend['r_squared']:.2f})")
    ax.axhline(0, color=DARK_NAVY, linewidth=0.9, linestyle=":")
    for r in wk_exp.itertuples():
        ax.text(r.week_number, r.ci_95_lift_high_pct + 1.5, f"{r.lift_pct:+.1f}%", ha="center", fontsize=8, fontweight="bold")
    ax.set_xticks(wk_exp["week_number"])
    ax.set_xticklabels([f"W{w}\n(LW{w-8})" for w in wk_exp["week_number"]])
    ax.set_ylabel("Night Orders / Assigned User Lift (%)")
    ax.set_title("Free-Delivery Experiment Novelty Decay: +36.6% (W9) → -0.03% (W16)", fontweight="bold", color=DARK_NAVY)
    ax.set_ylim(-14, 54)
    ax.legend(frameon=False, fontsize=8.5, loc="upper right")
    sns.despine(ax=ax)
    p4 = FIGURES_DIR / "04_experiment_novelty_decay.png"
    fig.tight_layout()
    fig.savefig(p4, dpi=180)
    plt.close(fig)
    paths["experiment_novelty"] = p4

    # 5. SLA Promise Illusion & Refund Rate Comparison
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.8, 3.5))
    periods = ["Night\n(15-min SLA)", "Day\n(10-min SLA)"]
    ontime = [summary["questions"]["q5_night_on_time_pct"], summary["questions"]["q5_day_on_time_pct"]]
    del_mins = [
        float(sl.loc[sl["is_night"], "delivered_minutes"].mean()),
        float(sl.loc[~sl["is_night"], "delivered_minutes"].mean()),
    ]
    x = np.arange(2)
    w = 0.35
    b_a = ax1.bar(x - w/2, ontime, w, color=INDIGO, label="On-Time %")
    ax1_t = ax1.twinx()
    b_b = ax1_t.bar(x + w/2, del_mins, w, color=AMBER, label="Avg Delivery Min")
    for b, v in zip(b_a, ontime):
        ax1.text(b.get_x() + b.get_width()/2, v + 1.5, f"{v:.1f}%", ha="center", fontsize=8.3, fontweight="bold")
    for b, v in zip(b_b, del_mins):
        ax1_t.text(b.get_x() + b.get_width()/2, v + 0.3, f"{v:.2f}m", ha="center", fontsize=8.3, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(periods)
    ax1.set_ylim(0, 100)
    ax1_t.set_ylim(0, 18)
    ax1.set_ylabel("On-Time %", color=INDIGO)
    ax1_t.set_ylabel("Actual Minutes", color=AMBER)
    ax1.set_title("SLA Window vs Actual Delivery Speed", fontweight="bold", color=DARK_NAVY)

    rf_vals = [summary["questions"]["q9_night_refund_rate_pct"], summary["questions"]["q9_day_refund_rate_pct"]]
    b_r = ax2.bar(["Night (00–04)", "Day (06–24)"], rf_vals, color=[CRIMSON, TEAL], width=0.5)
    for b, v in zip(b_r, rf_vals):
        ax2.text(b.get_x() + b.get_width()/2, v + 0.08, f"{v:.2f}%", ha="center", fontsize=9, fontweight="bold")
    ax2.set_ylim(0, 3.6)
    ax2.set_ylabel("Refunded GMV as % of GMV")
    ax2.set_title("Parent-Linked Refund Rate (1.5× Higher at Night)", fontweight="bold", color=DARK_NAVY)
    sns.despine(ax=ax2)

    p5 = FIGURES_DIR / "05_sla_and_refunds.png"
    fig.tight_layout()
    fig.savefig(p5, dpi=180)
    plt.close(fig)
    paths["sla_refunds"] = p5

    # 6. 4-Week Night Demand Forecast
    fig, ax = plt.subplots(figsize=(8.6, 3.5))
    fh = pd.DataFrame(summary["bonus"]["forecast_history_daily"])
    ff = pd.DataFrame(summary["bonus"]["forecast_next_28d"])
    fh["dt"] = pd.to_datetime(fh["date"])
    ff["dt"] = pd.to_datetime(ff["date"])
    ax.plot(fh["dt"], fh["actual_orders"], color=INDIGO, linewidth=1.8, label="Actual Daily Night Orders (W9–W16)")
    ax.plot(ff["dt"], ff["forecast_orders"], color=EMERALD, linewidth=2.2, linestyle="--", label="28-Day Forecast (W17–W20)")
    ax.fill_between(ff["dt"], ff["lower_95"], ff["upper_95"], color=EMERALD, alpha=0.16, label="95% Prediction Interval")
    ax.axvline(fh["dt"].max(), color=AMBER, linestyle=":", linewidth=1.4, label="Forecast Start")
    ax.set_ylabel("Daily Night Orders")
    ax.set_title(
        f"4-Week Night Demand Forecast — Damped Holt-Winters (Holdout MAPE = {summary['bonus']['forecast_validation']['mape_pct']:.2f}%)",
        fontweight="bold", color=DARK_NAVY,
    )
    ax.legend(frameon=False, fontsize=8.2, loc="upper right")
    fig.autofmt_xdate()
    sns.despine(ax=ax)
    p6 = FIGURES_DIR / "06_night_demand_forecast.png"
    fig.tight_layout()
    fig.savefig(p6, dpi=180)
    plt.close(fig)
    paths["forecast"] = p6

    return paths


def _table_style(font: str, font_bold: str, header_bg=DARK_NAVY) -> TableStyle:
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), font_bold),
        ("FONTNAME", (0, 1), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 7.6),
        ("LEADING", (0, 0), (-1, -1), 9.6),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(SLATE_BG)]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor(BORDER_HEX)),
        ("TOPPADDING", (0, 0), (-1, -1), 3.8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ])


def build_cfo_memo_pdf(summary: dict, fig_paths: dict[str, Path], font: str, font_bold: str) -> Path:
    """Build a crisp, strictly ONE-PAGE CFO Decision Memo PDF."""
    out_path = REPORTS_DIR / "Zippto_Night_Owl_CFO_Memo.pdf"
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=13 * mm,
        rightMargin=13 * mm,
        topMargin=9 * mm,
        bottomMargin=8 * mm,
        title="Zippto Night Owl — CFO Decision Memo",
    )

    h_title = ParagraphStyle("title", fontName=font_bold, fontSize=13.5, textColor=colors.HexColor(DARK_NAVY), spaceAfter=1.5)
    h_sub = ParagraphStyle("sub", fontName=font, fontSize=7.4, textColor=colors.HexColor("#475569"), spaceAfter=3)
    h_sec = ParagraphStyle("sec", fontName=font_bold, fontSize=8.6, textColor=colors.HexColor(INDIGO), spaceBefore=4.5, spaceAfter=2)
    body = ParagraphStyle("body", fontName=font, fontSize=7.4, leading=9.4, textColor=colors.HexColor("#1E293B"), spaceAfter=2)
    bullet = ParagraphStyle("bullet", fontName=font, fontSize=7.2, leading=9.1, leftIndent=9, textColor=colors.HexColor("#1E293B"), spaceAfter=1.5)
    small = ParagraphStyle("small", fontName=font, fontSize=6.3, leading=7.8, textColor=colors.HexColor("#64748B"))

    story = []
    # Header
    story.append(Paragraph("ZIPPTО  |  CFO DECISION MEMO — NIGHT OWL (00:00–04:00 IST)", h_title))
    story.append(Paragraph("<b>To:</b> Chief Financial Officer &amp; Executive Committee  |  <b>From:</b> Senior Data Analyst  |  <b>Date:</b> December 2026  |  <b>Scope:</b> 316,981 Cleaned Orders (W1–W16)", h_sub))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor(INDIGO), spaceAfter=5))

    # Executive Recommendation box
    rec_tbl = Table(
        [[Paragraph(
            "<b>EXECUTIVE RECOMMENDATION: DO NOT STOP NIGHT OWL — RESTRUCTURE &amp; OPTIMIZE IT.</b><br/>"
            "End blanket free night delivery immediately, keep all 4 Bengaluru &amp; Mumbai stores open at a ₹25 night delivery fee, "
            "and consolidate Gurugram &amp; Hyderabad from 4 → 2 night-enabled stores. This flips Night Owl from a "
            "<b>-₹6.32 L / 8-week loss</b> to a <b>projected +₹1.81 L to +₹2.77 L / 8-week profit (+₹11.8 L to +₹18.0 L annualized)</b> "
            "while preserving 85.7% repeat-customer habit.",
            ParagraphStyle("rec", fontName=font, fontSize=8.2, leading=10.8, textColor=colors.HexColor("#0F172A")),
        )]],
        colWidths=[doc.width],
    )
    rec_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EEF2FF")),
        ("BOX", (0, 0), (-1, -1), 0.9, colors.HexColor(INDIGO)),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(rec_tbl)

    # 1. Three Strongest Pieces of Evidence
    story.append(Paragraph("1. THREE STRONGEST PIECES OF EVIDENCE", h_sec))
    story.append(Paragraph(
        "• <b>Night orders are variable-margin positive (+₹48.71/order), NOT structurally broken:</b> Goods GM (₹102.13) + avg fee "
        "(₹11.58) covers rider (₹58) and packaging (₹7). The -₹21.52/order headline loss is driven entirely by fixed night-store costs "
        "(₹2,300/store-night = ₹20.61 L over 8 weeks). <b>Gurugram (-₹2.65 L) &amp; Hyderabad (-₹2.64 L) cause 83.8% of the loss</b>, "
        "averaging only 22.6–23.4 orders/store-night vs 40.1–45.0 in Mumbai &amp; Bengaluru.",
        bullet,
    ))
    story.append(Paragraph(
        "• <b>Free night delivery lift completely decayed to zero:</b> Although 8-week ITT lift averaged <b>+14.85%</b> "
        "(0.7467 vs 0.6501 night orders/user, p = 1.7e-10), weekly lift collapsed from <b>+36.6% (W9) to -0.03% (W16, p = 0.994)</b> "
        "— a linear decay of <b>-4.26 pp/week (R² = 0.81)</b>. It did not lift conversion (+0.35 pp, p = 0.377) and burned "
        "<b>₹198.51 in lost CM per incremental order</b> (-₹4.04 L total incremental CM drag).",
        bullet,
    ))
    story.append(Paragraph(
        "• <b>Real habit exists at night, with zero day cannibalization:</b> Night buyers show an <b>85.72% repeat rate</b> "
        "(7,687 of 8,968 customers placed 2+ night orders; avg 3.27 orders in 8 weeks). Day orders grew +0.79% post-launch "
        "(143.3k → 144.4k), and free delivery showed no statistically significant day-order halo (+0.033 orders/user, p = 0.275).",
        bullet,
    ))

    # Compact dual chart
    img_city = Image(str(fig_paths["city_night_economics"]), width=doc.width * 0.92, height=1.72 * inch)
    story.append(Spacer(1, 2))
    story.append(img_city)

    # 2. Financial Impact Table (wrapped Paragraph cells to prevent overflow)
    story.append(Paragraph("2. FINANCIAL IMPACT — CURRENT ACTUALS VS RESTRUCTURING LEVERS (8-WEEK RUN RATE)", h_sec))
    th_s = ParagraphStyle("th", fontName=font_bold, fontSize=6.8, leading=8.2, textColor=colors.white)
    td_s = ParagraphStyle("td", fontName=font, fontSize=6.8, leading=8.2, textColor=colors.HexColor("#1E293B"))
    def _wrap_table(rows, col_widths, hdr_bg=DARK_NAVY):
        wrapped = [[Paragraph(c, th_s) for c in rows[0]]]
        for r in rows[1:]:
            wrapped.append([Paragraph(c, td_s) for c in r])
        t = Table(wrapped, colWidths=col_widths)
        t.setStyle(_table_style(font, font_bold, header_bg=hdr_bg))
        t.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 2.8), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8)]))
        return t

    fin_data = [
        ["Lever / Scenario", "Avg Fee", "Store Footprint", "BE Ord / Store-Night", "8-Week Night CM", "Annualized vs Now"],
        ["Current Blended Actuals (W9–W16)", "₹11.58", "16 stores (4/city)", "47.2", "-₹6.32 L (-₹7.15 L ref-adj)", "Baseline (-₹41.1 L/yr)"],
        ["Control Pricing Only (₹25 fee)", "₹25.00", "16 stores (4/city)", "37.0", "-₹2.38 L (at 29.3k ord)", "+₹25.6 L/yr uplift"],
        ["₹25 Fee + Drop NIGHT15 Promo", "₹25.00", "16 stores (4/city)", "35.6", "-₹1.68 L (at 29.3k ord)", "+₹30.2 L/yr uplift"],
        ["₹25 Fee + Consolidate GUR & HYD (4→2)", "₹25.00", "12 stores", "37.0", "+₹1.81 L to +₹2.77 L*", "+₹52.9 L to +₹59.1 L/yr"],
    ]
    story.append(_wrap_table(fin_data, [152, 42, 76, 72, 102, 80]))
    story.append(Paragraph("*Assumes 85%–100% of Gurugram/Hyderabad night demand is retained in 2 hub stores; removes ₹5.15 L per 8 weeks in fixed store cost. Excludes minor potential elasticity drop (though W16 free-delivery lift was already -0.03%).", small))

    # 3. Customer Habit, Ops & Risks (side-by-side compact 2-col table)
    story.append(Paragraph("3. CUSTOMER HABIT, OPS QUALITY &amp; KEY RISKS", h_sec))
    two_col = Table(
        [[
            Paragraph(
                "<b>Customer Habit &amp; Operations</b><br/>"
                "• <b>16.89% order share</b> (29,343 night orders; ₹1.39 Cr GMV).<br/>"
                "• <b>85.72% repeat rate</b> signals durable core night cohort.<br/>"
                "• <b>SLA Illusion:</b> Night on-time is 80.3% vs 66.6% day <i>only</i> because night promises <b>15 min vs 10 min day</b>. Actual delivery is slower (12.51 vs 9.12 min).<br/>"
                "• <b>Refund Drag:</b> Night refund rate is <b>2.72%</b> vs 1.81% day (1.50× higher), costing an extra ₹2.84/order in GM loss.",
                ParagraphStyle("tc1", fontName=font, fontSize=7.4, leading=9.6, textColor=colors.HexColor("#1E293B")),
            ),
            Paragraph(
                "<b>Key Risks &amp; Analytical Limitations</b><br/>"
                "• <b>Demand retention:</b> Consolidating 4→2 stores in GUR/HYD may stretch delivery radii and raise ETA/refunds if hubs aren't centrally located.<br/>"
                "• <b>Price elasticity:</b> W16 showed 0% lift from free delivery, but sudden fee hikes above ₹25 could deter marginal buyers.<br/>"
                "• <b>Data scope:</b> Only 8 post-launch weeks observed; long-term LTV, churn, rider attrition &amp; item-level stockouts are not in this dataset.<br/>"
                "• <b>Covariate note:</b> Tenure differed by -2.95 days (p=0.009); pre-launch orders (p=0.826) &amp; GMV (p=0.534) were balanced.",
                ParagraphStyle("tc2", fontName=font, fontSize=7.4, leading=9.6, textColor=colors.HexColor("#1E293B")),
            ),
        ]],
        colWidths=[doc.width / 2.0 - 4, doc.width / 2.0 - 4],
    )
    two_col.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(SLATE_BG)),
        ("BOX", (0, 0), (0, 0), 0.4, colors.HexColor(BORDER_HEX)),
        ("BOX", (1, 0), (1, 0), 0.4, colors.HexColor(BORDER_HEX)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(two_col)

    # 4. Recommended Next Steps (wrapped Paragraph cells)
    story.append(Paragraph("4. RECOMMENDED 90-DAY ACTION PLAN", h_sec))
    steps_data = [
        ["Phase", "Action", "Owner", "Target KPI / Success Gate"],
        ["Days 1–14", "End blanket free night delivery; set ₹25 fee (free only above ₹599 basket threshold) and sunset NIGHT15.", "Growth &amp; Pricing", "Night fee/order ≥ ₹22; AOV lifted toward ₹530+"],
        ["Days 15–45", "Consolidate Gurugram &amp; Hyderabad from 4 → 2 central night-enabled hub stores; monitor ETA &amp; radius.", "Ops &amp; City Heads", "GUR/HYD ord/store-night ≥ 38; fixed cost -₹5.15 L / 8w"],
        ["Days 30–60", "Standardize night picking/QA checklist to close 2.72% → &lt;2.0% refund gap; align honest 12–15 min SLA.", "Supply &amp; Quality", "Refund rate ≤ 2.0%; avg actual delivery ≤ 11.5 min"],
        ["Day 90", "Review city-level CM after restructuring; re-test targeted retention offers only for high-LTV cohorts.", "CFO &amp; Analytics", "Portfolio Night CM positive (&gt; +₹10/order blended)"],
    ]
    story.append(_wrap_table(steps_data, [56, 250, 80, 138], hdr_bg=TEAL))

    story.append(Spacer(1, 5))
    story.append(Paragraph(
        "<i>Prepared from cleaned Zippto Night Owl dataset (v1.1): 340,249 raw rows → 3,702 duplicates removed, 900 test orders removed, "
        "102,224 UTC rows converted to IST, 10,005 refunds linked to parent delivered orders (6-hr lag corrected). "
        "All metrics cross-verified between Python (Pandas) and SQL (SQLite).</i>",
        small,
    ))

    doc.build(story)
    return out_path


def build_final_report_pdf(summary: dict, fig_paths: dict[str, Path], font: str, font_bold: str) -> Path:
    """Build the comprehensive multi-page Zippto Night Owl Final Analytics Report PDF."""
    out_path = REPORTS_DIR / "Zippto_Night_Owl_Final_Report.pdf"
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="Zippto Night Owl — End-to-End Business Analytics Report",
    )

    h1 = ParagraphStyle("h1", fontName=font_bold, fontSize=18, textColor=colors.HexColor(DARK_NAVY), spaceAfter=4)
    h2 = ParagraphStyle("h2", fontName=font_bold, fontSize=12.5, textColor=colors.HexColor(INDIGO), spaceBefore=10, spaceAfter=4)
    h3 = ParagraphStyle("h3", fontName=font_bold, fontSize=9.5, textColor=colors.HexColor(DARK_NAVY), spaceBefore=6, spaceAfter=2.5)
    body = ParagraphStyle("body", fontName=font, fontSize=8.5, leading=11.6, textColor=colors.HexColor("#1E293B"), spaceAfter=4)
    bullet = ParagraphStyle("bullet", fontName=font, fontSize=8.3, leading=11.2, leftIndent=12, textColor=colors.HexColor("#1E293B"), spaceAfter=2.5)
    caption = ParagraphStyle("cap", fontName=font, fontSize=7.2, textColor=colors.HexColor("#64748B"), spaceAfter=5)

    audit = summary["audit"]
    dq = audit["data_quality_issues"]
    cl = audit["cleaned_row_counts"]
    q = summary["questions"]
    ue = summary["unit_economics"]
    exp = summary["experiment"]
    bonus = summary["bonus"]
    answers_df = pd.read_csv(REPORTS_DIR / "business_questions_answers.csv")

    story = []

    # Cover / Executive Header
    story.append(Spacer(1, 18))
    story.append(Paragraph("ZIPPTО  |  NIGHT OWL", ParagraphStyle("kicker", fontName=font_bold, fontSize=11, textColor=colors.HexColor(INDIGO), spaceAfter=6)))
    story.append(Paragraph("End-to-End Business Analytics Report", h1))
    story.append(Paragraph("Profitability, Customer Habit, Operations SLA &amp; Free-Delivery A/B Experiment Evaluation", ParagraphStyle("sub", fontName=font, fontSize=11, textColor=colors.HexColor("#475569"), spaceAfter=10)))
    story.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor(INDIGO), spaceAfter=12))

    # Executive KPI strip
    kpi_tbl = Table(
        [
            ["Delivered Orders (16W)", "Night Share (W9–W16)", "Night CM / Order", "Night Repeat Rate", "Free-Del Lift (8W / W16)"],
            [f"{q['q1_delivered_all_16w']:,}", f"{q['q3_night_share_pct']:.2f}%", f"₹{q['q6_night_cm_per_order']:.2f}", f"{q['q8_night_repeat_rate_pct']:.2f}%", f"+{q['q12_lift_pct']:.2f}% / -0.03%"],
        ],
        colWidths=[doc.width / 5.0] * 5,
    )
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(DARK_NAVY)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), font_bold),
        ("FONTNAME", (0, 1), (-1, 1), font_bold),
        ("FONTSIZE", (0, 0), (-1, 0), 7.5),
        ("FONTSIZE", (0, 1), (-1, 1), 11.5),
        ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor(INDIGO)),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(kpi_tbl)
    story.append(Spacer(1, 10))

    story.append(Paragraph("Executive Summary &amp; Strategic Verdict", h2))
    story.append(Paragraph(
        "Eight weeks ago (28 September 2026, 00:00 IST), Zippto launched <b>Night Owl</b> — midnight-to-4 AM grocery delivery across "
        "four cities (Bengaluru, Mumbai, Gurugram, Hyderabad) using 16 night-enabled dark stores (4 per city) alongside a randomized "
        "50/50 experiment offering free night delivery (₹0 vs ₹25). The CFO questioned unit profitability; Growth argued the channel "
        "builds customer habits.",
        body,
    ))
    story.append(Paragraph(
        "Analysis of <b>340,249 raw rows</b> (cleaned to <b>316,981 delivered orders</b>, cross-verified between Python and SQL) shows "
        "<b>both teams are partially right</b>: Night Owl loses <b>-₹6.32 lakh (-₹21.52/order)</b> over 8 weeks, yet it is "
        "<b>variable-margin positive (+₹48.71/order)</b> with strong <b>85.72% repeat rate</b>. Crucially, the loss is concentrated "
        "in Gurugram &amp; Hyderabad (<b>83.8% of total loss</b>), and free delivery's lift suffered severe novelty decay — plunging from "
        "<b>+36.57% (Week 9) to -0.03% (Week 16)</b>. <b>Verdict: Do not stop Night Owl — restructure it</b> by ending blanket free "
        "delivery and consolidating Gurugram &amp; Hyderabad to 2 hub stores each.",
        body,
    ))

    story.append(Image(str(fig_paths["orders_by_hour"]), width=doc.width, height=2.25 * inch))
    story.append(Paragraph("Figure 1: Post-launch delivered order volume by IST hour. Hours 04:00–05:59 IST are closed (0 orders).", caption))

    # Page 2: Data Cleaning & Audit
    story.append(PageBreak())
    story.append(Paragraph("1. Methodology &amp; Data-Quality Audit", h2))
    story.append(Paragraph(
        "Every raw CSV file was inspected before cleaning. We built a reproducible Python pipeline (<code>src/clean_data.py</code>) "
        "and loaded both raw and cleaned tables into SQLite (<code>zippto_night_owl.db</code>) so every KPI could be independently "
        "cross-checked with SQL. All timestamps were normalized to IST (Asia/Kolkata) before classifying Night (00:00–04:00 IST) "
        "and Since Launch (≥ 2026-09-28 00:00 IST).",
        body,
    ))
    dq_rows = [
        ["Data Quality Issue", "Rows Affected", "Cleaning Decision &amp; Rationale"],
        ["Raw orders table", f"{audit['raw_row_counts']['orders']:,}", "Starting row count across 16 weeks (3 Aug – 22 Nov 2026 IST)."],
        ["Mixed UTC / IST timestamps", f"{dq['raw_utc_timestamp_rows']:,} UTC", "100% of legacy_pos rows end in 'Z' (UTC); converted to Asia/Kolkata (+5h30m)."],
        ["City spelling variations", f"{dq['city_spelling_variations_affected_rows']:,}", "Mapped 9 non-canonical forms (Bombay, BLR, Bangalore, Gurgaon, Hyd, casing/spaces)."],
        ["Exact duplicate rows", f"{dq['exact_duplicate_rows']:,}", "Removed exact row matches across all raw columns."],
        ["Non-exact duplicate order_ids", f"{dq['non_exact_duplicate_order_id_rows']:,}", "Same order_id differing only in city spelling or UTC/IST format; verified identical business attributes."],
        ["Total duplicates removed", f"{dq['total_duplicate_rows_removed']:,}", "3,477 DELIVERED, 123 REFUNDED, 102 CANCELLED (incl. 17 test rows)."],
        ["Internal test orders (is_test=True)", f"{dq['unique_test_orders_removed']:,}", "All T-prefixed internal orders (incl. ₹1.00 GMV orders) excluded."],
        ["Negative refund rows (-R suffix)", f"{dq['refund_negative_rows_linked']:,}", "100% matched to parent DELIVERED order_ids; separated to prevent double counting."],
        ["6-hour refund timestamp lag", f"{dq['naive_refund_rows_with_night_ts']:,} naive", "Refunds are stamped exactly +6h after order; parent join yields true 1,357 night refunds."],
        ["Cancelled orders", f"{dq['cancelled_orders_excluded']:,}", "Excluded from delivered KPIs; stored in cleaned orders_cancelled table."],
        ["Missing promo_code / delivered_min", f"{dq['raw_null_counts']['promo_code']:,} / {dq['raw_null_counts']['delivered_minutes']:,}", "promo_code NaN -> 'NONE'; delivered_minutes nulls exist ONLY on non-delivered rows (0 in DELIVERED)."],
        ["Final cleaned DELIVERED orders", f"{cl['delivered_orders_all_16_weeks']:,}", f"Pre-launch: {cl['delivered_orders_pre_launch']:,} | Post-launch: {cl['delivered_orders_since_launch']:,} (Night: {cl['delivered_night_orders_since_launch']:,})."],
    ]
    def _wrap_report_table(rows, col_widths, hdr_bg=DARK_NAVY, font_size=7.0):
        th = ParagraphStyle("rth", fontName=font_bold, fontSize=font_size, leading=font_size + 1.8, textColor=colors.white)
        td = ParagraphStyle("rtd", fontName=font, fontSize=font_size, leading=font_size + 1.8, textColor=colors.HexColor("#1E293B"))
        wrapped = [[Paragraph(str(c), th) for c in rows[0]]]
        for r in rows[1:]:
            wrapped.append([c if isinstance(c, Paragraph) else Paragraph(str(c), td) for c in r])
        t = Table(wrapped, colWidths=col_widths)
        t.setStyle(_table_style(font, font_bold, header_bg=hdr_bg))
        t.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 3.0), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.0)]))
        return t

    t_dq = _wrap_report_table(dq_rows, [142, 82, 292], hdr_bg=DARK_NAVY, font_size=6.9)
    story.append(t_dq)

    # 2. All 12 Business Questions Table
    story.append(Paragraph("2. Complete Answers to All 12 Business Questions (SQL Cross-Verified)", h2))
    q_rows = [["#", "Business Question", "Actual Answer", "Interpretation"]]
    for r in answers_df.itertuples():
        q_rows.append([
            str(r.question_no),
            Paragraph(r.business_question, ParagraphStyle("qcell", fontName=font, fontSize=7.2, leading=9.0)),
            Paragraph(f"<b>{r.actual_answer}</b>", ParagraphStyle("acell", fontName=font, fontSize=7.2, leading=9.0, textColor=colors.HexColor(DARK_NAVY))),
            Paragraph(r.interpretation, ParagraphStyle("icell", fontName=font, fontSize=6.9, leading=8.8, textColor=colors.HexColor("#334155"))),
        ])
    t_q = Table(q_rows, colWidths=[18, 152, 130, 216])
    t_q.setStyle(_table_style(font, font_bold, header_bg=INDIGO))
    story.append(t_q)

    # Page 3: Unit Economics
    story.append(PageBreak())
    story.append(Paragraph("3. Unit Economics &amp; Break-Even Analysis", h2))
    story.append(Paragraph(
        "Per <code>cost_sheet.json</code>, <b>Net Revenue = 22% × (GMV - Discount) + Delivery Fee</b>. "
        "Contribution Margin subtracts hourly rider cost (₹58 night / ₹34 day / ₹42 shoulder), packaging (₹7/order), "
        "and fixed night-store cost (₹2,300/store-night across all 16 night-enabled stores × 56 nights = 896 store-nights; 0 zero-order nights). "
        "We also report refund-adjusted CM as a CFO sensitivity check.",
        body,
    ))
    story.append(Image(str(fig_paths["unit_economics_bridge"]), width=doc.width, height=2.25 * inch))
    story.append(Paragraph("Figure 2: Waterfall bridge of average post-launch Night order economics (variable CM +₹48.71 vs fixed cost -₹70.23).", caption))
    story.append(Image(str(fig_paths["city_night_economics"]), width=doc.width, height=2.15 * inch))
    story.append(Paragraph("Figure 3: City-level night CM/order and store-night utilization relative to current and ₹25-fee break-even thresholds.", caption))

    # Hour band table
    story.append(Paragraph("Contribution Margin by Hour Band (Since Launch)", h3))
    hb_rows = [["Hour Band", "Orders", "Avg GMV", "Net Rev/Ord", "Rider/Ord", "Night Store/Ord", "CM / Order", "Total CM"]]
    for r in ue["by_hour_band"]:
        hb_rows.append([
            r["hour_band"], f"{r['orders']:,}", f"₹{r['gmv_per_order']:.2f}", f"₹{r['net_revenue_per_order']:.2f}",
            f"₹{r['rider_cost_per_order']:.2f}", f"₹{r['night_store_cost_per_order']:.2f}",
            f"₹{r['cm_per_order']:.2f}", f"₹{r['total_cm']:,.0f}",
        ])
    t_hb = _wrap_report_table(hb_rows, [80, 50, 58, 62, 54, 72, 62, 78], hdr_bg=TEAL, font_size=6.9)
    story.append(t_hb)

    story.append(Paragraph("Break-Even Scenarios &amp; Store Consolidation Simulation", h3))
    be_rows = [["Scenario", "Fee", "Disc", "GMV", "Rider", "Var CM/Ord", "BE Ord/Store-Night"]]
    for r in ue["breakeven_scenarios"]:
        be_rows.append([
            r["scenario"], f"₹{r['delivery_fee']:.2f}", f"₹{r['discount']:.2f}",
            f"₹{r['gmv']:.2f}", f"₹{r['rider_cost']:.2f}", f"₹{r['variable_cm_per_order']:.2f}",
            str(r["breakeven_orders_per_store_night"]),
        ])
    t_be = _wrap_report_table(be_rows, [186, 48, 48, 52, 48, 64, 70], hdr_bg=DARK_NAVY, font_size=6.9)
    story.append(t_be)

    # Page 4: Experiment Analysis & Ops/Refunds
    story.append(PageBreak())
    story.append(Paragraph("4. Free-Delivery A/B Experiment Analysis (N = 42,000 Users)", h2))
    story.append(Paragraph(
        "<b>Randomization &amp; Balance:</b> Sample Ratio Mismatch check confirms balanced 50/50 split "
        "(21,098 free delivery vs 20,902 control; χ² = 0.915, p = 0.339). City mix (p = 0.492), pre-launch orders (p = 0.826), "
        "and pre-launch GMV (p = 0.534) are all balanced. Tenure at launch shows a small statistical difference (-2.95 days, p = 0.0088, "
        "1.15% relative gap), noted as a minor caveat. Treatment fidelity is 100%: free-delivery users paid ₹0 on all 15,754 night orders; "
        "control users paid ₹25 on all 13,589 night orders.",
        body,
    ))

    itt_rows = [["ITT Metric (All 42,000 Users)", "Free Del", "Control", "Abs Diff", "Lift %", "95% CI (Diff)", "p-value"]]
    for r in exp["itt_results"]:
        pv = f"{r['p_value']:.2e}" if r["p_value"] < 0.001 else f"{r['p_value']:.4f}"
        itt_rows.append([
            r["metric"], f"{r['free_delivery']:.4f}", f"{r['control']:.4f}",
            f"{r['abs_diff']:+.4f}", f"{r['lift_pct']:+.2f}%",
            f"[{r['ci_95_low']:+.3f}, {r['ci_95_high']:+.3f}]", pv,
        ])
    t_itt = _wrap_report_table(itt_rows, [150, 56, 56, 56, 50, 92, 56], hdr_bg=INDIGO, font_size=6.9)
    story.append(t_itt)
    story.append(Paragraph(
        f"Non-parametric robustness: Mann-Whitney U on skewed night order counts gives p = {exp['mann_whitney_night_orders']['p_value']:.4f}. "
        f"Two-proportion z-test on night conversion rate gives z = {exp['conversion_ztest']['z_stat']:.3f}, p = {exp['conversion_ztest']['p_value']:.3f} (not significant). "
        f"Incremental economics: ~{exp['incremental_economics']['extra_night_orders_total_scaled']:,.0f} extra night orders cost "
        f"<b>₹{exp['incremental_economics']['cm_impact_per_incremental_night_order']:.2f} in lost CM per extra order</b>.",
        caption,
    ))

    story.append(Image(str(fig_paths["experiment_novelty"]), width=doc.width, height=2.2 * inch))
    story.append(Paragraph("Figure 4: Weekly free-delivery lift % (W9–W16) showing statistically significant novelty decay to zero by Week 16.", caption))

    story.append(Paragraph("5. Operations SLA &amp; Refund Analysis", h2))
    story.append(Image(str(fig_paths["sla_refunds"]), width=doc.width, height=2.08 * inch))
    story.append(Paragraph("Figure 5: Night on-time % beats day (80.3% vs 66.6%) only because night SLA is 15 min vs 10 min day; actual night speed is 3.39 min slower, and refunds are 1.50× higher.", caption))

    # Page 5: Bonus Analysis & AI Judgment
    story.append(PageBreak())
    story.append(Paragraph("6. Bonus Analyses: Day-Order Halo &amp; 4-Week Demand Forecast", h2))
    h_did = bonus["halo_causal_exp_did"]
    story.append(Paragraph(
        f"<b>Do night users order more during the day?</b> Overall day volume grew slightly (+{bonus['day_orders_change_pct']:.2f}%, "
        f"{bonus['total_day_orders_pre_8w']:,} → {bonus['total_day_orders_post_8w']:,} orders), ruling out broad daytime cannibalization. "
        f"Using the randomized assignment to avoid selection bias, free delivery changed day orders/user by "
        f"<b>{h_did['free_delivery_day_delta']:+.4f}</b> vs control <b>{h_did['control_day_delta']:+.4f}</b> "
        f"(DiD = {h_did['diff']:+.4f}, p = {h_did['p_value']:.3f} — not statistically significant).",
        body,
    ))
    story.append(Image(str(fig_paths["forecast"]), width=doc.width, height=2.1 * inch))
    story.append(Paragraph(
        f"Figure 6: {bonus['forecast_validation']['method']} 28-day forecast. "
        f"14-day holdout validation: MAE = {bonus['forecast_validation']['mae_orders_per_day']:.2f} orders/day, "
        f"MAPE = {bonus['forecast_validation']['mape_pct']:.2f}%. Projected W17–W20 total: ~14,157 night orders.",
        caption,
    ))

    story.append(Paragraph("7. AI Judgment &amp; Human Validation Documentation", h2))
    ai_rows = [
        ["Aspect", "Documented Evidence (Actual Observed Session Findings)"],
        ["Where AI helped", "Accelerated boilerplate scaffolding for the modular cleaning pipeline, SQLite cross-verification harness, Plotly/Streamlit dashboard layout, ReportLab PDF generation, and statistical test implementations."],
        ["How outputs were verified", "Every one of the 12 business questions was asserted mathematically to match between Pandas and standalone SQLite SQL queries. All cleaning counts, refund parent links, and store-night totals were validated via automated assertions (tests/test_pipeline.py)."],
        ["Actual observed AI error", "In the first draft of src/analysis.py (written before running the pipeline), AI inserted premature interpretation prose assuming (1) night on-time SLA would trail day SLA, and (2) night repeat rate would be 'about two-fifths' (~40%). Both were FALSE on the actual dataset: Night on-time % was 80.31% vs 66.58% Day, and night repeat rate was 85.72%."],
        ["How error was caught &amp; fixed", "Comparing printed pipeline outputs against draft interpretations immediately flagged both contradictions. A follow-up check revealed WHY night SLA looked higher (100% of night orders carry a 15-min promise vs 10-min day; actual night delivery is 12.51 min vs 9.12 min day). All prose, reports, and dashboard insights were rewritten strictly from verified outputs."],
        ["Why human validation mattered", "Without empirical execution and skepticism toward plausible-sounding narratives, subtle traps — (a) naive drop_duplicates() missing 2,569 cross-format duplicates (1,133 vs 3,702), (b) +6h refund lag shifting 2,946 evening refunds into night (vs true 1,357), and (c) SLA window confounding — would have distorted executive decisions."],
    ]
    t_ai = _wrap_report_table(ai_rows, [122, 394], hdr_bg=DARK_NAVY, font_size=7.2)
    story.append(t_ai)

    story.append(Paragraph("8. Reproducibility &amp; Repository Guide", h2))
    story.append(Paragraph(
        "• <b>Pipeline:</b> <code>python src/run_pipeline.py</code> rebuilds cleaned parquet files, SQLite DB, Q1–Q12 CSV, and summary JSON.<br/>"
        "• <b>Dashboard:</b> <code>streamlit run dashboard/app.py</code> launches the interactive 5-tab analytics app with Ask-the-Data chatbot.<br/>"
        "• <b>Tests:</b> <code>pytest tests/test_pipeline.py</code> verifies data integrity, zero orphan refunds, and Python-vs-SQL parity.<br/>"
        "• <b>Reports:</b> <code>python src/generate_reports.py</code> regenerates all 6 figures and both PDF deliverables.",
        bullet,
    ))

    doc.build(story)
    return out_path


def main() -> None:
    with (REPORTS_DIR / "analysis_summary.json").open("r", encoding="utf-8") as f:
        summary = json.load(f)

    # Re-sync updated Q1-Q12 CSV answers if needed
    font, font_bold = _register_unicode_fonts()
    print(f"Using PDF fonts: {font} / {font_bold}")
    print("Generating Matplotlib/Seaborn figures...")
    fig_paths = generate_figures(summary)
    print(f"Generated {len(fig_paths)} figures in {FIGURES_DIR}")

    print("Building 1-page CFO Decision Memo PDF...")
    cfo_pdf = build_cfo_memo_pdf(summary, fig_paths, font, font_bold)
    print(f"Saved: {cfo_pdf}")

    print("Building Final Analytics Report PDF...")
    final_pdf = build_final_report_pdf(summary, fig_paths, font, font_bold)
    print(f"Saved: {final_pdf}")


if __name__ == "__main__":
    main()

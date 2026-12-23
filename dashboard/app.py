"""Interactive Streamlit Dashboard for Zippto Night Owl Business Analytics.

Launch:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.bonus import answer_data_question
from src.config import DATA_PROCESSED_DIR, HOUR_BAND_ORDER, REPORTS_DIR, load_cost_sheet

# -----------------------------------------------------------------------------
# Page config & Zippto brand styling
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="ZIPPTО | NIGHT OWL BUSINESS ANALYTICS",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

PRIMARY = "#0F766E"     # Deep teal (Day / healthy)
NIGHT_COL = "#6366F1"   # Indigo (Night Owl)
DANGER = "#DC2626"      # Crimson (losses / refunds)
AMBER = "#D97706"       # Amber (warnings / highlights)
SLATE = "#334155"       # Neutral text
EMERALD = "#059669"     # Positive lift / savings

CITY_COLORS = {
    "Bengaluru": "#0F766E",
    "Mumbai": "#6366F1",
    "Gurugram": "#D97706",
    "Hyderabad": "#DC2626",
}

st.markdown(
    """
    <style>
        .block-container { padding-top: 1.4rem; padding-bottom: 2rem; }
        .hero-box {
            background: linear-gradient(135deg, #0F172A 0%, #1E293B 55%, #312E81 100%);
            color: #F8FAFC;
            padding: 1.25rem 1.6rem;
            border-radius: 14px;
            margin-bottom: 1.1rem;
            border: 1px solid rgba(148, 163, 184, 0.25);
        }
        .hero-title {
            font-size: 1.65rem;
            font-weight: 800;
            letter-spacing: 0.04em;
            margin: 0;
        }
        .hero-sub {
            color: #CBD5E1;
            font-size: 0.92rem;
            margin-top: 0.3rem;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 0.9rem 1.05rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
            margin-bottom: 0.5rem;
        }
        .kpi-label {
            font-size: 0.74rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748B;
        }
        .kpi-value {
            font-size: 1.45rem;
            font-weight: 800;
            color: #0F172A;
            margin-top: 0.2rem;
        }
        .kpi-delta {
            font-size: 0.78rem;
            font-weight: 600;
            margin-top: 0.15rem;
        }
        .insight-banner {
            background: #F8FAFC;
            border-left: 4px solid #6366F1;
            padding: 0.75rem 1rem;
            border-radius: 0 8px 8px 0;
            margin-bottom: 0.9rem;
            font-size: 0.9rem;
            color: #1E293B;
        }
        .verdict-pill {
            display: inline-block;
            background: #FEF3C7;
            color: #92400E;
            font-weight: 700;
            font-size: 0.78rem;
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            border: 1px solid #F59E0B;
            margin-left: 0.5rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------------------------------------------------------
# Cached data loaders
# -----------------------------------------------------------------------------
@st.cache_data(show_spinner="Loading cleaned Zippto Night Owl dataset...")
def load_all_data():
    delivered = pd.read_parquet(DATA_PROCESSED_DIR / "orders_delivered_clean.parquet")
    store_nights = pd.read_parquet(DATA_PROCESSED_DIR / "store_nights.parquet")
    answers = pd.read_csv(REPORTS_DIR / "business_questions_answers.csv")
    with (REPORTS_DIR / "analysis_summary.json").open("r", encoding="utf-8") as f:
        summary = json.load(f)
    cost_sheet = load_cost_sheet()
    return delivered, store_nights, answers, summary, cost_sheet


def _fmt_inr(val: float) -> str:
    abs_v = abs(val)
    sign = "-" if val < 0 else ""
    if abs_v >= 1e7:
        return f"{sign}₹{abs_v/1e7:.2f} Cr"
    if abs_v >= 1e5:
        return f"{sign}₹{abs_v/1e5:.2f} L"
    return f"{sign}₹{abs_v:,.2f}"


def kpi_card(label: str, value: str, delta: str = "", delta_color: str = "#64748B") -> None:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-delta" style="color:{delta_color};">{delta}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_fig(fig: go.Figure, height: int = 360) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=20, r=20, t=42, b=20),
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color="#1E293B"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


# -----------------------------------------------------------------------------
# Main app
# -----------------------------------------------------------------------------
def main() -> None:
    delivered, store_nights, answers_df, summary, cost_sheet = load_all_data()

    # Hero banner
    st.markdown(
        """
        <div class="hero-box">
            <div class="hero-title">ZIPPTО | NIGHT OWL BUSINESS ANALYTICS
                <span class="verdict-pill">RECOMMENDATION: OPTIMIZE, DO NOT STOP</span>
            </div>
            <div class="hero-sub">
                End-to-end profitability, SLA, customer habit &amp; A/B experiment analytics across 4 cities
                • 316,981 cleaned delivered orders (16 weeks: 3 Aug – 22 Nov 2026 IST) • Post-launch: Weeks 9–16
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Sidebar filters
    st.sidebar.header("🔎 Interactive Filters")
    scope_mode = st.sidebar.radio(
        "Time Window",
        ["Since Launch (Weeks 9–16)", "All 16 Weeks (Weeks 1–16)", "Pre-Launch (Weeks 1–8)"],
        index=0,
    )

    all_cities = sorted(delivered["city"].unique().tolist())
    sel_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)

    if scope_mode == "Since Launch (Weeks 9–16)":
        wk_min, wk_max = 9, 16
    elif scope_mode == "Pre-Launch (Weeks 1–8)":
        wk_min, wk_max = 1, 8
    else:
        wk_min, wk_max = 1, 16
    sel_weeks = st.sidebar.slider("Week Range", min_value=wk_min, max_value=wk_max, value=(wk_min, wk_max))

    avail_bands = [b for b in HOUR_BAND_ORDER if b in delivered["hour_band"].unique()]
    sel_bands = st.sidebar.multiselect("Hour Band", avail_bands, default=avail_bands)

    all_groups = sorted(delivered["experiment_group"].unique().tolist())
    sel_groups = st.sidebar.multiselect("Experiment Group", all_groups, default=all_groups)

    sel_period = st.sidebar.radio("Night vs Day", ["All", "Night (00–04 IST)", "Day (06–24 IST)"], index=0)

    # Apply filters
    mask = (
        delivered["city"].isin(sel_cities)
        & delivered["week_number"].between(sel_weeks[0], sel_weeks[1])
        & delivered["hour_band"].isin(sel_bands)
        & delivered["experiment_group"].isin(sel_groups)
    )
    if sel_period == "Night (00–04 IST)":
        mask &= delivered["is_night"]
    elif sel_period == "Day (06–24 IST)":
        mask &= ~delivered["is_night"]

    fdf = delivered.loc[mask].copy()

    st.sidebar.markdown("---")
    st.sidebar.caption(f"Filtered Orders: **{len(fdf):,}** / {len(delivered):,}")
    csv_summary = fdf.head(5000).to_csv(index=False).encode("utf-8")
    st.sidebar.download_button(
        "⬇️ Download Filtered Sample (CSV)",
        data=csv_summary,
        file_name="zippto_filtered_orders_sample.csv",
        mime="text/csv",
    )
    st.sidebar.download_button(
        "⬇️ Download Q1–Q12 Answers (CSV)",
        data=answers_df.to_csv(index=False).encode("utf-8"),
        file_name="zippto_12_business_questions.csv",
        mime="text/csv",
    )

    if len(fdf) == 0:
        st.warning("No orders match the current filter selection. Please widen your filters.")
        return

    # -------------------------------------------------------------------------
    # Top KPI cards (always responsive to sidebar filters)
    # -------------------------------------------------------------------------
    total_orders = len(fdf)
    total_gmv = float(fdf["gmv"].sum())
    net_gmv = float(fdf["net_gmv"].sum())
    aov = float(fdf["gmv"].mean())
    cm_per_order = float(fdf["contribution_margin"].mean())
    total_cm = float(fdf["contribution_margin"].sum())
    cust_counts = fdf.groupby("customer_id")["order_id"].count()
    repeat_rate = float((cust_counts >= 2).mean() * 100.0)
    on_time_pct = float(fdf["is_on_time"].mean() * 100.0)
    refund_rate_gmv = float(fdf["refund_amount"].sum() / total_gmv * 100.0) if total_gmv > 0 else 0.0

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        kpi_card("Total Orders", f"{total_orders:,}", f"{fdf['customer_id'].nunique():,} unique customers")
    with k2:
        kpi_card("Total GMV", _fmt_inr(total_gmv), f"Net GMV: {_fmt_inr(net_gmv)}")
    with k3:
        kpi_card("Average Order Value", f"₹{aov:.2f}", f"Refund rate: {refund_rate_gmv:.2f}% GMV", AMBER)
    with k4:
        kpi_card(
            "CM / Order",
            f"₹{cm_per_order:.2f}",
            f"Total CM: {_fmt_inr(total_cm)}",
            EMERALD if cm_per_order >= 0 else DANGER,
        )
    with k5:
        kpi_card("Repeat Rate", f"{repeat_rate:.2f}%", f"{int((cust_counts>=2).sum()):,} repeat buyers", NIGHT_COL)
    with k6:
        kpi_card(
            "On-Time Delivery %",
            f"{on_time_pct:.2f}%",
            f"Avg actual: {fdf['delivered_minutes'].mean():.2f} min",
            PRIMARY if on_time_pct >= 75 else AMBER,
        )

    st.markdown(
        """
        <div class="insight-banner">
            <strong>Executive Headline:</strong> Night Owl generates <strong>16.89%</strong> of post-launch orders with an
            <strong>85.72% repeat rate</strong>, and is <strong>variable-margin positive (+₹48.71/order)</strong>.
            However, fixed night-store costs (₹2,300/store-night) and blanket free delivery push total night CM to
            <strong>-₹21.52/order (-₹6.32L over 8 weeks)</strong> — <strong>83.8%</strong> of the loss comes from low-volume
            Gurugram &amp; Hyderabad, while free-delivery lift decayed from <strong>+36.6% (W9) to -0.03% (W16)</strong>.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # -------------------------------------------------------------------------
    # Navigation Tabs
    # -------------------------------------------------------------------------
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Executive Overview",
        "💰 Unit Economics & Break-Even",
        "🧪 Experiment Lab",
        "⏱️ Ops, SLA & Refunds",
        "📋 Q1–Q12, Forecast & Ask the Data",
    ])

    # ======================= TAB 1: EXECUTIVE OVERVIEW =======================
    with tab1:
        c1, c2 = st.columns(2)
        with c1:
            hr = fdf.groupby(["hour", "period"], as_index=False).agg(orders=("order_id", "count"), gmv=("gmv", "sum"))
            fig_hr = px.bar(
                hr,
                x="hour",
                y="orders",
                color="period",
                color_discrete_map={"Night": NIGHT_COL, "Day": PRIMARY},
                title="Orders by Hour of Day (IST)",
                labels={"hour": "Hour (IST)", "orders": "Delivered Orders", "period": "Period"},
            )
            fig_hr.update_xaxes(dtick=1)
            st.plotly_chart(style_fig(fig_hr), use_container_width=True)

        with c2:
            gc = (
                fdf.groupby(["city", "period"], as_index=False)
                .agg(net_gmv=("net_gmv", "sum"), orders=("order_id", "count"))
            )
            city_ord = gc.groupby("city")["net_gmv"].sum().sort_values(ascending=False).index.tolist()
            fig_city = px.bar(
                gc,
                x="city",
                y="net_gmv",
                color="period",
                barmode="stack",
                category_orders={"city": city_ord},
                color_discrete_map={"Night": NIGHT_COL, "Day": PRIMARY},
                title="Net GMV by City (Night vs Day)",
                labels={"city": "City", "net_gmv": "Net GMV (₹)", "period": "Period"},
            )
            st.plotly_chart(style_fig(fig_city), use_container_width=True)

        c3, c4 = st.columns(2)
        with c3:
            wk = (
                fdf.groupby(["week_number", "period"], as_index=False)
                .agg(orders=("order_id", "count"), gmv=("gmv", "sum"), cm=("contribution_margin", "sum"))
            )
            fig_wk = px.line(
                wk,
                x="week_number",
                y="orders",
                color="period",
                markers=True,
                color_discrete_map={"Night": NIGHT_COL, "Day": PRIMARY},
                title="Weekly Delivered Order Trends",
                labels={"week_number": "Week Number (W9 = Launch)", "orders": "Orders", "period": "Period"},
            )
            if wk["week_number"].min() <= 9 <= wk["week_number"].max():
                fig_wk.add_vline(x=8.5, line_dash="dash", line_color=AMBER, annotation_text="Night Owl Launch")
            st.plotly_chart(style_fig(fig_wk), use_container_width=True)

        with c4:
            # Night vs Day normalized scorecard
            nd = fdf.groupby("period", as_index=False).agg(
                Orders=("order_id", "count"),
                AOV=("gmv", "mean"),
                CM_per_Order=("contribution_margin", "mean"),
                On_Time_Pct=("is_on_time", lambda x: x.mean() * 100),
            )
            nd_m = nd.melt(id_vars="period", value_vars=["AOV", "CM_per_Order", "On_Time_Pct"], var_name="Metric", value_name="Value")
            fig_nd = px.bar(
                nd_m,
                x="Metric",
                y="Value",
                color="period",
                barmode="group",
                text_auto=".1f",
                color_discrete_map={"Night": NIGHT_COL, "Day": PRIMARY},
                title="Night vs Day Performance Comparison",
            )
            st.plotly_chart(style_fig(fig_nd), use_container_width=True)

        st.subheader("Repeat Customer Frequency Analysis")
        rep_dist = cust_counts.clip(upper=8).value_counts().sort_index().reset_index()
        rep_dist.columns = ["order_bucket", "customers"]
        rep_dist["label"] = rep_dist["order_bucket"].apply(lambda x: "8+" if x == 8 else str(int(x)))
        fig_rep = px.bar(
            rep_dist,
            x="label",
            y="customers",
            text_auto=True,
            title="Customer Distribution by Order Count (Filtered View)",
            labels={"label": "Orders Placed in Window", "customers": "Unique Customers"},
            color_discrete_sequence=[NIGHT_COL],
        )
        st.plotly_chart(style_fig(fig_rep, height=320), use_container_width=True)

    # ======================= TAB 2: UNIT ECONOMICS ===========================
    with tab2:
        ue = summary["unit_economics"]
        c1, c2 = st.columns(2)

        with c1:
            cm_city = (
                fdf.groupby(["city", "period"], as_index=False)
                .agg(cm_per_order=("contribution_margin", "mean"), total_cm=("contribution_margin", "sum"), orders=("order_id", "count"))
            )
            fig_cmc = px.bar(
                cm_city,
                x="city",
                y="cm_per_order",
                color="period",
                barmode="group",
                text_auto=".1f",
                color_discrete_map={"Night": NIGHT_COL, "Day": PRIMARY},
                title="Contribution Margin per Order by City (₹)",
                labels={"cm_per_order": "CM / Order (₹)", "city": "City"},
            )
            fig_cmc.add_hline(y=0, line_color=DANGER, line_dash="dash")
            st.plotly_chart(style_fig(fig_cmc), use_container_width=True)

        with c2:
            # Waterfall bridge for post-launch Night order unit economics
            night_row = next(r for r in ue["by_period"] if r["period"] == "Night")
            goods_gm = 0.22 * (night_row["gmv_per_order"] - night_row["discount_per_order"])
            fig_wf = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=["relative", "relative", "total", "relative", "relative", "relative", "total"],
                    x=["Goods GM (22%)", "Delivery Fee", "Net Revenue", "Rider Cost", "Packaging", "Night Store Cost", "CM / Order"],
                    y=[
                        round(goods_gm, 2),
                        round(night_row["delivery_fee_per_order"], 2),
                        0,
                        -round(night_row["rider_cost_per_order"], 2),
                        -round(night_row["packaging_cost_per_order"], 2),
                        -round(night_row["night_store_cost_per_order"], 2),
                        0,
                    ],
                    textposition="outside",
                    connector={"line": {"color": "#94A3B8"}},
                    increasing={"marker": {"color": EMERALD}},
                    decreasing={"marker": {"color": DANGER}},
                    totals={"marker": {"color": NIGHT_COL}},
                )
            )
            fig_wf.update_layout(title="Night Order Unit Economics Bridge (Post-Launch ₹/Order)")
            st.plotly_chart(style_fig(fig_wf), use_container_width=True)

        c3, c4 = st.columns(2)
        with c3:
            hb = fdf.groupby("hour_band", as_index=False).agg(cm_per_order=("contribution_margin", "mean"), total_cm=("contribution_margin", "sum"))
            hb["ord"] = hb["hour_band"].apply(lambda x: HOUR_BAND_ORDER.index(x) if x in HOUR_BAND_ORDER else 99)
            hb = hb.sort_values("ord")
            fig_hb = px.bar(
                hb,
                x="hour_band",
                y="cm_per_order",
                text_auto=".1f",
                color="cm_per_order",
                color_continuous_scale=[DANGER, "#FCD34D", PRIMARY],
                title="Contribution Margin per Order by Hour Band (₹)",
                labels={"hour_band": "Hour Band (IST)", "cm_per_order": "CM / Order (₹)"},
            )
            fig_hb.add_hline(y=0, line_color=DANGER, line_dash="dash")
            st.plotly_chart(style_fig(fig_hb), use_container_width=True)

        with c4:
            sn_df = pd.DataFrame(ue["by_store_night_city"])
            fig_sn = px.scatter(
                sn_df,
                x="avg_orders_per_store_night",
                y="fixed_cost_per_order",
                size="total_orders",
                color="city",
                text="city",
                color_discrete_map=CITY_COLORS,
                title="Store-Night Volume vs Fixed Cost per Order (All 896 Store-Nights)",
                labels={"avg_orders_per_store_night": "Avg Orders / Store-Night", "fixed_cost_per_order": "Fixed Store Cost / Order (₹)"},
            )
            fig_sn.update_traces(textposition="top center")
            fig_sn.add_vline(x=ue["breakeven_orders_per_store_night_current"], line_dash="dash", line_color=DANGER, annotation_text="Current BE (47.2)")
            st.plotly_chart(style_fig(fig_sn), use_container_width=True)

        st.subheader("🎛️ Interactive Night Profit Simulator (What-If Levers)")
        s1, s2, s3, s4 = st.columns(4)
        sim_fee = s1.slider("Night Delivery Fee (₹)", 0, 50, 25, 1)
        sim_disc = s2.slider("Avg Night Discount (₹)", 0, 30, 11, 1)
        sim_gmv = s3.slider("Target Night AOV (₹)", 400, 750, 475, 5)
        sim_stores = s4.slider("Active Night Stores / City", 1, 4, 4, 1)

        gm_rate = float(cost_sheet["gross_margin_on_goods"])
        pkg_cost = float(cost_sheet["packaging_cost_per_order"])
        fixed_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
        sim_var_cm = gm_rate * (sim_gmv - sim_disc) + sim_fee - 58.0 - pkg_cost
        sim_be = (fixed_cost / sim_var_cm) if sim_var_cm > 0 else float("inf")
        sim_total_fixed = sim_stores * 4 * 56 * fixed_cost
        sim_orders = 29343
        sim_total_cm = sim_var_cm * sim_orders - sim_total_fixed

        m1, m2, m3 = st.columns(3)
        m1.metric("Simulated Variable CM / Order", f"₹{sim_var_cm:.2f}")
        m2.metric("Break-Even Orders / Store-Night", f"{sim_be:.1f}" if np.isfinite(sim_be) else "Never")
        m3.metric("8-Week Total Night CM (at 29.3k orders)", _fmt_inr(sim_total_cm), delta=_fmt_inr(sim_total_cm - ue["total_night_cm_8w"]))

        st.dataframe(pd.DataFrame(ue["breakeven_scenarios"]), use_container_width=True, hide_index=True)

    # ======================= TAB 3: EXPERIMENT LAB ===========================
    with tab3:
        exp = summary["experiment"]
        st.markdown(
            f"""
            <div class="insight-banner">
                <strong>Randomization Check:</strong>
                SRM χ² = <strong>{exp['srm_test']['chi2']:.3f}</strong> (p = {exp['srm_test']['p_value']:.3f}, balanced 21,098 vs 20,902) •
                City balance p = {exp['city_balance_test']['p_value']:.3f} •
                Pre-launch orders p = {exp['covariate_balance'][1]['p_value']:.3f} •
                Pre-launch GMV p = {exp['covariate_balance'][2]['p_value']:.3f} •
                Tenure p = {exp['covariate_balance'][0]['p_value']:.4f} (-2.95 days).
            </div>
            """,
            unsafe_allow_html=True,
        )

        c1, c2 = st.columns(2)
        with c1:
            wk_exp = pd.DataFrame(exp["weekly_novelty"])
            fig_nov = go.Figure()
            fig_nov.add_trace(
                go.Scatter(
                    x=wk_exp["week_number"],
                    y=wk_exp["lift_pct"],
                    error_y=dict(
                        type="data",
                        symmetric=False,
                        array=wk_exp["ci_95_lift_high_pct"] - wk_exp["lift_pct"],
                        arrayminus=wk_exp["lift_pct"] - wk_exp["ci_95_lift_low_pct"],
                    ),
                    mode="lines+markers",
                    name="Weekly Lift % (95% CI)",
                    line=dict(color=NIGHT_COL, width=3),
                    marker=dict(size=8),
                )
            )
            fig_nov.add_hline(y=0, line_dash="dash", line_color=DANGER)
            fig_nov.update_layout(
                title="Novelty Decay: Weekly Free-Delivery Lift % (W9–W16)",
                xaxis_title="Week Number",
                yaxis_title="Lift in Night Orders / Assigned User (%)",
            )
            st.plotly_chart(style_fig(fig_nov), use_container_width=True)

        with c2:
            exp_city = pd.DataFrame(exp["city_heterogeneity"])
            fig_ec = px.bar(
                exp_city,
                x="city",
                y="lift_pct",
                color="city",
                text_auto=".1f",
                color_discrete_map=CITY_COLORS,
                title="Experiment Lift % by City (Free Delivery vs Control)",
                labels={"lift_pct": "Night Orders / User Lift (%)", "city": "City"},
            )
            st.plotly_chart(style_fig(fig_ec), use_container_width=True)

        c3, c4 = st.columns(2)
        with c3:
            grp_df = (
                fdf.loc[fdf["is_night"]]
                .groupby("experiment_group", as_index=False)
                .agg(orders=("order_id", "count"), aov=("gmv", "mean"), cm_per_order=("contribution_margin", "mean"))
            )
            if len(grp_df) > 0:
                fig_gc = px.bar(
                    grp_df,
                    x="experiment_group",
                    y="cm_per_order",
                    color="experiment_group",
                    text_auto=".2f",
                    color_discrete_map={"control": PRIMARY, "free_delivery": DANGER},
                    title="Filtered Night CM / Order: Free Delivery vs Control (₹)",
                )
                fig_gc.add_hline(y=0, line_color=SLATE)
                st.plotly_chart(style_fig(fig_gc), use_container_width=True)
        with c4:
            st.markdown("#### Key Experiment Metrics (ITT, All 42,000 Assigned Users)")
            itt_tbl = pd.DataFrame(exp["itt_results"])[["metric", "free_delivery", "control", "lift_pct", "p_value", "significant_at_0_05"]]
            itt_tbl["p_value"] = itt_tbl["p_value"].apply(lambda x: f"{x:.2e}" if x < 0.001 else f"{x:.4f}")
            st.dataframe(itt_tbl.round(4), use_container_width=True, hide_index=True)

        st.info(
            f"**Incremental Cost Warning:** Free delivery generated ~{exp['incremental_economics']['extra_night_orders_total_scaled']:,.0f} "
            f"incremental night orders over 8 weeks at an incremental CM impact of "
            f"**{_fmt_inr(exp['incremental_economics']['extra_night_cm_total_scaled'])}** "
            f"(**₹{exp['incremental_economics']['cm_impact_per_incremental_night_order']:.2f} lost per extra order**). "
            f"Linear novelty trend: **{exp['novelty_trend']['slope_pp_per_week']:.2f} pp/week** "
            f"(R² = {exp['novelty_trend']['r_squared']:.2f}, p = {exp['novelty_trend']['p_value']:.4f})."
        )

    # ======================= TAB 4: OPS, SLA & REFUNDS =======================
    with tab4:
        c1, c2 = st.columns(2)
        with c1:
            sla = fdf.groupby(["city", "period"], as_index=False).agg(
                on_time_pct=("is_on_time", lambda x: x.mean() * 100),
                avg_delivered=("delivered_minutes", "mean"),
                avg_promised=("promised_minutes", "mean"),
            )
            fig_sla = px.bar(
                sla,
                x="city",
                y="on_time_pct",
                color="period",
                barmode="group",
                text_auto=".1f",
                color_discrete_map={"Night": NIGHT_COL, "Day": PRIMARY},
                title="On-Time Delivery % by City (Night: 15-min SLA | Day: 10-min SLA)",
                labels={"on_time_pct": "On-Time %", "city": "City"},
            )
            st.plotly_chart(style_fig(fig_sla), use_container_width=True)

        with c2:
            fig_del = px.bar(
                sla,
                x="city",
                y="avg_delivered",
                color="period",
                barmode="group",
                text_auto=".2f",
                color_discrete_map={"Night": NIGHT_COL, "Day": PRIMARY},
                title="Actual Average Delivery Time (Minutes) — Night is Slower!",
                labels={"avg_delivered": "Avg Delivery Minutes", "city": "City"},
            )
            st.plotly_chart(style_fig(fig_del), use_container_width=True)

        c3, c4 = st.columns(2)
        with c3:
            rf = (
                fdf.groupby(["city", "period"], as_index=False)
                .apply(
                    lambda x: pd.Series({
                        "refund_rate_gmv_pct": x["refund_amount"].sum() / x["gmv"].sum() * 100 if x["gmv"].sum() > 0 else 0,
                        "refund_rate_orders_pct": x["is_refunded"].mean() * 100,
                    }),
                    include_groups=False,
                )
            )
            fig_rf = px.bar(
                rf,
                x="city",
                y="refund_rate_gmv_pct",
                color="period",
                barmode="group",
                text_auto=".2f",
                color_discrete_map={"Night": DANGER, "Day": PRIMARY},
                title="Refund Rate (% of GMV) by City & Period",
                labels={"refund_rate_gmv_pct": "Refunded GMV / GMV (%)", "city": "City"},
            )
            st.plotly_chart(style_fig(fig_rf), use_container_width=True)

        with c4:
            rf_hr = (
                fdf.groupby("hour", as_index=False)
                .apply(
                    lambda x: pd.Series({
                        "refund_rate_gmv_pct": x["refund_amount"].sum() / x["gmv"].sum() * 100 if x["gmv"].sum() > 0 else 0
                    }),
                    include_groups=False,
                )
            )
            fig_rfh = px.line(
                rf_hr,
                x="hour",
                y="refund_rate_gmv_pct",
                markers=True,
                title="Refund Rate (% of GMV) by Order Hour (IST, Parent-Linked)",
                labels={"hour": "Hour (IST)", "refund_rate_gmv_pct": "Refund Rate (%)"},
                color_discrete_sequence=[DANGER],
            )
            fig_rfh.update_xaxes(dtick=1)
            st.plotly_chart(style_fig(fig_rfh), use_container_width=True)

        st.warning(
            "**Data Quality Catch — 6-Hour Refund Lag:** Every refund row is timestamped **exactly 6 hours after** its parent order. "
            "Naively grouping refund rows by their own timestamp misclassifies **2,946** refunds as 'night' instead of the true **1,357**."
        )

    # ======================= TAB 5: Q1-Q12, FORECAST & CHATBOT ===============
    with tab5:
        st.subheader("All 12 Business Questions (SQL Cross-Verified)")
        st.dataframe(
            answers_df[["question_no", "business_question", "actual_answer", "interpretation"]],
            use_container_width=True,
            hide_index=True,
        )
        with st.expander("View exact SQL queries used for all 12 questions"):
            for r in answers_df.itertuples():
                st.markdown(f"**Q{r.question_no}: {r.business_question}**")
                st.code(r.sql_or_calculation, language="sql")

        st.markdown("---")
        st.subheader("Bonus: 4-Week Night Demand Forecast (Holt-Winters, MAPE = 3.12%)")
        fc_hist = pd.DataFrame(summary["bonus"]["forecast_history_daily"])
        fc_fut = pd.DataFrame(summary["bonus"]["forecast_next_28d"])
        fig_fc = go.Figure()
        fig_fc.add_trace(go.Scatter(x=fc_hist["date"], y=fc_hist["actual_orders"], mode="lines", name="Actual Daily Night Orders", line=dict(color=NIGHT_COL, width=2)))
        fig_fc.add_trace(go.Scatter(x=fc_fut["date"], y=fc_fut["forecast_orders"], mode="lines", name="28-Day Forecast", line=dict(color=EMERALD, width=2.5, dash="dash")))
        fig_fc.add_trace(go.Scatter(x=fc_fut["date"], y=fc_fut["upper_95"], mode="lines", line=dict(width=0), showlegend=False))
        fig_fc.add_trace(go.Scatter(x=fc_fut["date"], y=fc_fut["lower_95"], mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(5,150,105,0.16)", name="95% Prediction Interval"))
        fig_fc.update_layout(title="Daily Night Orders: Actual (W9–W16) vs 4-Week Forecast (W17–W20)", xaxis_title="Date", yaxis_title="Night Orders")
        st.plotly_chart(style_fig(fig_fc, height=340), use_container_width=True)

        st.markdown("---")
        st.subheader("💬 Ask the Data (Grounded on Active Filtered Dataset)")
        if "chat_history" not in st.session_state:
            st.session_state.chat_history = []
        user_q = st.text_input("Ask a question (e.g., 'What is the contribution margin for Hyderabad night orders?', 'refund rate', 'on-time SLA', 'repeat rate'):")
        if st.button("Ask") and user_q:
            ans = answer_data_question(user_q, fdf)
            st.session_state.chat_history.insert(0, (user_q, ans))
        for q_text, a_text in st.session_state.chat_history[:5]:
            st.markdown(f"**Q:** {q_text}")
            st.markdown(a_text)
            st.markdown("---")

        with st.expander("Drill-Down: Raw Cleaned Order Explorer (First 500 Rows)"):
            st.dataframe(
                fdf[[
                    "order_id", "created_at_ist", "city", "period", "hour_band",
                    "experiment_group", "gmv", "discount", "delivery_fee", "refund_amount",
                    "contribution_margin", "delivered_minutes", "promised_minutes", "is_on_time",
                ]].head(500),
                use_container_width=True,
                hide_index=True,
            )


if __name__ == "__main__":
    main()

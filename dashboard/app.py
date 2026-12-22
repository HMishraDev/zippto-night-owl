"""Zippto Night Owl executive dashboard. Reads processed CSVs only."""
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl — Executive Decision Dashboard", layout="wide")

DATA = Path(__file__).resolve().parents[1] / "data" / "processed"
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
BANDS = ["00", "01", "02", "03", "04-05", "06-21", "22-23"]
FILES = ["data_quality_audit", "unit_economics_summary", "unit_economics_city_hour",
         "answers_12", "experiment_summary", "experiment_weekly_novelty",
         "bonus_halo_did", "bonus_forecast_4w"]
QUESTIONS = [
    "Delivered orders after cleaning", "Net GMV by city and rank", "Night share of orders",
    "Average order value by period", "On-time rate by period", "Contribution per order",
    "Lowest-margin night city", "Night repeat rate", "Refund rate by period",
    "Duplicate rows removed", "UTC-stamped raw rows", "Night experiment frequency and lift",
]
BLUE, TEAL, RED = "#3159A7", "#11857D", "#C54B52"
CONFIG = {"displayModeBar": False}


@st.cache_data
def load_data():
    return {name: pd.read_csv(DATA / f"{name}.csv",
                              dtype={"hour_band": str} if name == "unit_economics_city_hour" else None)
            for name in FILES}


try:
    data = load_data()
except (FileNotFoundError, pd.errors.ParserError) as exc:
    st.error(f"Processed dashboard data is unavailable. Ensure all required CSVs are deployed. {exc}")
    st.stop()

summary = data["unit_economics_summary"].set_index("period")
city_hour = data["unit_economics_city_hour"]
answers = data["answers_12"]
experiment = data["experiment_summary"].set_index("metric")
weekly = data["experiment_weekly_novelty"].sort_values("post_launch_week")
halo = data["bonus_halo_did"]
forecast = data["bonus_forecast_4w"]


def rupees(value, digits=2, signed=False):
    sign = "+" if signed and value > 0 else "−" if value < 0 else ""
    return f"{sign}₹{abs(value):,.{digits}f}"


def answer(q, metric, segment="All"):
    return float(answers.loc[(answers.question == q) & (answers.metric == metric)
                             & (answers.segment == segment), "value"].iloc[0])


def style(fig, height=370, money=False):
    fig.update_layout(template="plotly_white", height=height, margin=dict(l=12, r=12, t=28, b=12),
                      font=dict(family="Arial", color="#26354B"), legend_title_text="")
    if money:
        fig.update_yaxes(tickprefix="₹", separatethousands=True)
    return fig


def aggregate(frame):
    cols = ["orders", "gmv", "discount", "refunds", "delivery_fee", "net_revenue",
            "rider_cost", "packaging_cost", "night_store_cost", "contribution_margin"]
    return frame.groupby("period")[cols].sum()


def simulate(frame, fee, fixed):
    n = frame["orders"].sum()
    store_nights = frame["night_store_cost"].sum() / 2300
    margin = (frame.net_revenue.sum() - frame.delivery_fee.sum() + fee * n
              - frame.rider_cost.sum() - frame.packaging_cost.sum() - fixed * store_nights)
    return margin, margin / n if n else np.nan, store_nights


st.sidebar.title("Night Owl")
st.sidebar.caption("Executive decision dashboard · M1–M4")
st.sidebar.error("RECOMMENDATION: KILL FREE DELIVERY + PAUSE NIGHT OPS IN HYDERABAD & GURUGRAM")
city = st.sidebar.selectbox("Unit economics city", ["All cities"] + CITIES)
fee = st.sidebar.slider("Delivery fee (INR)", 0, 50, 25)
fixed = st.sidebar.slider("Fixed cost / store-night (INR)", 1000, 3000, 2300, step=50)
filtered = city_hour if city == "All cities" else city_hour.loc[city_hour.city == city]
night_filtered = filtered.loc[filtered.period == "Night"]
sim_total, sim_per, store_nights = simulate(night_filtered, fee, fixed)
st.sidebar.subheader("What-if simulator")
st.sidebar.metric("Night margin / order", rupees(sim_per, signed=True))
st.sidebar.metric("8-week night margin", rupees(sim_total, 0, signed=True))
st.sidebar.caption("Scenario charges the selected fee on every night order. Order volume stays fixed.")

st.title("Zippto Night Owl")
st.caption("Executive decision dashboard  |  IST  |  Launch: 28 September 2026  |  Eight post-launch weeks")
tabs = st.tabs(["Executive Summary", "Unit Economics (M2)", "Experiment & Novelty (M4)",
                "Halo & 4-Week Forecast", "12 Questions & Data Audit"])

with tabs[0]:
    st.header("Executive Summary")
    k = st.columns(5)
    k[0].metric("Delivered orders", f"{answer(1, 'delivered_orders'):,.0f}")
    k[1].metric("Night order share", f"{answer(3, 'night_share_pct'):.2f}%")
    k[2].metric("Day margin / order", rupees(summary.loc["Day", "margin_per_order"], signed=True))
    k[3].metric("Night margin / order", rupees(summary.loc["Night", "margin_per_order"], signed=True))
    k[4].metric("Free delivery lift", f"{experiment.loc['night_orders_per_user', 'lift_pct']:+.2f}%",
                help=f"Week 8: {weekly.iloc[-1].lift_pct:+.2f}%")
    st.caption(f"Free delivery lift in Week 8: {weekly.iloc[-1].lift_pct:+.2f}%")
    st.subheader("CFO takeaways")
    st.markdown(
        "- Free delivery lifted night frequency overall, and the lift faded by Week 8.\n"
        "- Night orders lose money after fixed store costs. Hyderabad and Gurugram have the lowest margins per order.\n"
        "- The halo analysis finds no statistically significant daytime lift. Reassess night coverage and fee subsidies."
    )
    st.subheader("Night margin by city")
    city_margin = city_hour.loc[city_hour.period == "Night"].groupby("city", as_index=False)[
        ["orders", "contribution_margin"]].sum()
    city_margin["margin"] = city_margin.contribution_margin / city_margin.orders
    city_margin["group"] = np.where(city_margin.city.isin(["Hyderabad", "Gurugram"]),
                                    "Priority review", "Other cities")
    fig = px.bar(city_margin.sort_values("margin"), x="city", y="margin", color="group",
                 color_discrete_map={"Priority review": RED, "Other cities": TEAL},
                 labels={"city": "City", "margin": "Margin / order", "group": ""},
                 hover_data={"margin": ":,.2f", "orders": ":,d"})
    fig.update_traces(hovertemplate="%{x}<br>Margin/order: ₹%{y:,.2f}<extra></extra>")
    st.plotly_chart(style(fig, money=True), width='stretch', config=CONFIG)

with tabs[1]:
    st.header("Unit Economics")
    st.caption(f"City filter · {city} | Since launch | INR")
    agg = aggregate(filtered)
    st.subheader("Contribution waterfall")
    components = ["Net revenue", "Rider cost", "Packaging", "Night store cost", "Contribution margin"]
    fig = go.Figure()
    for period, color in [("Day", BLUE), ("Night", TEAL)]:
        row = agg.loc[period]
        fig.add_bar(name=period, x=components,
                    y=[row.net_revenue, -row.rider_cost, -row.packaging_cost,
                       -row.night_store_cost, row.contribution_margin],
                    marker_color=color, hovertemplate="%{x}<br>₹%{y:,.2f}<extra>%{fullData.name}</extra>")
    fig.update_layout(barmode="group")
    st.plotly_chart(style(fig, money=True), width='stretch', config=CONFIG)
    with st.expander("Full waterfall"):
        st.dataframe(agg, width='stretch')
    st.subheader("City × hour band")
    heat = filtered.pivot_table(index="city", columns="hour_band", values="contribution_margin",
                                aggfunc="sum") / filtered.pivot_table(
                                    index="city", columns="hour_band", values="orders", aggfunc="sum")
    heat = heat.reindex(columns=BANDS)
    fig = go.Figure(go.Heatmap(z=heat.values, x=heat.columns, y=heat.index,
                               colorscale="RdYlGn", zmid=0, colorbar=dict(title="₹/order"),
                               hovertemplate="%{y} · %{x}<br>₹%{z:,.2f}/order<extra></extra>"))
    st.plotly_chart(style(fig, height=300), width='stretch', config=CONFIG)
    st.subheader("What-if margin simulator")
    st.caption("Use sidebar sliders to set a uniform fee and fixed cost. Volume and other costs stay constant.")
    baseline = night_filtered.contribution_margin.sum()
    n = night_filtered.orders.sum()
    breakeven = ((night_filtered.rider_cost.sum() + night_filtered.packaging_cost.sum()
                  + fixed * store_nights - night_filtered.net_revenue.sum()
                  + night_filtered.delivery_fee.sum()) / n) if n else np.nan
    c = st.columns(3)
    c[0].metric("Scenario margin / order", rupees(sim_per, signed=True))
    c[1].metric("Change vs historical", rupees(sim_total - baseline, 0, signed=True))
    c[2].metric("Break-even uniform fee", rupees(breakeven))
    fees = np.arange(0, 51)
    margins = [simulate(night_filtered, f, fixed)[1] for f in fees]
    fig = go.Figure(go.Scatter(x=fees, y=margins, mode="lines", line=dict(color=TEAL, width=3),
                               hovertemplate="Fee ₹%{x}<br>Margin ₹%{y:,.2f}<extra></extra>"))
    fig.add_hline(y=0, line_dash="dash", line_color=RED)
    fig.add_vline(x=fee, line_dash="dot", line_color=BLUE)
    fig.update_xaxes(title="Uniform delivery fee (₹)")
    fig.update_yaxes(title="Night margin / order")
    st.plotly_chart(style(fig, money=True), width='stretch', config=CONFIG)

with tabs[2]:
    st.header("Experiment & Novelty")
    st.subheader("Randomization and pre-launch balance")
    balance = experiment.loc[["sample_ratio", "pre_launch_orders_per_user", "pre_launch_aov"],
                             ["treatment", "control", "test", "p_value"]]
    st.dataframe(balance, width='stretch')
    st.caption("All three observed p-values exceed 0.05. These checks support balance on the measured dimensions.")
    st.subheader("Treatment vs control")
    metrics = ["night_conversion", "night_orders_per_user", "night_aov", "night_variable_margin_per_order",
               "night_variable_margin_per_user", "day_orders_per_user"]
    st.dataframe(experiment.loc[metrics, ["unit", "treatment", "control", "difference", "lift_pct",
                                         "ci_low", "ci_high", "p_value"]], width='stretch')
    st.caption("95% CIs cover treatment minus control. Conversion differences are percentage points.")
    st.subheader("Weekly novelty decay")
    scale = 100 / weekly.control
    fig = go.Figure()
    fig.add_scatter(x=weekly.post_launch_week, y=weekly.ci_low * scale, mode="lines",
                    line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=weekly.post_launch_week, y=weekly.ci_high * scale, mode="lines",
                    line=dict(width=0), fill="tonexty", fillcolor="rgba(49,89,167,0.16)",
                    name="95% interval", hoverinfo="skip")
    fig.add_scatter(x=weekly.post_launch_week, y=weekly.lift_pct, mode="lines+markers",
                    line=dict(color=BLUE, width=3), name="Lift",
                    hovertemplate="Week %{x}<br>Lift %{y:+.2f}%<extra></extra>")
    fig.add_hline(y=0, line_dash="dash", line_color=RED)
    fig.update_xaxes(title="Post-launch week", dtick=1)
    fig.update_yaxes(title="Lift (%)", ticksuffix="%")
    st.plotly_chart(style(fig), width='stretch', config=CONFIG)
    st.caption("Bands scale the difference CI by the observed control mean. Weekly tests are unadjusted.")

with tabs[3]:
    st.header("Halo & 4-Week Forecast")
    st.subheader("Daytime halo")
    st.info("No statistically significant daytime halo detected. Post-launch adoption defines the groups, limiting causal interpretation.")
    st.dataframe(halo, width='stretch')
    st.subheader("Night demand forecast")
    demand = forecast.loc[forecast.scenario == "status_quo"].sort_values("week")
    fig = go.Figure()
    for level, color in [(95, "rgba(49,89,167,0.10)"), (80, "rgba(49,89,167,0.20)")]:
        fig.add_scatter(x=demand.week, y=demand[f"orders_lo{level}"], mode="lines",
                        line=dict(width=0), showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=demand.week, y=demand[f"orders_hi{level}"], mode="lines",
                        line=dict(width=0), fill="tonexty", fillcolor=color,
                        name=f"{level}% interval", hoverinfo="skip")
    fig.add_scatter(x=demand.week, y=demand.night_orders, mode="lines+markers",
                    line=dict(color=BLUE, width=3), name="Forecast",
                    hovertemplate="Week %{x}<br>%{y:,.0f} orders<extra></extra>")
    fig.update_xaxes(title="Week", dtick=1)
    fig.update_yaxes(title="Night orders", separatethousands=True)
    st.plotly_chart(style(fig), width='stretch', config=CONFIG)
    st.subheader("Scenario comparison")
    fig = px.line(forecast, x="week", y="contribution_margin", color="scenario", markers=True,
                  color_discrete_map={"status_quo": BLUE, "remove_free_delivery": TEAL},
                  labels={"week": "Week", "contribution_margin": "Weekly margin", "scenario": ""})
    fig.update_traces(hovertemplate="Week %{x}<br>₹%{y:,.0f}<extra>%{fullData.name}</extra>")
    st.plotly_chart(style(fig, money=True), width='stretch', config=CONFIG)
    st.caption("Both scenarios assume zero incremental demand lift and Week 16 unit economics. Fixed cost is ₹257,600/week.")

with tabs[4]:
    st.header("12 Questions & Data Audit")
    table = answers.copy()
    table.insert(1, "question_text", table.question.map(dict(enumerate(QUESTIONS, start=1))))
    search = st.text_input("Search questions, segments or metrics")
    if search:
        mask = table.astype(str).apply(lambda col: col.str.contains(search, case=False, regex=False)).any(axis=1)
        table = table.loc[mask]
    st.dataframe(table.sort_values(["question", "segment", "metric"]), width='stretch', hide_index=True)
    st.download_button("Download answers CSV", answers.to_csv(index=False), "answers_12.csv", "text/csv")
    st.subheader("M1 raw-to-clean reconciliation")
    audit = data["data_quality_audit"].sort_values("step")
    st.caption(f"{audit.before_rows.iloc[0]:,} raw rows → {audit.after_rows.iloc[-1]:,} delivered orders")
    st.dataframe(audit, width='stretch', hide_index=True)


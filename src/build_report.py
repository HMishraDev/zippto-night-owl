"""Build M6 artifacts from processed CSVs only.

Dependencies: pandas, numpy, matplotlib, reportlab, pypdf.
Run: python src/build_report.py
Scenario math holds order volume and variable costs fixed, replaces delivery
fees with INR 25 per retained order, and removes all fixed costs of paused cities.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
REPORT = ROOT / "report"
FIG = REPORT / "figures"
DASH = "https://zippto-night-owl-axzfiorbgfskon8qtunfcc.streamlit.app"
REPO = "https://github.com/HMishraDev/zippto-night-owl"
KEEP = ["Bengaluru", "Mumbai"]
NAVY, BLUE, TEAL, ORANGE, GRAY = "#19324D", "#3569A8", "#008579", "#C36A23", "#536579"
W, H = A4
M = 42


def money(x, digits=2):
    return f"INR {x:,.{digits}f}"


def load():
    names = ["data_quality_audit", "unit_economics_summary", "unit_economics_city_hour",
             "answers_12", "experiment_summary", "experiment_weekly_novelty",
             "bonus_halo_did", "bonus_forecast_4w", "night_economics_weekly"]
    return {name: pd.read_csv(DATA / f"{name}.csv") for name in names}


def action_matrix(city):
    n = city.loc[city.period == "Night"].groupby("city")[
        ["orders", "delivery_fee", "contribution_margin", "night_store_cost"]].sum()
    base = n.contribution_margin.sum()
    fee = n.contribution_margin + 25 * n.orders - n.delivery_fee
    rows = [("Baseline", base), ("Fee only", fee.sum()),
            ("Pause HYD + GUR", n.loc[KEEP, "contribution_margin"].sum()),
            ("Both actions", fee.loc[KEEP].sum())]
    return pd.DataFrame([{"action": label, "margin": value, "change": value - base}
                         for label, value in rows]), n


def figures(d, matrix, city):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.edgecolor": "#CAD3DC",
                         "axes.labelcolor": NAVY, "text.color": NAVY, "xtick.color": GRAY,
                         "ytick.color": GRAY, "figure.facecolor": "white", "axes.facecolor": "white"})
    def save(fig, name):
        fig.savefig(FIG / name, dpi=300, bbox_inches="tight", facecolor="white")
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.4, 3.5))
    vals = (city.contribution_margin / city.orders).sort_values()
    ax.barh(vals.index, vals.values, color=[ORANGE if x not in KEEP else TEAL for x in vals.index])
    ax.axvline(0, color=GRAY, lw=0.8)
    for i, v in enumerate(vals):
        ax.text(v - 1.2 if v < 0 else v + 1.2, i, f"{v:,.2f}",
                ha="right" if v < 0 else "left", va="center", fontweight="bold")
    ax.set_xlim(min(vals) * 1.25, max(6, max(vals) * 1.25))
    ax.set_xlabel("Night contribution margin / order (INR)")
    ax.set_title("Night margin by city | eight weeks", loc="left", fontweight="bold")
    fig.tight_layout()
    save(fig, "fig1_city_night_margin.png")

    summary = d["unit_economics_summary"].set_index("period")
    fig, axes = plt.subplots(2, 1, figsize=(8.2, 5.2))
    for ax, period in zip(axes, ["Day", "Night"]):
        r = summary.loc[period]
        amounts = [r.net_revenue / r.orders, -r.rider_cost / r.orders,
                   -r.packaging_cost / r.orders, -r.night_store_cost / r.orders]
        running = 0
        for i, v in enumerate(amounts):
            bottom = min(running, running + v) if i else 0
            ax.bar(i, abs(v), bottom=bottom, color=BLUE if i == 0 else ORANGE, width=.62)
            ax.annotate(f"{v:+.2f}" if i else f"{v:.2f}", (i, max(running, running + v)),
                        xytext=(0, 4), textcoords="offset points", ha="center", fontsize=9)
            running += v
        ax.bar(4, running, color=TEAL if running >= 0 else ORANGE, width=.62)
        ax.annotate(f"{running:+.2f}", (4, running), xytext=(0, 5 if running >= 0 else -12),
                    textcoords="offset points", ha="center", fontsize=9, fontweight="bold")
        ax.set_xticks(range(5), ["Net revenue", "Rider", "Packaging", "Store", "Margin"])
        ax.axhline(0, color=GRAY, lw=.7)
        ax.set_ylim(-45, max(amounts) * 1.35)
        ax.set_title(period, loc="left", fontweight="bold")
        ax.set_ylabel("INR / order")
    fig.tight_layout(h_pad=1.3)
    save(fig, "fig2_unit_econ_waterfall.png")

    w = d["experiment_weekly_novelty"].sort_values("post_launch_week")
    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    scale = 100 / w.control
    ax.fill_between(w.post_launch_week.to_numpy(), (w.ci_low * scale).to_numpy(),
                    (w.ci_high * scale).to_numpy(), color=BLUE, alpha=.16, label="95% scaled CI")
    ax.plot(w.post_launch_week, w.lift_pct, color=BLUE, marker="o", lw=2)
    ax.axhline(0, color=GRAY, lw=.8, ls="--")
    for _, r in w.iloc[[0, -1]].iterrows():
        label = f"{r.lift_pct:+.2f}%" + (f"\np={r.p_value:.3f}" if r.post_launch_week == 8 else "")
        ax.annotate(label, (r.post_launch_week, r.lift_pct), xytext=(0, 12),
                    textcoords="offset points", ha="center", fontweight="bold")
    ax.set_xticks(w.post_launch_week)
    ax.set_xlabel("Post-launch week")
    ax.set_ylabel("Night orders / user lift (%)")
    ax.set_ylim(min(-12, (w.ci_low * scale).min() - 3), (w.ci_high * scale).max() + 12)
    ax.set_title("Free delivery lift fades", loc="left", fontweight="bold")
    fig.tight_layout()
    save(fig, "fig3_novelty_decay.png")

    hist = d["night_economics_weekly"].sort_values("week")
    fc = d["bonus_forecast_4w"]
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    ax.plot(hist.week, hist.contribution_margin, color=NAVY, marker="o", label="Actual")
    for scenario, label, color in [("status_quo", "Status quo", BLUE),
                                    ("remove_free_delivery", "Remove free delivery", TEAL)]:
        f = fc.loc[fc.scenario == scenario].sort_values("week")
        ax.plot([hist.week.iloc[-1], *f.week], [hist.contribution_margin.iloc[-1], *f.contribution_margin],
                color=color, marker="o", ls="--", label=label)
    ax.axhline(0, color=GRAY, lw=.8)
    ax.axvline(16.5, color=GRAY, ls=":", lw=.8)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x / 1000:,.0f}k"))
    ax.set_xticks(range(9, 21))
    ax.set_ylabel("Weekly margin (INR)")
    ax.set_xlabel("Week")
    ax.set_title("Actual and forecast night margin", loc="left", fontweight="bold")
    ax.set_ylim(top=16000)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.01), ncol=3)
    ax.set_title("Actual and forecast night margin", loc="left", fontweight="bold", pad=34)
    ax.text(.99, .99, f"Fixed cost: {money(fc.fixed_store_cost.iloc[0], 0)} / week",
            transform=ax.transAxes, ha="right", va="top", fontsize=8, color=GRAY)
    fig.tight_layout()
    save(fig, "fig4_forecast_scenarios.png")


class Page:
    """Top-origin PDF layout in points."""
    def __init__(self, path, title):
        self.c = canvas.Canvas(str(path), pagesize=A4)
        self.c.setTitle(title)
        self.c.setAuthor("Zippto Analytics")

    def text(self, x, top, value, size=10, bold=False, color=NAVY):
        self.c.setFillColor(colors.HexColor(color))
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        self.c.drawString(x, H - top, str(value))

    def paragraph(self, top, value, size=10, width=None, color=GRAY, leading=None):
        leading = leading or size * 1.4
        lines = simpleSplit(value, "Helvetica", size, width or W - 2 * M)
        for line in lines:
            self.text(M, top, line, size, color=color)
            top += leading
        return top

    def header(self, kicker, title, page, total=8):
        self.c.setFillColor(colors.HexColor(TEAL))
        self.c.rect(0, H - 7, W, 7, fill=1, stroke=0)
        self.text(M, 34, "ZIPPTO  /  ANALYTICS", 9, True, TEAL)
        self.text(M, 60, kicker.upper(), 9, True, GRAY)
        self.text(M, 91, title, 23, True)
        self.c.setStrokeColor(colors.HexColor("#DCE3EA"))
        self.c.line(M, H - 105, W - M, H - 105)
        self.c.line(M, 40, W - M, 40)
        self.text(M, H - 25, "Night Owl  /  Decision brief  /  Source: processed CSVs", 8, color=GRAY)
        self.text(W - M - 32, H - 25, f"{page} / {total}", 8, color=GRAY)

    def heading(self, top, label):
        self.text(M, top, label, 13, True, TEAL)
        return top + 21

    def table(self, top, headers, rows, widths, size=9, row_height=21):
        for idx, row in enumerate([headers, *rows]):
            if top + row_height > H - 48:
                raise ValueError(f"Table exceeds page at {top}: {row}")
            self.c.setFillColor(colors.HexColor(NAVY if idx == 0 else
                                               "#F0F4F7" if idx % 2 else "#FFFFFF"))
            self.c.rect(M, H - top - row_height, sum(widths), row_height, fill=1, stroke=0)
            x = M + 6
            for value, width in zip(row, widths):
                text = str(value)
                font = "Helvetica-Bold" if idx == 0 else "Helvetica"
                if self.c.stringWidth(text, font, size) > width - 10:
                    raise ValueError(f"Table cell too wide: {text} ({width})")
                self.text(x, top + row_height * .68, text, size, idx == 0,
                          "#FFFFFF" if idx == 0 else NAVY)
                x += width
            top += row_height
        return top + 13

    def image(self, top, name, height):
        from PIL import Image
        path = FIG / name
        with Image.open(path) as im:
            iw, ih = im.size
        width = min(W - 2 * M, height * iw / ih)
        actual_h = width * ih / iw
        self.c.drawImage(str(path), (W - width) / 2, H - top - actual_h,
                         width, actual_h, preserveAspectRatio=True, mask="auto")
        return top + actual_h + 12

    def next(self):
        self.c.showPage()

    def save(self):
        self.c.save()


def matrix_table(p, top, matrix):
    rows = [(r.action, money(r.margin), money(r.change)) for r in matrix.itertuples()]
    return p.table(top, ["Action", "8-week margin", "Change vs baseline"], rows, [155, 170, 185])


def memo(d, matrix, city):
    s = d["unit_economics_summary"].set_index("period")
    e = d["experiment_summary"].set_index("metric")
    w = d["experiment_weekly_novelty"].sort_values("post_launch_week")
    h = d["bonus_halo_did"].set_index("metric")
    cm = lambda c: city.loc[c, "contribution_margin"] / city.loc[c, "orders"]
    lines = [
        f"Fixed costs drag night margin to {money(s.loc['Night','margin_per_order'])}/order versus day "
        f"{money(s.loc['Day','margin_per_order'])}. HYD {money(cm('Hyderabad'))}, GUR {money(cm('Gurugram'))}, "
        f"BLR {money(cm('Bengaluru'))}, MUM {money(cm('Mumbai'))} per order.",
        f"Free delivery lifted frequency {e.loc['night_orders_per_user','lift_pct']:.2f}% overall; "
        f"Week 8 was {w.iloc[-1].lift_pct:.2f}% (p={w.iloc[-1].p_value:.3f}). "
        f"Variable margin/user fell {abs(e.loc['night_variable_margin_per_user','lift_pct']):.2f}% "
        f"(p={e.loc['night_variable_margin_per_user','p_value']:.2g}). AOV was flat; conversion was non-significant.",
        f"Daytime halo lacks statistical support. Orders/user DiD {h.loc['day_orders_per_user','did']:.4f} "
        f"(p={h.loc['day_orders_per_user','p_value']:.4f}); GMV/user "
        f"{money(h.loc['day_gmv_per_user','did'])} (p={h.loc['day_gmv_per_user','p_value']:.4f}). "
        "The four-week status quo forecast remains negative.",
    ]
    md = ["# CFO Decision Memo", "", "TO: CFO & Leadership, Zippto  ",
          "FROM: Analytics (Himanshu Mishra)  ", "DATE: December 22, 2026  ",
          "SUBJECT: Night Owl Audit — Kill Free Delivery & Pause Hyderabad/Gurugram Night Ops", "",
          "## Decision", "Charge INR 25 on all night orders. Pause night operations in Hyderabad and Gurugram.",
          "", "| Action | 8-week margin | Change vs baseline |", "|---|---:|---:|"]
    md += [f"| {r.action} | {money(r.margin)} | {money(r.change)} |" for r in matrix.itertuples()]
    md += ["", "Static scenario holds demand and variable costs fixed; paused-city store costs are fully avoidable.",
           "", "## Evidence", *[f"- {line}" for line in lines], "", "## 30/60-day plan",
           "- 30 days: end the subsidy and pause Hyderabad/Gurugram nights. Track refunds and on-time delivery weekly.",
           "- 60 days: review demand and margin in Bengaluru/Mumbai; test a minimum order value or a shorter 00:00–02:00 window.",
           "", f"[Live dashboard]({DASH}) | [GitHub]({REPO})"]
    (REPORT / "cfo_memo.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    p = Page(REPORT / "cfo_memo.pdf", "CFO Decision Memo")
    p.header("Decision memo", "Night Owl | CFO decision", 1, 1)
    p.text(M, 130, "TO: CFO & Leadership, Zippto    |    FROM: Analytics (Himanshu Mishra)", 10, True)
    p.text(M, 148, "DATE: December 22, 2026", 10)
    p.paragraph(171, "SUBJECT: Night Owl Audit - Kill Free Delivery & Pause Hyderabad/Gurugram Night Ops", 10)
    p.heading(207, "Decision")
    p.paragraph(230, "Charge INR 25 on all night orders. Pause night operations in Hyderabad and Gurugram.", 12, color=NAVY)
    matrix_table(p, 264, matrix)
    p.paragraph(390, "Eight-week static scenario. Demand and variable costs stay fixed. Paused-city fixed costs are fully avoidable.", 9)
    p.heading(430, "Evidence")
    top = 454
    for line in lines:
        top = p.paragraph(top, "- " + line, 10, leading=15) + 10
    p.heading(620, "30 / 60-day plan")
    p.paragraph(646, "30 days: end the subsidy and pause Hyderabad/Gurugram nights. Monitor refunds and on-time delivery weekly.", 10)
    p.paragraph(687, "60 days: review Bengaluru/Mumbai demand and margin. Test a minimum order value or a shorter 00:00-02:00 window.", 10)
    p.text(M, 751, "Live dashboard", 10, True, BLUE)
    p.c.linkURL(DASH, (M, H - 755, M + 90, H - 738), relative=0)
    p.text(M + 120, 751, "GitHub repository", 10, True, BLUE)
    p.c.linkURL(REPO, (M + 120, H - 755, M + 215, H - 738), relative=0)
    p.save()


def report(d, matrix, city):
    s = d["unit_economics_summary"].set_index("period")
    e = d["experiment_summary"].set_index("metric")
    w = d["experiment_weekly_novelty"].sort_values("post_launch_week")
    h = d["bonus_halo_did"]
    fc = d["bonus_forecast_4w"]
    p = Page(REPORT / "zippto_night_owl_report.pdf", "Zippto Night Owl | Executive Report")
    p.header("Executive report  /  December 22, 2026", "Night Owl | Decision brief", 1)
    p.heading(138, "Decision")
    p.paragraph(165, "End free night delivery and pause night operations in Hyderabad and Gurugram. "
                "Retain Bengaluru and Mumbai for a narrower operating test.", 12)
    p.heading(222, "Eight-week action matrix")
    matrix_table(p, 240, matrix)
    p.paragraph(365, "Scenario assumptions: INR 25 charged on every retained night order; unchanged volume and "
                "variable costs; all paused-city store costs avoided. Values are static estimates.", 10)
    p.heading(435, "Executive summary")
    top = 463
    for line in [
        f"Night margin is {money(s.loc['Night','margin_per_order'])} per order versus "
        f"{money(s.loc['Day','margin_per_order'])} for day orders.",
        f"Overall night frequency lift was {e.loc['night_orders_per_user','lift_pct']:.2f}%. "
        f"Week 8 lift was {w.iloc[-1].lift_pct:.2f}% (p={w.iloc[-1].p_value:.3f}).",
        "The daytime halo estimates are inconclusive. The adoption-based comparison is subject to selection bias.",
    ]:
        top = p.paragraph(top, "- " + line, 11) + 15
    p.text(M, 700, "Live dashboard", 10, True, BLUE)
    p.c.linkURL(DASH, (M, H - 705, M + 95, H - 688), relative=0)
    p.next()

    p.header("M1  /  Data integrity", "Raw-to-clean reconciliation", 2)
    audit = d["data_quality_audit"].sort_values("step")
    p.table(135, ["Step", "Operation", "Before", "After"],
            [(r.step, r.operation.replace("_", " "), f"{r.before_rows:,}", f"{r.after_rows:,}")
             for r in audit.itertuples()], [38, 220, 126, 126], size=9, row_height=25)
    p.heading(405, "Audit checkpoints")
    details = audit.set_index("operation")
    top = 435
    for op in ["timestamp_standardization", "city_standardization", "deduplicate_order_id",
               "remove_test_orders", "separate_refunds", "filter_delivered"]:
        r = details.loc[op]
        top = p.paragraph(top, f"{op.replace('_', ' ').title()}: {r.details}.", 10) + 13
    p.paragraph(top + 8, "Refunds are saved separately and linked to delivered orders. "
                "Deduplication counts repeated IDs, including cross-source copies. "
                "Test removal follows deduplication.", 10)
    p.next()

    p.header("M2  /  Unit economics", "Night margin by city", 3)
    p.paragraph(132, "Contribution includes fixed store-night costs. City values use eight weeks of orders and costs.", 10)
    p.image(163, "fig1_city_night_margin.png", 285)
    p.heading(466, "City economics")
    p.table(485, ["City", "Night orders", "Total margin", "Margin / order"],
            [(name, f"{r.orders:,}", money(r.contribution_margin, 0),
              money(r.contribution_margin / r.orders)) for name, r in city.iterrows()],
            [110, 100, 150, 150], row_height=25)
    p.paragraph(650, "Orange identifies the two cities proposed for a pause. The action matrix assumes "
                "their fixed costs can be eliminated in full.", 10)
    p.next()

    p.header("M2  /  Unit economics", "Per-order cost bridge", 4)
    p.image(120, "fig2_unit_econ_waterfall.png", 300)
    p.heading(435, "Hour-band economics")
    ch = d["unit_economics_city_hour"].copy()
    ch["band"] = ch.hour_band.astype(str).replace({"0": "00", "1": "01", "2": "02", "3": "03"})
    bands = ["00", "01", "02", "03", "04-05", "06-21", "22-23"]
    rows = []
    for band in bands:
        r = ch.loc[ch.band == band].set_index("city")
        rows.append([band] + [f"{r.loc[c,'margin_per_order']:,.2f}" if c in r.index else "n/a"
                             for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]])
    p.table(455, ["Hour IST", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"], rows,
            [90, 105, 100, 105, 110], size=9, row_height=23)
    p.paragraph(660, "Table values are contribution margin per order in INR. Revenue uses gross GMV less "
                "discounts plus delivery fees. Refund-adjusted sensitivity appears on page 8.", 10)
    p.next()

    p.header("M3  /  Business questions", "Answers from the SQL pipeline", 5)
    a = d["answers_12"].sort_values(["question", "segment", "metric"])
    rows = [(r.query_ref, r.segment, r.metric, f"{r.value:,.4f}") for r in a.itertuples()]
    p.table(125, ["Query", "Segment", "Metric", "Value"], rows, [52, 135, 210, 113],
            size=8, row_height=19)
    p.next()

    p.header("M4  /  Experiment", "Lift faded by Week 8", 6)
    p.paragraph(126, "Treatment is free delivery. Confidence intervals cover treatment minus control. "
                "Order-level metrics use order-level tests.", 9)
    keys = ["sample_ratio", "pre_launch_orders_per_user", "pre_launch_aov", "night_conversion",
            "night_orders_per_user", "night_aov", "night_variable_margin_per_order",
            "night_variable_margin_per_user", "day_orders_per_user"]
    labels = ["SRM", "Pre orders/user", "Pre AOV", "Night conversion", "Night orders/user",
              "Night AOV", "Night margin/order", "Night margin/user", "Day orders/user"]
    rows = [(label, f"{e.loc[k,'treatment']:,.3f}", f"{e.loc[k,'control']:,.3f}",
             f"{e.loc[k,'p_value']:.3g}") for k, label in zip(keys, labels)]
    p.table(158, ["Metric", "Treatment", "Control", "p-value"], rows, [185, 110, 110, 105],
            size=9, row_height=21)
    p.image(390, "fig3_novelty_decay.png", 285)
    p.paragraph(700, "The shaded interval scales the difference CI by the observed control mean. "
                "Weekly tests have no multiple-comparison adjustment.", 9)
    p.next()

    p.header("Bonus  /  Halo and forecast", "No supported daytime halo", 7)
    p.table(125, ["DiD metric", "Estimate", "95% CI", "p-value"],
            [(r.metric.replace("day_", "").replace("_per_user", "/user").replace("_", " "),
              f"{r.did:,.3f}", f"[{r.ci_low:,.2f}, {r.ci_high:,.2f}]", f"{r.p_value:.4f}")
             for r in h.itertuples()], [155, 90, 165, 100], size=9)
    p.paragraph(207, "Adopters are defined by post-launch behavior. Selection and differing trends can "
                "confound the DiD estimate.", 9)
    p.image(245, "fig4_forecast_scenarios.png", 250)
    p.heading(525, "Forecast assumptions")
    p.paragraph(551, "Holt linear trend uses eight weekly observations. Both scenarios assume zero "
                "incremental demand lift and Week 16 unit economics. Removing free delivery charges "
                "INR 25 on every order. Fixed cost remains INR 257,600 per week.", 10)
    p.table(620, ["Week", "Orders", "Status quo", "Remove free"],
            [(week, f"{g.night_orders.iloc[0]:,.0f}",
              money(g.loc[g.scenario == "status_quo", "contribution_margin"].iloc[0], 0),
              money(g.loc[g.scenario == "remove_free_delivery", "contribution_margin"].iloc[0], 0))
             for week, g in fc.groupby("week")], [65, 95, 175, 175], size=9)
    p.next()

    p.header("Decision  /  Risks and sensitivity", "Execution and guardrails", 8)
    p.heading(140, "30 days")
    p.paragraph(168, "End the subsidy and pause Hyderabad/Gurugram night operations. Confirm which store "
                "costs can be removed. Track refunds, on-time delivery, order volume and contribution weekly.", 11)
    p.heading(240, "60 days")
    p.paragraph(268, "Review Bengaluru and Mumbai performance. Test a minimum order value or a shorter "
                "00:00-02:00 window with a holdout. Monitor daytime orders for unintended shifts.", 11)
    p.heading(340, "Demand sensitivity")
    kept = city.loc[KEEP]
    fixed = kept.night_store_cost.sum()
    variable = (kept.contribution_margin + kept.night_store_cost + 25 * kept.orders - kept.delivery_fee).sum()
    threshold = 100 * (1 - fixed / variable)
    p.paragraph(368, f"At retained-city fee-only unit economics, combined margin breaks even at "
                f"{100 - threshold:.2f}% of historical volume if variable costs scale with orders and "
                f"fixed costs remain {money(fixed, 0)}. A demand decline of {threshold:.2f}% would erase "
                "the modeled positive margin. Validate willingness to pay with a holdout.", 11)
    p.heading(475, "Refund-adjusted sensitivity")
    adj = s.loc["Night", "revenue_after_refunds"] - s.loc["Night", "net_revenue"]
    p.paragraph(503, f"Applying the pipeline's refund-adjusted revenue reduces baseline night margin by "
                f"{money(-adj)} to {money(s.loc['Night','contribution_margin'] + adj)}. "
                "This sensitivity applies the gross margin rate to refunded GMV. The action matrix uses "
                "the cost-sheet revenue definition.", 11)
    p.heading(600, "Interpretation limits")
    p.paragraph(628, "The static matrix assumes no demand response and fully avoidable paused-city costs. "
                "Forecasts use a short history. The halo comparison cannot establish causality. "
                "Review service quality and customer retention before expanding the test.", 11)
    p.text(M, 735, "Live dashboard  |  GitHub repository", 10, True, BLUE)
    p.c.linkURL(DASH, (M, H - 740, M + 90, H - 723), relative=0)
    p.c.linkURL(REPO, (M + 95, H - 740, M + 210, H - 723), relative=0)
    p.save()


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    d = load()
    matrix, city = action_matrix(d["unit_economics_city_hour"])
    summary = d["unit_economics_summary"].set_index("period")
    if not np.isclose(city.contribution_margin.sum(), summary.loc["Night", "contribution_margin"]):
        raise ValueError("City and summary night margins do not reconcile")
    if not np.isclose(d["night_economics_weekly"].contribution_margin.sum(),
                      summary.loc["Night", "contribution_margin"]):
        raise ValueError("Weekly history and summary night margins do not reconcile")
    print("=== Eight-week action impact (INR) ===")
    print(matrix.to_string(index=False, float_format=lambda x: f"{x:,.4f}"))
    figures(d, matrix, city)
    memo(d, matrix, city)
    report(d, matrix, city)
    for name in ["cfo_memo.pdf", "zippto_night_owl_report.pdf"]:
        pages = len(PdfReader(REPORT / name).pages)
        print(f"{name}: {pages} pages")
        if name == "cfo_memo.pdf" and pages != 1:
            raise ValueError("Memo must be one page")
        if name != "cfo_memo.pdf" and not 6 <= pages <= 8:
            raise ValueError("Report must be 6-8 pages")


if __name__ == "__main__":
    main()

"""M4 experiment readout. Run with python src/experiment_stats.py.

Differences and confidence intervals are treatment minus control. AOV and
per-order margin use order-level Welch tests. User-level metrics include
zero-order assigned users. Fixed store costs are excluded from variable margin.
"""
from pathlib import Path
import json

import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
LAUNCH = pd.Timestamp("2026-09-28")
TREAT = "free_delivery"
CONTROL = "control"


def welch(name, treatment, control, unit):
    t = pd.Series(treatment, dtype=float).dropna()
    c = pd.Series(control, dtype=float).dropna()
    if len(t) < 2 or len(c) < 2:
        raise ValueError(f"Insufficient observations for {name}")
    if t.nunique() == 1 and c.nunique() == 1:
        # Constant fees have no sampling variance for a Welch test.
        return result(name, t.mean(), c.mean(), len(t), len(c), unit,
                      "constant values", float("nan"), float("nan"),
                      t.mean() - c.mean(), t.mean() - c.mean())
    test = stats.ttest_ind(t, c, equal_var=False)
    ci = test.confidence_interval(confidence_level=0.95)
    return result(name, t.mean(), c.mean(), len(t), len(c), unit,
                  "Welch t", test.statistic, test.pvalue, ci.low, ci.high)


def result(name, t, c, nt, nc, unit, test, stat, p, low, high):
    diff = t - c
    return dict(metric=name, unit=unit, treatment=t, control=c,
                n_treatment=nt, n_control=nc, difference=diff,
                lift_pct=100 * diff / c if c != 0 else float("nan"),
                test=test, statistic=stat, p_value=p, ci_low=low, ci_high=high)


def conversion(t, c):
    nt, nc = len(t), len(c)
    pt, pc = t.mean(), c.mean()
    pooled = (t.sum() + c.sum()) / (nt + nc)
    se_null = (pooled * (1 - pooled) * (1 / nt + 1 / nc)) ** 0.5
    z = (pt - pc) / se_null if se_null else 0.0
    p = 2 * stats.norm.sf(abs(z))
    se = (pt * (1 - pt) / nt + pc * (1 - pc) / nc) ** 0.5
    zcrit = stats.norm.ppf(0.975)
    return result("night_conversion", 100 * pt, 100 * pc, nt, nc, "percent",
                  "two-proportion z", z, p, 100 * (pt - pc - zcrit * se),
                  100 * (pt - pc + zcrit * se))


def main():
    orders = pd.read_parquet(OUT / "orders_clean.parquet")
    orders["created_at_ist"] = pd.to_datetime(orders["created_at_ist"])
    orders["night"] = orders["created_at_ist"].dt.hour.isin([0, 1, 2, 3])
    assignment = pd.read_csv(RAW / "experiment_assignment.csv")
    if not assignment["customer_id"].is_unique:
        raise ValueError("Assignment contains duplicate users")
    if set(assignment["experiment_group"]) != {TREAT, CONTROL}:
        raise ValueError("Unexpected experiment groups")
    costs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8-sig"))
    rider = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    orders = orders.merge(assignment, on="customer_id", how="inner", validate="many_to_one")
    orders["rider_cost"] = orders["created_at_ist"].dt.hour.map(rider)
    if orders["rider_cost"].isna().any():
        raise ValueError("Missing hourly rider costs")
    orders["variable_margin"] = (
        costs["gross_margin_on_goods"] * (orders["gmv"] - orders["discount"])
        + orders["delivery_fee"] - orders["rider_cost"] - costs["packaging_cost_per_order"]
    )
    counts = assignment["experiment_group"].value_counts().reindex([TREAT, CONTROL])
    chi, p = stats.chisquare(counts.to_numpy(), f_exp=[len(assignment) / 2] * 2)
    print("=== Randomization / SRM ===")
    print(pd.DataFrame({"count": counts, "split_pct": 100 * counts / len(assignment)}).to_string())
    print(f"Chi-square: {chi:.6f}, p-value: {p:.6g}")
    srm = result("sample_ratio", counts[TREAT], counts[CONTROL], counts[TREAT],
                 counts[CONTROL], "users", "chi-square GOF 50/50", chi, p, float("nan"), float("nan"))
    srm["lift_pct"] = float("nan")

    pre = orders.loc[orders["created_at_ist"] < LAUNCH]
    post = orders.loc[orders["created_at_ist"] >= LAUNCH]
    night = post.loc[post["night"]]
    day = post.loc[~post["night"]]
    users = assignment.copy().set_index("customer_id")

    def user_sum(frame, column=None):
        grouped = frame.groupby("customer_id")
        values = grouped.size() if column is None else grouped[column].sum()
        return users.index.to_series().map(values).fillna(0).astype(float)

    def split(values):
        return values.loc[users["experiment_group"] == TREAT], values.loc[users["experiment_group"] == CONTROL]

    def order_test(name, frame, column, unit):
        return welch(name, frame.loc[frame.experiment_group == TREAT, column],
                     frame.loc[frame.experiment_group == CONTROL, column], unit)

    pre_counts = user_sum(pre)
    night_counts = user_sum(night)
    day_counts = user_sum(day)
    rows = [
        welch("pre_launch_orders_per_user", *split(pre_counts), "orders/user"),
        order_test("pre_launch_aov", pre, "gmv", "INR/order"),
        conversion(*split((night_counts >= 1).astype(float))),
        welch("night_orders_per_user", *split(night_counts), "orders/user"),
        order_test("night_aov", night, "gmv", "INR/order"),
        order_test("night_variable_margin_per_order", night, "variable_margin", "INR/order"),
        welch("night_variable_margin_per_user", *split(user_sum(night, "variable_margin")), "INR/user"),
        welch("day_orders_per_user", *split(day_counts), "orders/user"),
        order_test("night_delivery_fee", night, "delivery_fee", "INR/order"),
        order_test("night_discount", night, "discount", "INR/order"),
    ]
    summary = pd.DataFrame([srm, *rows])
    OUT.mkdir(parents=True, exist_ok=True)
    summary.to_csv(OUT / "experiment_summary.csv", index=False)

    weekly = []
    for week in range(1, 9):
        start = LAUNCH + pd.Timedelta(weeks=week - 1)
        end = start + pd.Timedelta(weeks=1)
        frame = night.loc[(night.created_at_ist >= start) & (night.created_at_ist < end)]
        row = welch("night_orders_per_user", *split(user_sum(frame)), "orders/user")
        weekly.append(dict(post_launch_week=week, start_date=start.date(),
                           end_date_exclusive=end.date(), **row))
    weekly = pd.DataFrame(weekly)
    weekly.to_csv(OUT / "experiment_weekly_novelty.csv", index=False)
    fmt = lambda x: f"{x:,.6f}"
    print("\n=== Experiment summary ===")
    print("Differences and 95% CIs are treatment minus control. Conversion differences are percentage points.")
    print("Order-level tests use orders as observations. Variable margin excludes fixed store costs.")
    def display(frame):
        return frame.to_string(index=False, float_format=fmt,
                               formatters={"p_value": lambda p: f"{p:.4g}"})
    print(display(summary))
    print("\n=== Weekly novelty ===")
    print(display(weekly))


if __name__ == "__main__":
    main()

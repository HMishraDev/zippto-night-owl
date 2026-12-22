"""Bonus analyses. Inputs are read-only. Run with python src/bonus_analysis.py.

Halo estimates compare groups defined by post-launch behavior and are descriptive.
Forecast intervals condition on fitted Holt parameters and scenario assumptions.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.holtwinters import ExponentialSmoothing

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
START = pd.Timestamp("2026-08-03")
LAUNCH = pd.Timestamp("2026-09-28")
END = pd.Timestamp("2026-11-23")


def halo(orders, assignment):
    day = orders.loc[~orders["night"]]
    users = pd.DataFrame(index=pd.Index(assignment["customer_id"], name="customer_id"))
    adopters = orders.loc[orders["night"] & orders["created_at_ist"].ge(LAUNCH), "customer_id"]
    users["group"] = np.where(users.index.isin(adopters), "night_adopters", "non_night_users")
    for period, mask in [("pre", day.created_at_ist.lt(LAUNCH)), ("post", day.created_at_ist.ge(LAUNCH))]:
        grouped = day.loc[mask].groupby("customer_id")
        users[f"{period}_orders"] = users.index.to_series().map(grouped.size()).fillna(0)
        users[f"{period}_gmv"] = users.index.to_series().map(grouped["gmv"].sum()).fillna(0)
    rows = []
    for metric in ["orders", "gmv"]:
        a = users.loc[users.group == "night_adopters"]
        b = users.loc[users.group == "non_night_users"]
        da = a[f"post_{metric}"] - a[f"pre_{metric}"]
        db = b[f"post_{metric}"] - b[f"pre_{metric}"]
        test = stats.ttest_ind(da, db, equal_var=False)
        ci = test.confidence_interval(0.95)
        se = (da.var(ddof=1) / len(da) + db.var(ddof=1) / len(db)) ** 0.5
        rows.append(dict(metric=f"day_{metric}_per_user", n_adopters=len(a), n_non_night=len(b),
                         pre_adopters=a[f"pre_{metric}"].mean(), post_adopters=a[f"post_{metric}"].mean(),
                         pre_non_night=b[f"pre_{metric}"].mean(), post_non_night=b[f"post_{metric}"].mean(),
                         delta_adopters=da.mean(), delta_non_night=db.mean(),
                         did=da.mean() - db.mean(), standard_error=se,
                         ci_low=ci.low, ci_high=ci.high, p_value=test.pvalue))
    return pd.DataFrame(rows)


def forecast(orders, costs, riders, stores):
    night = orders.loc[orders["night"]].copy()
    night["week"] = ((night.created_at_ist - START).dt.days // 7 + 1).astype(int)
    night["variable_margin"] = (
        costs["gross_margin_on_goods"] * (night.gmv - night.discount) + night.delivery_fee
        - night.created_at_ist.dt.hour.map(riders) - costs["packaging_cost_per_order"]
    )
    if night.variable_margin.isna().any():
        raise ValueError("Missing margin inputs")
    fixed = int(stores["night_enabled"].sum()) * 7 * costs["night_store_cost_per_store_per_night_inr"]
    history = night.loc[night.week.between(9, 16)].groupby("week").agg(
        night_orders=("order_id", "size"), variable_margin=("variable_margin", "sum"))
    history = history.reindex(range(9, 17), fill_value=0)
    history["contribution_margin"] = history.variable_margin - fixed
    model = ExponentialSmoothing(history.night_orders.to_numpy(dtype=float), trend="add",
                                 seasonal=None, initialization_method="estimated").fit()
    point = np.maximum(model.forecast(4), 0)
    paths = model.simulate(4, anchor="end", repetitions=10000, error="add",
                           rng=np.random.default_rng(42))
    paths = np.maximum(np.asarray(paths), 0)
    # Week 16 represents current unit economics. Both scenarios use the same
    # demand forecast under the assumed zero incremental free-delivery lift.
    recent = night.loc[night.week == 16]
    current_margin = recent.variable_margin.mean()
    no_free_margin = (recent.variable_margin - recent.delivery_fee + 25.0).mean()
    rows = []
    for i in range(4):
        lo95, lo80, hi80, hi95 = np.quantile(paths[i], [0.025, 0.10, 0.90, 0.975])
        for scenario, margin in [("status_quo", current_margin), ("remove_free_delivery", no_free_margin)]:
            bounds = sorted([lo95 * margin - fixed, hi95 * margin - fixed])
            bounds80 = sorted([lo80 * margin - fixed, hi80 * margin - fixed])
            rows.append(dict(week=17 + i, week_start=(LAUNCH + pd.Timedelta(weeks=8 + i)).date(),
                             scenario=scenario, night_orders=point[i], orders_lo80=lo80, orders_hi80=hi80,
                             orders_lo95=lo95, orders_hi95=hi95, variable_margin_per_order=margin,
                             fixed_store_cost=fixed, contribution_margin=point[i] * margin - fixed,
                             margin_lo80=bounds80[0], margin_hi80=bounds80[1],
                             margin_lo95=bounds[0], margin_hi95=bounds[1]))
    return history, pd.DataFrame(rows)


def main():
    orders = pd.read_parquet(OUT / "orders_clean.parquet")
    orders["created_at_ist"] = pd.to_datetime(orders["created_at_ist"])
    orders = orders.loc[orders.created_at_ist.ge(START) & orders.created_at_ist.lt(END)].copy()
    orders["night"] = orders.created_at_ist.dt.hour.isin([0, 1, 2, 3])
    assignment = pd.read_csv(RAW / "experiment_assignment.csv")
    if not assignment.customer_id.is_unique:
        raise ValueError("Duplicate assigned customers")
    costs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8-sig"))
    riders = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    stores = pd.read_csv(RAW / "stores.csv")
    did = halo(orders, assignment)
    history, projection = forecast(orders, costs, riders, stores)
    OUT.mkdir(parents=True, exist_ok=True)
    did.to_csv(OUT / "bonus_halo_did.csv", index=False)
    history.to_csv(OUT / "night_economics_weekly.csv", index_label="week")
    projection.to_csv(OUT / "bonus_forecast_4w.csv", index=False)
    fmt = lambda x: f"{x:,.4f}"
    print("=== Daytime halo DiD ===")
    print("Post-launch adoption defines groups. Estimates are descriptive and subject to selection bias.")
    print(did.to_string(index=False, float_format=fmt))
    print("\n=== Weekly night history ===")
    print(history.to_string(float_format=fmt))
    print("\n=== Four-week forecast ===")
    print("Holt additive trend. Intervals use 10,000 seeded Gaussian-error simulation paths.")
    print("Scenarios assume zero incremental demand lift and Week 16 unit economics.")
    print("Margin intervals reflect demand uncertainty conditional on fixed unit economics.")
    print(projection.to_string(index=False, float_format=fmt))


if __name__ == "__main__":
    main()

"""Independent pandas calculation of M3 answers. No DuckDB or SQL is used."""
from pathlib import Path
import json

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
TOLERANCE = 0.01


def main():
    orders = pd.read_parquet(PROCESSED / "orders_clean.parquet")
    orders["created_at_ist"] = pd.to_datetime(orders["created_at_ist"])
    orders["order_date_ist"] = orders["created_at_ist"].dt.normalize()
    orders["night"] = orders["created_at_ist"].dt.hour.isin([0, 1, 2, 3])
    orders["period"] = orders["night"].map({True: "Night", False: "Day"})
    launched = orders.loc[orders["created_at_ist"] >= pd.Timestamp("2026-09-28")].copy()
    stores = pd.read_csv(RAW / "stores.csv")
    riders = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    costs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8-sig"))
    assignments = pd.read_csv(RAW / "experiment_assignment.csv")
    raw_orders = pd.read_csv(RAW / "orders.csv", usecols=["order_id", "source_system"])

    # Include every enabled store on every calendar date, including empty nights.
    enabled = stores.loc[stores["night_enabled"], ["store_id", "city"]]
    dates = pd.DataFrame({"order_date_ist": pd.date_range("2026-09-28", orders["order_date_ist"].max())})
    grid = enabled.merge(dates, how="cross")
    counts = (launched.loc[launched["night"]].groupby(["store_id", "order_date_ist"])
              .size().rename("night_orders").reset_index())
    grid = grid.merge(counts, on=["store_id", "order_date_ist"], how="left")
    grid["night_orders"] = grid["night_orders"].fillna(0)
    grid["cost"] = costs["night_store_cost_per_store_per_night_inr"]
    print(f"Enabled store-nights: {len(grid):,}; zero-order store-nights: {(grid.night_orders == 0).sum():,}")
    launched["revenue"] = (costs["gross_margin_on_goods"] * (launched["gmv"] - launched["discount"])
                           + launched["delivery_fee"])
    launched["rider"] = launched["created_at_ist"].dt.hour.map(riders)
    assert launched["rider"].notna().all(), "Missing rider cost"
    launched["variable_margin"] = launched["revenue"] - launched["rider"] - costs["packaging_cost_per_order"]

    answers = {}

    def put(q, segment, metric, value):
        answers[(q, segment, metric)] = float(value)

    put(1, "All", "delivered_orders", len(orders))
    net = launched.groupby("city")["net_gmv"].sum().sort_values(ascending=False)
    for city, value in net.items():
        put(2, city, "net_gmv", value)
        put(2, city, "rank", net.rank(ascending=False, method="min")[city])
    put(3, "All", "night_share_pct", 100 * launched["night"].mean())
    for period, group in launched.groupby("period"):
        put(4, period, "average_gmv", group["gmv"].mean())
        put(5, period, "on_time_pct", 100 * (group["delivered_minutes"] <= group["promised_minutes"]).mean())
        store_cost = grid["cost"].sum() if period == "Night" else 0
        put(6, period, "margin_per_order", (group["variable_margin"].sum() - store_cost) / len(group))
        put(9, period, "refund_rate_pct", 100 * group["refund_gmv"].sum() / group["gmv"].sum())
    night = launched.loc[launched["night"]]
    city_margin = night.groupby("city")["variable_margin"].sum().sub(grid.groupby("city")["cost"].sum())
    city_margin = city_margin / night.groupby("city").size()
    put(7, city_margin.idxmin(), "night_margin_per_order", city_margin.min())
    repeats = night.groupby("customer_id").size()
    put(8, "All", "night_repeat_pct", 100 * (repeats >= 2).mean())
    put(10, "All", "duplicate_rows_removed", raw_orders["order_id"].duplicated().sum())
    put(11, "All", "utc_raw_rows", raw_orders["source_system"].eq("legacy_pos").sum())
    per_user = assignments.copy()
    per_user["night_orders"] = per_user["customer_id"].map(night.groupby("customer_id").size()).fillna(0)
    rates = per_user.groupby("experiment_group")["night_orders"].mean()
    for group, rate in rates.items():
        put(12, group, "night_orders_per_assigned_user", rate)
    put(12, "free_delivery_vs_control", "lift_pct", 100 * (rates["free_delivery"] / rates["control"] - 1))

    actual = pd.read_csv(PROCESSED / "answers_12.csv").set_index(["question", "segment", "metric"])["value"]
    expected = pd.Series(answers, dtype=float)
    expected.index = pd.MultiIndex.from_tuples(expected.index, names=actual.index.names)
    all_passed = True
    for q in range(1, 13):
        a = actual[actual.index.get_level_values("question") == q]
        e = expected[expected.index.get_level_values("question") == q]
        passed = (a.index.is_unique and set(a.index) == set(e.index)
                  and ((a - e).abs() <= TOLERANCE).all())
        print(f"{'PASS' if passed else 'FAIL'} Q{q}")
        if not passed:
            print(pd.concat([a.rename("SQL"), e.rename("pandas")], axis=1))
        all_passed &= passed
    if not all_passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

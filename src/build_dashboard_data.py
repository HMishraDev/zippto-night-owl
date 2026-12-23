"""Build lightweight, additive dashboard CSVs from M1 inputs."""
from pathlib import Path
import json

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
LAUNCH = pd.Timestamp("2026-09-28")
DIM = ["week_num", "week_start_ist", "period_scope", "period", "city", "hour_band", "experiment_group"]
ADDITIVE = ["orders", "gmv", "discount", "refunds", "delivery_fee", "net_revenue",
            "rider_cost", "packaging_cost", "night_store_cost", "on_time_orders"]


def main():
    orders = pd.read_parquet(OUT / "orders_clean.parquet")
    assignment = pd.read_csv(RAW / "experiment_assignment.csv")[["customer_id", "experiment_group"]]
    stores = pd.read_csv(RAW / "stores.csv")[["store_id", "night_enabled"]]
    riders = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    costs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8-sig"))
    orders = orders.merge(assignment, on="customer_id", how="left", validate="many_to_one")
    missing = orders.experiment_group.isna()
    print(f"Unassigned orders: {missing.sum():,}")
    orders["experiment_group"] = orders.experiment_group.fillna("Unassigned")
    orders = orders.merge(stores, on="store_id", how="left", validate="many_to_one")
    if orders.night_enabled.isna().any():
        raise ValueError("Unknown store IDs")
    orders["created_at_ist"] = pd.to_datetime(orders.created_at_ist)
    orders["date"] = orders.created_at_ist.dt.normalize()
    orders["week_start_ist"] = orders.date - pd.to_timedelta(orders.date.dt.dayofweek, unit="D")
    orders["period_scope"] = np.where(orders.created_at_ist >= LAUNCH,
                                      "Since Launch (W9-W16)", "Pre-Launch (W1-W8)")
    hour = orders.created_at_ist.dt.hour
    orders["period"] = np.where(hour < 4, "Night", "Day")
    orders["hour_band"] = np.select([hour < 4, hour < 6, hour < 22],
                                    [hour.astype(str).str.zfill(2), "04-05", "06-21"], default="22-23")
    orders["orders"] = 1
    orders["refunds"] = orders.refund_gmv
    orders["net_revenue"] = (costs["gross_margin_on_goods"] * (orders.gmv - orders.discount)
                             + orders.delivery_fee)
    orders["rider_cost"] = hour.map(riders)
    if orders.rider_cost.isna().any():
        raise ValueError("Missing rider cost")
    orders["packaging_cost"] = costs["packaging_cost_per_order"]
    eligible = ((orders.created_at_ist >= LAUNCH) & orders.period.eq("Night") & orders.night_enabled)
    orders["night_store_cost"] = 0.0
    # Count across all hours and experiment arms before assigning each order its share.
    n = orders.loc[eligible].groupby(["store_id", "date"])["order_id"].transform("size")
    orders.loc[eligible, "night_store_cost"] = costs["night_store_cost_per_store_per_night_inr"] / n
    orders["on_time_orders"] = orders.is_on_time.astype(int)
    cube = orders.groupby(DIM, as_index=False, dropna=False)[ADDITIVE].sum()
    rollup = orders.groupby(["customer_id"] + [c for c in DIM if c != "week_start_ist"],
                            as_index=False, dropna=False)["orders"].sum()
    OUT.mkdir(parents=True, exist_ok=True)
    cube.to_csv(OUT / "dashboard_cube.csv", index=False)
    rollup.to_csv(OUT / "dashboard_customer_rollup.csv.gz", index=False,
                  compression={"method": "gzip", "mtime": 0})

    launch = cube.loc[cube.period_scope == "Since Launch (W9-W16)"]
    day, night = (launch.loc[launch.period == p] for p in ["Day", "Night"])
    def margin(frame):
        return (frame.net_revenue.sum() - frame.rider_cost.sum() - frame.packaging_cost.sum()
                - frame.night_store_cost.sum()) / frame.orders.sum()
    saved = pd.read_csv(OUT / "dashboard_customer_rollup.csv.gz")
    customers = saved.loc[(saved.period_scope == "Since Launch (W9-W16)") & (saved.period == "Night")]
    per_user = customers.groupby("customer_id").orders.sum()
    checks = [
        ("All orders", cube.orders.sum(), 316981, 0),
        ("Since launch day orders", day.orders.sum(), 144383, 0),
        ("Since launch night orders", night.orders.sum(), 29343, 0),
        ("Night fixed cost", night.night_store_cost.sum(), 2060800, .01),
        ("Night margin/order", margin(night), -21.5218, .01),
        ("Day margin/order", margin(day), 97.1743, .01),
        ("Night on-time %", 100 * night.on_time_orders.sum() / night.orders.sum(), 80.3122, .01),
        ("Day on-time %", 100 * day.on_time_orders.sum() / day.orders.sum(), 66.5840, .01),
        ("Night repeat %", 100 * (per_user >= 2).mean(), 85.7159, .01),
        ("Rollup orders", saved.orders.sum(), cube.orders.sum(), 0),
    ]
    for name, actual, expected, tolerance in checks:
        passed = abs(actual - expected) <= tolerance
        print(f"{'PASS' if passed else 'FAIL'} {name}: {actual:,.4f} (expected {expected:,.4f})")
    for name in ["dashboard_cube.csv", "dashboard_customer_rollup.csv.gz"]:
        print(f"{name}: {(OUT / name).stat().st_size / 1024**2:.2f} MiB")
    if any(abs(a - e) > t or not np.isfinite(a) for _, a, e, t in checks):
        raise SystemExit("Dashboard data validation failed")


if __name__ == "__main__":
    main()

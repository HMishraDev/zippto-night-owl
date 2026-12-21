"""Read-only audit of the M1 raw inputs. Run: python src/audit_raw_data.py"""

from pathlib import Path
import json

import pandas as pd


RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def section(title):
    print(f"\n{'=' * 18} {title} {'=' * 18}")


def show(label, value):
    print(f"\n{label}")
    print(value.to_string() if isinstance(value, (pd.DataFrame, pd.Series)) else value)


def counts(series):
    return series.value_counts(dropna=False)


def main():
    frames = {}
    section("CSV inventory")
    for path in sorted(RAW.glob("*.csv")):
        # Preserve literal whitespace and empty fields for inspection.
        df = pd.read_csv(path, keep_default_na=False)
        frames[path.name] = df
        section(path.name)
        print(f"Rows: {len(df):,}")
        show("Columns, inferred dtypes, empty/null counts",
             pd.DataFrame({"dtype": df.dtypes.astype(str),
                           "null_or_empty": (df.isna() | df.eq("")).sum()}))

    section("JSON inventory")
    for path in sorted(RAW.glob("*.json")):
        raw = path.read_text(encoding="utf-8-sig")
        show(path.name, raw)
        try:
            obj = json.loads(raw)
            table = pd.json_normalize(obj)
            show("Parsed fields and dtypes", table.dtypes)
        except (ValueError, TypeError) as exc:
            print(f"JSON parse error: {exc}")

    orders = frames["orders.csv"]
    customers = frames["customers.csv"]
    section("Orders")
    print(f"Raw rows: {len(orders):,}")
    print(f"Exact full-row duplicates beyond first: {orders.duplicated().sum():,}")
    non_refund = orders.loc[orders["status"].ne("REFUNDED")]
    true_dup = non_refund["order_id"].duplicated(keep=False)
    print(f"Repeated order_id rows beyond first (all statuses): {orders['order_id'].duplicated().sum():,}")
    print(f"Repeated order_id rows beyond first (excluding REFUNDED): {non_refund['order_id'].duplicated().sum():,}")
    print(f"Distinct repeated non-refund IDs: {non_refund.loc[true_dup, 'order_id'].nunique():,}")
    sample_ids = non_refund.loc[true_dup, "order_id"].drop_duplicates().head(5)
    show("Five repeated non-refund IDs, all raw rows (including refunds)",
         orders.loc[orders["order_id"].isin(sample_ids)].sort_values("order_id"))
    for col in ["city", "status", "source_system"]:
        values = counts(orders[col])
        if col == "city":
            values.index = values.index.map(repr)
        show(f"{col} counts", values)
    show("Sample raw timestamps by source",
         orders.groupby("source_system", dropna=False)["created_at"].head(5).to_frame()
         .join(orders["source_system"]))
    utc = orders["created_at"].astype(str).str.contains(r"(?:Z|[+]00:00|[+]0000)$", regex=True)
    print(f"Raw rows explicitly stamped UTC: {utc.sum():,}")
    show("Raw timestamp min / max (lexical, mixed formats)",
         orders["created_at"].agg(["min", "max"]))
    negative = pd.to_numeric(orders["gmv"], errors="coerce").lt(0)
    refunds = orders.loc[negative | orders["status"].eq("REFUNDED")]
    print(f"Negative GMV rows: {negative.sum():,}")
    print(f"Negative GMV or REFUNDED rows: {len(refunds):,}")
    show("Refund/negative status breakdown", counts(refunds["status"]))
    delivered_ids = set(orders.loc[orders["status"].eq("DELIVERED"), "order_id"])
    matched = refunds["order_id"].isin(delivered_ids)
    print(f"Refund/negative rows matching delivered ID: {matched.sum():,}; unmatched: {(~matched).sum():,}")

    section("Test account and order indicators")
    # Flag explicit test markers in available identifying fields for review.
    def marker_mask(df):
        mask = pd.Series(False, index=df.index)
        for col in df.columns:
            if col.lower() in {"is_test", "test", "is_test_order", "is_test_account"}:
                mask |= df[col].astype(str).str.lower().isin(["true", "1", "yes", "y"])
            elif any(key in col.lower() for key in ("email", "name", "promo", "customer_id", "account")):
                mask |= df[col].astype(str).str.contains(r"test|dummy|sandbox|qa[_@-]", case=False, regex=True, na=False)
        return mask

    customer_mask = marker_mask(customers)
    order_mask = marker_mask(orders)
    linked = orders["customer_id"].isin(customers.loc[customer_mask, "customer_id"])
    combined = order_mask | linked
    print(f"Flagged customer rows: {customer_mask.sum():,}")
    print(f"Directly flagged order rows: {order_mask.sum():,}")
    print(f"Orders linked to flagged customers: {linked.sum():,}")
    print(f"Distinct flagged order rows (union): {combined.sum():,}")
    show("Customer examples", customers.loc[customer_mask].head(5))
    show("Order examples", orders.loc[combined].head(5))

    section("Stores")
    stores = frames["stores.csv"]
    enabled = stores["night_enabled"].astype(str).str.lower().isin(["true", "1", "yes"])
    print(f"Total stores: {len(stores):,}; night-enabled: {enabled.sum():,}")
    show("Stores by city", stores.assign(enabled=enabled).groupby("city", dropna=False)
         .agg(total=("store_id", "size"), night_enabled=("enabled", "sum")))
    section("Full hourly rider costs")
    show("cost_rider_by_hour.csv", frames["cost_rider_by_hour.csv"])
    section("Experiment assignment")
    exp = frames["experiment_assignment.csv"]
    show("Group counts", counts(exp["experiment_group"]))
    show("Null or empty counts", (exp.isna() | exp.eq("")).sum())
    print(f"Repeated customer_id rows beyond first: {exp['customer_id'].duplicated().sum():,}")
    print(f"Distinct repeated customer IDs: {exp.loc[exp['customer_id'].duplicated(keep=False), 'customer_id'].nunique():,}")


if __name__ == "__main__":
    main()

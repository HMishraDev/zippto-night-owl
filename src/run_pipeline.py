"""Run the M1 DuckDB cleaning pipeline from any working directory."""

from pathlib import Path
import csv
import os

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def main():
    os.chdir(ROOT)
    output = ROOT / "data" / "processed"
    output.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(":memory:") as con:
        con.execute((ROOT / "sql" / "01_data_cleaning.sql").read_text(encoding="utf-8"))
        print("\nDATA QUALITY AUDIT")
        with (output / "data_quality_audit.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
        for row in rows:
            print(" | ".join(value.ljust(widths[i]) for i, value in enumerate(row)))

        def scalar(query):
            return con.execute(query).fetchone()[0]

        delivered = scalar("SELECT count(*) FROM orders_clean")
        refunds = scalar("SELECT count(*) FROM refunds_clean")
        matched = scalar("""SELECT count(*) FROM refunds_clean r
            WHERE EXISTS (SELECT 1 FROM orders_clean d WHERE d.order_id = r.parent_order_id)""")
        print(f"\nRefund match rate: {matched}/{refunds} ({matched / refunds:.2%})" if refunds else "\nNo refunds")
        checks = [
            ("Raw rows", scalar("SELECT count(*) FROM raw_orders"), 340249),
            ("UTC rows", scalar("SELECT count(*) FROM time_orders WHERE is_utc"), 102224),
            ("Order ID duplicates removed", scalar("SELECT count(*) FROM raw_orders") -
             scalar("SELECT count(*) FROM dedup_orders"), 3702),
            ("Unique cities", scalar("SELECT count(DISTINCT city) FROM orders_clean"), 4),
            ("Duplicate delivered IDs", scalar("SELECT count(*) - count(DISTINCT order_id) FROM orders_clean"), 0),
            ("Test orders remaining", scalar("""SELECT count(*) FROM orders_clean WHERE is_test
                OR customer_id = 'C_TEST_QA' OR order_id LIKE 'T%'"""), 0),
            ("Unmatched refunds", refunds - matched, 0),
            ("Delivered rows", delivered, 316981),
        ]
        print("\nVERIFICATION")
        for label, actual, expected in checks:
            print(f"{'PASS' if actual == expected else 'FAIL'} {label}: {actual:,} (expected {expected:,})")
        if any(actual != expected for _, actual, expected in checks):
            raise SystemExit("Verification failed. Review the audit before using outputs.")


if __name__ == "__main__":
    main()

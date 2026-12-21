"""Run M2 and M3 from the project root. Inputs are read-only."""
from pathlib import Path
import os

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def main():
    os.chdir(ROOT)
    out = ROOT / "data" / "processed"
    out.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(":memory:") as con:
        con.execute("SET threads = 1")
        for name in ("02_unit_economics.sql", "03_12_questions.sql"):
            con.execute((ROOT / "sql" / name).read_text(encoding="utf-8"))
        exports = {
            "unit_economics_summary.csv": "SELECT * FROM economics_summary ORDER BY period",
            "unit_economics_city_period.csv": "SELECT * FROM economics_city_period ORDER BY city, period",
            "unit_economics_city_hour.csv": "SELECT * FROM economics_city_hour ORDER BY city, hour_band",
            "answers_12.csv": """SELECT question, segment, metric, value,
                'Q' || question AS query_ref FROM answers ORDER BY question, segment, metric""",
        }
        for filename, query in exports.items():
            con.execute(f"COPY ({query}) TO 'data/processed/{filename}' (FORMAT CSV, HEADER)")
        grid = con.execute("SELECT count(*), count(*) FILTER (WHERE n = 0) FROM store_nights").fetchone()
        print(f"Enabled store-nights: {grid[0]:,}; zero-order store-nights: {grid[1]:,}")
        print("Store cost allocation: occupied nights across orders; empty nights equally across hours 00–03.")
        print("Net revenue uses gross GMV less discount, per cost_sheet.json. Refund-adjusted revenue is also shown.")
        for title, query in [
            ("M2 Night / Day", """SELECT *, (revenue_after_refunds - rider_cost - packaging_cost -
                night_store_cost) / nullif(orders, 0) AS margin_per_order_after_refunds
                FROM economics_summary ORDER BY period"""),
            ("M2 City / Night / Day", exports["unit_economics_city_period.csv"]),
            ("M2 City / Hour Band", exports["unit_economics_city_hour.csv"]),
            ("M3 Answers", exports["answers_12.csv"]),
        ]:
            print(f"\n=== {title} ===")
            print(con.execute(query).fetchdf().to_string(index=False, float_format=lambda x: f"{x:,.4f}"))


if __name__ == "__main__":
    main()

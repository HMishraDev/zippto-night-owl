# Zippto Night Owl

An audit of 340,249 quick-commerce rows yielded 316,981 delivered orders across 16 weeks and four cities.
Charge INR 25 on all night orders and pause Hyderabad and Gurugram night operations. At constant volume, eight-week night margin moves from INR -631,513.43 to INR 153,887.70, a modeled INR 785,401.13 improvement.

## Submission links

| Deliverable | Link |
|---|---|
| Live Dashboard, 6 tabs on Streamlit Cloud | [Open dashboard](https://zippto-night-owl-axzfiorbgfskon8qtunfcc.streamlit.app) |
| Full Report, 10 pages, with CFO memo on page 1 and a 2-page SQL appendix | [Report PDF](https://github.com/HMishraDev/zippto-night-owl/blob/main/report/zippto_night_owl_report.pdf) |
| Standalone 1-Page CFO Memo | [Memo PDF](https://github.com/HMishraDev/zippto-night-owl/blob/main/report/cfo_memo.pdf) |
| AI Judgment Log (M7) | [AI log](https://github.com/HMishraDev/zippto-night-owl/blob/main/ai_log.md) |

Free-tier Streamlit apps may sleep after roughly 12 hours of inactivity. Select **Yes, get this app back up!** to wake the app.

## Key findings and action impact

Eight-week night contribution margin, INR. Each cell shows margin and change from baseline.

| Night operations | Current fee mix | INR 25 on every order |
|---|---:|---:|
| All cities | -631,513.43 (baseline) | -237,663.43 (+393,850.00) |
| Pause Hyderabad + Gurugram | -102,237.30 (+529,276.13) | +153,887.70 (+785,401.13) |

### Margin definitions

| Measure | Definition |
|---|---|
| INR -21.52/order | Actual eight-week night contribution after fixed store costs. INR 2,300 per store-night totals INR 2,060,800 across 896 store-nights, or INR 70.23/order. |
| INR -8.10/order | Dashboard What-If default with INR 25 charged on every night order, all cities open and volume fixed. |
| INR +37.26 vs +61.99/order | M4 treatment vs control **variable** margin. Excludes fixed store-night costs. |

## Results by milestone

| Milestone | Result |
|---|---|
| M1 | 340,249 → 316,981 delivered; 102,224 UTC rows; 3,702 duplicate IDs; 900 test rows removed; 10,005/10,005 cleaned -R refunds linked; 8,661 cancelled excluded. |
| M2 | Day INR +97.17/order, Night INR -21.52/order. Night margin/order: Bengaluru -1.77, Mumbai -9.41, Gurugram -50.65, Hyderabad -52.14. |
| M4 | SRM p=0.339. Night frequency lift fell from +36.57% in W1 to -0.03% in W8 (p=0.994). Variable margin/user fell 30.96% (p=5.50e-48). |
| Bonus | Daytime Halo DiD p=0.0889 for orders/user and p=0.1102 for GMV/user. Holt forecast covers W17–W20. |

## The 12 business questions

Since launch means 28 September 2026 onward, in IST. Full precision is in [answers_12.csv](data/processed/answers_12.csv). Queries are in [sql/03_12_questions.sql](sql/03_12_questions.sql), with M2 calculations in [sql/02_unit_economics.sql](sql/02_unit_economics.sql).

| # | Question | Answer |
|---|---|---|
| Q1 | Delivered orders, all weeks | 316,981 |
| Q2 | Net GMV by city since launch | Bengaluru INR 32,123,771.74; Mumbai INR 29,164,027.49; Gurugram INR 17,017,372.66; Hyderabad INR 16,815,852.52 |
| Q3 | Night share of orders | 16.89% |
| Q4 | Average order value | Night INR 475.08; Day INR 575.30 |
| Q5 | On-time rate | Night 80.31%; Day 66.58% |
| Q6 | Contribution per order | Night INR -21.52; Day INR +97.17 |
| Q7 | Lowest night margin per order | Hyderabad, INR -52.14 |
| Q8 | Night repeat rate | 85.72% |
| Q9 | Refund rate | Night 2.72%; Day 1.81% |
| Q10 | Duplicate rows removed by order ID | 3,702 |
| Q11 | Raw UTC rows | 102,224 |
| Q12 | Night orders per assigned user | Free delivery 0.7467; control 0.6501; lift +14.85% |

## Dashboard overview (M5)

Six tabs cover Executive Summary, Filtered Explorer & Drill-Down (M5), Unit Economics (M2), Experiment & Novelty (M4), Halo & 4-Week Forecast, and 12 Questions & Data Audit.

The Explorer supports City, Hour Band, Week and Experiment Group filters, plus a since-launch/all-weeks scope toggle. It recalculates Orders, GMV, AOV, Margin/Order, exact deduplicated Repeat Rate % from [dashboard_customer_rollup.csv.gz](data/processed/dashboard_customer_rollup.csv.gz), On-Time % and Refund Rate %. Drill down by one or two dimensions and export the filtered table as CSV. What-If defaults are INR 25 delivery fee and INR 2,300 per store-night.

## Repository structure

```text
.
├── .gitignore
├── README.md
├── ai_log.md
├── audit_output.txt
├── requirements.txt
├── dashboard/app.py
├── data/processed/
│   ├── answers_12.csv
│   ├── bonus_forecast_4w.csv
│   ├── bonus_halo_did.csv
│   ├── dashboard_cube.csv
│   ├── dashboard_customer_rollup.csv.gz
│   ├── data_quality_audit.csv
│   ├── experiment_summary.csv
│   ├── experiment_weekly_novelty.csv
│   ├── night_economics_weekly.csv
│   ├── orders_clean.parquet
│   ├── refunds_clean.parquet
│   ├── unit_economics_city_hour.csv
│   ├── unit_economics_city_period.csv
│   └── unit_economics_summary.csv
├── report/
│   ├── cfo_memo.md
│   ├── cfo_memo.pdf
│   ├── zippto_night_owl_report.pdf
│   └── figures/
│       ├── fig1_city_night_margin.png
│       ├── fig2_unit_econ_waterfall.png
│       ├── fig3_novelty_decay.png
│       └── fig4_forecast_scenarios.png
├── sql/
│   ├── 01_data_cleaning.sql
│   ├── 02_unit_economics.sql
│   └── 03_12_questions.sql
└── src/
    ├── audit_raw_data.py
    ├── bonus_analysis.py
    ├── build_dashboard_data.py
    ├── build_report.py
    ├── experiment_stats.py
    ├── run_analytics.py
    ├── run_pipeline.py
    └── verify_12_questions.py
```

`data/raw/` and `tmp/` are gitignored. The deployed dashboard reads processed CSVs only.

## Reproduce locally

Place the supplied dataset in `data/raw/`. From the repository root:

```powershell
python -m pip install -r requirements.txt
python -m pip install duckdb pyarrow scipy statsmodels matplotlib reportlab pypdf
python src/audit_raw_data.py
python src/run_pipeline.py
python src/run_analytics.py
python src/verify_12_questions.py
python src/experiment_stats.py
python src/bonus_analysis.py
python src/build_dashboard_data.py
python src/build_report.py
streamlit run dashboard/app.py
```

The extra packages support local analysis and PDF generation. Streamlit Cloud uses the four dependencies in `requirements.txt`.

## Limitations and guardrails

- The action matrix holds volume and variable costs fixed. After pausing Hyderabad and Gurugram and charging INR 25, break-even is 87.01% of retained-city volume. A 12.99% drop erases the modeled profit.
- Store exits may lag. Stranded overhead reduces the savings from a pause. Track on-time and refund rates weekly.
- Refund-adjusted revenue puts baseline night margin at INR -714,893.05. The main analysis follows the cost-sheet revenue definition before refunds.
- Halo groups are defined by post-launch adoption. The DiD is non-causal and may reflect selection or different trends.
- Holt uses eight weekly observations. The forecast retains all four cities and assumes no incremental demand lift.

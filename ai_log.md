# AI Judgment Log (M7)

## Where AI Helped

Codex scaffolded DuckDB cleaning and economics queries, the 12-question SQL and pandas cross-check, Streamlit layouts and filters, Matplotlib figures, ReportLab PDFs, and validation scripts. The outputs were reviewed against the brief and processed data.

## How I Verified Independently

- `src/verify_12_questions.py` recomputes Q1-Q12 in pandas and checks SQL results within 0.01.
- M1 accounts for raw rows, duplicate IDs, tests, refunds and cancellations through `data_quality_audit.csv`.
- `src/build_dashboard_data.py` checks order counts, fixed costs, margin, on-time rates and deduplicated repeat rate. `src/build_report.py` checks the cube, answers and action matrix.
- M4 checks the assignment split with a chi-square test and pre-launch balance with Welch tests. The dashboard was checked with Streamlit runtime tests, including combined filters. Rendered PDF PNGs were inspected for layout, currency and SQL operators.

## Concrete Cases Where AI Was Wrong / Incomplete - Caught & Fixed

### M1 Audit Catch (Day 1)
- **Where AI was wrong:** Codex's initial audit script joined REFUNDED rows on exact order_id and reported 10,128 unmatched refunds.
- **How I caught & fixed it:** Manually inspected sample REFUNDED rows and found they use a -R suffix (e.g., O0306630-R) plus 123 duplicate refund rows. Updated cleaning SQL to strip -R when linking refunds to delivered orders.

### M5 Dashboard & Bonus Verification (Day 2)
- **Where AI slipped:** Codex initially set the Streamlit sidebar fixed-cost slider default to INR 2,250 instead of the exact INR 2,300 from cost_sheet.json.
- **How I caught & fixed it:** Compared the live sidebar default against cost_sheet.json during visual QA and updated the slider default to 2300 (step=50) before deploying to Streamlit Cloud.
- **Methodological caveat kept:** Bonus 1 (Daytime Halo DiD) uses adoption-based grouping, which limits causal interpretation; flagged explicitly in dashboard and CFO memo rather than over-claiming causality.

### M5 filters and repeat rate

The initial dashboard lacked the brief's full filter and KPI set. Averaging precomputed repeat rates cannot deduplicate customers across slices. The Explorer now uses `dashboard_customer_rollup.csv.gz` to count each customer within the selected slice.

### M4 report table

The first report table omitted the variable-margin qualifier, uncertainty column and conversion units. It displayed underflowed p-values as zero and long floats. The revised table labels variable margin, includes differences and 95% CIs, uses percentage points for conversion and formats underflow as <1e-300.

### Report visual QA

Scratch PNGs under `tmp/pdfs/` were tracked in an earlier commit. They were removed from tracking and `tmp/` is ignored. The city-margin figure title needed more space at the top; title and save padding were increased after visual review.

## Analytical Judgment & Caveats Kept

- The halo comparison groups customers by post-launch adoption. Its DiD is descriptive and cannot establish causality.
- The action matrix holds demand constant. The report shows the 87.01% retained-volume break-even threshold and notes possible stranded store costs.
- The optional chat add-on was not built, preserving time for accuracy checks and submission work.
- The dashboard defaults to INR 25 per delivery and INR 2,300 per store-night, aligned with the cost sheet.

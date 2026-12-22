# AI Judgment Log (M7)

Log of where Codex helped, how outputs were verified, and any mistakes caught.

## M1 Audit Catch (Day 1)
- **Where AI was wrong:** Codex's initial audit script joined REFUNDED rows on exact order_id and reported 10,128 unmatched refunds.
- **How I caught & fixed it:** Manually inspected sample REFUNDED rows and found they use a -R suffix (e.g., O0306630-R) plus 123 duplicate refund rows. Updated cleaning SQL to strip -R when linking refunds to delivered orders.

## M5 Dashboard & Bonus Verification (Day 2)
- **Where AI slipped:** Codex initially set the Streamlit sidebar fixed-cost slider default to INR 2,250 instead of the exact INR 2,300 from cost_sheet.json.
- **How I caught & fixed it:** Compared the live sidebar default against cost_sheet.json during visual QA and updated the slider default to 2300 (step=50) before deploying to Streamlit Cloud.
- **Methodological caveat kept:** Bonus 1 (Daytime Halo DiD) uses adoption-based grouping, which limits causal interpretation; flagged explicitly in dashboard and CFO memo rather than over-claiming causality.

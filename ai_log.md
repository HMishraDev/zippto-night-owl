# AI Judgment Log (M7)

Log of where Codex helped, how outputs were verified, and any mistakes caught.

## M1 Audit Catch (Day 1)
- **Where AI was wrong:** Codex's initial audit script joined REFUNDED rows on exact order_id and reported 10,128 unmatched refunds.
- **How I caught & fixed it:** Manually inspected sample REFUNDED rows and found they use a -R suffix (e.g., O0306630-R) plus 123 duplicate refund rows. Updated cleaning SQL to strip -R when linking refunds to delivered orders.
